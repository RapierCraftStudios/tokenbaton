#!/usr/bin/env bash
# Stand-in for `tokenbaton [account] [prompt]` in a test instance (TOKENBATON_TEST_LAUNCH): records its cwd and argv as
# JSON in $TOKENBATON_HOME/launched/<pane number>.json, then becomes an idle fake Claude session whose typed lines go
# to $TOKENBATON_HOME/launched/<pane number>.typed.
set -euo pipefail
here="$(dirname "$(readlink -f "$0")")"
pane="${TMUX_PANE#%}"
dir="$TOKENBATON_HOME/launched"; mkdir -p "$dir"
python3 - "$dir/$pane.json" "$@" <<'PY'
import json, os, sys
open(sys.argv[1], "w").write(json.dumps({"cwd": os.path.realpath(os.getcwd()), "argv": sys.argv[2:]}))
PY
export FAKE_SID="$(python3 -c 'import uuid; print(uuid.uuid4())')" FAKE_OUT="$dir/$pane.typed"
exec python3 "$here/../decisions/fake-idle.py"
