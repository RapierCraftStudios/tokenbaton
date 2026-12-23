#!/usr/bin/env python3
"""the checks of tests/restart/e2e.sh, which starts the server itself: argv = port, the scratch folder"""
import atexit, base64, glob, json, os, signal, subprocess, sys, threading, time, urllib.request
PORT, O = int(sys.argv[1]), sys.argv[2]
BASE, H, REPO = f"http://127.0.0.1:{PORT}", os.path.join(O, "home"), os.path.realpath(os.path.join(os.path.dirname(__file__), "../.."))
fails, srv = 0, None


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print(("   PASS  " if ok else "   FAIL  ") + name + ("" if ok else f"  {detail}"), flush=True)


def tok():
    return open(os.path.join(H, "board-web.token")).read().strip()


def call(path, body=None):
    r = urllib.request.Request(BASE + path, None if body is None else json.dumps(body).encode(),
                               {"Cookie": "bt=" + tok(), "X-Board": "1", "Content-Type": "application/json"})
    return urllib.request.urlopen(r, timeout=30).read().decode()


def wait(fn, s=30, every=0.1):
    end = time.time() + s
    while time.time() < end:
        try:
            if v := fn():
                return v
        except (OSError, ValueError):
            pass
        time.sleep(every)
    return None


def start():
    global srv
    srv = subprocess.Popen([REPO + "/bin/tokenbaton-board-web", "--bind", "127.0.0.1", "--port", str(PORT)],
                           stdout=open(O + "/server.log", "a"), stderr=subprocess.STDOUT, start_new_session=True)
    if not wait(lambda: call("/api/copilot/auto"), 60):
        sys.exit("   FAIL  the server did not answer")


def stop(sig=signal.SIGTERM, group=True):
    """as systemd stops it: the signal reaches the server and its children (group) or only the server (KillMode=mixed)"""
    t0 = time.time()
    (os.killpg if group else os.kill)(srv.pid, sig)
    rc = srv.wait(30)
    try:
        os.killpg(srv.pid, signal.SIGKILL)       # what a service manager does with what is left
    except ProcessLookupError:
        pass
    return rc, time.time() - t0


atexit.register(lambda: srv and srv.poll() is None and os.killpg(srv.pid, signal.SIGKILL))
msgs = lambda: json.loads(call("/api/copilot/auto"))["msgs"]
rec = lambda tag: next((m for m in msgs() if m["text"].startswith(tag)), {})
prompts = lambda tag: [p for p in (open(f, errors="replace").read() for f in glob.glob(O + "/prompts/*")) if "MESSAGE from the" in p and f'"{tag}' in p]


def say(cop, to, text):
    card = base64.b64encode(json.dumps([{"do": "copilot", "op": "message", "to": to, "text": text}]).encode()).decode()
    call("/api/copilot", {"msg": f"go [sflow:{card}]", "cop": cop})


def scale(x):
    call("/api/copilot/auto/settings", {"scale": x, "quiet_from": "", "quiet_to": "", "wake": True, "paused": False})


def slow(s=""):
    open(O + "/slow", "w").write(str(s))
    if os.path.exists(O + "/started"):
        os.unlink(O + "/started")


started = lambda: os.path.exists(O + "/started")
start()
scale(1.0)
rule = "~" + O[len(os.path.expanduser("~")):]
A, B = (json.loads(call("/api/copilot/project", {"op": "open", "rule": f"{rule}/{n}", "name": n}))["copilot"]["key"] for n in ("Alpha", "Beta"))

print("== queued, not sent yet")
say(A, B, "queued-1 hold the release")
check("queued", rec("queued-1").get("status") == "queued", rec("queued-1"))
rc, took = stop()
check("an idle baton stops at once, exit 0", rc == 0 and took < 3, (rc, took))
start()
check("after the restart it isn't failed", rec("queued-1").get("status") in ("queued", "delivered"), rec("queued-1"))
scale(0.02)
check("... and is delivered", wait(lambda: rec("queued-1").get("status") == "delivered"), rec("queued-1"))
p = prompts("queued-1")
check("... once, labelled resent with its time, not as sent again", len(p) == 1 and "sent again" not in p[0]
      and "RESENT after a baton restart, original time " in p[0], len(p))

for tag, sig, group, what in (("term-1", signal.SIGTERM, True, "SIGTERM to the server and its copilot"), ("kill-1", signal.SIGKILL, True, "kill -9")):
    print(f"== {what}, in the turn that carries it")
    slow(20)
    say(A, B, f"{tag} ship notes")
    check("its turn runs", wait(started), rec(tag))
    rc, took = stop(sig, group)
    check("stopped" + (", exit 0, well within the grace" if sig == signal.SIGTERM else ""), rc == (0 if sig == signal.SIGTERM else -9) and took < 6, (rc, took))
    slow()
    start()
    st = rec(tag).get("status")
    check("not failed after the restart", st in ("queued", "delivered"), rec(tag))
    check("delivered", wait(lambda: rec(tag).get("status") == "delivered"), rec(tag))
    p = prompts(tag)
    check("the second delivery says it is sent again", len(p) == 2 and sum("sent again: baton restarted" in x for x in p) == 1, len(p))
    n = len(p)
    stop(); start(); time.sleep(4)
    check("another restart doesn't send it once more", len(prompts(tag)) == n and rec(tag)["status"] == "delivered", len(prompts(tag)))

print("== SIGTERM to the server only (KillMode=mixed): the turn is let finish")
slow(3)
say(A, B, "mixed-1 ship notes")
check("its turn runs", wait(started))
rc, took = stop(signal.SIGTERM, False)
check("the stop waited for it, exit 0", rc == 0 and 0.5 < took < 8, (rc, took))
slow(); start()
check("delivered before the stop", rec("mixed-1").get("status") == "delivered", rec("mixed-1"))
time.sleep(3)
check("... and not again", len(prompts("mixed-1")) == 1, len(prompts("mixed-1")))

if os.environ.get("NOPAGE") != "1":
    for w, h in ((1400, 900), (390, 844)):
        print(f"== the page, {w} px")
        slow(30)
        pg = subprocess.Popen(["nice", "-n19", "node", REPO + "/tests/restart/page.mjs", BASE, B, str(w), str(h)], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "BATON_TEST_TOKEN": tok()})
        killer = threading.Timer(240, pg.kill); killer.start()
        for l in pg.stdout:
            if l.strip() == "RESTART":              # its message is on its way: restart in the middle of the delivery
                check("the other copilot's turn runs", wait(started))
                stop(); slow(); start()
                pg.stdin.write("done\n"); pg.stdin.flush()
            else:
                print("   " + l.rstrip(), flush=True)
        killer.cancel()
        check(f"page checks at {w} px", pg.wait() == 0)
        check("the message reached the other copilot", rec(f"page-{w}").get("status") == "delivered", rec(f"page-{w}"))
stop()
print("restart e2e: " + (f"{fails} failed" if fails else "all passed"))
sys.exit(1 if fails else 0)
