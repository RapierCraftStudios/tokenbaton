#!/usr/bin/env bash
# trace.sh NAME [SECONDS]: snapshot, listen to process events, snapshot. Writes ../raw/NAME.*  Read-only.
cd "$(dirname "$0")"; mkdir -p ../raw; [ -x cputrace ] || gcc -O2 -o cputrace cputrace.c; n="$1"; s="${2:-600}"
python3 snap.py ../raw/$n.a.json
sudo ./cputrace "$s" > ../raw/$n.events
python3 snap.py ../raw/$n.b.json; echo done
