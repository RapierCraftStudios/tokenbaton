#!/usr/bin/env bash
# /api/scrollback's `have` argument, server side: missing, "undefined", garbage and valid values. Anything that is not a
# whole number means "send everything" (0), never an exception (a page with an unknown line count once sent
# have=undefined on reconnect: 91 tracebacks in 3 days). No server, no tmux: runs here, niced.
set -euo pipefail
cd "$(dirname "$0")/../.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
TOKENBATON_HOME="$T/home" TOKENBATON_COPILOT_HOME="$T/copilot" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=reconnect-unit-none \
nice -n19 python3 - <<'PY'
import importlib.machinery, importlib.util
from urllib.parse import parse_qs
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
def ok(c, msg, info=""):
    print(("PASS " if c else "FAIL ") + msg + ("" if c else f"  · {info}"))
    c or fails.append(msg)
H = lambda qs: m.have_arg(parse_qs(qs, keep_blank_values=True))
for qs, want, what in [
    ("id=%251", 0, "missing: everything"),
    ("id=%251&have=", 0, "empty: everything"),
    ("id=%251&have=undefined", 0, "'undefined': everything"),
    ("id=%251&have=null", 0, "'null': everything"),
    ("id=%251&have=NaN", 0, "'NaN': everything"),
    ("id=%251&have=12abc", 0, "garbage: everything"),
    ("id=%251&have=1.5", 0, "not whole: everything"),
    ("id=%251&have=99999999999999999999", 0, "absurdly long: everything"),
    ("id=%251&have=0", 0, "valid 0"),
    ("id=%251&have=2950", 2950, "valid count"),
    ("id=%251&have=-1", -1, "negative passes through (the handler treats it as a reset)"),
]:
    try: got = H(qs)
    except Exception as e: got = repr(e)
    ok(got == want, f"have: {what}", f"{qs} -> {got!r}")
raise SystemExit(1 if fails else 0)
PY
