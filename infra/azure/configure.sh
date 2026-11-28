#!/usr/bin/env bash
# Points one environment's Container Apps at the provider keys and the model version (ADR-014).
# Run after provision.sh, from the repo root in bash (Git Bash on Windows), with Azure CLI logged in:
#   STAGE=dev  LIVEKIT_URL=... LIVEKIT_API_KEY=... infra/azure/configure.sh
#   STAGE=prod DRY_RUN=1 ... infra/azure/configure.sh
# Inputs come only from environment variables, so no value lands in shell history as an argument
# or in a file. Every provider group is optional on dev; prod needs all of them.
#   LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET, LIVEKIT_AGENT_NAME (default ishara-worker)
#   ELEVENLABS_API_KEY, ELEVENLABS_VOICE_DARIJA, ELEVENLABS_VOICE_ARABIC, ELEVENLABS_VOICE_FRENCH
#   MODEL_VERSION (files already uploaded to models/<version>/), LLM_EFFORT (default medium)
#   DRY_RUN=1 prints the Azure writes with secrets masked and changes nothing.
#   ELEVENLABS_PROBE=0 skips the ElevenLabs key check (GET /v1/user).
# Safe to re-run: secrets are overwritten in place and env vars are set, never appended.
# Never prints a secret value.
set -euo pipefail
# Git Bash rewrites arguments that start with / (Azure resource ids) into Windows paths.
export MSYS_NO_PATHCONV=1

STAGE="${STAGE:-}"
RG="${RG:-ishara-rg}"
ENV_NAME="${ENV_NAME:-ishara-env}"
DRY_RUN="${DRY_RUN:-0}"
ELEVENLABS_PROBE="${ELEVENLABS_PROBE:-1}"
SPEECH_LOCATION="${SPEECH_LOCATION:-germanywestcentral}"
LLM_MODEL="${LLM_MODEL:-claude-haiku-5-5}"
LLM_EFFORT="${LLM_EFFORT:-medium}"
LIVEKIT_URL="${LIVEKIT_URL:-}"
LIVEKIT_API_KEY="${LIVEKIT_API_KEY:-}"
LIVEKIT_API_SECRET="${LIVEKIT_API_SECRET:-}"
LIVEKIT_AGENT_NAME="${LIVEKIT_AGENT_NAME:-ishara-worker}"
ELEVENLABS_API_KEY="${ELEVENLABS_API_KEY:-}"
ELEVENLABS_VOICE_DARIJA="${ELEVENLABS_VOICE_DARIJA:-}"
ELEVENLABS_VOICE_ARABIC="${ELEVENLABS_VOICE_ARABIC:-}"
ELEVENLABS_VOICE_FRENCH="${ELEVENLABS_VOICE_FRENCH:-}"
MODEL_VERSION="${MODEL_VERSION:-}"
HEALTH_TIMEOUT_S="${HEALTH_TIMEOUT_S:-300}"

exists() { "$@" --only-show-errors -o none 2>/dev/null; }
step() { printf '\n== %s\n' "$1"; }
fail() { printf 'configure: %s\n' "$1" >&2; exit 1; }
errors=()
problem() { errors+=("$1"); }

# Values that must never reach the terminal; masked in every printed command.
SECRET_VALUES=()
mask() {
  local text=$1 value
  for value in "${SECRET_VALUES[@]}"; do
    [ -n "$value" ] && text=${text//"$value"/***}
  done
  printf '%s' "$text"
}
# Runs an Azure write, or only prints it (masked) with DRY_RUN=1.
write() {
  local arg shown=""
  for arg in "$@"; do
    arg=$(mask "$arg")
    case $arg in *[[:space:]]*) arg="'$arg'" ;; esac
    shown+=" $arg"
  done
  if [ "$DRY_RUN" = 1 ]; then
    printf '  [dry-run]%s\n' "$shown"
  else
    printf '  +%s\n' "$shown"
    "$@"
  fi
}

PY=""
for candidate in python3 python; do
  if "$candidate" -c '' 2>/dev/null; then PY=$candidate; break; fi
done
[ -n "$PY" ] || fail "Python 3 is needed to read JSON (python3 or python on PATH)"
json_field() { "$PY" -c 'import json,sys; print(json.load(sys.stdin).get(sys.argv[1]) or "")' "$1"; }

step "Inputs ($STAGE)"
case $STAGE in dev|prod) ;; *) fail "set STAGE=dev or STAGE=prod" ;; esac
case $LLM_EFFORT in low|medium|high) ;; *) problem "LLM_EFFORT must be low, medium or high" ;; esac
no_space() { [[ $1 =~ ^[^[:space:]]+$ ]]; }

# A group counts as provided when any of its values is set; then all of them must be.
livekit=0
if [ -n "$LIVEKIT_URL$LIVEKIT_API_KEY$LIVEKIT_API_SECRET" ]; then
  livekit=1
  [[ $LIVEKIT_URL =~ ^wss://[A-Za-z0-9.-]+(:[0-9]+)?/?$ ]] ||
    problem "LIVEKIT_URL must look like wss://<project>.livekit.cloud"
  no_space "$LIVEKIT_API_KEY" || problem "LIVEKIT_API_KEY is empty or contains whitespace"
  no_space "$LIVEKIT_API_SECRET" || problem "LIVEKIT_API_SECRET is empty or contains whitespace"
  [[ $LIVEKIT_AGENT_NAME =~ ^[A-Za-z0-9_-]{1,64}$ ]] ||
    problem "LIVEKIT_AGENT_NAME must be 1 to 64 letters, digits, _ or -"
  SECRET_VALUES+=("$LIVEKIT_API_KEY" "$LIVEKIT_API_SECRET")
fi

tts=0
if [ -n "$ELEVENLABS_API_KEY$ELEVENLABS_VOICE_DARIJA$ELEVENLABS_VOICE_ARABIC$ELEVENLABS_VOICE_FRENCH" ]; then
  tts=1
  no_space "$ELEVENLABS_API_KEY" || problem "ELEVENLABS_API_KEY is empty or contains whitespace"
  for voice in ELEVENLABS_VOICE_DARIJA ELEVENLABS_VOICE_ARABIC ELEVENLABS_VOICE_FRENCH; do
    [[ ${!voice} =~ ^[A-Za-z0-9]{1,64}$ ]] || problem "$voice must be a non-empty ElevenLabs voice id"
  done
  SECRET_VALUES+=("$ELEVENLABS_API_KEY")
fi

model=0
if [ -n "$MODEL_VERSION" ]; then
  model=1
  # Same rule as worker/config.py: the version becomes a path segment of every download URL.
  [[ $MODEL_VERSION =~ ^[a-z0-9][a-z0-9._-]{0,47}$ && $MODEL_VERSION != *..* ]] ||
    problem "MODEL_VERSION must match ^[a-z0-9][a-z0-9._-]{0,47}$ without '..'"
fi

if [ "$STAGE" = prod ]; then
  [ "$livekit" = 1 ] || problem "prod needs LIVEKIT_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET"
  [ "$tts" = 1 ] || problem "prod needs ELEVENLABS_API_KEY and the three ELEVENLABS_VOICE_* ids"
  [ "$model" = 1 ] || problem "prod needs MODEL_VERSION (the LLM and the worker load its vocab.json)"
fi
if [ ${#errors[@]} -gt 0 ]; then
  printf 'configure: refusing to touch Azure:\n' >&2
  printf '  - %s\n' "${errors[@]}" >&2
  exit 1
fi
printf '  livekit=%s  elevenlabs=%s  model_version=%s  dry_run=%s\n' \
  "$([ "$livekit" = 1 ] && echo given || echo absent)" \
  "$([ "$tts" = 1 ] && echo given || echo absent)" "${MODEL_VERSION:-absent}" "$DRY_RUN"

step "Azure names (read only)"
SUFFIX="${SUFFIX:-$(az account show --query id -o tsv | tr -d '-' | cut -c1-6)}"
STORAGE="${STORAGE:-isharastore${SUFFIX}}"
DOMAIN="${DOMAIN:-$(az containerapp env show -g "$RG" -n "$ENV_NAME" --query properties.defaultDomain -o tsv)}"
BLOB="https://${STORAGE}.blob.core.windows.net"
API="ishara-api-${STAGE}"
WEB_ORIGIN="https://ishara-web-${STAGE}.${DOMAIN}"
WORKER="ishara-worker-${STAGE}"
for app in "$API" "$WORKER"; do
  exists az containerapp show -g "$RG" -n "$app" || fail "$app not found in $RG: run provision.sh first"
done
printf '  api=%s  worker=%s  storage=%s  domain=%s\n' "$API" "$WORKER" "$STORAGE" "$DOMAIN"

step "Checks before any write"
# Body and status stay in memory: with MSYS_NO_PATHCONV, native curl cannot resolve /tmp or /dev/null.
# Prints the body, then the HTTP status on the last line. Extra curl options (stdin headers) go first.
fetch() { curl -sS --max-time 20 -w '\n%{http_code}' "$@" || true; }
if [ "$model" = 1 ]; then
  VOCAB_URL="${BLOB}/models/${MODEL_VERSION}/vocab.json"
  reply=$(fetch "$VOCAB_URL")
  status=${reply##*$'\n'}
  [ "$status" = 200 ] ||
    fail "$VOCAB_URL answered HTTP ${status:-none}: upload models/${MODEL_VERSION}/ (vocab.json, model files) first"
  signs=$(printf '%s' "${reply%$'\n'*}" | "$PY" -c '
import json, sys
try:
    vocab = json.load(sys.stdin)
except ValueError:
    print("not-json"); sys.exit()
print(len(vocab) if isinstance(vocab, list) else "not-a-list")')
  [[ $signs =~ ^[0-9]+$ ]] || fail "$VOCAB_URL is not a JSON list ($signs)"
  [ "$signs" -gt 2 ] || fail "$VOCAB_URL has $signs entries; entries 0 and 1 are blank and false start, so it has no signs"
  printf '  vocab.json: %s entries\n' "$signs"
  # The worker downloads these at startup (worker/models.py) and does not run without them.
  for file in manifest.json "recogniser-${MODEL_VERSION}.onnx" holistic_landmarker.task; do
    reply=$(fetch -I "${BLOB}/models/${MODEL_VERSION}/${file}")
    status=${reply##*$'\n'}
    [ "$status" = 200 ] ||
      fail "${BLOB}/models/${MODEL_VERSION}/${file} answered HTTP ${status:-none}: the worker needs it; upload it first"
  done
  echo "  worker files: manifest.json, recogniser-${MODEL_VERSION}.onnx, holistic_landmarker.task"
fi

if [ "$tts" = 1 ] && [ "$ELEVENLABS_PROBE" = 1 ]; then
  # The key goes to curl on stdin, not as an argument other processes could read.
  reply=$(printf 'xi-api-key: %s\n' "$ELEVENLABS_API_KEY" | fetch -H @- https://api.elevenlabs.io/v1/user)
  status=${reply##*$'\n'}
  if [ "$status" = 200 ]; then
    echo "  ElevenLabs key: accepted"
  elif [ "$status" = 401 ] && [[ $reply == *missing_permissions* ]]; then
    # A key scoped to text-to-speech only cannot read /v1/user but is valid.
    echo "  ElevenLabs key: valid, without user_read permission (fine for text-to-speech)"
  else
    fail "ElevenLabs rejected the key (HTTP ${status:-none}); set ELEVENLABS_PROBE=0 to skip this check"
  fi
fi

# Secrets that provision.sh and the lead stored already; names only, values are never read.
api_secrets=$(az containerapp secret list -g "$RG" -n "$API" --query '[].name' -o tsv)
for name in anthropic-api-key azure-speech-key; do
  grep -qx "$name" <<<"$api_secrets" || fail "$API has no secret $name: store it before configuring"
done
echo "  $API secrets present: anthropic-api-key, azure-speech-key"

# On dev, a provider configured by an earlier run stays real when its inputs are not repeated.
api_env=$(az containerapp show -g "$RG" -n "$API" --query 'properties.template.containers[0].env[].name' -o tsv)
has_env() { grep -qx "$1" <<<"$api_env"; }
has_secret() { grep -qx "$1" <<<"$api_secrets"; }
src_livekit=missing; src_llm=missing; src_tts=missing
[ "$livekit" = 1 ] && src_livekit=input
[ "$tts" = 1 ] && src_tts=input
[ "$model" = 1 ] && src_llm=input
if [ "$STAGE" = dev ]; then
  if [ "$livekit" = 0 ] && has_env LIVEKIT_URL && has_secret livekit-api-key && has_secret livekit-api-secret; then
    src_livekit=existing
  fi
  if [ "$tts" = 0 ] && has_env ELEVENLABS_VOICE_FRENCH && has_secret elevenlabs-api-key; then
    src_tts=existing
  fi
  if [ "$model" = 0 ] && has_env VOCAB_URL && has_env MODEL_VERSION; then
    src_llm=existing
  fi
fi
mocks=()
[ "$src_livekit" = missing ] && mocks+=(livekit)
[ "$src_llm" = missing ] && mocks+=(llm)
[ "$src_tts" = missing ] && mocks+=(tts)
MOCKS=$(IFS=,; echo "${mocks[*]}")

# The worker has no mock mode: worker/config.py refuses to start without LiveKit and a model, so
# the summary says which of the two it still lacks after this run, counting values it already has.
worker_env=$(az containerapp show -g "$RG" -n "$WORKER" --query 'properties.template.containers[0].env[].name' -o tsv)
worker_secrets=$(az containerapp secret list -g "$RG" -n "$WORKER" --query '[].name' -o tsv)
worker_has() { printf '%s\n%s\n' "$worker_env" "$worker_secrets" | grep -qx "$1"; }
worker_missing=()
if [ "$livekit" = 0 ] && ! { worker_has LIVEKIT_URL && worker_has LIVEKIT_AGENT_NAME &&
                             worker_has livekit-api-key && worker_has livekit-api-secret; }; then
  worker_missing+=(livekit)
fi
if [ "$model" = 0 ] && ! { worker_has MODEL_BASE_URL && worker_has MODEL_VERSION; }; then
  worker_missing+=(model)
fi

# Applies secrets and env vars to one app. Secret changes reach running replicas only through a new
# revision, so the active one is restarted when the update did not create one.
configure_app() {
  local app=$1; shift
  local -a secrets=() envs=() removes=()
  while [ $# -gt 0 ]; do
    case $1 in
      --secret) secrets+=("$2") ;;
      --env) envs+=("$2") ;;
      --remove) removes+=("$2") ;;
    esac
    shift 2
  done
  local before after
  before=$(az containerapp show -g "$RG" -n "$app" --query properties.latestRevisionName -o tsv)
  if [ ${#secrets[@]} -gt 0 ]; then
    write az containerapp secret set -g "$RG" -n "$app" --secrets "${secrets[@]}" -o none
  fi
  local -a update=(az containerapp update -g "$RG" -n "$app" -o none --set-env-vars "${envs[@]}")
  [ ${#removes[@]} -gt 0 ] && update+=(--remove-env-vars "${removes[@]}")
  write "${update[@]}"
  if [ ${#secrets[@]} -gt 0 ]; then
    after=$before
    [ "$DRY_RUN" = 1 ] || after=$(az containerapp show -g "$RG" -n "$app" --query properties.latestRevisionName -o tsv)
    if [ "$after" = "$before" ]; then
      [ "$DRY_RUN" = 1 ] && echo "  [dry-run] only if the update above creates no new revision:"
      # Express environments reject revision restart; stopping and starting the app is the
      # supported way to make running replicas read changed secrets.
      local app_url
      app_url="https://management.azure.com$(az containerapp show -g "$RG" -n "$app" --query id -o tsv)"
      write az rest --method post --url "${app_url}/stop?api-version=2025-07-01" -o none
      write az rest --method post --url "${app_url}/start?api-version=2025-07-01" -o none
    fi
  fi
}

step "API $API"
args=(
  --env "APP_ENV=$STAGE"
  --env "CORS_ORIGINS=$WEB_ORIGIN"
  --env TRUSTED_PROXY_HOPS=1
  --env "AZURE_SPEECH_REGION=$SPEECH_LOCATION"
  --env AZURE_SPEECH_KEY=secretref:azure-speech-key
  --env ANTHROPIC_API_KEY=secretref:anthropic-api-key
  --env "LLM_MODEL=$LLM_MODEL"
  --env "LLM_EFFORT=$LLM_EFFORT"
  --env "CLIPS_BASE_URL=${BLOB}/clips"
)
if [ "$livekit" = 1 ]; then
  args+=(
    --secret "livekit-api-key=$LIVEKIT_API_KEY"
    --secret "livekit-api-secret=$LIVEKIT_API_SECRET"
    --env "LIVEKIT_URL=$LIVEKIT_URL"
    --env LIVEKIT_API_KEY=secretref:livekit-api-key
    --env LIVEKIT_API_SECRET=secretref:livekit-api-secret
    --env "LIVEKIT_AGENT_NAME=$LIVEKIT_AGENT_NAME"
  )
fi
if [ "$tts" = 1 ]; then
  args+=(
    --secret "elevenlabs-api-key=$ELEVENLABS_API_KEY"
    --env ELEVENLABS_API_KEY=secretref:elevenlabs-api-key
    --env "ELEVENLABS_VOICE_DARIJA=$ELEVENLABS_VOICE_DARIJA"
    --env "ELEVENLABS_VOICE_ARABIC=$ELEVENLABS_VOICE_ARABIC"
    --env "ELEVENLABS_VOICE_FRENCH=$ELEVENLABS_VOICE_FRENCH"
  )
fi
if [ "$model" = 1 ]; then
  args+=(--env "MODEL_VERSION=$MODEL_VERSION" --env "VOCAB_URL=$VOCAB_URL")
fi
if [ -n "$MOCKS" ]; then
  args+=(--env "MOCK_PROVIDERS=$MOCKS")
elif has_env MOCK_PROVIDERS; then
  args+=(--remove MOCK_PROVIDERS)
fi
configure_app "$API" "${args[@]}"

step "Worker $WORKER"
if [ "$livekit" = 0 ] && [ "$model" = 0 ]; then
  echo "  No LiveKit or model input: worker left unchanged."
else
  args=(--env "MODEL_BASE_URL=${BLOB}/models" --env DEVICE=cpu)
  if [ "$livekit" = 1 ]; then
    args+=(
      --secret "livekit-api-key=$LIVEKIT_API_KEY"
      --secret "livekit-api-secret=$LIVEKIT_API_SECRET"
      --env "LIVEKIT_URL=$LIVEKIT_URL"
      --env LIVEKIT_API_KEY=secretref:livekit-api-key
      --env LIVEKIT_API_SECRET=secretref:livekit-api-secret
      --env "LIVEKIT_AGENT_NAME=$LIVEKIT_AGENT_NAME"
    )
  fi
  [ "$model" = 1 ] && args+=(--env "MODEL_VERSION=$MODEL_VERSION")
  configure_app "$WORKER" "${args[@]}"
fi

step "Health https://ishara-api-${STAGE}.${DOMAIN}/api/v1/health"
expected="$MODEL_VERSION"
if [ -z "$expected" ] && [ "$src_llm" = existing ]; then
  expected=$(az containerapp show -g "$RG" -n "$API" \
    --query "properties.template.containers[0].env[?name=='MODEL_VERSION'].value | [0]" -o tsv)
fi
if [ "$DRY_RUN" = 1 ]; then
  echo "  [dry-run] would wait up to ${HEALTH_TIMEOUT_S}s for status ok, model_version=${expected:-any}"
else
  deadline=$((SECONDS + HEALTH_TIMEOUT_S))
  served=""
  until [ $SECONDS -ge $deadline ]; do
    reply=$(curl -fsS --max-time 10 "https://ishara-api-${STAGE}.${DOMAIN}/api/v1/health" || true)
    if [ -n "$reply" ]; then
      served=$(json_field model_version <<<"$reply" || true)
      if [ "$(json_field status <<<"$reply" || true)" = ok ] &&
         { [ -z "$expected" ] || [ "$served" = "$expected" ]; }; then
        break
      fi
    fi
    sleep 10
  done
  [ $SECONDS -lt $deadline ] ||
    fail "API did not report status ok${expected:+ with model_version $expected} within ${HEALTH_TIMEOUT_S}s (last: ${served:-no answer}); check: az containerapp logs show -g $RG -n $API"
  echo "  ok, model_version=${served:-none}"
fi

step "Summary ($STAGE)"
row() { printf '  %-8s %-6s %s\n' "$1" "$2" "$3"; }
state() { [ "$1" = missing ] && echo mocked || echo real; }
row provider mode source
row livekit "$(state "$src_livekit")" "$src_livekit"
row llm "$(state "$src_llm")" "$src_llm${expected:+ (model $expected)}"
row stt real "existing secret azure-speech-key"
row tts "$(state "$src_tts")" "$src_tts"
printf '  MOCK_PROVIDERS=%s\n' "${MOCKS:-<removed>}"
if [ ${#worker_missing[@]} -eq 0 ]; then
  echo "  $WORKER: configured (LiveKit and model)"
else
  echo "  $WORKER: cannot start until it also gets: ${worker_missing[*]}"
fi
[ "$DRY_RUN" = 1 ] && echo "  Dry run: nothing in Azure was changed."
exit 0
