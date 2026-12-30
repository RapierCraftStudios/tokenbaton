#!/usr/bin/env python3
"""The keeper of paired devices and linked machines (bin/tokenbaton-owner), and who baton lets in by where a request comes
from. No server, no tmux, never the real keeper.   python3 tests/owner-keeper.py"""
import importlib.machinery, importlib.util, os, sys, tempfile, time, types

TMP = tempfile.mkdtemp(prefix="baton-keeper-test-")
os.environ["TOKENBATON_HOME"] = TMP
os.environ["TOKENBATON_OWNER_SOCK"] = os.path.join(TMP, "none.sock")
os.environ.pop("TOKENBATON_BOARD_TEST", None)
BIN = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "bin")
sys.path.insert(0, BIN)


def load(name, f):
    ld = importlib.machinery.SourceFileLoader(name, os.path.join(BIN, f))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, ld))
    ld.exec_module(m)
    return m


fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({str(detail)[:400]})" if detail != "" and not cond else ""))
    fails += not cond


ow, ME, ROOT = load("ow", "tokenbaton-owner"), 1000, 0
F = os.path.join(TMP, "keeper.json")


def pair(k, op="start", **kw):
    s = k.handle({"op": op, "ua": "x", "ip": "100.64.0.9", **kw}, ME)
    a = k.handle({"op": "approve", "code": s["code"]}, ROOT)
    return a, k.handle({"op": "poll", "id": s["id"], "claim": s["claim"]}, ME)["secret"]


k = ow.Keeper(state=F)
a, dev = pair(k)
m, mach = pair(k, "mstart", name="desk", os="Windows", node="n1")
check("a machine is approved by its code, as a device is", m.get("machine") == "desk", m)
check("a device's secret is the owner's", k.handle({"op": "verify", "secret": dev}, ME)["ok"])
check("a machine's key never is", not k.handle({"op": "verify", "secret": mach}, ME)["ok"])
check("...nor may it approve", "error" in k.handle({"op": "approve", "code": "x", "by": mach}, ME))
check("a machine's key says which machine it is", k.handle({"op": "mverify", "secret": mach}, ME)["node"] == "n1")
check("a device's secret isn't a machine's", not k.handle({"op": "mverify", "secret": dev}, ME)["ok"])
check("the file holds no secret, and only its owner reads it", dev not in open(F).read() and mach not in open(F).read())
k = ow.Keeper(state=F)
check("after a restart the device is still paired", k.handle({"op": "verify", "secret": dev}, ME)["ok"])
check("...and the machine still linked", k.handle({"op": "mverify", "secret": mach}, ME)["ok"])
w = k.handle({"op": "mstart", "name": "lap", "os": "Linux", "node": "n2"}, ME)
r = k.handle({"op": "machines"}, ME)
check("baton hears who waits, and never the code", r["waiting"][0]["name"] == "lap" and w["code"] not in str(r) and w["code"].replace("-", "") not in str(r), r)
check("refusing takes the owner", "error" in k.handle({"op": "refuse", "id": w["id"]}, ME) and k.handle({"op": "refuse", "id": w["id"], "by": dev}, ME)["refused"] == 1)
_, mach2 = pair(k, "mstart", name="desk", os="Windows", node="n1")
check("linked again: the old key is out", not k.handle({"op": "mverify", "secret": mach}, ME)["ok"] and k.handle({"op": "mverify", "secret": mach2}, ME)["ok"])
k.handle({"op": "revoke", "dev": a["dev"], "by": dev}, ME)
check("unpaired stays unpaired after a restart", not ow.Keeper(state=F).handle({"op": "verify", "secret": dev}, ME)["ok"])
open(F, "w").write("{")
try:
    ow.Keeper(state=F)
    check("a damaged file stops the keeper instead of emptying it", False)
except ValueError:
    check("a damaged file stops the keeper instead of emptying it", True)

bw = load("bw", "tokenbaton-board-web")
bw._own_ips.update(t=time.time(), v={"127.0.0.1", "::1", "100.64.0.1"})
bw.tailnet_trusted = lambda ip: True               # Tailscale says it is the owner's own device: no longer enough
bw.owner_verify = lambda s: "d1" if s == "s" * 43 else ""


def req(cls, ip, **h):
    r = cls.__new__(cls)
    r.client_address, r.headers = (ip, 5), h
    r.server = types.SimpleNamespace(server_address=("100.64.0.1", 7000))
    return r.authed()


T = {"Cookie": "bt=" + bw.token()}
P = {"Cookie": "bo=" + "s" * 43}
check("this machine, with the token: in", req(bw.H, "127.0.0.1", **T))
check("this machine by its tailnet address: in", req(bw.H, "100.64.0.1"))
check("another device, with the token: refused", not req(bw.H, "100.64.0.9", **T))
check("another device, paired: in", req(bw.H, "100.64.0.9", **P))
check("a test header means nothing outside tests", not req(bw.H, "100.64.0.9", **{**T, "X-Test-Peer": "127.0.0.1"}))
check("the HTTPS door goes by the device tailscale serve names", not req(bw.HFront, "127.0.0.1", **{**T, "X-Forwarded-For": "100.64.0.9"}))
check("...in when paired", req(bw.HFront, "127.0.0.1", **{**P, "X-Forwarded-For": "100.64.0.9"}))
check("...this machine through it: in", req(bw.HFront, "127.0.0.1", **{**T, "X-Forwarded-For": "100.64.0.1"}))
check("...and one it can't name: refused", not req(bw.HFront, "127.0.0.1", **T))
print(f"{fails} failed" if fails else "all passed")
sys.exit(1 if fails else 0)
