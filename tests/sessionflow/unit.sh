#!/usr/bin/env bash
# session flow, no server: wt_slug, new_extras, how cop_card carries name/group/track/worktree on new cards and spawn
# items, the exit card's check, and that the copilot's prompt documents all of it.
set -euo pipefail
cd "$(dirname "$0")/../.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
TOKENBATON_HOME="$T/home" TOKENBATON_COPILOT_HOME="$T/copilot" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=sflow-unit-none python3 - <<'PY'
import importlib.machinery, importlib.util, sys, time, types
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))

# ── wt_slug ──
ok(m.wt_slug("Fix login flow!") == "fix-login-flow", "punctuation and case: 'Fix login flow!' -> fix-login-flow")
ok(m.wt_slug("  --Add: OAuth2 / SSO (v2)?? ") == "add-oauth2-sso-v2", "runs of punctuation collapse, edges trimmed")
ok(__import__("re").fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", m.wt_slug("ünïcode ✓ naïve")) is not None, "non-ascii never leaves odd characters in the slug (" + m.wt_slug("ünïcode ✓ naïve") + ")")
long = m.wt_slug("a" * 100)
ok(long == "a" * 40, "a long word is cut to 40")
s = m.wt_slug("alpha bravo charlie delta echo foxtrot golf hotel india")
ok(s == "alpha-bravo-charlie-delta-echo-foxtrot" and len(s) <= 40, "at most six words (" + s + ")")
s = m.wt_slug("internationalization-and localization of the configuration subsystem")
ok(len(s) <= 40 and not s.endswith("-") and not s.startswith("-"), "cut at 40 never leaves a trailing dash (" + s + ")")
ok(m.wt_slug("", "second try") == "second-try" and m.wt_slug(None, "!!!", "third") == "third", "falls through empty names to the next text (the prompt)")
for e in (m.wt_slug(""), m.wt_slug("???", None), m.wt_slug()):
    ok(__import__("re").fullmatch(r"wt-\d{4}-\d{4}", e) is not None, f"nothing usable -> wt-MMDD-HHMM ({e})")

# ── new_extras ──
ok(m.new_extras({}) == {}, "new_extras: nothing set, nothing returned")
ok(m.new_extras({"group": "  auth ", "track": " k1 ", "worktree": True}) == {"group": "auth", "track": "k1", "worktree": True}, "new_extras: trims group and track, worktree true")
ok(m.new_extras({"group": "", "track": "  ", "worktree": False}) == {}, "new_extras: empty group/track and worktree false are dropped")
for v in ("true", 1, "1"):
    ok(m.new_extras({"worktree": v}) == {"worktree": True}, f"new_extras: worktree {v!r} counts as true")
for v in ("false", 0, "no", None, "yes"):
    ok(m.new_extras({"worktree": v}) == {}, f"new_extras: worktree {v!r} does not count")
ok(len(m.new_extras({"group": "g" * 50})["group"]) == 24 and len(m.new_extras({"track": "t" * 50})["track"]) == 20, "new_extras: group cut to 24, track to 20")

# ── cop_card: new ──
c = m.cop_card({"do": "new", "dir": "~/Projects/x", "prompt": "do it", "name": " Fix login ", "group": "auth", "track": "k1", "worktree": True, "why": "w"}, {})
ok(c and c["do"] == "new" and c["name"] == "Fix login" and c["group"] == "auth" and c["track"] == "k1" and c["worktree"] is True
   and c["dir"] == "~/Projects/x" and c["prompt"] == "do it" and "invalid" not in c, "new card keeps name, group, track, worktree")
c = m.cop_card({"do": "new", "prompt": "p", "name": "", "group": "", "track": "", "worktree": False}, {})
ok(c and not any(k in c for k in ("name", "group", "track", "worktree")), "new card drops empty name/group/track and worktree false (" + str(sorted(c)) + ")")
c = m.cop_card({"do": "new", "prompt": "p", "worktree": "true"}, {})
ok(c["worktree"] is True, "new card: worktree \"true\" normalised to true")

# ── cop_card: spawn items ──
m.goal_get = lambda gid: {"id": gid}          # a goal exists
c = m.cop_card({"do": "spawn", "goal": "g1", "task": "t1", "dir": "~/Projects/x", "prompt": "go", "name": "N", "group": "grp", "track": "k2", "worktree": True}, {})
ok(c and "invalid" not in c and c["name"] == "N" and c["group"] == "grp" and c["track"] == "k2" and c["worktree"] is True, "spawn card carries name/group/track/worktree")
c = m.cop_card({"do": "spawn_many", "goal": "g1", "items": [
    {"task": "t1", "dir": "~/a", "prompt": "one", "name": "A", "worktree": True, "track": "k1"},
    {"task": "t2", "dir": "~/b", "prompt": "two", "group": "g"}]}, {})
it = c["items"]
ok(it[0]["name"] == "A" and it[0]["worktree"] is True and it[0]["track"] == "k1" and "group" not in it[0], "spawn_many item 1 carries its extras")
ok(it[1]["group"] == "g" and "worktree" not in it[1] and "track" not in it[1], "spawn_many item 2 carries only what it set")

# ── cop_card: exit ──
def fake(state="idle", draft=""):
    return types.SimpleNamespace(id="%9", state=state, draft=draft, since=None, title="x", label="x")
live = {"%9": fake()}
m.exit_cwd = lambda pid: "/x"
m.exit_git_look = lambda d, wait=0.0: {"mod": 1.0, "new": None, "cts": [1, 2], "cerr": False, "noremote": False, "files": 3, "hub": True}
m.panes_info = lambda: {"%9": {"cwd": "/x"}}
c = m.cop_card({"do": "exit", "to": "%9", "why": "done"}, live)
ok(c and c["do"] == "exit" and c.get("leaves") == "2 commits not on GitHub, 3 files not committed; everything stays in the folder" and "invalid" not in c and "blocked" not in c, "exit card on a dirty session: says what stays there, not blocked (" + str(c.get("leaves")) + ")")
m.exit_git_look = lambda d, wait=0.0: {"mod": None, "new": None, "cts": [], "cerr": False, "noremote": False, "files": 0, "hub": True}
c = m.cop_card({"do": "exit", "to": "%9", "why": "done"}, live)
ok(c and "invalid" not in c and "leaves" not in c and c["to"] == "%9", "exit card on a clean idle session: nothing to say, not invalid")
c = m.cop_card({"do": "exit", "to": "%404"}, live)
ok(c is not None and c["to"] == "%404", "exit card for an unknown session still a card (no crash)")

print(); print("all passed" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
PY
TOKENBATON_HOME="$T/home" TOKENBATON_COPILOT_HOME="$T/copilot" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=sflow-unit-none python3 - <<'PY'
import importlib.machinery, importlib.util, os, subprocess, tempfile, types
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))
S = lambda state="idle", draft="": types.SimpleNamespace(id="%9", state=state, draft=draft, since=None)

# ── exit_block on its own (the pane's folder is faked) ──
ok(m.exit_block("%9", None) in ("that session is gone",), "exit_block: no session -> gone")
ok(m.exit_block("%9", S("busy")) == "it is working", "exit_block: busy")
ok(m.exit_block("%9", S("ask")) == "it is showing a prompt", "exit_block: ask")
ok(m.exit_block("%9", S("job")) == "it is waiting on its own job", "exit_block: job")
ok(m.exit_block("%9", S("idle", "half typed")) == "its input box has text", "exit_block: draft text")
m.panes_info = lambda: {}
ok(m.exit_block("%9", S()) == "its folder is unknown", "exit_block: unknown folder")
with tempfile.TemporaryDirectory(dir=os.path.expanduser("~/.cache") if os.path.isdir(os.path.expanduser("~/.cache")) else None) as d:
    m.panes_info = lambda: {"%9": {"cwd": d}}
    ok(m.exit_block("%9", S()) == "not a git checkout: use archive instead", "exit_block: plain folder is not a git checkout (use archive)")
    g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", d, *a], check=True, capture_output=True)
    g("init", "-q", "-b", "main"); open(d + "/f", "w").write("x"); g("add", "-A"); g("commit", "-qm", "c")
    ok(m.exit_block("%9", S()) == "", "exit_block: no remote configured -> its commit doesn't block (" + m.exit_block("%9", S()) + ")")
    g("remote", "add", "origin", d + "/none.git")
    ok(m.exit_block("%9", S()) == "1 unpushed commit", "exit_block: commit not on its remote -> '1 unpushed commit' (" + m.exit_block("%9", S()) + ")")
    open(d + "/u", "w").write("y")
    ok("untracked files" in m.exit_block("%9", S()), "exit_block: untracked file listed")
    open(d + "/f", "a").write("z")
    ok(m.exit_block("%9", S()).startswith("uncommitted changes, 1 unpushed commit"), "exit_block: tracked change wins over untracked, reasons joined (" + m.exit_block("%9", S()) + ")")

# ── constants and prompt ──
ok("exit" in m.COP_ACTIONS, "exit is in COP_ACTIONS")
ok("exit" in m.BATCH_DO and "new" in m.BATCH_DO, "exit and new are in BATCH_DO")
ok('"worktree": true' in m.COP_SYSTEM, "COP_SYSTEM documents \"worktree\": true")
ok('"track"' in m.COP_SYSTEM and '"track": "k1"' in m.COP_SYSTEM, "COP_SYSTEM documents \"track\" on new cards")
ok('{"do": "exit"' in m.COP_SYSTEM, "COP_SYSTEM documents {\"do\": \"exit\"")
import sys
print(); print("all passed" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
PY
