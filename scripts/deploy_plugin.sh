#!/usr/bin/env bash
set -euo pipefail

repo_path="${SUPERPOWERS_LITE_REPO:-/home/ubuntu/Documents/GitHub/superpowers-lite}"
install_path="${SUPERPOWERS_LITE_INSTALL:-/home/ubuntu/plugins/superpowers-lite}"
backup_root="${SUPERPOWERS_LITE_BACKUPS:-/home/ubuntu/plugins/.backups}"
plugin_tools="${PLUGIN_CREATOR_ROOT:-/home/ubuntu/.codex/skills/.system/plugin-creator}"

cd "$repo_path"

branch="$(git branch --show-current)"
if [[ "$branch" != "main" ]]; then
  echo "Refusing to deploy from branch $branch; deploy only from main." >&2
  exit 1
fi

git fetch origin main
git pull --ff-only origin main

head_sha="$(git rev-parse HEAD)"
origin_sha="$(git rev-parse origin/main)"
if [[ "$head_sha" != "$origin_sha" ]]; then
  echo "Refusing to deploy because local main is not origin/main." >&2
  exit 1
fi

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
stage_dir="$(mktemp -d)"
backup_path="$backup_root/superpowers-lite-$stamp"
mkdir -p "$backup_root"
installed_updated=0

rollback_installed_copy() {
  if [[ "$installed_updated" -eq 1 ]]; then
    echo "Deployment failed; restoring $install_path from $backup_path" >&2
    rsync -a --delete "$backup_path/" "$install_path/"
  fi
}

trap rollback_installed_copy ERR

mkdir -p "$stage_dir/superpowers-lite"
git archive HEAD | tar -x -C "$stage_dir/superpowers-lite"

python3 "$plugin_tools/scripts/validate_plugin.py" "$stage_dir/superpowers-lite"
(cd "$stage_dir/superpowers-lite" && python3 scripts/upstream_sync.py validate-invariants)

rsync -a --delete "$install_path/" "$backup_path/"
rsync -a --delete "$stage_dir/superpowers-lite/" "$install_path/"
installed_updated=1

marketplace_name="$(python3 "$plugin_tools/scripts/read_marketplace_name.py")"
codex plugin add "superpowers-lite@$marketplace_name"

python3 - <<'PY'
from pathlib import Path

config = Path("/home/ubuntu/.codex/config.toml").read_text(encoding="utf-8")
if '[plugins."superpowers-lite@personal"]' not in config or "enabled = true" not in config.split('[plugins."superpowers-lite@personal"]', 1)[1].split("[", 1)[0]:
    raise SystemExit("superpowers-lite@personal is not enabled")
if '[plugins."superpowers@openai-curated"]' in config and "enabled = false" not in config.split('[plugins."superpowers@openai-curated"]', 1)[1].split("[", 1)[0]:
    raise SystemExit("superpowers@openai-curated is not disabled")
PY

trap - ERR
echo "Deployed superpowers-lite from $head_sha"
echo "Previous installed copy backed up at $backup_path"
