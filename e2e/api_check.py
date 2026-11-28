"""End-to-end check of a deployed Ishara API, called the way the web app calls it.

Every JSON response is validated against contracts/openapi.json for its route and status, and every
error must use the contract error format with request_id equal to the X-Request-ID header.

Run from the repo root:
    python e2e/make_audio.py              # once, writes the test speech to e2e/.out/
    python e2e/api_check.py --api https://ishara-api-dev... --web https://ishara-web-dev...
Needs: pip install httpx jsonschema
Exit code: 0 all passed, 1 a check failed, 2 the API is unreachable or not the Ishara API.
"""

from __future__ import annotations

import argparse
import base64
import json
import struct
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT_DIR = HERE / ".out"
PREFIX = "/api/v1"
EXPECTED_CONTEXTS = {"pharmacy", "hospital", "bank", "administration", "police", "public"}
EVIL_ORIGIN = "https://evil.example"
REACH_TIMEOUT = httpx.Timeout(20.0, connect=10.0)
# Above the API's provider budgets (LLM 10 s, speech 15 s): a slow provider shows as an API error.
CALL_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
ASR_MAX_AUDIO_BYTES = 2 * 1024 * 1024
OVERSIZE_EXTRA_BYTES = 16 * 1024
MIN_TTS_BYTES = 1024
UNAVAILABLE = {502, 503, 504}
MOCK_TOKEN_MARKER = "MOCK"  # noqa: S105 (marker of the contract example token)
SPEECH_FILES = {"fr-FR": "speech_fr-FR.wav", "ar-MA": "speech_ar-MA.wav"}


@dataclass
class Result:
    name: str
    ok: bool | None  # None = skipped
    ms: float | None
    detail: str


class Contract:
    def __init__(self) -> None:
        self.spec = json.loads((REPO / "contracts" / "openapi.json").read_text(encoding="utf-8"))
        self.examples = json.loads(
            (REPO / "contracts" / "examples.json").read_text(encoding="utf-8")
        )

    def _schema(self, method: str, route: str, status: int) -> dict[str, Any] | None:
        op = self.spec["paths"].get(PREFIX + route, {}).get(method.lower())
        if op is None:
            return None
        resp = op["responses"].get(str(status))
        if resp is None:
            return None
        if "$ref" in resp:
            resp = self.spec["components"]["responses"][resp["$ref"].rsplit("/", 1)[-1]]
        return resp.get("content", {}).get("application/json", {}).get("schema")

    def problems(self, method: str, route: str, resp: httpx.Response) -> list[str]:
        """Contract problems in a JSON response, rooted like contracts/validate.py."""
        schema = self._schema(method, route, resp.status_code)
        if schema is None:
            return [f"status {resp.status_code} is not in the contract for {method} {route}"]
        try:
            body = resp.json()
        except ValueError:
            return [f"body is not JSON ({resp.headers.get('content-type', '?')})"]
        validator = Draft202012Validator({**schema, "components": self.spec["components"]})
        out = []
        for err in validator.iter_errors(body):
            path = "/".join(str(p) for p in err.absolute_path) or "<root>"
            out.append(f"{path}: {err.message[:120]}")
        return out


class Runner:
    def __init__(self, api: str, web: str) -> None:
        self.api = api.rstrip("/")
        self.web = web.rstrip("/")
        self.contract = Contract()
        self.client = httpx.Client(
            base_url=self.api, timeout=CALL_TIMEOUT, headers={"User-Agent": "ishara-e2e"}
        )
        self.results: list[Result] = []
        # One-line success detail per check, filled in by its `extra` callback.
        self.summary: dict[str, str] = {}

    def record(self, name: str, ok: bool | None, ms: float | None, detail: str = "") -> None:
        self.results.append(Result(name, ok, ms, detail))

    def call(
        self, method: str, route: str, **kwargs: Any
    ) -> tuple[httpx.Response | None, float, str]:
        start = time.perf_counter()
        try:
            resp = self.client.request(method, PREFIX + route, **kwargs)
        except httpx.HTTPError as exc:
            return None, (time.perf_counter() - start) * 1000, f"{type(exc).__name__}: {exc}"[:160]
        return resp, (time.perf_counter() - start) * 1000, ""

    def check_json(
        self,
        name: str,
        method: str,
        route: str,
        expect: int,
        extra=None,
        schema_route: str | None = None,
        **kwargs: Any,
    ) -> Any:
        """Checks status, schema and `extra(body) -> problems`; returns the body if all passed."""
        resp, ms, err = self.call(method, route, **kwargs)
        if resp is None:
            self.record(name, False, ms, err)
            return None
        problems = (
            []
            if resp.status_code == expect
            else [f"HTTP {resp.status_code} {error_code(resp)}, expected {expect}"]
        )
        problems += self.contract.problems(method, schema_route or route, resp)
        if resp.status_code >= 400:
            problems += self.error_problems(resp)
        body = None
        if not problems:
            body = resp.json()
            problems += extra(body) if extra else []
        summary = self.summary.pop(name, "")
        self.record(name, not problems, ms, "; ".join(problems) or summary)
        return body if not problems else None

    def error_problems(self, resp: httpx.Response, code: str | None = None) -> list[str]:
        try:
            err = resp.json().get("error", {})
        except (ValueError, AttributeError):
            return ["error body is not the contract error format"]
        out = []
        if code and err.get("code") != code:
            out.append(f"code {err.get('code')!r}, expected {code}")
        header = resp.headers.get("x-request-id")
        if not header:
            out.append("no X-Request-ID header")
        elif err.get("request_id") != header:
            out.append(f"request_id {err.get('request_id')!r} != X-Request-ID {header!r}")
        return out

    def check_error(
        self,
        name: str,
        method: str,
        route: str,
        status: int,
        code: str,
        schema_route=None,
        **kwargs,
    ):
        resp, ms, err = self.call(method, route, **kwargs)
        if resp is None:
            self.record(name, False, ms, err)
            return
        problems = (
            [] if resp.status_code == status else [f"HTTP {resp.status_code}, expected {status}"]
        )
        problems += self.contract.problems(method, schema_route or route, resp)
        problems += self.error_problems(resp, code)
        self.record(
            name, not problems, ms, "; ".join(problems) or f"{status} {code}, request_id matches"
        )

    # ---- checks -------------------------------------------------------------------------------

    def reachable(self) -> bool:
        start = time.perf_counter()
        try:
            resp = self.client.get(PREFIX + "/health", timeout=REACH_TIMEOUT)
        except httpx.HTTPError as exc:
            ms = (time.perf_counter() - start) * 1000
            self.record(
                "health", False, ms, f"API DOWN: {type(exc).__name__} after {ms / 1000:.0f} s"
            )
            return False
        ms = (time.perf_counter() - start) * 1000
        if resp.status_code in UNAVAILABLE and "x-request-id" not in resp.headers:
            # Answered by the Container Apps ingress, not the API: no replica is serving.
            self.record("health", False, ms, f"API DOWN: HTTP {resp.status_code} from the ingress")
            return False
        if "application/json" not in resp.headers.get("content-type", ""):
            self.record(
                "health",
                False,
                ms,
                f"NOT THE ISHARA API: HTTP {resp.status_code}, "
                f"{resp.headers.get('content-type', '?')} (placeholder image still deployed?)",
            )
            return False
        problems = [] if resp.status_code == 200 else [f"HTTP {resp.status_code}"]
        problems += self.contract.problems("GET", "/health", resp)
        body = resp.json() if not problems else {}
        self.record(
            "health",
            not problems,
            ms,
            "; ".join(problems)
            or f"version {body.get('version')}, model {body.get('model_version')}",
        )
        return not problems

    def contexts(self) -> list[str]:
        def extra(body):
            ids = {c["id"] for c in body}
            missing, unexpected = EXPECTED_CONTEXTS - ids, ids - EXPECTED_CONTEXTS
            self.summary["contexts"] = f"{len(ids)} contexts: {', '.join(sorted(ids))}"
            out = []
            if missing:
                out.append(f"missing {sorted(missing)}")
            if unexpected:
                out.append(f"unexpected {sorted(unexpected)}")
            return out

        body = self.check_json("contexts", "GET", "/contexts", 200, extra)
        return [c["id"] for c in body] if body else sorted(EXPECTED_CONTEXTS)

    def phrases(self, contexts: list[str]) -> None:
        for ctx in contexts:

            def extra(body, ctx=ctx):
                self.summary[f"phrases/{ctx}"] = f"{len(body)} phrases"
                return [] if body else ["empty phrase list"]

            self.check_json(
                f"phrases/{ctx}",
                "GET",
                f"/phrases/{ctx}",
                200,
                extra,
                schema_route="/phrases/{context}",
            )

    def cors(self) -> None:
        headers = {
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        }
        for origin, allowed in ((self.web, True), (EVIL_ORIGIN, False)):
            name = f"cors preflight {'web origin' if allowed else 'evil.example'}"
            resp, ms, err = self.call("OPTIONS", "/sessions", headers={**headers, "Origin": origin})
            if resp is None:
                self.record(name, False, ms, err)
                continue
            acao = resp.headers.get("access-control-allow-origin")
            if allowed:
                ok = resp.status_code in (200, 204) and acao == origin
                detail = f"HTTP {resp.status_code}, allow-origin {acao!r}"
            else:
                ok = acao not in (origin, "*")
                verdict = "refused" if ok else "ALLOWED"
                detail = f"HTTP {resp.status_code}, allow-origin {acao!r} ({verdict})"
            self.record(name, ok, ms, detail)

    def session(self) -> None:
        def extra(body):
            token = body["token"]
            self.summary["sessions"] = token_kind(token)
            return []

        self.check_json(
            "sessions",
            "POST",
            "/sessions",
            201,
            extra,
            json=self.contract.examples["sessions.request"]["value"],
        )

    def translate(self) -> None:
        def extra(body):
            self.summary["translate"] = (
                f"french: {body['french'][:60]!r}, uncertain {body['uncertain']}"
            )
            return [f"empty {k}" for k in ("darija", "arabic", "french") if not body[k].strip()]

        self.check_json(
            "translate",
            "POST",
            "/translate",
            200,
            extra,
            json=self.contract.examples["translate.request"]["value"],
        )

    def gloss(self) -> None:
        def extra(body):
            self.summary["gloss"] = (
                f"{len(body['signs'])} signs: {', '.join(s['gloss_id'] for s in body['signs'])}"
            )
            return (
                []
                if body["signs"] or body["fingerspell"] or body["unknown"]
                else ["no signs, fingerspell or unknown"]
            )

        self.check_json(
            "gloss",
            "POST",
            "/gloss",
            200,
            extra,
            json=self.contract.examples["gloss.request"]["value"],
        )

    def tts(self) -> None:
        resp, ms, err = self.call(
            "POST", "/tts", json=self.contract.examples["tts.request"]["value"]
        )
        if resp is None:
            self.record("tts", False, ms, err)
            return
        ctype = resp.headers.get("content-type", "")
        problems = (
            [] if resp.status_code == 200 else [f"HTTP {resp.status_code} {error_code(resp)}"]
        )
        if resp.status_code >= 400:
            problems += self.contract.problems("POST", "/tts", resp) + self.error_problems(resp)
        elif not ctype.startswith("audio/mpeg"):
            problems.append(f"content-type {ctype!r}")
        elif len(resp.content) < MIN_TTS_BYTES or not looks_like_mp3(resp.content):
            problems.append(f"{len(resp.content)} bytes, not MP3 data")
        self.record(
            "tts", not problems, ms, "; ".join(problems) or f"audio/mpeg, {len(resp.content)} bytes"
        )

    def asr(self) -> None:
        for lang, filename in SPEECH_FILES.items():
            name = f"asr {lang} (real speech)"
            path = OUT_DIR / filename
            if not path.exists():
                self.record(name, False, None, f"missing {path.name}: run python e2e/make_audio.py")
                continue

            def extra(body, lang=lang):
                out = []
                if not body["text"].strip():
                    out.append("empty transcript")
                if not 0.0 <= body["confidence"] <= 1.0:
                    out.append(f"confidence {body['confidence']} outside [0,1]")
                if body["lang"] != lang:
                    out.append(f"lang {body['lang']!r}, expected {lang}")
                self.summary[f"asr {lang} (real speech)"] = (
                    f"{body['text'][:50]!r} conf {body['confidence']:.2f}"
                )
                return out

            files = {"audio": (filename, path.read_bytes(), "audio/wav")}
            self.check_json(name, "POST", "/asr", 200, extra, files=files, data={"lang": lang})

    def errors(self) -> None:
        self.check_error(
            "error: unknown context",
            "GET",
            "/phrases/nowhere",
            404,
            "UNKNOWN_CONTEXT",
            schema_route="/phrases/{context}",
        )
        oversize = wav_header(ASR_MAX_AUDIO_BYTES + OVERSIZE_EXTRA_BYTES)
        self.check_error(
            "error: oversize audio",
            "POST",
            "/asr",
            413,
            "PAYLOAD_TOO_LARGE",
            files={"audio": ("big.wav", oversize, "audio/wav")},
            data={"lang": "fr-FR"},
        )
        self.check_error(
            "error: mp3 audio",
            "POST",
            "/asr",
            415,
            "UNSUPPORTED_MEDIA",
            files={"audio": ("speech.mp3", fake_mp3(), "audio/mpeg")},
            data={"lang": "fr-FR"},
        )
        self.check_error(
            "error: bad body",
            "POST",
            "/translate",
            422,
            "VALIDATION_ERROR",
            json={"recognition": "not an object", "context": "pharmacy"},
        )

    def run(self) -> int:
        if not self.reachable():
            return 2
        self.phrases(self.contexts())
        self.cors()
        self.session()
        self.translate()
        self.gloss()
        self.tts()
        self.asr()
        self.errors()
        return 0 if all(r.ok is not False for r in self.results) else 1


def error_code(resp: httpx.Response) -> str:
    try:
        return str(resp.json()["error"]["code"])
    except (ValueError, KeyError, TypeError):
        return ""


def token_kind(token: str) -> str:
    if MOCK_TOKEN_MARKER in token:
        return "token is the MOCK example (LiveKit not configured)"
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError):
        return "token is not a JWT"
    grant = claims.get("video", {})
    if grant.get("room"):
        ttl = claims.get("exp", 0) - claims.get("nbf", claims.get("iat", 0))
        return f"real LiveKit JWT, room grant, ttl {ttl // 60} min"
    return "JWT without a LiveKit room grant"


def looks_like_mp3(data: bytes) -> bool:
    return data.startswith(b"ID3") or (data[0] == 0xFF and data[1] & 0xE0 == 0xE0)


def wav_header(total_bytes: int) -> bytes:
    """A valid 16 kHz mono PCM WAV of silence, so only its size can be wrong."""
    data_len = total_bytes - 44
    rate, channels, bits = 16_000, 1, 16
    header = b"RIFF" + struct.pack("<I", 36 + data_len) + b"WAVEfmt "
    header += struct.pack(
        "<IHHIIHH", 16, 1, channels, rate, rate * channels * bits // 8, channels * bits // 8, bits
    )
    return header + b"data" + struct.pack("<I", data_len) + bytes(data_len)


def fake_mp3() -> bytes:
    """An ID3 tag and one MPEG-1 Layer III frame header: enough to be recognisably MP3."""
    return b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x64" + bytes(413)


def print_table(results: list[Result]) -> None:
    width = max(len(r.name) for r in results)
    print(f"{'check'.ljust(width)}  result  {'ms':>6}  detail")
    print(f"{'-' * width}  ------  {'-' * 6}  ------")
    for r in results:
        status = "SKIP" if r.ok is None else "PASS" if r.ok else "FAIL"
        ms = f"{r.ms:6.0f}" if r.ms is not None else "     -"
        print(f"{r.name.ljust(width)}  {status:<6}  {ms}  {r.detail}")
    failed = sum(1 for r in results if r.ok is False)
    print(
        f"\n{len(results) - failed}/{len(results)} passed"
        + (f", {failed} FAILED" if failed else "")
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="End-to-end check of a deployed Ishara API.")
    parser.add_argument("--api", required=True, help="API origin, e.g. https://ishara-api-dev...")
    parser.add_argument("--web", required=True, help="web origin the API must allow in CORS")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    runner = Runner(args.api, args.web)
    print(f"Ishara API check: {runner.api} (web origin {runner.web})\n")
    code = runner.run()
    print_table(runner.results)
    if code == 2:
        print("\nAPI unreachable or not serving the Ishara image: nothing else was tested.")
    return code


if __name__ == "__main__":
    sys.exit(main())
