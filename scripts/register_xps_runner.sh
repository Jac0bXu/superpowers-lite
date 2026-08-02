#!/usr/bin/env bash
set -euo pipefail

runner_dir="${XPS_RUNNER_DIR:-/home/ubuntu/actions-runner-superpowers-lite}"
repo_url="${XPS_RUNNER_REPO_URL:-https://github.com/Jac0bXu/superpowers-lite}"
runner_name="${XPS_RUNNER_NAME:-xps-superpowers-lite}"
runner_labels="${XPS_RUNNER_LABELS:-superpowers-lite}"
runner_work="${XPS_RUNNER_WORK:-_work}"

cd "$runner_dir"

if [[ ! -x ./config.sh ]]; then
  echo "Runner package is not installed at $runner_dir" >&2
  exit 1
fi

if [[ -f .runner ]]; then
  echo "Runner is already configured at $runner_dir" >&2
  exit 0
fi

printf "GitHub runner registration token (typing hidden): "
IFS= read -rs runner_token
printf "\n"
if [[ -z "$runner_token" ]]; then
  echo "Registration token is required." >&2
  exit 1
fi

trap 'unset runner_token' EXIT

./config.sh \
  --unattended \
  --url "$repo_url" \
  --token "$runner_token" \
  --name "$runner_name" \
  --labels "$runner_labels" \
  --work "$runner_work" \
  --replace

echo "Runner configured as $runner_name with labels: self-hosted, linux, x64, $runner_labels"
