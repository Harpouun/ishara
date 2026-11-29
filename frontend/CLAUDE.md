# frontend/CLAUDE.md: Ishara web app

> Adds to the root `CLAUDE.md`; never overrides it. Owner: **Zakaria**. Haroun may contribute here.

## What this app is

The only thing users touch: a mobile-first PWA on a phone or tablet standing on a counter. It captures the deaf person's camera, shows recognised signs for confirmation, shows and speaks text for the hearing person, records the hearing person's speech, and plays sign clips with words for the deaf person. It contains **no recognition logic and no secrets**.

## Stack

Next.js (App Router, `output: 'export'`), TypeScript strict, Tailwind, `livekit-client`, zod, `openapi-typescript` for API types. Node 22. Served by nginx on Azure Container Apps (`infra/web/`, ADR-014).

## Rules

- Talk only to the API (`NEXT_PUBLIC_API_URL`) and to LiveKit with the token from `POST /sessions`. Types come from `npm run gen:api`, which runs `openapi-typescript ../contracts/openapi.json -o src/lib/api/schema.d.ts` and copies `contracts/examples.json` to `src/lib/api/examples.json`, so the typed client can be built before the backend exists. Both generated files are committed; never edit them by hand. Never hand-write response types. Data-channel messages (`WorkerMessage`, `BrowserMessage` in the same generated file) are also parsed with zod at runtime before use. Until the API is up, build with `NEXT_PUBLIC_MOCK=1`: the app serves those examples and simulates the worker (including a "try a sample message" button), so every screen and state works without the API or LiveKit.
- Camera (all in `src/lib/media/camera.ts`): ask for `ideal` 30 fps only, **never `min`** (it makes `getUserMedia` throw on weak phones). Tune exposure and focus per device from `getCapabilities()`, measure the delivered rate after a warm-up, keep the best of 720p, 480p and 360p, give a non-blocking light hint under `CAMERA.goodFps` (20), and refuse only below `CAMERA.minFps` (10, a frozen camera) with the "device too slow" screen and the phrase grid. Map `getUserMedia` errors to translated messages; never leave a blank camera view. Publish as track `sign-cam`. Treat the worker's `quality.warning: low_fps` the same way.
- Turn-based flow: the deaf person's turn (Record, sign, Stop, confirm) and the staff member's turn (read, listen, reply) take the whole screen one after the other; the switch is automatic after send and after a reply, and manual from the top bar. Worker recognition only counts while Record is on. Each new conversation opens on a notice showing the rhythm (sign, pause, sign, pause) as icons with one short sentence and an OK button; the record button appears only after OK. Record then starts at once. The rhythm stays as a small reminder while recording. The pauses are how the recogniser separates signs.
- No Next.js server features (no route handlers, server actions, middleware). Everything server-side lives in `backend/`.
- All copy in Darija, MSA and French from one translations module. Arabic scripts render `dir="rtl"`. Never hardcode strings in components.
- Accessibility is scored by the jury: every state change has a visual cue (and vibration where supported), never sound only; touch targets at least 48 px; text on the hearing side at least 24 px; WCAG AA contrast; works in portrait and landscape; keyboard reachable.
- **Phone app only.** Design and test for a portrait phone (360 to 430 px wide). On a wider screen the app stays one centred phone-width column (`.app-shell`, max 480 px); there are no tablet, landscape or desktop layouts.
- **The deaf person may not be able to read.** Nothing on their half may require reading or choosing written options: states are icons, the camera and its ring; recognised signs are clips of the sign (`SignTile`, from `NEXT_PUBLIC_CLIPS_BASE_URL`); actions are large icon buttons (check = send, circle arrow = sign again); places and phrases are large pictograms (`PlaceIcon`, real-world sign shapes and colours). Words appear only as small captions for people who read and as accessible names.
- Counter mode: split screen, the hearing person's half rotated 180 degrees.
- Show text before playing TTS audio. Doses and numbers always visible as text.
- The phrase grid and its data are cached by the service worker and must work offline.
- Errors from the API use the contract error format: show a calm, translated message and offer the fallback (phrase grid or typed input). Never show raw error text.
- No analytics, trackers or third-party scripts.

## Structure (target)

```
src/app/            routes: / (context picker), /conversation
src/components/     ChipBar, ClipPlayer, PhraseGrid, CounterLayout, MicButton
src/lib/api/        generated types + typed fetch client
src/lib/livekit/    room connect, data-channel parse (zod)
src/lib/i18n/       translations (darija, arabic, french)
public/             PWA manifest, icons
staticwebapp.config.json   CSP, headers, SPA fallback
```

## Verify

`npm run lint && npm run typecheck && npm run build`. For UI changes, check on a real phone over HTTPS (camera needs it) and attach a screenshot to the PR.
