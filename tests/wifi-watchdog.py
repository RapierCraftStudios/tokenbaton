#!/usr/bin/env python3
"""ops/wifi-watchdog/wifi-watchdog.py: the decision on simulated pings, then the whole script against stand-in
ping, ip, nmcli and sudo commands and a stand-in baton. Touches no real network, driver or service."""
import http.server
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

here = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(here, "../ops/wifi-watchdog/wifi-watchdog.py")
spec = importlib.util.spec_from_file_location("wd", SCRIPT)
wd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wd)
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))


T0 = 1_800_000_000


def sim(pings, st=None, t=T0, every=15):
    """pings: [(seconds, up)], one check every 15 s; returns (state, [(seconds from t, action)])"""
    st, got, now = st or {}, [], t
    for secs, up in pings:
        for _ in range(secs // every):
            st, acts = wd.decide(st, now, up)
            got += [(now - t, a) for a in acts]
            now += every
    return st, got


# ── the decision ──
check("a working network: nothing to do", sim([(7200, True)])[1] == [])
check("45 s without an answer: nothing", sim([(60, True), (60, False), (60, True)])[1] == [])
check("60 s: reconnect once; back: recovered", sim([(60, True), (105, False), (60, True)])[1] == [(120, "reconnect"), (165, "recovered")])
check("60 s after the reconnect: reload", sim([(135, False)])[1] == [(60, "reconnect"), (120, "reload")])
_, got = sim([(6 * 3600, False)])
rec, rel = [t for t, a in got if a == "reconnect"], [t for t, a in got if a == "reload"]
check("a long outage backs off 5, 10, 20, 40, 60, 60 min", [b - a for a, b in zip(rec, rec[1:])][:6] == [300, 600, 1200, 2400, 3600, 3600], rec)
check("reloads are 30 min apart or more", len(rel) > 3 and all(b - a >= 1800 for a, b in zip(rel, rel[1:])), rel)
check("a round inside the 30 min says the reload was skipped", (420, "reload-skipped") in got, got[:6])
_, got = sim([(75, False), (30, True)] * 200)
rec = [t for t, a in got if a == "reconnect"]
check("a flapping network backs off too", len(rec) <= 9 and all(b - a >= 300 for a, b in zip(rec, rec[1:])), rec)
check("... and says so once per outage", any(a == "wait" for _, a in got))
_, got = sim([(75, False), (1860, True), (75, False)])
check("30 min of a working network clears the back-off", [a for _, a in got] == ["reconnect", "recovered", "reconnect"], got)
st, _ = sim([(45, False)])
check("a suspend starts the count again", sim([(60, False)], st, T0 + 9000)[1] == [])
check("Wi-Fi switched off: nothing, however long", sim([(7200, None)])[1] == [])
check("one answer in between starts the 60 s again", sim([(60, False), (15, True), (60, False)])[1] == [])
st, _ = sim([(135, False)])
st2, got = sim([(135, False)], {"last_reload": st["last_reload"]}, T0 + 300)
check("the reload limit holds across a reboot", [a for _, a in got] == ["reconnect", "reload-skipped"], got)
_, got = sim([(135, False)], {"last_reload": T0 + 10 ** 7, "next_round": T0 + 10 ** 7})
check("a clock set back never blocks it for good", [a for _, a in got] == ["reconnect", "reload-skipped"], got)

# ── the whole script ──
FAKE = """#!/usr/bin/env python3
import json, os, sys
W = os.environ["FAKE_WORLD"]
w = json.load(open(W))
name, a = os.path.basename(sys.argv[0]), sys.argv[1:]
if name == "ip":
    print(json.dumps(w["routes"]))
elif name == "ping":
    sys.exit(0 if a[a.index("-I") + 1] in w["answer"] else 1)
elif a == ["-t", "radio", "wifi"]:
    print(w.get("radio", "enabled"))
elif a == ["-t", "networking", "connectivity"]:
    print(w.get("net", "full"))
elif "--active" in a:
    print("uuid-1:wlan9")
else:
    w["calls"].append([name] + a)
    if name == "nmcli" and a[-1] == "eth9" and w.get("cable_works"):
        w["routes"].append({"gateway": "10.0.0.1", "dev": "eth9", "metric": 100}); w["answer"].append("eth9")
    json.dump(w, open(W, "w"))
    if name == "sudo" and w.get("sudo_refuses"):
        print("sudo: a password is required"); sys.exit(1)
"""
got_msgs = []


class Baton(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ok = self.path == "/api/copilot" and self.headers["X-Board"] == "1" and self.headers["Cookie"] == "bt=tok"
        got_msgs.append(b if ok else {"bad": self.path})
        self.send_response(200); self.end_headers()
        self.wfile.write(b'{"t": "run", "run": "x", "n": 0}\n')

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Baton)
threading.Thread(target=srv.serve_forever, daemon=True).start()
WIFI = {"gateway": "192.0.2.1", "dev": "wlan9", "metric": 600}

with tempfile.TemporaryDirectory() as tmp:
    j = lambda *p: os.path.join(tmp, *p)
    os.makedirs(j("bin"))
    for n in ("ip", "ping", "nmcli", "sudo"):
        with open(j("bin", n), "w") as f:
            f.write(FAKE)
        os.chmod(j("bin", n), 0o755)
    os.makedirs(j("sys/class/net/wlan9/wireless")); os.makedirs(j("sys/class/net/wlan9/device"))
    os.makedirs(j("sys/drivers/ath10k_pci")); os.symlink(j("sys/drivers/ath10k_pci"), j("sys/class/net/wlan9/device/driver"))
    os.makedirs(j("sys/module/ath10k_pci")); os.makedirs(j("sys/class/net/docker9"))
    with open(j("tok"), "w") as f:
        f.write("tok\n")
    env = {**os.environ, "PATH": j("bin") + ":" + os.environ["PATH"], "FAKE_WORLD": j("world"), "WIFI_WATCHDOG_SYS": j("sys"),
           "WIFI_WATCHDOG_STATE": j("state"), "WIFI_WATCHDOG_TOKEN_FILE": j("tok"),
           "WIFI_WATCHDOG_BATON": f"http://127.0.0.1:{srv.server_address[1]}"}
    env.pop("INVOCATION_ID", None)
    world = lambda **k: json.dump({"routes": [WIFI], "answer": [], "calls": [], **k}, open(j("world"), "w"))
    calls = lambda: json.load(open(j("world")))["calls"]
    state = lambda: json.load(open(j("state/state.json")))

    def tick(*args, **age):
        """one run; age: move these times in the state into the past first (seconds)"""
        if age:
            s = state()
            s.update({k: time.time() - v for k, v in age.items()})
            json.dump(s, open(j("state/state.json"), "w"))
        r = subprocess.run([sys.executable, "-I", SCRIPT, *args], env=env, capture_output=True, text=True, timeout=60)
        if r.returncode or r.stderr:
            check("the script ran", False, r.stderr)
        return r.stdout

    fresh = lambda: os.path.exists(j("state/state.json")) and os.remove(j("state/state.json"))

    world(); tick()
    check("first missed ping: nothing run", calls() == [])
    out = tick("--dry-run")
    check("--dry-run says what it sees", "no answer from 192.0.2.1 over wlan9; would do: nothing" in out, out)
    tick(down_since=61)
    up_cmd = ["nmcli", "-w", "30", "connection", "up", "uuid", "uuid-1", "ifname", "wlan9"]
    check("after 60 s: exactly one nmcli reconnect", calls() == [up_cmd], calls())
    tick()
    check("the next check doesn't repeat it", calls() == [up_cmd], calls())
    check("nothing is sent to baton while the network is down", not got_msgs)
    tick(reconnect_at=61)
    sudo = [["sudo", "-n", "/usr/bin/modprobe", "-r", "ath10k_pci"], ["sudo", "-n", "/usr/bin/modprobe", "ath10k_pci"]]
    check("60 s later: exactly the two sudo commands", calls()[1:] == sudo, calls())
    tick(reconnect_at=61)
    check("no second reload", len(calls()) == 3, calls())
    world(answer=["wlan9"], net="limited"); tick()
    tick(up_since=31)
    check("router back, internet not yet: still waiting", not got_msgs)
    world(answer=["wlan9"]); tick(up_since=31, tell_at=1)
    m = got_msgs[0]["msg"] if got_msgs else ""
    check("network back: one message with the whole story", len(got_msgs) == 1 and all(
        x in m for x in ("no answer from 192.0.2.1", "reconnected Wi-Fi (wlan9): ok", "reloaded ath10k_pci: unload ok, load ok", "network is back")), got_msgs)
    tick(up_since=31, tell_at=1)
    check("told once", len(got_msgs) == 1 and state()["notes"] == [])

    fresh(); world(sudo_refuses=True); tick(); tick(down_since=61); tick(reconnect_at=61)
    check("no sudoers rule: says so, and doesn't go on", "a password is required" in state()["notes"][-1]["text"] and
          [c for c in calls() if c[0] == "sudo"] == sudo[:1], calls())

    fresh(); world(radio="disabled", routes=[]); tick(); tick(last=10)
    check("Wi-Fi switched off by hand is left off", calls() == [] and "down_since" not in state())

    os.makedirs(j("sys/class/net/eth9/device"))
    with open(j("sys/class/net/eth9/carrier"), "w") as f:
        f.write("1\n")
    ETH = {"gateway": "10.0.0.1", "dev": "eth9", "metric": 100}
    fresh(); world(routes=[WIFI, ETH], answer=["eth9"]); tick(); tick()
    check("a working wired link: dead Wi-Fi is left alone", calls() == [] and "up_since" in state())
    fresh(); world(cable_works=True); tick(); tick(down_since=61)
    check("a plugged-in cable is connected before Wi-Fi is touched", calls() == [["nmcli", "-w", "20", "device", "connect", "eth9"]], calls())

    with open(j("sudoers.txt"), "w") as f:
        f.write(open(os.path.join(here, "../ops/wifi-watchdog/sudoers")).read())
    rule = [ln for ln in open(j("sudoers.txt")) if ln.strip() and not ln.startswith("#")]
    check("the sudoers rule allows exactly the commands the script runs", rule == [
        "dev ALL=(root) NOPASSWD: " + ", ".join(" ".join(c[2:]) for c in (wd.UNLOAD, wd.LOAD)) + "\n"], rule)

print(f"{bad} failed" if bad else "all passed")
sys.exit(bool(bad))
