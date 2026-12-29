#!/usr/bin/env python3
"""Has a Claude Code conversation stopped at its account's usage limit, and may it be moved to another account now?

Read from its transcript, because neither the screen nor Claude's own status says it any more (2026-12-29, Claude Code
2.1.358): a refused turn ends with "You've hit your 5-hour limit" and "Usage limit reached · set to continue automatically at
…", with no dialog, and while helper agents run in the background the status stays "busy", as if a turn were running. The
windows' watchers never touch a running turn, so "example session" sat refused for 3 min 44 s with an account free.

The rule: a turn that is running is never cut off. Once the account has refused the conversation, or ended its turn at the
limit, it moves
  - at once when no helper agent of it is working;
  - else when the last one has finished, but at most TOKENBATON_LIMIT_AGENTS_S (60) seconds after the refusal.
Why not wait for them: they run on what is left of the same account (a small grace allowance) and are cut off without warning
when that is gone, while the conversation they report to can't answer. Why not at once: many are a step or two from done. What
one had done is in its own transcript, and the conversation is told to look at how far each got and let it carry on.

  limitstop.py TRANSCRIPT [STARTED_MS]     prints "go", "wait", or nothing (not stopped), for bin/tokenbaton's watcher"""
import datetime, glob, json, os, re, sys, time

AGENTS_S = float(os.environ.get("TOKENBATON_LIMIT_AGENTS_S") or 60)
SETTLE_S = 3                              # a prompt that has just gone in may be about to start a turn
AGENT_QUIET_S = 600                       # an agent that has written nothing for this long isn't counted as working
TAIL = 4 << 20
ENDED_RE = re.compile(r"^Usage limit reached( again)?\b.*\bset to continue automatically")
KINDS = {"five_hour": "5-hour", "seven_day": "weekly"}


def _ts(v):
    try:
        return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _rows(path, size=TAIL):
    """the entries at the end of a transcript, oldest first"""
    try:
        with open(path, "rb") as f:
            n = f.seek(0, 2)
            f.seek(max(0, n - size))
            lines = f.read().split(b"\n")
    except OSError:
        return
    for l in lines[1:] if n > size else lines:
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if isinstance(d, dict):
            yield d


def _text(d):
    c = d.get("message")
    c = c.get("content") if isinstance(c, dict) else d.get("content")
    return c if isinstance(c, str) else " ".join(str(b.get("text") or "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text")


def _tools(d):
    c = (d.get("message") or {}).get("content") if isinstance(d.get("message"), dict) else None
    return [b.get("name") for b in c if isinstance(b, dict) and b.get("type") == "tool_use"] if isinstance(c, list) else []


_cache = {}                               # path -> ((size, mtime), what _stop found)


def _stop(path):
    """the refusal a conversation ends in: {"since" (the first in a row), "last", "kind", "resets"}, or None: it goes on"""
    try:
        st = os.stat(path)
    except OSError:
        return None
    k = (st.st_size, st.st_mtime_ns)
    if path in _cache and _cache[path][0] == k:
        return _cache[path][1]
    out, running, asked, told = None, False, 0.0, False         # told: this version writes down each request it sends
    for d in _rows(path):
        t, at = d.get("type"), _ts(d.get("timestamp"))
        if d.get("isSidechain"):
            continue
        if t == "api-request":
            told = running = True
        elif t == "assistant":
            running = False
            if d.get("error") == "rate_limit":
                q = d.get("quotaLimits") or {}
                out = {"since": out["since"] if out else at, "last": at, "kind": KINDS.get(q.get("rateLimitType"), "usage"),
                       "resets": int(q.get("resetsAt") or 0)}
            else:
                out = None
        elif t == "system" and ENDED_RE.match(_text(d)):          # its turn ended on the grace allowance, with no error
            running = False
            out = out or {"since": at, "last": at, "kind": "usage", "resets": 0}
        elif t == "user" and not d.get("isMeta"):
            asked = max(asked, at)
    if out:
        # after the refusal: a request on its way, or (from a version that doesn't note those) something was asked
        out.update(running=running or not told and asked > out["last"], asked=max(asked, out["last"]))
    if len(_cache) > 300:
        _cache.clear()
    _cache[path] = (k, out)
    return out


def agents(path, started=0.0, now=None):
    """the helper agents of this conversation that are in the middle of something: their ids. started: when its Claude did
    (epoch s): an agent from before that ended with the one it ran in"""
    now, out = now or time.time(), []
    if len(_agents) > 1000:
        _agents.clear()
    for f in glob.glob(os.path.join(glob.escape(path[:-6]), "subagents", "*.jsonl")):
        try:
            st = os.stat(f)
        except OSError:
            continue
        if now - st.st_mtime > AGENT_QUIET_S:
            continue
        k = (st.st_size, st.st_mtime_ns)
        if f not in _agents or _agents[f][0] != k:
            _agents[f] = (k, _working(f))
        at = _agents[f][1]
        if at and at >= started and now - at <= AGENT_QUIET_S:
            out.append(os.path.basename(f)[:-6])
    return out


_agents = {}                              # an agent's transcript -> ((size, mtime), when it last did something, 0: it is over)


def _working(f):
    last = said = None
    for d in _rows(f, 1 << 20):
        if d.get("type") in ("assistant", "user", "api-request"):
            last = d
            if d["type"] == "assistant":
                said = d
    if not last:
        return 0
    if last["type"] == "assistant" and (last.get("error") or _text(last) and not _tools(last)):
        return 0                                                 # refused, or it has given its answer
    if last["type"] == "user" and (said and "SubagentHandback" in _tools(said) or "interrupted" in _text(last)[:60]):
        return 0                                                 # handed back, or stopped
    return _ts(last.get("timestamp"))


def look(path, started=0.0, now=None):
    """None while the conversation isn't stopped at a limit; else {"kind", "resets", "since", "agents": how many work, "go":
    may it move now, "left": the seconds it still waits for them at most}. started: when its Claude did (epoch s); a refusal
    from before that is another account's"""
    now = now or time.time()
    s = _stop(path) if path else None
    if not s or s["running"] or s["last"] < started or s["resets"] and s["resets"] <= now:
        return None
    ag = agents(path, started, now)
    since = max(s["since"], started)
    left = max(0.0, AGENTS_S - (now - since)) if ag else 0.0
    return {"kind": s["kind"], "resets": s["resets"], "since": since, "agents": len(ag), "left": left,
            "go": not left and now - s["asked"] >= SETTLE_S}


if __name__ == "__main__":
    r = look(sys.argv[1], float(sys.argv[2]) / 1000 if len(sys.argv) > 2 and sys.argv[2].isdigit() else 0.0)
    if r:
        print("go" if r["go"] else "wait")
