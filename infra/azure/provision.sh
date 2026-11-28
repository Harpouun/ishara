#!/usr/bin/env bash
# One-time Azure setup for Ishara (ADR-014). Safe to re-run: existing resources are kept.
# Needs: Azure CLI logged in (az login) on the target subscription. Run from the repo root in
# bash (Git Bash on Windows):  infra/azure/provision.sh
# Prints the names GitHub Actions needs; never prints a secret.
set -euo pipefail
# Git Bash rewrites arguments that start with / (Azure resource ids) into Windows paths.
export MSYS_NO_PATHCONV=1

LOCATION="${LOCATION:-spaincentral}"
# Speech is not offered in Spain Central; Germany West Central is the nearest allowed region with it.
SPEECH_LOCATION="${SPEECH_LOCATION:-germanywestcentral}"
RG="${RG:-ishara-rg}"
REPO="${REPO:-Harpouun/ishara}"
# GitHub signs OIDC tokens with owner and repo ids in the subject (repo:owner@id/name@id). Read it
# with an authenticated gh CLI, or pass OIDC_REPO_SUBJECT to skip the lookup.
OIDC_REPO_SUBJECT="${OIDC_REPO_SUBJECT:-$(gh api "repos/$REPO" --jq '"repo:" + .owner.login + "@" + (.owner.id|tostring) + "/" + .name + "@" + (.id|tostring)')}"
# Globally unique names derive from the subscription, so re-runs find the same resources.
SUFFIX="${SUFFIX:-$(az account show --query id -o tsv | tr -d '-' | cut -c1-6)}"
ACR="isharaacr${SUFFIX}"
STORAGE="isharastore${SUFFIX}"
LOGS="ishara-logs"
ENV_NAME="ishara-env"
PULL_ID="ishara-acr-pull"
SPEECH="ishara-speech"
GH_APP="ishara-github-actions"
PLACEHOLDER_IMAGE="mcr.microsoft.com/k8se/quickstart:latest"

exists() { "$@" --only-show-errors -o none 2>/dev/null; }
step() { printf '\n== %s\n' "$1"; }

step "Resource providers"
for ns in Microsoft.App Microsoft.OperationalInsights Microsoft.ContainerRegistry \
          Microsoft.CognitiveServices Microsoft.Storage Microsoft.ManagedIdentity; do
  az provider register -n "$ns" --wait -o none
done

step "Resource group $RG ($LOCATION)"
az group create -n "$RG" -l "$LOCATION" -o none

step "Log Analytics $LOGS"
exists az monitor log-analytics workspace show -g "$RG" -n "$LOGS" ||
  az monitor log-analytics workspace create -g "$RG" -n "$LOGS" -l "$LOCATION" --retention-time 30 -o none
LOGS_ID=$(az monitor log-analytics workspace show -g "$RG" -n "$LOGS" --query customerId -o tsv)
LOGS_KEY=$(az monitor log-analytics workspace get-shared-keys -g "$RG" -n "$LOGS" --query primarySharedKey -o tsv)

step "Container Apps environment $ENV_NAME"
exists az containerapp env show -g "$RG" -n "$ENV_NAME" ||
  az containerapp env create -g "$RG" -n "$ENV_NAME" -l "$LOCATION" \
    --logs-workspace-id "$LOGS_ID" --logs-workspace-key "$LOGS_KEY" -o none
DOMAIN=$(az containerapp env show -g "$RG" -n "$ENV_NAME" --query properties.defaultDomain -o tsv)

step "Container registry $ACR"
exists az acr show -g "$RG" -n "$ACR" ||
  az acr create -g "$RG" -n "$ACR" -l "$LOCATION" --sku Basic --admin-enabled false -o none
ACR_ID=$(az acr show -g "$RG" -n "$ACR" --query id -o tsv)

step "Pull identity $PULL_ID (apps pull images without registry passwords)"
exists az identity show -g "$RG" -n "$PULL_ID" ||
  az identity create -g "$RG" -n "$PULL_ID" -l "$LOCATION" -o none
PULL_ID_RES=$(az identity show -g "$RG" -n "$PULL_ID" --query id -o tsv)
PULL_PRINCIPAL=$(az identity show -g "$RG" -n "$PULL_ID" --query principalId -o tsv)
az role assignment create --assignee-object-id "$PULL_PRINCIPAL" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$ACR_ID" -o none

step "Storage $STORAGE: clips/ and models/ (public read: sign clips and model files are not secret)"
exists az storage account show -g "$RG" -n "$STORAGE" ||
  az storage account create -g "$RG" -n "$STORAGE" -l "$LOCATION" --sku Standard_LRS --kind StorageV2 \
    --min-tls-version TLS1_2 --allow-blob-public-access true --https-only true -o none
STORAGE_KEY=$(az storage account keys list -g "$RG" -n "$STORAGE" --query '[0].value' -o tsv)
for container in clips models; do
  az storage container create --account-name "$STORAGE" --account-key "$STORAGE_KEY" \
    -n "$container" --public-access blob -o none
done
BLOB="https://${STORAGE}.blob.core.windows.net"

step "Speech $SPEECH (free tier, $SPEECH_LOCATION)"
exists az cognitiveservices account show -g "$RG" -n "$SPEECH" ||
  az cognitiveservices account create -g "$RG" -n "$SPEECH" -l "$SPEECH_LOCATION" --kind SpeechServices \
    --sku F0 --yes -o none
SPEECH_KEY=$(az cognitiveservices account keys list -g "$RG" -n "$SPEECH" --query key1 -o tsv)

# Apps start from a placeholder image; the deploy workflow replaces it with the real one.
# One replica always runs: scaling to zero made the first request after idle wait 10 to 30 s for a
# cold start, longer than the front end's request timeouts.
MIN_REPLICAS=1
create_app() {
  local name=$1 port=$2
  if exists az containerapp show -g "$RG" -n "$name"; then
    az containerapp update -g "$RG" -n "$name" --min-replicas "$MIN_REPLICAS" -o none
    return 0
  fi
  az containerapp create -g "$RG" -n "$name" --environment "$ENV_NAME" \
    --image "$PLACEHOLDER_IMAGE" --target-port "$port" --ingress external \
    --min-replicas "$MIN_REPLICAS" --max-replicas 2 --cpu 0.5 --memory 1.0Gi \
    --user-assigned "$PULL_ID_RES" -o none
}

for stage in dev prod; do
  api="ishara-api-${stage}"; web="ishara-web-${stage}"
  step "Apps $api and $web"
  create_app "$api" 8000
  create_app "$web" 8080
  # Registry credentials are set by infra/azure/deploy-app.sh on an app's first deploy: the
  # Express environment rejects identity pulls and drops registry entries no image uses.
  az containerapp secret set -g "$RG" -n "$api" --secrets "azure-speech-key=${SPEECH_KEY}" -o none
done

step "Dev API settings (real Azure Speech; LiveKit, LLM and TTS mocked until their keys exist)"
az containerapp update -g "$RG" -n ishara-api-dev -o none --set-env-vars \
  APP_ENV=dev \
  MOCK_PROVIDERS=livekit,llm,tts \
  "CORS_ORIGINS=https://ishara-web-dev.${DOMAIN}" \
  TRUSTED_PROXY_HOPS=1 \
  "AZURE_SPEECH_REGION=${SPEECH_LOCATION}" \
  AZURE_SPEECH_KEY=secretref:azure-speech-key \
  "CLIPS_BASE_URL=${BLOB}/clips"

# A user-assigned managed identity with federated credentials, not an app registration: student
# tenants do not let members register applications, and the identity needs only Azure RBAC.
step "GitHub Actions identity $GH_APP (OIDC: no password stored in GitHub)"
exists az identity show -g "$RG" -n "$GH_APP" ||
  az identity create -g "$RG" -n "$GH_APP" -l "$LOCATION" -o none
APP_ID=$(az identity show -g "$RG" -n "$GH_APP" --query clientId -o tsv)
GH_PRINCIPAL=$(az identity show -g "$RG" -n "$GH_APP" --query principalId -o tsv)
for stage in dev prod; do
  # Delete and recreate so a changed subject format is always applied.
  if exists az identity federated-credential show -g "$RG" --identity-name "$GH_APP" -n "github-${stage}"; then
    az identity federated-credential delete -g "$RG" --identity-name "$GH_APP" -n "github-${stage}" --yes -o none
  fi
  az identity federated-credential create -g "$RG" --identity-name "$GH_APP" -n "github-${stage}" \
    --issuer https://token.actions.githubusercontent.com \
    --subject "${OIDC_REPO_SUBJECT}:environment:${stage}" \
    --audiences api://AzureADTokenExchange -o none
done
RG_ID=$(az group show -n "$RG" --query id -o tsv)
az role assignment create --assignee-object-id "$GH_PRINCIPAL" --assignee-principal-type ServicePrincipal \
  --role Contributor --scope "$RG_ID" -o none

step "Done. GitHub settings for $REPO"
cat <<OUT
Secrets (Settings > Secrets and variables > Actions):
  AZURE_CLIENT_ID=$APP_ID
  AZURE_TENANT_ID=$(az account show --query tenantId -o tsv)
  AZURE_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
Variables:
  AZURE_RG=$RG
  ACR_NAME=$ACR
  STORAGE_ACCOUNT=$STORAGE
  ACA_DOMAIN=$DOMAIN
Environments: dev, prod
URLs:
  dev  web  https://ishara-web-dev.${DOMAIN}
  dev  api  https://ishara-api-dev.${DOMAIN}
  prod web  https://ishara-web-prod.${DOMAIN}
  prod api  https://ishara-api-prod.${DOMAIN}
  blob      ${BLOB}
OUT
