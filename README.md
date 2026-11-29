<div align="center">

# 🤟 Ishara · إشارة

### A live interpreter between Moroccan Sign Language and spoken Darija, Arabic and French, built for service counters.

A deaf person signs to a phone. The pharmacist reads it and hears it.<br>
The pharmacist answers out loud. The deaf person sees the signs and the words.<br>
**No app to install. No login. Nothing stored.**

<br>

![Next.js](https://img.shields.io/badge/Next.js-PWA-000000?logo=nextdotjs&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.11-009688?logo=fastapi&logoColor=white)
![LiveKit](https://img.shields.io/badge/LiveKit-WebRTC-FF6352?logo=webrtc&logoColor=white)
![MediaPipe](https://img.shields.io/badge/MediaPipe-Holistic-0097A7?logo=google&logoColor=white)
![ONNX](https://img.shields.io/badge/ONNX_Runtime-recogniser-005CED?logo=onnx&logoColor=white)
![Azure](https://img.shields.io/badge/Azure-Container_Apps-0078D4?logo=microsoftazure&logoColor=white)

**neoCedrus Hackathon 2026** · Al Akhawayn University · Theme: *Tech for Inclusivity*

[How it works](#-how-it-works) · [Architecture](#-architecture) · [Vocabulary](#-vocabulary) · [Run it](#-run-it-locally) · [Docs](docs/)

</div>

---

## 💡 Why

At a pharmacy, hospital, bank or police counter, a deaf person who signs and reads little has no way to be understood without a human interpreter. Ishara puts one phone between the two people and turns each side's language into the other's, in a few seconds, at the counter.

## 🔁 How it works

| | Deaf person ➜ hearing person | Hearing person ➜ deaf person |
|---|---|---|
| **1** | Signs in front of the phone camera | Speaks into the phone |
| **2** | The server recognises each sign live | Azure AI Speech writes the transcript |
| **3** | The deaf person checks the recognised signs and confirms | An LLM picks signs from the closed vocabulary |
| **4** | An LLM writes the sentence, using only the confirmed signs | The deaf person sees the sign clips and the written words |
| **5** | The staff member reads it and hears it (ElevenLabs voice) | |

A conversation starts by picking a context: pharmacy, hospital, bank, administration, police or public place. Ready-made phrases are always one tap away when recognition is not enough.

## 🏗 Architecture

```mermaid
flowchart LR
    subgraph Phone["📱 Phone browser (PWA)"]
        Deaf["Deaf side<br/>camera, signs, clips"]
        Staff["Staff side<br/>mic, text, voice"]
    end

    subgraph Azure["☁️ Azure Container Apps"]
        Web["Web<br/>nginx + Next.js"]
        API["API<br/>FastAPI"]
        Worker["Worker<br/>MediaPipe ➜ segmenter ➜ ONNX"]
    end

    LK(("LiveKit<br/>room"))
    LLM["Claude Haiku<br/>LLM"]
    STT["Azure AI<br/>Speech"]
    TTS["ElevenLabs"]
    Blob[("Blob storage<br/>model + sign clips")]

    Web -. serves .-> Phone
    Deaf -- "video (WebRTC)" --> LK
    LK -- frames --> Worker
    Worker -- "recognised signs" --> LK
    LK -- "data channel" --> Deaf
    Phone -- "HTTPS JSON" --> API
    API -- "/sessions: room + token" --> LK
    API -- "/translate, /gloss" --> LLM
    API -- "/asr" --> STT
    API -- "/tts" --> TTS
    Worker -- "loads model" --> Blob
    Deaf -- "plays clips" --> Blob
```

| Component | Role |
|---|---|
| **Web** (`frontend/`) | Next.js PWA: context picker, deaf side, staff side, phrase grid. Talks only to the API and LiveKit. |
| **API** (`backend/`) | FastAPI. Holds every third-party key, creates LiveKit rooms and short-lived tokens, and calls the LLM, speech to text and voice. Validates every input, rate-limits every route, logs no content. |
| **Worker** (`worker/`) | Joins each conversation room, reads the deaf person's video in memory, turns frames into landmarks, cuts signs at the pauses and recognises them, then sends the result on the data channel. |
| **AI package** (`ai/`) | The single home of feature extraction, the pause segmenter, the recogniser, training, held-out evaluation and ONNX export. The worker imports it, so training and serving never drift apart. |
| **Contract** (`contracts/`) | OpenAPI schema and examples shared by all three. The front end generates its types from it and the API is tested against it. |

**Privacy by design:** video, audio and transcripts are processed in memory and discarded. Nothing is recorded, stored or logged.

## ✋ Vocabulary

The recogniser knows **25 signs** chosen for pharmacy conversations. A movement that matches none of them is reported as "no sign" instead of being forced into a word.

| | | | | |
|---|---|---|---|---|
| pain · ألم | headache · صداع | fever · حمى | sick · مريض | head · رأس |
| stomach · بطن | medicine · دواء | want · أريد | child · طفل | two · اثنان |
| three · ثلاثة | day · يوم | morning · صباح | night · ليل | yes · نعم |
| doctor · طبيب | help · ساعد | wait · انتظر | understand · فهم | water · ماء |
| eat · أكل | thank you · شكرا | cold · زكام | allergy · حساسية | diarrhea · إسهال |

Translation follows one rule above all: **never put words in a deaf person's mouth.** The sentence uses only the confirmed signs, and doses and numbers always also appear as text.

## 🧰 Stack

| Layer | Technology |
|---|---|
| Front end | Next.js, TypeScript, Tailwind, LiveKit client, PWA |
| API | Python 3.11, FastAPI, Pydantic v2, httpx, slowapi |
| Real time | LiveKit Cloud (WebRTC media + data channel), livekit-agents |
| Recognition | MediaPipe Holistic landmarks, PyTorch encoder exported to ONNX Runtime |
| Language | Claude Haiku (translation and sign selection), Azure AI Speech (ar-MA, fr-FR), ElevenLabs (voice) |
| Cloud | Azure Container Apps, Container Registry, Blob Storage, Log Analytics |
| Delivery | GitHub Actions: CI on every pull request, build and deploy on `dev` and `main`, Azure login through OIDC |

## 🚀 Run it locally

Copy each app's `.env.example` to `.env` first. On Windows, activate a virtual environment with `.venv\Scripts\Activate.ps1`.

```bash
# Contract
pip install jsonschema openapi-spec-validator
python contracts/validate.py

# Front end (Node 22)
cd frontend && npm ci && npm run gen:api
npm run dev                                   # http://localhost:3000, needs NEXT_PUBLIC_API_URL

# API (Python 3.11)
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000     # MOCK_PROVIDERS=1 serves contracts/examples.json

# Worker (Python 3.11, installs ../ai)
cd worker && python -m venv .venv && source .venv/bin/activate
pip install -e ../ai -e ".[dev]"
python -m worker dev                          # needs LIVEKIT_* and MODEL_* variables

# AI: train, evaluate on held-out signers, export
cd ai && pip install -e ".[dev,train]"
python -m ishara.train --config configs/encoder-adapt.yaml
python -m ishara.eval --run <run dir> --test minds|msl
python -m ishara.export --run <run dir> --vocab configs/vocab-v3.json --version <v> --out <dir> --landmarker <holistic_landmarker.task>
```

Checks run in CI: `ruff check . && pytest` for the API, worker and AI, and `npm run lint && npm run typecheck && npm run build` for the front end.

## ☁️ Deployment

Everything runs in one Azure resource group in Spain Central. Merging into `dev` deploys the dev environment and merging into `main` deploys production, each as Container Apps for the web app, the API and the worker. Models and sign clips are published to Blob Storage by `python -m ishara.deploy` and selected per environment with `MODEL_VERSION` (`infra/azure/configure.sh`). Details in [`docs/architecture.md`](docs/architecture.md).

## 📚 Docs

| | |
|---|---|
| [Architecture](docs/architecture.md) | Components, both flows end to end, deployment |
| [API contract](docs/api-contract.md) | Every route and data-channel message |
| [Security](docs/security.md) | Privacy rules, per-layer requirements, OWASP mapping |
| [Decisions](docs/decisions.md) | Why each technical choice was made |
| [LLM integration](docs/llm-integration.md) | What the LLM gets, what is checked before use |
| [Known issues](docs/known-issues.md) | Open risks and deliberate limits |
| [Environment variables](docs/env-vars.md) | Every setting per app |

## ⚖️ Honest scope

Ishara v1 recognises a limited vocabulary of isolated and chained signs. Fluent continuous MoSL with full facial grammar is the long-term goal and needs data collected with deaf signers. MoSL accuracy is leave-one-clip-out, since the public MoSL dataset does not identify its signers; unseen-signer accuracy is measured on other sign languages. None of the team are native signers. Measured numbers are in [`ai/reports/`](ai/reports/).

## 👥 Team

| | | |
|---|---|---|
| **Fatih Kettani** | AI: recognition, training, evaluation, prompts | [TFFy1](https://github.com/TFFy1) |
| **Zakaria Hibaoui** | Front end: UI and UX | [ZakariaHibaoui2](https://github.com/ZakariaHibaoui2) |
| **Haroun Errandi** | Back end, worker, infrastructure, CI/CD | [Harpouun](https://github.com/Harpouun) |

## 🙏 Data credits

- MSL dataset: Maarouf et al., 2025, Mendeley Data, doi:10.17632/85hhbtykrp, CC BY 4.0 (reference clips)
- MoSL dataset: Ben Zaid et al., 2025, Mendeley Data, doi:10.17632/23phgyt3mt, CC BY 4.0 (labels; videos not distributed)
- KArSL-502: Sidig et al., ACM TALLIP 2021, MediaPipe landmarks via Kaggle `tfmohamedyahia/kars502-pose-75`, CC BY-SA 4.0 (reference clips of the signs MSL lacks)
- Encoder pre-training landmarks: Hugging Face `danielelvs/{ksl,minds,ufop,include50}_mediapipe` (MIT), derived from KSL, MINDS-Libras, LIBRAS-UFOP and INCLUDE-50; source licences to be confirmed before public release
- MediaPipe Holistic Landmarker model: Google, Apache 2.0

<div align="center">
<br>
<sub>Built with care for the deaf community of Morocco. ✋</sub>
</div>
