#!/usr/bin/env bash
# Package baton for Windows: Electron's prebuilt runtime + this folder as resources/app. No compiling.
set -euo pipefail
cd "$(dirname "$0")"
V="${ELECTRON_VERSION:-$(python3 -c "import json;print(json.load(open('package.json'))['electron'])")}"; ARCH="${ARCH:-x64}"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/baton-electron"; mkdir -p "$CACHE" dist
Z="$CACHE/electron-v$V-win32-$ARCH.zip"
[ -s "$Z" ] || curl -fL --retry 3 -o "$Z" "https://github.com/electron/electron/releases/download/v$V/electron-v$V-win32-$ARCH.zip"
OUT="dist/baton-win32-$ARCH"; rm -rf "$OUT"; mkdir -p "$OUT"
nice -n19 python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$Z" "$OUT"
mv "$OUT/electron.exe" "$OUT/baton.exe"
rm -f "$OUT/resources/default_app.asar"
mkdir -p "$OUT/resources/app"; cp main.js package.json icon.png "$OUT/resources/app/"
# the server address new installs start with: BATON_URL, or local.env (kept out of git), else localhost
[ -f local.env ] && . ./local.env
[ -n "${BATON_URL:-}" ] && python3 -c "import json,sys; p=sys.argv[1]; d=json.load(open(p)); d['batonUrl']=sys.argv[2]; json.dump(d,open(p,'w'),indent=2)" "$OUT/resources/app/package.json" "$BATON_URL"
cat > "$OUT/README.txt" <<TXT
baton, the tokenbaton console, as a desktop app.
Run baton.exe (pin it to the taskbar or Start). Tailscale must be up on this PC.
No sign-in needed on your own Tailscale devices.
The server address is in %APPDATA%\\baton\\config.json.
In this window Ctrl+W, Ctrl+T, Ctrl+R and friends go to your sessions.
F5 reloads, F11 is fullscreen, Ctrl+plus and Ctrl+minus zoom.
If it ever stops answering: %APPDATA%\\baton\\diag\\diag.jsonl says when and what was running; Ctrl+Shift+F10 records 20 seconds there.
If Voice Access or a screen reader is on and baton stalls, add "accessibility": "off" to config.json (they then can't see baton's buttons).
TXT
( cd dist && rm -f "baton-win32-$ARCH.zip" && nice -n19 python3 -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', '.', sys.argv[1])" "baton-win32-$ARCH" )
ls -la "dist/baton-win32-$ARCH.zip"
