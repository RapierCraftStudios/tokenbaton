#!/usr/bin/env bash
# trace.sh NAME [SECONDS] [DIR]: snapshot, listen to process events, snapshot, at nice 19; beside it, the live baton server's CPU per
# thread. Read-only. Needs sudo and gcc. The output holds full command lines: it goes to DIR, a private folder outside the repo and ~/reports.
cd "$(dirname "$0")" || exit 1
[ -n "$1" ] || { sed -n 2,3p "$0"; exit 2; }
n="$1"; s="${2:-600}"; export CPUTRACE_DIR="${3:-$HOME/.local/share/baton-background-cpu/raw-$(date +%F)}"; d="$CPUTRACE_DIR"
mkdir -p "$d" && chmod 700 "$d" || exit 1
[ -x cputrace ] || gcc -O2 -o cputrace cputrace.c || exit 1
nice -n19 python3 snap.py "$d/$n.a.json"
pid=$(systemctl --user show -P MainPID tokenbaton-board-web)
[ "${pid:-0}" = 0 ] || nice -n19 python3 threads.py "$pid" "$s" > "$d/$n.threads" &
( time sudo nice -n19 ./cputrace "$s" > "$d/$n.events" ) 2> "$d/$n.cost"
wait
nice -n19 python3 snap.py "$d/$n.b.json"
nice -n19 python3 analyse.py "$n" 110 > "$d/$n.txt"
nice -n19 python3 live.py "$n" | tee "$d/$n.live"
