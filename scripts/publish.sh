#!/bin/bash
# Publicação manual de release estável pelo mantenedor, após revisão.
set -euo pipefail
cd "$(dirname "$0")/.."
tag="v$(cat VERSION)"
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
notes="docs/releases/$tag.md"
test -s "$notes"
test -z "$(git status --porcelain)"
repo=cleziotc/monitor-rf
sha=$(git rev-parse HEAD)
test "$(gh api "repos/$repo/commits/main" --jq .sha)" = "$sha"
python3 -m unittest discover -p 'test_*.py'
node test_panel.cjs
python3 teste_fluxos.py
bash scripts/package.sh
gh release create "$tag" -R "$repo" --target "$sha" --notes-file "$notes" \
 "dist/monitor-rf-$tag.tar.gz" "dist/monitor-rf-$tag.tar.gz.sha256"
