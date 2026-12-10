#!/usr/bin/env bash
# Builds baton's self-hosted Excalidraw bundle (no CDN at runtime): Excalidraw + React in one ESM bundle with its CSS
# and fonts, written to bin/sketch/vendor/ (served by baton at /sketch/vendor/). Run it where npm is (Legion):
#   bin/sketch/build.sh [outdir]
# Pinned versions; bump them here and rebuild. The output is committed, so the server needs no npm.
set -euo pipefail
EXCALIDRAW=0.18.1 REACT=19.1.1 ESBUILD=0.25.9
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(mkdir -p "${1:-$HERE/vendor}" && cd "${1:-$HERE/vendor}" && pwd)"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
cd "$W"
npm init -y >/dev/null
npm i --no-audit --no-fund --loglevel=error "@excalidraw/excalidraw@$EXCALIDRAW" "react@$REACT" "react-dom@$REACT" "esbuild@$ESBUILD" >/dev/null
cp "$HERE/entry.js" "$HERE/no-mermaid.js" "$W/"
rm -rf "$OUT"/*
npx esbuild entry.js --bundle --conditions=production --alias:@excalidraw/mermaid-to-excalidraw=./no-mermaid.js --format=esm --splitting --minify --outdir="$OUT" --entry-names=excalidraw --chunk-names=chunks/[name]-[hash] \
  --define:process.env.NODE_ENV='"production"' --define:import.meta.env.DEV=false --define:import.meta.env.PROD=true \
  --define:import.meta.env.MODE='"production"' --define:import.meta.env='{"DEV":false,"PROD":true,"MODE":"production"}' \
  --loader:.woff2=file --loader:.ttf=file --loader:.png=file --loader:.svg=file --asset-names=assets/[name]-[hash] --log-level=warning
python3 "$HERE/no-cdn.py" "$OUT"
# fonts: Excalidraw fetches them from EXCALIDRAW_ASSET_PATH/fonts/; the big CJK font (Xiaolai) is left out
FD="node_modules/@excalidraw/excalidraw/dist/prod/fonts"
mkdir -p "$OUT/fonts"
for f in "$FD"/*/; do n="$(basename "$f")"; [[ "$n" == Xiaolai ]] && continue; cp -r "$f" "$OUT/fonts/"; done
printf '{"excalidraw": "%s", "react": "%s", "esbuild": "%s", "built": "%s"}\n' "$EXCALIDRAW" "$REACT" "$ESBUILD" "$(date -u +%FT%TZ)" > "$OUT/VERSION.json"
du -sh "$OUT"
