# frontend/CLAUDE.md: Ishara web app

> Adds to the root `CLAUDE.md`; never overrides it. Owner: **Zakaria**. Haroun may contribute here.

## What this app is

The only thing users touch: a mobile-first PWA on a phone or tablet standing on a counter. It captures the deaf person's camera, shows recognised signs for confirmation, shows and speaks text for the hearing person, records the hearing person's speech, and plays sign clips with words for the deaf person. It contains **no recognition logic and no secrets**.

## Stack

Next.js (App Router, `output: 'export'`), TypeScript strict, Tailwind, `livekit-client`, zod, `openapi-typescript` for API types. Node 22. Served by Azure Static Web Apps.

## Rules

- Talk only to the API (`NEXT_PUBLIC_API_URL`) and to LiveKit with the token from `POST /sessions`. Types come from `npm run gen:api`, which runs `openapi-typescript ../contracts/openapi.json -o src/lib/api/schema.d.ts` and copies `contracts/examples.json` to `src/lib/api/examples.json`, so the typed client can be built before the backend exists. Both generated files are committed; never edit them by hand. Never hand-write response types. Data-channel messages (`WorkerMessage`, `BrowserMessage` in the same generated file) are also parsed with zod at runtime before use. Until the API is up, build with `NEXT_PUBLIC_MOCK=1`: the app serves those examples and simulates the worker (including a "try a sample message" button), so every screen and state works without the API or LiveKit.
- Camera: the team minimum is 30 fps, but **never put `min` in the constraints**. `frameRate: { min: 30 }` makes `getUserMedia` throw `OverconstrainedError` on phones that cannot reach it, so the user gets a dead camera instead of an explanation. Do this instead:
  1. Request `{ video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } } }`.
  2. Catch `getUserMedia` errors and map each to a translated message: `NotAllowedError` (permission denied, show how to allow), `NotFoundError` (no camera), `NotReadableError` (camera busy in another app), `OverconstrainedError` (device too limited). Never leave a blank camera view.
  3. After the stream starts, read `track.getSettings().frameRate`. If it is below 30, first retry at 640x480 (lower resolution often unlocks 30 fps); if still below 30, show the "device too slow for sign recognition" screen and offer the phrase grid.
  4. Publish as track name `sign-cam`. Treat the worker's `quality.warning` (`low_fps` with `measured_fps`) the same way: some devices report 30 fps but deliver less.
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
