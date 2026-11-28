# Ishara: Git Workflow

> How code moves from a laptop to the demo. The jury reads this repository, so the history must look like a disciplined team built it.
> Claude Code: follow this for every branch, commit and PR. Never push to `main` or `dev` directly.

---

## Branches

```
feat/<area>-<topic>   fix/<area>-<topic>   docs/<topic>   chore/<topic>
        |  one task each, branched from dev, lives hours not days
        |  PR -> dev: CI green + 1 teammate approval, squash merge, branch deleted
        v
dev     protected integration branch
        auto-deploys the dev environment (ishara-web-dev + ishara-api-dev) after ci passes
        E2E smoke test runs here
        |  release PR dev -> main at each milestone, all 3 approve, merge commit
        v
main    protected; production = the demo build; tagged v0.1, v0.2, ...
```

Areas: `ai` (Fatih), `fe` (Zakaria), `be` (Haroun), `wk` (worker), `docs`.
Examples: `feat/fe-chip-confirm`, `feat/ai-dtw-fallback`, `feat/be-sessions-endpoint`, `fix/wk-segment-timeout`.

**Why no staging branch:** `dev` already deploys a full environment identical in shape to production. A third long-lived branch would add a merge step without catching anything new.

---

## Commits

[Conventional Commits](https://www.conventionalcommits.org): `type(scope): summary`, imperative, under 72 chars.

- Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `ci`, `perf`
- Scopes: `fe`, `be`, `wk`, `ai`, `contract`, `docs`, `ci`
- Examples: `feat(be): add POST /sessions with LiveKit token`, `fix(fe): keep text visible while TTS loads`, `docs(contract): add quality.warning message`

Small commits on the branch are fine; the squash merge produces one clean commit on `dev` named after the PR title, so **the PR title must be a valid Conventional Commit**.

---

## Pull requests

1. Rebase on latest `dev` before opening (`git fetch && git rebase origin/dev`).
2. Fill in `.github/pull_request_template.md`: what, why, how verified, screenshots for UI, contract impact.
3. Keep PRs small (aim for under 400 changed lines). One concern per PR.
4. Required to merge into `dev`: CI green, 1 approval from a teammate who did not write it.
5. Contract changes (`contracts/`, `CLAUDE_DOCS/api-contract.md`): Fatih plus the owner on the other side approve.
6. Squash merge; delete the branch.

---

## Releases (dev to main)

At each milestone (see brief: Sat 12:00, Sat 18:00, Sun 02:00 freeze, final before submission):
1. Open PR `dev -> main` titled `release: v0.x <milestone>`.
2. Check the E2E smoke list on the `dev` environment (below). Paste results into the PR.
3. All three approve. Merge with a merge commit (keeps the release boundary visible).
4. Tag: `git tag -a v0.x -m "<milestone>" && git push origin v0.x`. Production deploy runs from `main`.

E2E smoke list:
- [ ] Start conversation in pharmacy context; worker sends `worker.ready`
- [ ] Sign 3 known signs; chips appear; confirm; text shows on hearing side, voice plays
- [ ] Speak a sentence; transcript shows; clips play with words
- [ ] Phrase grid works with network off
- [ ] Each of Darija, MSA, French output renders correctly (RTL for Arabic)

**Hotfix during demo prep:** branch `fix/<area>-<topic>` from `main`, PR into `main` (all 3 approve), then merge `main` back into `dev` immediately.

---

## Branch protection (set once by Haroun)

Run `scripts/setup-github.sh <owner>/<repo>` (on Windows: from Git Bash or WSL, with `gh` logged in) after creating the repo and pushing `main`. It creates `dev`, sets `dev` as the default branch, and protects both. Run it once now without a required check; when the CI workflow (job name `ci`) is merged, re-run it with `CI_CHECK=ci scripts/setup-github.sh <owner>/<repo>`.

| Rule | `main` | `dev` |
|---|---|---|
| Require PR before merge | yes | yes |
| Required approvals | 2 | 1 |
| Required status checks (CI) | yes | yes |
| Dismiss stale approvals on new commits | yes | no |
| Allow force push / deletion | no | no |
| Linear history | no (merge commits for releases) | yes (squash only) |

Branch protection on private repos needs a paid GitHub plan; make the repo public (the jury needs to read it anyway) or use GitHub Education.

---

## Never in git

`.env*`, datasets, extracted features, model weights (`*.onnx`, `*.pt`), audio/video files, keys, tokens, `node_modules`, `.venv`. Datasets live in `AI_DATA_DIR` on each machine; models in Azure Blob or GitHub Releases.

---

## Change Log
- 2026-11-28 05:30 UTC | Dev deploy target updated for Container Apps | Haroun (feat/be-api)
- 2026-11-28 00:30 UTC | Git flow main + dev + feature branches, release and protection rules | Fatih
