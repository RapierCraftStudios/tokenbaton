#!/usr/bin/env bash
# run.sh <host> <seconds> <outdir>: ONE ETW capture of baton on a Windows host: one login, copy the script, run it, bring the files back, remove them there.
# Then, on Windows: an.exe (Program.cs) <hang.etl> "<electron symbols dir>;SRV*…" <main pid> <out dir>. Never in a loop on the owner's PC.
set -euo pipefail
H=$1; SEC=$2; O=$3; mkdir -p "$O"; C=$(mktemp -d); trap 'ssh -o ControlPath=$C/c -O exit $H 2>/dev/null || true; rm -rf $C' EXIT
S=(-o LogLevel=ERROR -o ControlMaster=auto -o ControlPath=$C/c -o ControlPersist=60)
scp -q "${S[@]}" "$(dirname "$0")/capture.ps1" "$H:baton-capture.ps1"
ssh "${S[@]}" "$H" "powershell -NoProfile -ExecutionPolicy Bypass -File baton-capture.ps1 -Seconds $SEC"
scp -q "${S[@]}" "$H:baton-hang/info.txt" "$O/"
[ -n "${NOETL:-}" ] || scp -q "${S[@]}" "$H:baton-hang/hang.zip" "$O/"
ssh "${S[@]}" "$H" 'powershell -NoProfile -Command "Remove-Item -Recurse -Force baton-hang, baton-capture.ps1"'
