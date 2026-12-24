#!/usr/bin/env python3
"""Wi-Fi watchdog: one check per run (wifi-watchdog.timer runs it every 15 s).

Does the default gateway answer a ping? A wired gateway is asked first; while it answers, Wi-Fi is left alone.
  60 s without an answer    reconnect once with nmcli (a plugged-in cable first, then Wi-Fi) and note it for baton
  60 s after that           reload ath10k_pci through sudo's two exact commands, at most once per 30 min
  still down                the next round waits 5 min, then 10, 20, 40, 60; forgotten after 30 min of a working network
It never reboots, never ends a process and touches no other service. Wi-Fi switched off (nmcli radio wifi off) is left off.
Notes for baton wait on disk until the network is back (its copilot needs the internet to answer), also across a reboot,
then go out as one POST /api/copilot, which baton labels as coming from a script, not from the owner.

  wifi-watchdog.py             one check, acting on it
  wifi-watchdog.py --dry-run   one check; prints what it sees and would do, changes and sends nothing
Install, sudoers rule: README.md, "Wi-Fi watchdog". Test: tests/wifi-watchdog.py
"""
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request

DOWN_S = 60                     # no answer for this long: reconnect
RELOAD_S = 60                   # still none this long after the reconnect: reload the driver
RELOAD_EVERY = 30 * 60          # never two reloads closer than this
BACKOFF = (300, 600, 1200, 2400, 3600)     # from one round's start to the next one's
STABLE_S = 30 * 60              # a network that worked this long: the next outage starts without a back-off
GAP_S = 180                     # no check for this long (suspend, timer stopped): what came before doesn't count
SETTLE_S = 30                   # notes go to baton once the gateway has answered this long
DRIVER = "ath10k_pci"
UNLOAD = ["sudo", "-n", "/usr/bin/modprobe", "-r", DRIVER]
LOAD = ["sudo", "-n", "/usr/bin/modprobe", DRIVER]

SYS = os.environ.get("WIFI_WATCHDOG_SYS", "/sys")                      # tests point these elsewhere
STATE_DIR = os.environ.get("WIFI_WATCHDOG_STATE") or os.path.expanduser("~/.local/state/wifi-watchdog")
BATON = os.environ.get("WIFI_WATCHDOG_BATON", "")                      # http://<address>:<port>
TOKEN_F = os.environ.get("WIFI_WATCHDOG_TOKEN_FILE", "")


# ── the decision: no clock, no network, no files ──
def decide(st, now, up):
    """(new state, actions). up: True (a gateway answers), False (none does), None (Wi-Fi is switched off on purpose).
    actions: reconnect, reload, reload-skipped (30-minute limit), wait (back-off), recovered"""
    st, acts = dict(st), []
    last = st.get("last")
    if last is not None and not 0 <= now - last <= GAP_S:
        for k in ("down_since", "up_since", "reconnect_at", "reload_done", "waited"):
            st.pop(k, None)
    for k in ("last_reload", "next_round"):         # the clock was set back: never wait longer than the rule says
        if st.get(k, 0) > now + (BACKOFF[-1] if k == "next_round" else 0):
            st[k] = now
    st["last"] = now

    if up is None or up:
        if up and (st.get("reconnect_at") is not None or st.get("waited")):
            acts.append("recovered")
        for k in ("down_since", "reconnect_at", "reload_done", "waited"):
            st.pop(k, None)
        if up is None:
            st.pop("up_since", None)
            return st, acts
        st.setdefault("up_since", now)
        if now - st["up_since"] >= STABLE_S:
            st["rounds"], st["next_round"] = 0, 0
        return st, acts

    st.pop("up_since", None)
    st.setdefault("down_since", now)
    at = st.get("reconnect_at")
    if at is not None and not st.get("reload_done"):
        if now - at >= RELOAD_S:
            st["reload_done"] = True
            if "last_reload" not in st or now - st["last_reload"] >= RELOAD_EVERY:
                st["last_reload"] = now
                acts.append("reload")
            else:
                acts.append("reload-skipped")
    elif now - st["down_since"] >= DOWN_S:
        if now >= st.get("next_round", 0):
            n = st["rounds"] = st.get("rounds", 0) + 1
            st["next_round"] = now + BACKOFF[min(n, len(BACKOFF)) - 1]
            st["reconnect_at"] = now
            st.pop("reload_done", None)
            acts.append("reconnect")
        elif at is None and not st.get("waited"):
            st["waited"] = True                     # an outage soon after the last one: said once
            acts.append("wait")
    return st, acts


# ── looking ──
def run(cmd, timeout):
    """(exit code, output). A command that takes too long is left to finish by itself: exit code None"""
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    except OSError as e:
        return 127, str(e)
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out.strip()
    except subprocess.TimeoutExpired:
        return None, f"no result after {timeout} s"


def links():
    """({wifi interfaces}, {wired interfaces}): real hardware only, no bridges, veths or tunnels"""
    wifi, wired = set(), set()
    base = os.path.join(SYS, "class/net")
    for n in sorted(os.listdir(base)):
        d = os.path.join(base, n)
        if os.path.exists(d + "/wireless") or os.path.exists(d + "/phy80211"):
            wifi.add(n)
        elif os.path.exists(d + "/device"):
            wired.add(n)
    return wifi, wired


def gateways(wifi, wired):
    """[(interface, gateway)] of the default routes over real links, wired first, then by metric"""
    rc, out = run(["ip", "-j", "-4", "route", "show", "default"], 5)
    try:
        rows = json.loads(out or "[]") if rc == 0 else []
    except ValueError:
        rows = []
    rows = [r for r in rows if r.get("gateway") and r.get("dev") in wifi | wired]
    rows.sort(key=lambda r: (r["dev"] not in wired, r.get("metric", 0)))
    return [(r["dev"], r["gateway"]) for r in rows]


def answers(dev, gw):
    return run(["ping", "-n", "-q", "-I", dev, "-c", "2", "-i", "0.5", "-W", "2", gw], 10)[0] == 0


def look():
    """(up, what was seen)"""
    wifi, wired = links()
    gws = gateways(wifi, wired)
    for dev, gw in gws:
        if answers(dev, gw):
            return True, f"{gw} answers over {dev}"
    if not wired & {d for d, _ in gws} and run(["nmcli", "-t", "radio", "wifi"], 5) == (0, "disabled"):
        return None, "Wi-Fi is switched off"
    return False, "no answer from " + (", ".join(f"{g} over {d}" for d, g in gws) or "any gateway (no default route)")


# ── acting ──
def said(rc, out):
    return "ok" if rc == 0 else (out.splitlines() or [f"exit code {rc}"])[-1][:160]


def loaded():
    return os.path.isdir(os.path.join(SYS, "module", DRIVER))


def load_driver():
    for i in range(3):
        rc, out = run(LOAD, 30)
        if rc == 0:
            break
        time.sleep(2)
    return said(rc, out)


def reconnect():
    done = []
    wifi, wired = links()
    routed = {d for d, _ in gateways(wifi, wired)}
    for dev in sorted(wired - routed):
        try:
            cable = open(os.path.join(SYS, "class/net", dev, "carrier")).read().strip() == "1"
        except OSError:                              # the interface is down: its carrier can't be read
            cable = False
        if cable:
            done.append(f"connected the wired {dev}: {said(*run(['nmcli', '-w', '20', 'device', 'connect', dev], 25))}")
            if any(d == dev and answers(d, g) for d, g in gateways(wifi, wired)):
                return "; ".join(done) + ", it answers, Wi-Fi left alone"
    if not wifi and not loaded():                    # an earlier reload took the driver out and couldn't put it back
        return "; ".join(done + [f"{DRIVER} was not loaded, loaded it: {load_driver()}"])
    if not wifi:
        return "; ".join(done + ["there is no Wi-Fi interface to reconnect"])
    rc, out = run(["nmcli", "-t", "-f", "UUID,DEVICE", "connection", "show", "--active"], 5)
    active = {d: u for u, _, d in (ln.partition(":") for ln in out.splitlines())} if rc == 0 else {}
    for dev in sorted(wifi):
        cmd = ["connection", "up", "uuid", active[dev], "ifname", dev] if dev in active else ["device", "connect", dev]
        done.append(f"reconnected Wi-Fi ({dev}): {said(*run(['nmcli', '-w', '30', *cmd], 35))}")
    return "; ".join(done)


def reload_driver():
    wifi, _ = links()
    for dev in wifi:
        drv = os.path.basename(os.path.realpath(os.path.join(SYS, "class/net", dev, "device/driver")))
        if drv != DRIVER:
            return f"driver not reloaded: {dev} uses {drv}, not {DRIVER}"
    rc, out = run(UNLOAD, 60)
    if rc not in (0, None) and loaded():
        return f"could not unload {DRIVER}: {said(rc, out)}"
    return f"reloaded {DRIVER}: unload {said(rc, out)}, load {load_driver()}"


# ── telling baton ──
def log(text):
    print("<5>" + text if os.environ.get("INVOCATION_ID") else text, flush=True)     # <5>: notice, for the journal


def message(notes):
    return ("Automatic report from the Wi-Fi watchdog on this machine. Please pass it on to the owner; nothing else is "
            "asked for.\n" + "\n".join("- " + time.strftime("%d %b %H:%M:%S ", time.localtime(n["t"])) + n["text"] for n in notes)
            + "\nLog: journalctl --user -u wifi-watchdog")


def tell(text):
    """start a copilot turn with this text; the same text sent again joins the first turn (its run id)"""
    tok = open(TOKEN_F).read().strip()
    body = {"msg": text, "run": "wifi-" + hashlib.sha256(text.encode()).hexdigest()[:16]}
    req = urllib.request.Request(BATON + "/api/copilot", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "X-Board": "1", "Cookie": "bt=" + tok})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=20) as r:
        first = json.loads(r.readline() or b"{}")    # {"t": "run"}: baton has it; the turn goes on without us
    if first.get("t") != "run":
        raise ValueError(f"unexpected answer {str(first)[:100]}")


def deliver(st, now):
    if not st.get("notes") or now - st.get("up_since", now) < SETTLE_S or now < st.get("tell_at", 0) <= now + 60:
        return
    st["tell_at"] = now + 60
    rc, net = run(["nmcli", "-t", "networking", "connectivity"], 5)
    if rc == 0 and net in ("none", "limited", "portal"):
        return                                       # the router answers, the internet doesn't yet
    try:
        tell(message(st["notes"]))
        log(f"told baton ({len(st['notes'])} notes)")
        st["notes"] = []
    except (OSError, ValueError) as e:
        log(f"baton not told yet, trying again in a minute: {e}")


# ── one check ──
def boot():
    try:
        return open("/proc/sys/kernel/random/boot_id").read().strip()
    except OSError:
        return ""


def load():
    try:
        st = json.load(open(os.path.join(STATE_DIR, "state.json")))
    except (OSError, ValueError):
        st = {}
    if st.get("boot") != boot():                     # after a reboot only the reload limit and unsent notes still count
        st = {k: st[k] for k in ("last_reload", "notes") if k in st}
    st["boot"] = boot()
    return st


def save(st):
    p = os.path.join(STATE_DIR, "state.json")
    with open(p + ".tmp", "w") as f:
        json.dump(st, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(p + ".tmp", p)


def main(args):
    if args not in ([], ["--dry-run"]):
        print(__doc__)
        return 2
    if args:
        up, seen = look()
        print(f"{seen}; would do: {', '.join(decide(load(), time.time(), up)[1]) or 'nothing'}")
        return 0
    os.makedirs(STATE_DIR, exist_ok=True)
    lock = open(os.path.join(STATE_DIR, "lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0                                     # another check is running
    now, st = time.time(), load()
    since = st.get("down_since", now)
    up, seen = look()
    st, acts = decide(st, now, up)
    if acts:
        save(st)                                     # before acting: a reload cut short still counts for its limit

    def note(text):
        log(text)
        st["notes"] = (st.get("notes") or [])[-39:] + [{"t": time.time(), "text": text}]
    for a in acts:
        if a == "reconnect":
            note(f"{seen} for {round(now - since)} s; {reconnect()}")
            st["reconnect_at"] = time.time()         # the 60 s before a reload start when the reconnect is done
        elif a == "reload":
            note(f"still down; {reload_driver()}")
        elif a == "reload-skipped":
            note(f"still down; driver not reloaded, the last reload was {round((now - st['last_reload']) / 60)} min ago (limit: one per 30 min)")
        elif a == "wait":
            note(f"{seen} again; backing off until {time.strftime('%H:%M', time.localtime(st['next_round']))}")
        elif a == "recovered":
            note(f"network is back after about {round(now - since)} s: {seen}")
    if up:
        deliver(st, now)
    st["last"] = time.time()
    save(st)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
