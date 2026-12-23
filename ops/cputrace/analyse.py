#!/usr/bin/env python3
"""analyse.py NAME: joins the two snapshots with the event log → CPU seconds, starts and starter per process family.
CPU of a process = what it used inside the window: (end - start) if alive at the end, else its exit accounting minus what its
live threads had used at the start. A fork without exec counts as its parent's command."""
import collections, json, os, re, sys
R = os.path.join(os.environ.get("CPUTRACE_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "../raw"), ""); N = sys.argv[1]
A, B = (json.load(open(f"{R}{N}.{x}.json")) for x in "ab")
P = {}                       # pid -> record; a reused pid gets a new one (old kept in ALL)
ALL = []
def new(pid, pp, cmd, cg, base=0.0, live=0.0, st=None, started=False):
    r = dict(pid=pid, par=P.get(pp), pp=pp, cmd=cmd, cg=cg, c0=base, live0=live, st=st, cpu=0.0, started=started, x=0.0); P[pid] = r; ALL.append(r); return r
for p in sorted(A["procs"], key=lambda p: p[4]): new(p[0], p[1], p[6], p[5], p[2], p[3], p[4])
for r in ALL: r["par"] = P.get(r["pp"])
lost, T, execs, orphan = 0, [], 0, 0.0
for ln in open(f"{R}{N}.events", errors="replace"):
    f = ln.rstrip("\n").split(" ", 4)
    if f[0] == "T": T.append(float(f[1]))
    elif f[0] == "LOST": lost += 1
    elif f[0] == "F":
        a = P.get(int(f[1])); new(int(f[2]), int(f[1]), a["cmd"] if a else "?", a["cg"] if a else "?", started=True); P[int(f[2])]["fork"] = True
    elif f[0] == "E":
        execs += 1; pid = int(f[2]); r = P.get(pid) or new(pid, 0, "?", "?", started=True)
        if len(f) > 4 and f[4] != "?": r["cmd"] = f[4]
        if f[3] != "?": r["cg"] = f[3].split("::")[-1]
        else: r["cmd"] = "(gone before its name could be read)"
        r["fork"] = False; r["execs"] = r.get("execs", 0) + 1
    elif f[0] == "X":
        r = P.get(int(f[1]))

        q = ln.split(" ", 5)
        if r: r["x"] += int(q[4]) / 1e6
        else: orphan += int(q[4]) / 1e6
endp = {(p[0], p[4]): p for p in B["procs"]}; bypid = {p[0]: p for p in B["procs"]}
for r in ALL:
    e = bypid.get(r["pid"]) if P.get(r["pid"]) is r else None
    if e and (r["st"] is None or r["st"] == e[4]): r["cpu"] = max(0, e[2] - r["c0"])
    else: r["cpu"] = max(0, r["x"] - r["live0"])
def fam(c):
    if c.startswith("["): return "kernel: " + re.sub(r"[/:\d-].*", "", c[1:]).strip("]")
    w = c.split(); i = 0
    while i < len(w) and (os.path.basename(w[i]) in ("nice", "ionice", "env", "timeout", "setsid", "nohup", "stdbuf") or (i and (w[i].startswith("-") or re.fullmatch(r"[\d.]+[smh]?|\w+=.*", w[i])))): i += 1
    w = w[i:] or w
    if not w: return "?"
    b = os.path.basename(w[0]).rstrip(":"); a = w[1:]
    if re.match(r"python|node$|bash|sh$|zsh|bun$|uv$", b):
        if "-c" in a[:3] or "-lc" in a[:2] or "-ic" in a[:2]: return b.split("3.")[0] + " -c"
        s = next((x for x in a if not x.startswith("-")), "")
        if "-m" in a[:3]: s = "-m " + a[a.index("-m") + 1]
        s = os.path.basename(s) if not s.startswith("-m") else s
        ex = next((x for x in a[a.index(next((y for y in a if os.path.basename(y) == s), a[0])) + 1:] if re.fullmatch(r"[a-z-]{3,14}", x) and not x.startswith("-")), "") if s.startswith(("tokenbaton-", "forgedock")) and a else ""
        return f"{s} {ex}".strip() or b
    if b == "gh":
        k = [x for x in a if not x.startswith("-")][:2]; k = [re.sub(r"\d{3,}", "N", x)[:40] for x in k]
        if k[:1] == ["api"]: k = ["api", "graphql" if "graphql" in a else "rest"]
        l = a[a.index("--limit") + 1] if "--limit" in a[:-1] else ""
        return "gh " + " ".join(k) + (f" --limit {l}" if l else "")
    if b in ("git", "tmux", "docker", "systemctl", "forgedock"):
        k = []; j = 0
        while j < len(a):
            if a[j] in ("-C", "-c", "-L", "-S", "-f"): j += 2; continue
            if not a[j].startswith("-"): k.append(a[j]); break
            j += 1
        return b + " " + " ".join(k)[:30]
    return b[:40]
def starter(r):
    cg = r["cg"] or ""; u = re.findall(r"([^/]+\.(?:service|scope))", cg); u = u[-1] if u else ""
    if u == "tokenbaton-board-web.service": return "baton: live server"
    if u.startswith("tokenbaton-board-test") or "tokenbaton-tests" in cg: return "baton: test server"
    if u.startswith(("tokenbaton-prime", "tokenbaton-keepalive")): return "baton: timers"
    if u.startswith("baton-coldcopy") or u.startswith("tokenbaton-") and "board" in u: return "baton: test server"
    if u.startswith("tokenbaton-owner"): return "baton: owner keeper"
    chain, x, n = [], r, 0
    while x and n < 40: chain.append(re.sub(r"(/claude) .*", r"\1", x["cmd"], flags=re.S)); x = x["par"]; n += 1   # its --settings name baton's scripts
    j = " | ".join(chain)
    if "tmux-spawn" in cg or "tmux" in cg or any(re.match(r"(bash )?\S*/tokenbaton( |$)", c) for c in chain):
        cl = [i for i, c in enumerate(chain) if re.match(r"\S*/?(claude|codex|pi)( |$)", c)]
        if any("tokenbaton-statusline" in c for c in chain[:6]): return "baton: session status lines"
        if cl and cl[0] == 0 and not any(re.search(r"tokenbaton-(statusline|hook)", c) for c in chain): return "sessions: Claude/Codex itself"
        if any("tokenbaton-hook" in c for c in chain[:6]): return "baton: session hooks"
        if cl and cl[0] == 0: return "sessions: Claude/Codex itself"
        if cl:
            if re.search(r"tokenbaton-wt|Projects/tokenbaton|baton-test|tokenbaton-board", j[:j.find(chain[cl[0]])]): return "sessions: work on tokenbaton (tests, tools)"
            return "sessions: commands they run"
        if re.search(r"/tokenbaton( |$)", chain[0]) or "/tokenbaton " in j: return "baton: session wrappers"
        return "tmux: other"
    if r["cmd"].startswith("[") or cg == "/": return "kernel"
    return u or cg.strip("/")[:50] or "?"
dur = B["t"] - A["t"]; G = collections.defaultdict(lambda: [0.0, 0, 0, None]); S = collections.defaultdict(lambda: [0.0, 0])
for r in ALL:
    s, f = starter(r), fam(r["cmd"]); r["s"], r["f"] = s, f
    g = G[(s, f)]; g[0] += r["cpu"]; S[s][0] += r["cpu"]
    if r["started"] and not r.get("fork"): g[1] += 1; S[s][1] += 1
    if not r["started"]: g[2] += 1
    if g[3] is None or r["cpu"] > g[3]["cpu"]: g[3] = r
sd = [int(y) - int(x) for x, y in zip(A["stat"], B["stat"])]; busy = (sum(sd[:3]) + sum(sd[5:8])) / 100
out = {"name": N, "secs": dur, "busy": busy, "idle": (sd[3] + sd[4]) / 100, "load": [A["load"], B["load"]], "lost": lost, "execs": execs, "seen": sum(r["cpu"] for r in ALL), "orphan": orphan,
       "starters": [[k, round(v[0], 1), v[1]] for k, v in sorted(S.items(), key=lambda i: -i[1][0])],
       "families": [[k[0], k[1], round(v[0], 1), v[1], v[2]] for k, v in sorted(G.items(), key=lambda i: -i[1][0])]}
def chain(r):
    o = []; n = 0
    while r and n < 8: o.append(f"{r['pid']} {r['cmd'][:110]}"); r = r["par"]; n += 1
    return " <- ".join(o)
out["chains"] = {f"{k[0]} / {k[1]}": chain(v[3]) for k, v in sorted(G.items(), key=lambda i: -i[1][0])[:80]}
u0, u1 = A["units"], B["units"]; out["units"] = sorted(((k, round(v - u0.get(k, 0), 1)) for k, v in u1.items() if v - u0.get(k, 0) > 1), key=lambda i: -i[1])[:70]
json.dump(out, open(f"{R}{N}.result.json", "w"), indent=1)
if __name__ == "__main__":
    print(f"{N}: {dur:.0f} s, busy {busy:.0f} core-s of {4*dur:.0f}, idle {out['idle']:.0f}, accounted {out['seen']:.0f} (+{orphan:.1f} unattributed), {execs} execs, lost {lost}, load {out['load']}")
    for s in out["starters"][:40]: print(f"{s[1]:8.1f} s {s[2]:6d} starts  {s[0]}")
    print()
    for f in out["families"][:int(sys.argv[2]) if len(sys.argv) > 2 else 70]: print(f"{f[2]:8.1f} s {f[3]:6d} new {f[4]:4d} old  {f[0]} / {f[1]}")
