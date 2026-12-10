#!/usr/bin/env bash
# safe temp cleanup inside baton: a session on "This shell -c script runs rm and could not be checked" is read from
# its pane and its transcript, queued as an automatic update with a 20 s undo window, checked again and answered
# with 1; unsafe commands, the switch, pause, undo and a changed screen keep it with the owner; the copilot's own key
# cards use the same standing approval. Audit lines carry the command, the session and the reason.
# No server, no real tmux (stubbed), no model calls.
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/home/copilot" "$T/home/test-transcripts"
TOKENBATON_HOME="$T/home" TOKENBATON_BOARD_TEST=1 TOKENBATON_TMUX_SOCKET=tc-unit-none python3 - "$T" <<'PY'
import importlib.machinery, importlib.util, json, os, sys, time, types
L = importlib.machinery.SourceFileLoader("bw", "bin/tokenbaton-board-web")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
fails = []
ok = lambda c, msg: (print(("PASS " if c else "FAIL ") + msg), c or fails.append(msg))
SID, SCR = "5a13f0e3-0000-4000-8000-00000000c1ea", "/tmp/claude-1000/s/620010622548/scratchpad"
TR = os.path.join(m.ACC, "test-transcripts", SID + ".jsonl")


def transcript(cmd, done=False, tid="toolu_01TC"):
    rows = [{"type": "attachment", "attachment": {"type": "environment", "scratchpadDirectory": SCR}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "toolu_old", "name": "Bash", "input": {"command": "ls"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_old", "content": "x"}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}]}}]
    if done:
        rows.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": "ok"}]}})
    open(TR, "w").write("\n".join(json.dumps(r) for r in rows) + "\n")


def pane(cmd, width=60):
    out, line = [], ""
    for wd in cmd.replace("\n", " \n ").split(" "):
        if wd == "\n" or len(line) + len(wd) + 1 > width:
            out.append(line); line = ""
        if wd != "\n":
            line = (line + " " + wd).strip() if line else wd
    out.append(line)
    box = [" Bash command"] + [" │ " + l for l in out if l] + [" " + "╌" * 60, "",
           " This shell -c script runs rm and could not be checked", "", " Do you want to proceed?", "   1. Yes", " ❯ 2. No",
           " tab to amend · esc to cancel"]
    return "● Working on it\n\n" + "\n".join(box) + "\n"


screen = {"text": ""}
calls = []
def tmux(*a):
    if a[0] == "capture-pane":
        return screen["text"]
    calls.append(a)
    return ""
m.board.tmux = tmux
m.kick = lambda pid: None
sess = types.SimpleNamespace(id="%1", state="ask", body=[], title="Decisions e2e", draft="", since=None, options=[])
def show(cmd):
    screen["text"] = pane(cmd)
    sess.body = screen["text"].split("\n")[:-5]
m.find = lambda pid: sess if pid == "%1" else None
m.sessions = lambda fresh=False: [sess]
m.session_id_for = lambda pid: SID if pid == "%1" else None
m.test_own = lambda add=None: {"%1"}
m.meta_load = lambda: {"panes": {"%1": {"label": "Decisions e2e"}}}
audit = lambda: [json.loads(l) for l in open(m.AA_LOG)] if os.path.exists(m.AA_LOG) else []
feed = lambda: m.auto_feed()["wakes"]
def due_now(f):
    for w in f["wakes"]:
        for c in w.get("actions", []):
            if c.get("auto") == "queued":
                c["due"] = time.time() - 1
def reset():
    m._tc_seen.clear(); m._tc_hold.clear(); calls.clear()

SAFE = "legion-run bash -lc \"rm -rf /tmp/dec-shots; node tests/decisions/e2e.mjs http://x --shots /tmp/dec-shots/p2 | tail -1\""
UNSAFE = "rm -rf /tmp/dec-shots && git push origin main"

# 1) a passing command: queued, 20 s to undo, audit with command + session + reason, its ask doesn't wake the copilot
ok(m.auto_settings()["classes"]["tempclean"] is True, "standing approval 'tempclean' is on by default")
transcript(SAFE); show(SAFE)
m.tc_scan([sess])
w = feed()[-1]; c = w["actions"][0]
ok(w["kind"] == "tempclean" and c["do"] == "key" and c["key"] == "1" and c["auto"] == "queued", "queued as a key card in an automatic-update entry")
ok(19 <= c["due"] - time.time() <= 20.5, f"undo window is 20 s ({c['due'] - time.time():.1f})")
ok(c["tc"]["cmd"] == SAFE and c["tc"]["tool"] == "toolu_01TC", "the card carries the exact command from the transcript")
ok("/tmp/dec-shots" in w["text"] and "Safe temp cleanup" in w["text"], "the entry's text names the command and why")
a = [x for x in audit() if x.get("type") == "safe temp cleanup"][-1]
ok(a["ev"] == "decide" and a["decision"] == "approve" and a["command"] == SAFE and a["session"] == SID and a["to"] == "%1"
   and "legion:/tmp/dec-shots" in a["reason"] and a["name"] == "Decisions e2e", "audit: decision with command, session, name and reason")
m._auto_q.clear()
m.auto_event({"id": "%1", "from": "busy", "to": "ask", "label": ""})
ok(not m._auto_q, "its 'needs you' event doesn't wake the copilot")
m.tc_scan([sess]); ok(len([x for x in feed() if x.get("kind") == "tempclean"]) == 1, "the same prompt is queued once")
m.auto_execute(); ok(not calls, "nothing pressed inside the undo window")
m.auto_feed(due_now); m.auto_execute()
ok(("send-keys", "-t", "%1", "1") in calls, "after the window: baton presses 1")
c = feed()[-1]["actions"][0]
ok(c["auto"] == "done" and c["done"] == "pressed 1 (Yes)", "card marked done")
a = audit()[-1]; ok(a["ev"] == "run" and a["command"] == SAFE and a["result"] == "pressed 1 (Yes)" and a["reason"], "audit: run with command and reason")
ok("%1" not in m._tc_hold, "hold released after the run")

# 2) an unsafe command: never queued; the audit says why
reset(); transcript(UNSAFE, tid="toolu_02"); show(UNSAFE); n = len(feed())
m.tc_scan([sess])
ok(len(feed()) == n and not calls, "unsafe (rm + git push): not queued, nothing pressed")
a = audit()[-1]; ok(a["decision"] == "ask" and "push" in a["reason"] and a["command"] == UNSAFE, f"audit says why it asks ({a['reason']})")
m._auto_q.clear(); m.auto_event({"id": "%1", "from": "busy", "to": "ask", "label": ""})
ok(len(m._auto_q) == 1, "and its 'needs you' event still reaches the copilot")

# 3) switch off; paused
reset(); m.auto_settings({"classes": {"tempclean": False}}); transcript(SAFE, tid="toolu_03"); show(SAFE); n = len(feed())
m.tc_scan([sess]); ok(len(feed()) == n and "switched off" in audit()[-1]["reason"], "switched off: stays with the owner")
m.auto_settings({"classes": {"tempclean": True}, "paused": True}); reset()
m.tc_scan([sess]); ok(len(feed()) == n and "paused" in audit()[-1]["reason"], "paused: stays with the owner")
m.auto_settings({"paused": False})

# 4) undo inside the window
reset(); transcript(SAFE, tid="toolu_04"); show(SAFE); m.tc_scan([sess]); w = feed()[-1]
ok(m.auto_undo(w["id"], 0), "undo inside the window")
m.auto_feed(due_now); m.auto_execute()
ok(not calls and feed()[-1]["actions"][0]["auto"] == "undone", "undone: never pressed")
ok(audit()[-1]["ev"] == "undone" and audit()[-1]["command"] == SAFE, "audit: undone")
m.tc_scan([sess]); ok(feed()[-1]["id"] == w["id"], "an undone prompt isn't queued again")

# 5) the screen changes before the press: held, back to the owner
reset(); transcript(SAFE, tid="toolu_05"); show(SAFE); m.tc_scan([sess])
OTHER = SAFE.replace("/tmp/dec-shots;", "/tmp/dec-shots /tmp/other;")
transcript(OTHER, tid="toolu_06"); show(OTHER)
m.auto_feed(due_now); m.auto_execute()
c = feed()[-1]["actions"][0]
ok(not calls and c["auto"] == "needs you" and "different command" in c["why_not"], f"a different command on screen: held ({c['why_not']})")
reset(); transcript(SAFE, tid="toolu_07"); show(SAFE); m.tc_scan([sess])
sess.state = "idle"; m.auto_feed(due_now); m.auto_execute(); sess.state = "ask"
ok(not calls and "isn't on that prompt" in feed()[-1]["actions"][0]["why_not"], "prompt gone: held")
reset(); transcript(SAFE, tid="toolu_08"); show(SAFE); m.tc_scan([sess])
m.auto_settings({"paused": True}); m.auto_feed(due_now); m.auto_execute(); m.auto_settings({"paused": False})
ok(not calls and "paused" in feed()[-1]["actions"][0]["why_not"], "paused during the window: held")

# 6) the transcript doesn't have the call (yet): retried, then it asks
reset(); transcript(SAFE, done=True, tid="toolu_09"); show(SAFE); n = len(feed())
m.tc_scan([sess]); ok(len(feed()) == n and "%1" in m._tc_seen and not m._tc_seen["%1"]["done"], "no pending call yet: waits")
m._tc_seen["%1"]["t0"] -= m.TC_RETRY + 1; m.tc_scan([sess])
ok(len(feed()) == n and "doesn't match" in audit()[-1]["reason"], "still none after the retry window: asks")

# 7) another session's scratchpad / the session's own one
reset(); OWN = f"rm -rf {SCR}/shots && bash -c 'mkdir -p {SCR}/shots'"; transcript(OWN, tid="toolu_10"); show(OWN)
m.tc_scan([sess]); ok(feed()[-1]["actions"][0].get("tc", {}).get("cmd") == OWN, "the session's own scratchpad (from its transcript) passes")
reset(); NOT = "rm -rf /tmp/claude-1000/s/902289708958/scratchpad/shots"; transcript(NOT, tid="toolu_11"); show(NOT); n = len(feed())
m.tc_scan([sess]); ok(len(feed()) == n and "scratchpad" in audit()[-1]["reason"], "another session's scratchpad asks")

# 8) the copilot's key card on that prompt uses the same standing approval (20 s, rechecked, pressed by baton)
reset(); transcript(SAFE, tid="toolu_12"); show(SAFE)
m.cop_cost = lambda: 0.0
m.cop_turn = lambda msg, focus, ids, emit, standing="", **k: emit({"t": "done", "text": "ok", "actions": [
    {"do": "key", "to": "%1", "key": "1", "why": "it only clears the shots folder"}, {"do": "key", "to": "%1", "key": "2", "why": "x"}]})
m.auto_wake([{"t": time.time(), "kind": "ask", "id": "%1", "label": ""}])
A = feed()[-1]["actions"]
ok(A[0]["auto"] == "queued" and A[0]["tc"]["tool"] == "toolu_12" and 19 <= A[0]["due"] - time.time() <= 20.5, "copilot key card 1: queued as safe temp cleanup, 20 s")
ok(A[1]["auto"] == "needs you", "key 2 on the same prompt: not a cleanup")
m.tc_scan([sess]); ok(feed()[-1]["actions"][0]["tc"]["tool"] == "toolu_12" and feed()[-1].get("kind") != "tempclean", "baton doesn't queue it a second time")
m.auto_feed(due_now); m.auto_execute(); ok(("send-keys", "-t", "%1", "1") in calls, "copilot card: pressed after the window")
reset(); transcript(UNSAFE, tid="toolu_13"); show(UNSAFE)
m.cop_turn = lambda msg, focus, ids, emit, standing="", **k: emit({"t": "done", "text": "ok", "actions": [{"do": "key", "to": "%1", "key": "1", "why": "y"}]})
m.auto_wake([{"t": time.time(), "kind": "ask", "id": "%1", "label": ""}])
ok(feed()[-1]["actions"][0]["auto"] == "needs you", "copilot key card on an unsafe command: needs you")

# 9) ids: a cleanup entry made while a wake turn runs never shares its id
reset(); transcript(SAFE, tid="toolu_14"); show(SAFE)
def slow_turn(msg, focus, ids, emit, standing="", **k):
    m._tc_seen.clear(); m.tc_scan([sess])              # a cleanup lands in the middle of the turn
    emit({"t": "done", "text": "ok", "actions": []})
m.cop_turn = slow_turn
m.auto_wake([{"t": time.time(), "kind": "move", "id": "%1", "label": "", "said": "x"}])
ids = [w["id"] for w in feed()]
ok(len(ids) == len(set(ids)), f"automatic-update ids stay unique ({ids[-3:]})")
ok("tempclean" in m.AUTO_CLASSES and "20 s" in m.AUTO_CLASSES["tempclean"], "the switch is listed with the standing approvals")
sys.exit(1 if fails else 0)
PY
