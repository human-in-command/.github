#!/usr/bin/env bash
# Apply the common Human in Command `protect-main` repository ruleset and merge settings
# to one repository (idempotent). Preserves the repository's existing required CI status
# checks, merge queue and `allow_auto_merge` preference.
#
# Organization-level rulesets require a paid GitHub Team plan; this script keeps public
# repositories aligned for free on GitHub Free.
#
# Usage: scripts/sync-protect-main.sh <owner/repo> [--dry-run]
set -euo pipefail

repo="${1:?usage: sync-protect-main.sh <owner/repo> [--dry-run]}"
dry="${2:-}"
here="$(cd "$(dirname "$0")/.." && pwd)"
profile="$here/rulesets/protect-main.json"

existing_id="$(gh api "/repos/$repo/rulesets" --jq '.[] | select(.name == "protect-main") | .id' | head -n 1 || true)"
existing_checks="[]"
existing_queue="[]"
if [ -n "$existing_id" ]; then
  existing_checks="$(gh api "/repos/$repo/rulesets/$existing_id" --jq '[.rules[] | select(.type == "required_status_checks") | .parameters.required_status_checks[]] // []')"
  existing_queue="$(gh api "/repos/$repo/rulesets/$existing_id" --jq '[.rules[] | select(.type == "merge_queue") | {type, parameters}]')"
fi

payload="$(python3 - "$profile" "$existing_checks" "$existing_queue" <<'PY'
import json, sys

with open(sys.argv[1], encoding="utf-8") as f:
    cfg = json.load(f)
checks = json.loads(sys.argv[2])
queue = json.loads(sys.argv[3])

ruleset = cfg["ruleset"]
if checks:
    ruleset["rules"].append({
        "type": "required_status_checks",
        "parameters": {
            "strict_required_status_checks_policy": cfg["strict_required_status_checks_policy"],
            "do_not_enforce_on_create": False,
            "required_status_checks": [
                {k: v for k, v in c.items() if k in ("context", "integration_id")}
                for c in checks
            ],
        },
    })
ruleset["rules"].extend(queue)

print(json.dumps({"repo_settings": cfg["repo_settings"], "ruleset": ruleset}, indent=2))
PY
)"

if [ "$dry" = "--dry-run" ]; then
  echo "=== DRY RUN for $repo (existing ruleset id: ${existing_id:-none}) ==="
  echo "$payload"
  exit 0
fi

echo "$payload" | jq '.repo_settings' | gh api -X PATCH "/repos/$repo" --input - >/dev/null
if [ -n "$existing_id" ]; then
  echo "$payload" | jq '.ruleset' | gh api -X PUT "/repos/$repo/rulesets/$existing_id" --input - >/dev/null
  echo "updated ruleset protect-main ($existing_id) and merge settings on $repo"
else
  new_id="$(echo "$payload" | jq '.ruleset' | gh api -X POST "/repos/$repo/rulesets" --input - --jq '.id')"
  echo "created ruleset protect-main ($new_id) and updated merge settings on $repo"
fi
