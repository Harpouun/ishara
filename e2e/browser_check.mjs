// End-to-end check of the deployed Ishara web app in Chromium on a mid-range Android phone profile.
// The fake camera and microphone are on, and the microphone hears the generated test speech, so the
// staff reply goes through real Azure speech to text on the deployed API.
//
// Run from the repo root:
//   python e2e/make_audio.py                     # once, writes e2e/.out/speech_fr-FR.wav
//   node e2e/browser_check.mjs --web https://ishara-web-dev...
// Needs Playwright with Chromium (npm i -g playwright && npx playwright install chromium).
// Exit code: 0 all passed, 1 a step failed, 2 the web app is not reachable or not the Ishara app.

import { execSync } from "node:child_process";
import { existsSync, mkdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT_DIR = path.join(HERE, ".out");
const SHOTS_DIR = path.join(OUT_DIR, "screens");
const SPEECH_WAV = path.join(OUT_DIR, "speech_fr-FR.wav");

const REACH_TIMEOUT_MS = 20_000;
const STEP_TIMEOUT_MS = 20_000;
// Above the front end's own speech budget (20 s) so its error notice, not our timeout, reports a failure.
const ASR_TIMEOUT_MS = 30_000;
// Long enough for the generated sentence (about 3 s) to play in full at least once from any offset.
const RECORD_MS = 7_000;
// Time for the deaf side to show a reply once /gloss has answered.
const REPLY_TIMEOUT_MS = 10_000;
// A mid-range Android phone: 1080 x 2400 panel at 2.625x, Chrome on Android user agent.
const PHONE = {
  viewport: { width: 412, height: 915 },
  deviceScaleFactor: 2.625,
  isMobile: true,
  hasTouch: true,
  userAgent:
    "Mozilla/5.0 (Linux; Android 14; SM-A546B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36",
  locale: "fr-FR",
};

function parseArgs() {
  const args = process.argv.slice(2);
  const get = (flag) => {
    const i = args.indexOf(flag);
    return i >= 0 ? args[i + 1] : undefined;
  };
  const web = get("--web");
  if (!web) {
    console.error("usage: node e2e/browser_check.mjs --web <web origin> [--headed]");
    process.exit(2);
  }
  return { web: web.replace(/\/+$/, ""), headed: args.includes("--headed") };
}

/** Playwright from the project, or from the global npm root (ESM ignores NODE_PATH). */
function loadPlaywright() {
  const require = createRequire(import.meta.url);
  try {
    return require("playwright");
  } catch {
    const root = execSync("npm root -g", { encoding: "utf8" }).trim();
    return require(path.join(root, "playwright"));
  }
}

const results = [];
let shot = 0;

async function step(name, page, fn) {
  const start = Date.now();
  try {
    const detail = (await fn()) ?? "";
    results.push({ name, ok: true, ms: Date.now() - start, detail });
  } catch (error) {
    results.push({ name, ok: false, ms: Date.now() - start, detail: String(error?.message ?? error).split("\n")[0].slice(0, 200) });
  }
  if (page) {
    shot += 1;
    const file = `${String(shot).padStart(2, "0")}-${name.replace(/[^a-z0-9]+/gi, "-").toLowerCase()}.png`;
    await page.screenshot({ path: path.join(SHOTS_DIR, file) }).catch(() => undefined);
  }
  return results.at(-1).ok;
}

function printTable() {
  const width = Math.max(...results.map((r) => r.name.length));
  console.log(`${"step".padEnd(width)}  result  ${"ms".padStart(6)}  detail`);
  console.log(`${"-".repeat(width)}  ------  ${"-".repeat(6)}  ------`);
  for (const r of results) {
    console.log(`${r.name.padEnd(width)}  ${(r.ok ? "PASS" : "FAIL").padEnd(6)}  ${String(r.ms).padStart(6)}  ${r.detail}`);
  }
  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - failed}/${results.length} passed${failed ? `, ${failed} FAILED` : ""}`);
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

/** The app's radios are visually hidden inputs inside a label: press the label, as a finger would. */
async function pickRadio(radio) {
  await radio.locator("xpath=ancestor::label[1]").click();
  await radio.waitFor({ state: "attached" });
  assert(await radio.isChecked(), "radio did not become checked");
}

/** Fetches the HTML once without a browser, so a down or placeholder app fails in seconds. */
async function preflight(web) {
  const start = Date.now();
  let resp;
  try {
    resp = await fetch(`${web}/`, { signal: AbortSignal.timeout(REACH_TIMEOUT_MS), redirect: "follow" });
  } catch (error) {
    results.push({ name: "web reachable", ok: false, ms: Date.now() - start, detail: `WEB DOWN: ${error.name} after ${Math.round((Date.now() - start) / 1000)} s` });
    return null;
  }
  const html = await resp.text();
  const isIshara = resp.ok && /<link[^>]+manifest\.webmanifest/i.test(html) && /Ishara/i.test(html);
  results.push({
    name: "web reachable",
    ok: isIshara,
    ms: Date.now() - start,
    detail: isIshara ? `HTTP ${resp.status}` : `NOT THE ISHARA APP: HTTP ${resp.status}, title ${JSON.stringify(html.match(/<title>([^<]*)/i)?.[1] ?? "?")} (placeholder image still deployed?)`,
  });
  return isIshara ? resp.headers : null;
}

function checkHeaders(headers) {
  const start = Date.now();
  const csp = headers.get("content-security-policy") ?? "";
  const pp = headers.get("permissions-policy") ?? "";
  const problems = [];
  if (!csp) problems.push("no CSP");
  else {
    for (const directive of ["default-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "connect-src"]) {
      if (!csp.includes(directive)) problems.push(`CSP lacks ${directive}`);
    }
  }
  if (!/camera=\(self\)/.test(pp) || !/microphone=\(self\)/.test(pp)) problems.push(`Permissions-Policy ${JSON.stringify(pp) || "missing"}`);
  if ((headers.get("x-content-type-options") ?? "").toLowerCase() !== "nosniff") problems.push("no X-Content-Type-Options: nosniff");
  results.push({ name: "security headers", ok: problems.length === 0, ms: Date.now() - start, detail: problems.join("; ") || "CSP, Permissions-Policy, nosniff present" });
}

async function main() {
  const { web, headed } = parseArgs();
  rmSync(SHOTS_DIR, { recursive: true, force: true });
  mkdirSync(SHOTS_DIR, { recursive: true });
  console.log(`Ishara browser check: ${web}\n`);

  const headers = await preflight(web);
  if (!headers) {
    printTable();
    console.log("\nWeb app unreachable or not serving the Ishara image: nothing else was tested.");
    return 2;
  }
  checkHeaders(headers);
  if (!existsSync(SPEECH_WAV)) {
    results.push({ name: "test audio", ok: false, ms: 0, detail: `missing ${path.basename(SPEECH_WAV)}: run python e2e/make_audio.py` });
    printTable();
    return 1;
  }

  const { chromium } = loadPlaywright();
  const browser = await chromium.launch({
    headless: !headed,
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${SPEECH_WAV}`,
    ],
  });
  const context = await browser.newContext({ ...PHONE, permissions: ["camera", "microphone"] });
  context.setDefaultTimeout(STEP_TIMEOUT_MS);
  // Collected before any app script runs, so violations during boot are caught too.
  await context.addInitScript(() => {
    window.__cspViolations = [];
    document.addEventListener("securitypolicyviolation", (e) => {
      window.__cspViolations.push(`${e.violatedDirective} blocked ${e.blockedURI || "inline"} at ${e.sourceFile || "?"}:${e.lineNumber}`);
    });
  });
  const page = await context.newPage();
  const consoleErrors = [];
  page.on("console", (msg) => msg.type() === "error" && consoleErrors.push(msg.text().slice(0, 160)));
  page.on("pageerror", (error) => consoleErrors.push(`pageerror: ${error.message.slice(0, 160)}`));
  const apiCalls = [];
  page.on("response", (resp) => {
    const url = new URL(resp.url());
    if (url.pathname.startsWith("/api/v1/")) apiCalls.push(`${resp.request().method()} ${url.pathname} ${resp.status()}`);
  });

  try {
    await run(page, web);
  } finally {
    const csp = await page.evaluate(() => window.__cspViolations ?? []).catch(() => []);
    results.push({ name: "no CSP violations", ok: csp.length === 0, ms: 0, detail: csp.slice(0, 3).join(" | ") || "none" });
    results.push({ name: "no console errors", ok: consoleErrors.length === 0, ms: 0, detail: consoleErrors.slice(0, 3).join(" | ") || "none" });
    await browser.close();
  }
  printTable();
  console.log(`\nAPI calls made by the page: ${apiCalls.join(", ") || "none"}`);
  console.log(`Screenshots: ${SHOTS_DIR}`);
  return results.every((r) => r.ok) ? 0 : 1;
}

async function run(page, web) {
  let phrases = null;
  page.on("response", async (resp) => {
    if (/\/api\/v1\/phrases\/pharmacy$/.test(new URL(resp.url()).pathname) && resp.ok()) phrases = await resp.json().catch(() => null);
  });

  const loaded = await step("start screen loads", page, async () => {
    await page.goto(`${web}/`, { waitUntil: "load" });
    const pharmacy = page.getByRole("radio", { name: /Pharmacie|الصيدلية/ });
    const failed = page.getByRole("button", { name: /Réessayer|عاود|أعد/ });
    await pharmacy.or(failed).filter({ visible: true }).first().waitFor();
    assert(!(await failed.isVisible()), "contexts failed to load (the API call from the page failed)");
    return `${await page.getByRole("radio", { name: /./ }).count()} radios on screen`;
  });
  if (!loaded) return;

  await step("switch screen and output to French", page, async () => {
    // The first segmented control is the screen language, the second the output language.
    await pickRadio(page.getByRole("radio", { name: "Français", exact: true }).first());
    await page.getByRole("heading", { level: 1, name: "Où êtes‑vous ?" }).waitFor();
    await pickRadio(page.getByRole("radio", { name: "Français", exact: true }).nth(1));
  });

  if (!(await step("pick pharmacy", page, () => pickRadio(page.getByRole("radio", { name: "Pharmacie" }))))) return;

  const started = await step("start conversation", page, async () => {
    const session = page.waitForResponse((r) => r.url().endsWith("/api/v1/sessions"));
    session.catch(() => undefined);
    await page.getByRole("button", { name: /Commencer la conversation/ }).click();
    const resp = await session;
    assert(resp.status() === 201, `POST /sessions answered ${resp.status()}`);
    await page.waitForURL(/\/conversation\/?$/);
    await page.getByRole("heading", { level: 2, name: "Côté personne sourde" }).waitFor({ state: "attached" });
    const token = (await resp.json()).token ?? "";
    return token.includes("MOCK") ? "session token is the MOCK example" : "real session token";
  });
  if (!started) return;

  const opened = await step("open phrase grid", page, async () => {
    // Whatever the camera and LiveKit state, one of these is reachable: the rhythm notice first, then the
    // phrases button, or the "use ready phrases" button when the camera or connection is blocked.
    const coachOk = page.getByRole("button", { name: "J'ai compris" });
    const phrasesButton = page.getByRole("button", { name: /^(Phrases prêtes|Utiliser les phrases prêtes)$/ });
    await coachOk.or(phrasesButton).filter({ visible: true }).first().waitFor();
    if (await coachOk.isVisible()) await coachOk.click();
    await phrasesButton.first().click();
    await page.getByRole("region", { name: "Phrases prêtes" }).getByRole("button").first().waitFor();
  });
  if (!opened) return;

  const sent = await step("send a phrase", page, async () => {
    const grid = page.getByRole("region", { name: "Phrases prêtes" });
    const first = grid.getByRole("listitem").first().getByRole("button");
    const label = (await first.innerText()).trim();
    await first.click();
    // Picking a phrase hands the screen to the staff side, which shows it as a bubble.
    await page.getByRole("heading", { level: 2, name: "Côté agent" }).waitFor({ state: "attached" });
    const expected = phrases?.[0]?.french ?? label;
    await page.getByText(expected, { exact: true }).last().waitFor();
    await page.getByText("Phrase prête", { exact: true }).first().waitFor();
    return `"${expected}" shown to staff`;
  });
  if (!sent) return;

  let transcript = null;
  const gloss = page.waitForResponse((r) => r.url().endsWith("/api/v1/gloss"), { timeout: RECORD_MS + 2 * ASR_TIMEOUT_MS });
  // Awaited only after the recording; without this an earlier failure leaves it rejecting unobserved.
  gloss.catch(() => undefined);

  const spoke = await step("staff speaks, speech to text", page, async () => {
    await pickRadio(page.getByRole("radio", { name: "Français", exact: true }));
    const mic = page.getByRole("button", { name: "Parler" });
    const asr = page.waitForResponse((r) => r.url().endsWith("/api/v1/asr"), { timeout: RECORD_MS + ASR_TIMEOUT_MS });
    asr.catch(() => undefined);
    // A short tap starts tap mode: tap again to stop.
    await mic.click();
    const recording = page.getByRole("button", { name: "Envoyer", pressed: true });
    // Inside main and visible: Next.js keeps a role=alert route announcer outside main, and the hidden
    // deaf side can hold its own alerts.
    const micFailed = page.getByRole("main").getByRole("alert").filter({ visible: true });
    const started = await Promise.race([
      recording.waitFor().then(() => true),
      micFailed.first().waitFor().then(() => false),
    ]);
    if (!started) throw new Error(`microphone did not start: ${await micFailed.first().innerText()}`);
    await page.waitForTimeout(RECORD_MS);
    await recording.click();
    const resp = await asr;
    const body = await resp.json().catch(() => ({}));
    assert(resp.status() === 200, `POST /asr answered ${resp.status()} ${body?.error?.code ?? ""}`);
    assert(typeof body.text === "string" && body.text.trim(), "empty transcript");
    transcript = body.text.trim();
    return `transcript "${transcript.slice(0, 50)}" (conf ${body.confidence})`;
  });
  if (!spoke) return;

  await step("reply shown on deaf side", page, async () => {
    const resp = await gloss;
    // The reply is the sign clips with the text under them, or the text alone when glossing failed.
    const words = transcript.split(/\s+/).slice(0, 3).join(" ");
    const shown = page.getByRole("main").getByText(words).first();
    await page.getByRole("heading", { level: 2, name: "Côté personne sourde" }).waitFor({ state: "attached" });
    try {
      await shown.waitFor({ timeout: REPLY_TIMEOUT_MS });
    } catch {
      const screen = (await page.getByRole("main").innerText().catch(() => "")).replace(/\s+/g, " ").slice(0, 160);
      throw new Error(`gloss ${resp.status()}, but the reply is not on the deaf screen, which shows: "${screen}"`);
    }
    const signs = await page.getByRole("region", { name: "Réponse de l'agent" }).count();
    return `gloss ${resp.status()}, ${signs ? "sign clips and text shown" : "text shown without signs"}`;
  });
}

main().then(
  (code) => process.exit(code),
  (error) => {
    console.error(`browser_check crashed: ${error.stack ?? error}`);
    process.exit(1);
  },
);
