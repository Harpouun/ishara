"""Generate the test speech for the end-to-end suite with Azure Speech text to speech.

Audio is made at run time and never committed (*.wav is gitignored); files land in e2e/.out/.
The key comes from AZURE_SPEECH_KEY, or, if unset, from the Azure CLI. It stays in memory and is
never printed.

Run from the repo root:  python e2e/make_audio.py
Needs:                   pip install httpx
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

import httpx

OUT_DIR = Path(__file__).resolve().parent / ".out"
DEFAULT_ENDPOINT = "https://germanywestcentral.tts.speech.microsoft.com/cognitiveservices/v1"
OUTPUT_FORMAT = "riff-16khz-16bit-mono-pcm"
RESOURCE_GROUP = "ishara-rg"
SPEECH_ACCOUNT = "ishara-speech"
TIMEOUT_S = 30.0

# File name -> (speech locale, voice, sentence). The sentences match the demo context (pharmacy).
CLIPS = {
    "speech_fr-FR.wav": ("fr-FR", "fr-FR-DeniseNeural", "J'ai mal à la tête depuis deux jours."),
    "speech_ar-MA.wav": ("ar-MA", "ar-MA-MounaNeural", "عندي الحريق فراسي"),
}


def speech_key() -> str:
    key = os.environ.get("AZURE_SPEECH_KEY", "").strip()
    if key:
        return key
    az = os.environ.get("AZ") or shutil.which("az")
    if not az:
        sys.exit("make_audio: set AZURE_SPEECH_KEY or install the Azure CLI (or point AZ at it)")
    cmd = [
        az,
        "cognitiveservices",
        "account",
        "keys",
        "list",
        "-g",
        RESOURCE_GROUP,
        "-n",
        SPEECH_ACCOUNT,
    ]
    # Fixed argument list, no shell: only the CLI path comes from the environment.
    result = subprocess.run(  # noqa: S603
        [*cmd, "--query", "key1", "-o", "tsv"], capture_output=True, text=True, check=False
    )
    key = result.stdout.strip()
    if result.returncode != 0 or not key:
        sys.exit(
            "make_audio: could not read the Speech key with the Azure CLI (is `az login` done?)"
        )
    return key


def ssml(locale: str, voice: str, text: str) -> str:
    return (
        f"<speak version='1.0' xml:lang='{locale}'>"
        f"<voice xml:lang='{locale}' name='{voice}'>{escape(text)}</voice></speak>"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--endpoint", default=os.environ.get("AZURE_TTS_ENDPOINT", DEFAULT_ENDPOINT)
    )
    parser.add_argument("--force", action="store_true", help="regenerate files that already exist")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    todo = {
        name: spec for name, spec in CLIPS.items() if args.force or not (OUT_DIR / name).exists()
    }
    if not todo:
        print(f"make_audio: test audio already in {OUT_DIR}")
        return 0

    key = speech_key()
    headers = {
        "Ocp-Apim-Subscription-Key": key,
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": OUTPUT_FORMAT,
        "User-Agent": "ishara-e2e",
    }
    with httpx.Client(timeout=TIMEOUT_S) as client:
        for name, (locale, voice, text) in todo.items():
            resp = client.post(
                args.endpoint, headers=headers, content=ssml(locale, voice, text).encode()
            )
            if resp.status_code != 200 or not resp.content.startswith(b"RIFF"):
                print(f"make_audio: {name}: HTTP {resp.status_code}, no audio", file=sys.stderr)
                return 1
            (OUT_DIR / name).write_bytes(resp.content)
            print(f"make_audio: wrote {name} ({len(resp.content)} bytes, {voice})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
