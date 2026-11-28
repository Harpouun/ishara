#!/usr/bin/env bash
# Roll a Container App to an image in our registry.
#   infra/azure/deploy-app.sh <app> <image>
# Needs: az logged in; RG, ACR and ACR_PULL_PASSWORD in the environment.
#
# The Container Apps environment is an Express environment: it rejects identity-based registry
# pulls and drops any registry entry that no container image uses. So an app's first switch to
# our registry must set the image and the pull-only token (ACR token ishara-apps, scope map
# ishara-pull) in one request; later deploys only change the image.
set -euo pipefail
export MSYS_NO_PATHCONV=1

APP="${1:?usage: deploy-app.sh <app> <image>}"
IMAGE="${2:?usage: deploy-app.sh <app> <image>}"
: "${RG:?set RG}" "${ACR:?set ACR}" "${ACR_PULL_PASSWORD:?set ACR_PULL_PASSWORD}"
SERVER="${ACR}.azurecr.io"
PULL_USER="ishara-apps"
PULL_SECRET="acr-pull-password"

current=$(az containerapp show -g "$RG" -n "$APP" --query "properties.configuration.registries[?server=='$SERVER'] | [0].server" -o tsv)
if [ "$current" = "$SERVER" ]; then
  az containerapp update -g "$RG" -n "$APP" --image "$IMAGE" -o none
  exit 0
fi

# Secrets are added by name; the app's other secrets stay as they are.
az containerapp secret set -g "$RG" -n "$APP" --secrets "${PULL_SECRET}=${ACR_PULL_PASSWORD}" -o none
id=$(az containerapp show -g "$RG" -n "$APP" --query id -o tsv)
url="https://management.azure.com${id}?api-version=2025-07-01"
body=$(az rest --method get --url "$url" | python3 -c '
import json, sys
app = json.load(sys.stdin)
image, server, user, secret = sys.argv[1:5]
template = app["properties"]["template"]
template["containers"][0]["image"] = image
print(json.dumps({"properties": {
    "configuration": {"registries": [{"server": server, "username": user, "passwordSecretRef": secret}]},
    "template": template,
}}))
' "$IMAGE" "$SERVER" "$PULL_USER" "$PULL_SECRET")
az rest --method patch --url "$url" --body "$body" -o none

for attempt in $(seq 1 30); do
  state=$(az containerapp show -g "$RG" -n "$APP" --query "properties.provisioningState" -o tsv)
  case "$state" in
    Succeeded)
      image_now=$(az containerapp show -g "$RG" -n "$APP" --query "properties.template.containers[0].image" -o tsv)
      [ "$image_now" = "$IMAGE" ] && exit 0
      echo "$APP is on $image_now, expected $IMAGE" >&2; exit 1 ;;
    Failed) echo "$APP failed to provision" >&2; exit 1 ;;
  esac
  sleep 10
done
echo "$APP did not finish provisioning" >&2
exit 1
