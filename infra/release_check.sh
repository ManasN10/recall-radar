#!/bin/bash
# Prove the committed code works from a fresh clone, with nothing borrowed from this folder.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
[ -z "$(git -C "$root" status --porcelain)" ] || { echo "Commit your changes first."; exit 1; }
if git -C "$root" grep -nIE 'AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{30,}|AccountKey=[A-Za-z0-9+/]{20,}' $(git -C "$root" rev-list --all) -- ; then
  echo "Something that looks like a secret is in the history."; exit 1
fi
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
git clone --quiet "$root" "$work/repo"
cd "$work/repo"
make setup
make verify
make demo
uv run --frozen python -m radar.release
echo "release check passed"
