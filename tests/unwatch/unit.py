#!/usr/bin/env python3
"""Unwatch cards always resolve (owner's report 2026-12-17: Approve on an unwatch card whose watch had already ended was
refused, so the card came back to the Decisions tray at every click). Approving stops a running watch; one that ended or
never existed gives 'done (watch already ended)'; either way the card is settled in the store at once, for the main
copilot's cards and a project copilot's, from a chat turn and from an automatic update. A watch that ends while its card
waits takes the card out of the tray; a card proposed for an ended watch says so and never reaches it. The same for other
cards whose target is gone. Runs the real /api/watch/approve on a throwaway port, state in a temp dir.
   python3 tests/unwatch/unit.py"""
import http.server, importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request

T = tempfile.mkdtemp(prefix="baton-unwatch-test-")
SOCK = "unwatch-%d" % os.getpid()
os.environ.update(TOKENBATON_HOME=os.path.join(T, "home"), TOKENBATON_TMUX_SOCKET=SOCK, TOKENBATON_BOARD_AUTOLABEL="0")
os.environ.pop("TMUX", None)
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(bw)
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else "")); fails += not cond


def watch(wid, state="active", **kw):
    def m(d):
        d["watches"] = [w for w in d["watches"] if w["id"] != wid]
        d["watches"].append({"id": wid, "kind": "timer", "target": "look", "until": "2099-01-01 10:00", "why": "", "source": "copilot",
                             "expires": time.time() + 86400, "base": {"at": time.time() + 80000}, "since": time.time(), "state": state,
                             "last": 0, "errors": 0, "results": 0, "status": "", **({"ended": time.time()} if state != "active" else {}), **kw})
    bw.watches(m)


def state(wid):
    return next((w["state"] for w in bw.watches()["watches"] if w["id"] == wid), None)


N = [0]


def propose(card, cop="", wake=False):
    """a finished turn with this card; returns it as the page gets it from the tray"""
    N[0] += 1
    t = time.time() - 5
    c = {"why": f"card {N[0]}", **card, "cid": f"{N[0]:012x}.0", **({"pcop": cop, "proj": "~/Projects/x"} if cop else {})}
    bw.dec_raise_turn(t, [c], cop=cop)
    bw.cop_log(ev="turn", t=t, msg="m", answer="a", actions=[c], **({"cop": cop} if cop else {}))
    if wake:
        def add(f):
            f["seq"] = f.get("seq", 0) + 1
            f["wakes"].append({"id": f["seq"], "t": t, "events": [], "actions": [{**c, "auto": "needs you"}], "text": "", "lines": [], "error": ""})
        bw.auto_feed(add)
    return c["item"]


def tray(iid):
    return next((x for x in bw.decisions_build()["items"] if x["id"] == iid), None)


def status(iid):
    return bw.ds().get(iid)["status"]


try:
    subprocess.run(["tmux", "-L", SOCK, "-f", "/dev/null", "new-session", "-d", "-s", "u", "sleep 600"], check=True)
    bw.dec_migrate(); bw.dec_log_follow()
    H = next(v for v in vars(bw).values() if isinstance(v, type) and hasattr(v, "do_POST"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    tok = bw.token()

    def approve(card):
        body = {"card": card, **({"wake": card["wake"], "i": card["wi"]} if card.get("wake") else {})}
        r = urllib.request.Request(base + "/api/watch/approve", json.dumps(body).encode(),
                                   {"Content-Type": "application/json", "X-Board": "1", "Origin": base, "Cookie": f"bt={tok}"})
        try:
            return json.loads(urllib.request.urlopen(r, timeout=10).read())
        except urllib.error.HTTPError as ex:
            return {"http": ex.code, "body": ex.read().decode()[:200]}

    n = 0
    for cop in ("", "alterproj-1234"):
        for wake in (False, True):
            who = ("project copilot" if cop else "main copilot") + (", automatic update" if wake else ", chat turn")
            n += 1
            w = f"w{n}0"
            # running
            watch(w); iid = propose({"do": "unwatch", "id": w}, cop, wake); x = tray(iid)
            check(f"{who}: an unwatch of a running watch waits in the tray", x and bool(x["card"].get("wake")) == wake, x)
            r = approve(x["card"])
            check("  approve stops it", r.get("done") == "cancelled" and state(w) == "cancelled", (r, state(w)))
            check("  …and the card is executed and out of the tray at once", status(iid) == "executed" and not tray(iid), bw.ds().get(iid))
            # ended between the tray's last build and the click
            w = f"w{n}1"
            watch(w); iid = propose({"do": "unwatch", "id": w}, cop, wake); card = tray(iid)["card"]
            bw.watch_result(w, "info", "fired")
            r = approve(card)
            check("  ended before the click: done (watch already ended)", r.get("done") == "done (watch already ended)", r)
            check("  …the watch keeps its own end, the card is executed and gone", state(w) == "done" and status(iid) == "executed" and not tray(iid), bw.ds().get(iid))
            # unknown id
            w = f"w{n}2"
            watch(w); iid = propose({"do": "unwatch", "id": w}, cop, wake); card = tray(iid)["card"]
            bw.watches(lambda d: d["watches"].__setitem__(slice(None), [y for y in d["watches"] if y["id"] != w]))
            r = approve(card)
            check("  unknown id: done (watch already ended), executed and gone", r.get("done") == "done (watch already ended)" and status(iid) == "executed" and not tray(iid), (r, bw.ds().get(iid)))
            check("  a second click is harmless", approve(card).get("ok") is True)
            # never clicked: leaves by itself (the live card c:e2bf403515)
            w = f"w{n}3"
            watch(w); iid = propose({"do": "unwatch", "id": w}, cop, wake)
            check("  waiting while its watch runs", tray(iid) and bw.decisions_build()["n"] == 1, bw.decisions_build()["n"])
            bw.watch_result(w, "info", "fired")
            check("  its watch ends: the card leaves at the next build, expired with the reason",
                  not tray(iid) and status(iid) == "expired" and bw.ds().get(iid)["reason"] == "watch already ended", bw.ds().get(iid))
            check("  …an old page's click on it still succeeds", approve({"do": "unwatch", "id": w, "item": iid}).get("ok") is True)
            # taken back while its watch runs: a click must not stop the watch
            w = f"w{n}4"
            watch(w); iid = propose({"do": "unwatch", "id": w}, cop, wake); card = tray(iid)["card"]
            bw.ds().transition(iid, "retracted", by="copilot", reason="keep it")
            r = approve({**card, "item": iid})
            check("  taken back while its watch runs: refused, the watch goes on", "not run" in str(r.get("body")) and w in bw.watches_active(), r)
            check("  …and the copilot is told", "watch already ended" in bw.dec_changes_section(time.time() - 60, cop))
    ap = [d for d in map(json.loads, open(bw.COP_LOG)) if d.get("ev") == "approve"]
    check("automatic-update approvals are in the log once each (the page doesn't log those)", len(ap) == 6 and all(d["card"].get("wake") for d in ap), len(ap))

    print("── proposed for a watch that is over")
    watch("w90", "done"); watch("w91")
    P = lambda a: bw.cop_actions("```baton-action\n" + json.dumps(a) + "\n```")[0]
    check("an ended watch: says so at once", P({"do": "unwatch", "id": "w90"}).get("invalid", "").startswith("watch already ended: w90 done"), P({"do": "unwatch", "id": "w90"}))
    check("an unknown watch: says so", "no watch w99" in P({"do": "unwatch", "id": "w99"}).get("invalid", ""))
    check("a running one: nothing in the way", not P({"do": "unwatch", "id": "w91"}).get("invalid"))
    c = P({"do": "unwatch", "id": "w90"}); bw.dec_raise_turn(time.time(), [c], cop="")
    check("…the ended one never reaches the tray", not c.get("item") and bw.decisions_build()["n"] == 0)

    print("── unreadable watches: nothing is expired on a guess")
    iid = propose({"do": "unwatch", "id": "w91"}); keep = open(bw.WATCH_F).read()
    open(bw.WATCH_F, "w").write("{broken"); bw._dec_cache["key"] = None
    check("a broken watches.json keeps the card", tray(iid) is not None)
    open(bw.WATCH_F, "w").write(keep); bw._dec_cache["key"] = None
    check("…and it waits as before once readable", tray(iid) is not None); bw.unwatch("w91")

    print("── other cards whose target is gone")
    os.makedirs(bw.SKETCH_DIR, exist_ok=True); sk = os.path.join(bw.SKETCH_DIR, "flow.json"); open(sk, "w").write("{}")
    live = subprocess.run(["tmux", "-L", SOCK, "list-panes", "-a", "-F", "#{pane_id}"], capture_output=True, text=True).stdout.split()[0]
    at = lambda s: time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + s))
    gone = {"unarchive of a gone session": {"do": "unarchive", "to": "%9999"},
            "watch on a gone session": {"do": "watch", "kind": "session", "target": "%9998", "until": "idle"},
            "watch for a time that passed": {"do": "watch", "kind": "timer", "target": "t", "until": at(-600)},
            "open of a deleted sketch": {"do": "open", "kind": "sketch", "target": "nosuch"}}
    stay = {"unarchive of a session tmux still has": {"do": "unarchive", "to": live},
            "watch on a session tmux still has": {"do": "watch", "kind": "session", "target": live, "until": "idle"},
            "watch for a time ahead": {"do": "watch", "kind": "timer", "target": "t2", "until": at(3600)},
            "open of a sketch that is there": {"do": "open", "kind": "sketch", "target": "flow"}}
    for k, c in gone.items():
        iid = propose(c); check(f"{k}: leaves the tray with a reason", not tray(iid) and status(iid) == "expired" and bw.ds().get(iid)["reason"], bw.ds().get(iid))
    for k, c in stay.items():
        iid = propose(c); check(f"{k}: waits", tray(iid) is not None and status(iid) == "pending", bw.ds().get(iid))

    print("── counted nowhere")
    feed = {"wakes": [{"t": time.time() - 900, "id": 1, "actions": [{"do": "unwatch", "id": "w90", "auto": "needs you"}]}]}
    check("the 'cards waiting on you' badge skips it", bw.auto_stale_cards(feed, st={"scale": 1.0}) == 0)
    t0 = time.time()
    for _ in range(20):
        bw._dec_cache["key"] = None; bw.decisions_build()
    check("a tray rebuild stays fast (< 100 ms)", (time.time() - t0) / 20 < 0.1, (time.time() - t0) / 20)
finally:
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], capture_output=True)
    shutil.rmtree(T, ignore_errors=True)
print(); print("all passed" if not fails else f"{fails} failed"); sys.stdout.flush(); os._exit(1 if fails else 0)
