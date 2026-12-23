#!/usr/bin/env python3
"""Seeds a TEST baton (never the real one) for the Decisions tray tests. Importable (tray_seed) or
   seed.py <test home> <tmux socket> <base url> <token> <outdir> [bulk n]      prints the pane ids and times as JSON
Sessions: three idle stand-ins (I1..I3, typed lines go to <outdir>/typedN) and one in state "ask" (tests/waiting/fake-pane.py).
Copilot log: a day-old turn (its cards have left), then T1 (3000 s ago), T2 (2000 s), T3 (1000 s, chat only).
  T1: send->I1 (superseded by T2's), label->I2, key->ASK, layout equalize, send->dead pane (never shown)
  T2: send->I1 (same do+target as T1), send->I3
Questions: q1 (3 options, recommends the 2nd, one card per option, the 2nd sends to I3) and q2 (no recommendation)."""
import json, os, subprocess, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))


def tmux(sock, *a):
    return subprocess.run(["tmux", "-L", sock, *a], capture_output=True, text=True).stdout.strip()


def api(base, tok, path, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "X-Board": "1", "Cookie": f"bt={tok}", "Origin": base})
    return json.loads(urllib.request.urlopen(req, timeout=15).read() or b"{}")


def sessions(home, sock, base, tok, out):
    """start the stand-ins; returns {"I": [3 pane ids], "ask": pane id}"""
    if sock in ("", "default") or any(f":{p}" in base for p in (7461, 7465, 7471)):
        sys.exit("never the real baton")
    os.makedirs(out, exist_ok=True)
    sockpath = tmux(sock, "display-message", "-p", "#{socket_path}")
    ids = []
    for k in (1, 2, 3):
        ids.append(tmux(sock, "new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "test", "-c", out,
                        "-e", f"FAKE_SID=11111111-2222-4333-8444-0000000d0{k}", "-e", f"FAKE_OUT={out}/typed{k}",
                        f"python3 {REPO}/tests/decisions/fake-idle.py"))
    spec = os.path.join(out, "ask.json")
    json.dump({"state": "ask", "title": "deploy-check", "tool": "Bash command", "cmd": "gh pr merge 44037 --squash",
               "said": ["CI is green. Merging now."], "question": "Do you want to proceed?",
               "options": ["Yes", "Yes, and don't ask again for gh pr merge", "No"]}, open(spec, "w"))
    ask = tmux(sock, "new-window", "-d", "-P", "-F", "#{pane_id}", "-t", "test", f"python3 {REPO}/tests/waiting/fake-pane.py {spec}")
    # its pane says "ask" once the prompt is on screen, as Claude's hook does: said before, baton reads an empty prompt first
    # and the drawn one is another, for which the seeded key card is outdated
    end = time.time() + 30
    while "1. Yes" not in tmux(sock, "capture-pane", "-p", "-t", ask):
        if time.time() > end:
            sys.exit(f"the stand-in prompt never came on screen in {ask}")
        time.sleep(0.1)
    own = os.path.join(home, "test-own-panes.json")
    json.dump(ids + [ask], open(own, "w"))
    os.makedirs(os.path.join(home, "panes"), exist_ok=True)
    with open(os.path.join(home, "panes", ask.lstrip("%")), "w") as f:
        f.write(f"ask {int(time.time()) - 300} fake-ask {sockpath}\n")
    # the instance sees new panes on its next scan, later on a loaded machine: retried while it says "that session is gone"
    deadline = time.time() + 60
    for pid, label in zip(ids + [ask], ("auth-redirect", "billing", "invoices", "deploy-check")):
        while True:
            try:
                api(base, tok, "/api/meta", {"id": pid, "label": label, "group": "tray"})
                break
            except urllib.error.HTTPError as e:
                body = e.read().decode(errors="replace")
                if e.code != 400 or "gone" not in body or time.time() > deadline:
                    sys.exit(f"labelling {label} ({pid}) failed: {e.code} {body[:200]}")
                time.sleep(0.5)
    return {"I": ids, "ask": ask, "sockpath": sockpath, "typed": [f"{out}/typed{k}" for k in (1, 2, 3)]}


def append_turn(home, t, msg, actions):
    os.makedirs(os.path.join(home, "copilot"), exist_ok=True)
    with open(os.path.join(home, "copilot", "log.jsonl"), "a") as f:
        f.write(json.dumps({"t": t, "ev": "turn", "msg": msg, "focus": "", "answer": msg, "actions": actions}) + "\n")


def question(qid, t, title, options, rec, cards=(), context="", descs=None, to=""):
    return {"id": qid, "t": t, "state": "open", "turn": "a" + qid, "title": title, "context": context,
            "recommend": options[rec] if rec >= 0 else "", "rec": rec, "options": options, "descs": descs or [""] * len(options),
            "to": to, "sketch": "", "cards": [dict(c, q=qid) for c in cards]}


def files(home, P, bulk=0):
    now = time.time()
    I1, I2, I3 = P["I"]
    A = P["ask"]
    cop = os.path.join(home, "copilot"); os.makedirs(cop, exist_ok=True)
    try:        # a new file (new inode), so a server that already read the old one starts over instead of resuming mid-line
        os.unlink(os.path.join(cop, "log.jsonl"))
    except OSError:
        pass
    append_turn(home, now - 90000, "old", [{"do": "label", "to": I3, "label": "stale", "why": "a day old", "state": "idle"}])
    append_turn(home, now - 3000, "T1 propose", [
        {"do": "send", "to": I1, "text": "run the migration dry-run", "why": "ready for the check", "state": "idle"},
        {"do": "label", "to": I2, "label": "Billing fix", "group": "billing", "why": "make it findable", "state": "idle"},
        {"do": "key", "to": A, "key": "1", "why": "the merge is the plan the owner approved", "state": "ask"},
        {"do": "layout", "op": "equalize", "why": "tidy the panes"},
        {"do": "send", "to": "%9999", "text": "to a gone session", "why": "gone", "state": "idle"}])
    append_turn(home, now - 2000, "T2 propose", [
        {"do": "send", "to": I1, "text": "rebase on main and run the tests", "why": "main moved", "state": "idle"},
        {"do": "send", "to": I3, "text": "write the changelog entry", "why": "release is close", "state": "idle"}])
    append_turn(home, now - 1000, "T3 just chat", [])
    qs = [question("q1", now - 2500, "Merge the login branch before the cut?", ["Merge now", "Split the cookie change", "Wait for review"], 1,
                   cards=[{"do": "send", "to": I3, "text": "QCARD merge it now", "for": "Merge now", "why": "q1 a"},
                          {"do": "send", "to": I3, "text": "QCARD split the cookie change", "for": "Split the cookie change", "why": "q1 b"},
                          {"do": "send", "to": I3, "text": "QCARD wait", "for": "Wait for review", "why": "q1 c"}],
                   context="CI is green, one review comment is open.", descs=["squash into main", "merge the redirect, cookies later", "hold"]),
          question("q2", now - 1500, "Which account runs the nightly import?", ["Profile 2", "Profile 4"], -1)]
    for k in range(int(bulk)):
        qs.append(question(f"bq{k}", now - 100 - k, f"Bulk question {k}?", ["Yes", "No"], 0, context="seeded for the speed check"))
    json.dump(qs, open(os.path.join(cop, "questions.json"), "w"))
    if bulk:    # distinct do+target each: none supersedes another
        append_turn(home, now - 500, "bulk", [{"do": "tab", "op": "create", "name": f"bulk{k}", "kind": "manual", "why": f"bulk tab {k}"} for k in range(int(bulk))])


if __name__ == "__main__":
    home, sock, base, tok, out = sys.argv[1:6]
    bulk = int(sys.argv[6]) if len(sys.argv) > 6 else 0
    P = sessions(home, sock, base, tok, out)
    files(home, P, bulk)
    print(json.dumps(P))
