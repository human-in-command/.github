#!/usr/bin/env bash
# Apply labels.yml to one repository: create missing labels, update color/description of existing ones.
# Never deletes a label. Usage: scripts/sync-labels.sh <owner/repo> [--dry-run]
set -euo pipefail
repo="${1:?usage: sync-labels.sh <owner/repo> [--dry-run]}"
dry="${2:-}"
here="$(cd "$(dirname "$0")/.." && pwd)"
python3 - "$here/labels.yml" <<'PY' | while IFS=$'\t' read -r name color desc; do
import re, sys
for line in open(sys.argv[1], encoding="utf-8"):
    m = re.match(r'\s*-\s*\{name:\s*"([^"]+)",\s*color:\s*"([0-9a-fA-F]{6})",\s*description:\s*"([^"]*)"\}', line)
    if m:
        print("\t".join(m.groups()))
PY
  if [ "$dry" = "--dry-run" ]; then
    echo "would apply: $name ($color) $desc"
  else
    gh label create "$name" --repo "$repo" --color "$color" --description "$desc" --force
  fi
done
