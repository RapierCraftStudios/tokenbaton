#!/usr/bin/env bash
# pcmon: the light monitor on the owner's Main PC (asked for 2026-12-17, after "70-80 terminals opening and closing").
# pcmon.cs runs there as the scheduled task "baton-pcmon": no window, below-normal priority, never starts a process. It sends
# one HTTP POST a minute to pcmon-recv.py here (user unit pcmon-recv), which feeds the page ~/reports/mainpc-monitor/.
# Nothing polls the PC over SSH: each SSH command there is an sshd + powershell + conhost, the very storm it watches for.
#   bin/pcmon/pcmon.sh install      build on the PC (the C# compiler Windows ships), start the task, the receiver and the page
#   bin/pcmon/pcmon.sh page         only refresh the page
#   bin/pcmon/pcmon.sh uninstall    remove all of it: the task, its files and logs, the receiver (the page stays)
# On the PC itself, from an admin PowerShell:  powershell -ExecutionPolicy Bypass -File C:\ProgramData\baton-pcmon\uninstall.ps1
set -euo pipefail
HOST="${PCMON_HOST:-main-pc}"
PC_IP="${PCMON_PC_IP:-100.90.48.79}"
BIND="${PCMON_BIND:-100.105.62.23}"
PORT="${PCMON_PORT:-7458}"
OUT="${PCMON_OUT:-$HOME/reports/mainpc-monitor}"
HERE="$(dirname "$(readlink -f "$0")")"
UNIT="$HOME/.config/systemd/user/pcmon-recv.service"
CTL="$(mktemp -d)"; trap 'ssh -o ControlPath="$CTL/c" -O exit "$HOST" 2>/dev/null || true; rm -rf "$CTL"' EXIT
SSHO=(-o LogLevel=ERROR -o ConnectTimeout=15 -o ControlMaster=auto -o ControlPath="$CTL/c" -o ControlPersist=30)   # one login for all steps

page() { mkdir -p "$OUT"; install -m644 "$HERE/index.html" "$OUT/index.html"; }

case "${1:-}" in
  install)
    page
    mkdir -p "$(dirname "$UNIT")" "$HOME/.local/share/pcmon"
    install -m755 "$HERE/pcmon-recv.py" "$HOME/.local/share/pcmon/pcmon-recv.py"
    cat > "$UNIT" <<UNITEOF
[Unit]
Description=Receives the Main PC monitor's summary once a minute (tokenbaton bin/pcmon)

[Service]
ExecStart=/usr/bin/nice -n19 /usr/bin/python3 -I %h/.local/share/pcmon/pcmon-recv.py --bind $BIND --port $PORT --from $PC_IP --out $OUT
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
UNITEOF
    systemctl --user daemon-reload; systemctl --user enable -q pcmon-recv; systemctl --user restart pcmon-recv
    sed "s|@PUSH@|http://$BIND:$PORT/push|" "$HERE/install.ps1" > "$CTL/install.ps1"
    ssh "${SSHO[@]}" "$HOST" 'New-Item -ItemType Directory -Force "$env:USERPROFILE\pcmon-setup" | Out-Null'
    scp -q "${SSHO[@]}" "$CTL/install.ps1" "$HERE/uninstall.ps1" "$HERE/pcmon.cs" "$HOST:pcmon-setup/"
    ssh "${SSHO[@]}" "$HOST" 'powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\pcmon-setup\install.ps1"; $c = $LASTEXITCODE; Remove-Item -Recurse "$env:USERPROFILE\pcmon-setup"; exit $c'
    ;;
  page) page ;;
  uninstall)
    ssh "${SSHO[@]}" "$HOST" 'powershell -NoProfile -ExecutionPolicy Bypass -File C:\ProgramData\baton-pcmon\uninstall.ps1'
    systemctl --user disable -q --now pcmon-recv 2>/dev/null || true
    rm -rf "$UNIT" "$HOME/.local/share/pcmon"; systemctl --user daemon-reload
    echo "removed here too; the page stays in $OUT"
    ;;
  *) sed -n '2,10p' "$0"; exit 1 ;;
esac
