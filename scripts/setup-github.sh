#!/usr/bin/env bash
# One-time repository setup: creates dev, makes it the default branch, protects main and dev.
# Usage: scripts/setup-github.sh <owner>/<repo>
# Needs: gh CLI logged in as a repo admin; main already pushed.
# Branch protection on private repos requires a paid plan or GitHub Education; public repos are free.
set -euo pipefail

REPO="${1:?usage: scripts/setup-github.sh <owner>/<repo>}"
# Required status check (CI job name). Leave unset until the CI workflow exists, then re-run with CI_CHECK=ci.
CI_CHECK="${CI_CHECK:-}"
if [ -n "$CI_CHECK" ]; then
  CHECKS="{\"strict\": true, \"contexts\": [\"$CI_CHECK\"]}"
else
  CHECKS="null"
fi

main_sha=$(gh api "repos/$REPO/git/ref/heads/main" --jq .object.sha)

if ! gh api "repos/$REPO/git/ref/heads/dev" >/dev/null 2>&1; then
  gh api "repos/$REPO/git/refs" -f ref=refs/heads/dev -f sha="$main_sha" >/dev/null
  echo "created dev from main"
fi

gh api -X PATCH "repos/$REPO" \
  -f default_branch=dev \
  -F allow_squash_merge=true -F allow_merge_commit=true -F allow_rebase_merge=false \
  -F delete_branch_on_merge=true >/dev/null
echo "default branch: dev; squash + merge commits allowed; branches auto-deleted"

protect() {
  local branch=$1 approvals=$2 linear=$3 dismiss=$4
  gh api -X PUT "repos/$REPO/branches/$branch/protection" --input - >/dev/null <<JSON
{
  "required_status_checks": $CHECKS,
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "required_approving_review_count": $approvals,
    "dismiss_stale_reviews": $dismiss
  },
  "restrictions": null,
  "required_linear_history": $linear,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
  echo "protected $branch ($approvals approvals, linear=$linear)"
}

protect main 2 false true
protect dev 1 true false

echo "done. Add teammates as collaborators: gh api -X PUT repos/$REPO/collaborators/<username> -f permission=push"
