#!/usr/bin/env python3
"""Record GitHub API replies for the gh tile tests (real gh, read-only): tests/ghtiles/record.py <out dir> <target>...
Each reply baton's fetcher asks for while building a target's view (and the log of each job in it, for the
log-tail view) is saved as <out dir>/<path as a file name>.json = {status, etag, body}. Logs are cut to their last
3000 lines to keep the fixtures small."""
import importlib.machinery, importlib.util, json, os, re, sys, tempfile
out = os.path.abspath(sys.argv[1]); os.makedirs(out, exist_ok=True)
os.environ.update(TOKENBATON_HOME=tempfile.mkdtemp(), TOKENBATON_COPILOT_HOME=tempfile.mkdtemp(), TOKENBATON_TMUX_SOCKET="ght-record-none")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(os.path.dirname(__file__), "../../bin/tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)
real = m._ght_call
def rec(path, etag="", raw=False, query=None, timeout=40, accept=""):
    st, et, body = real(path, "", raw, query, timeout, accept)
    if raw and st == 200:
        body = "\n".join(body.splitlines()[-3000:])
    name = path if query is None else "graphql_" + m.hashlib.sha1(query.encode()).hexdigest()[:12]
    f = os.path.join(out, re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_")[:200] + ".json")
    json.dump({"status": st, "etag": et, "body": body}, open(f, "w"))
    return st, et, body
m._ght_call = rec
for t in sys.argv[2:]:
    v = m.ght_build(t)
    print(t, v.get("st") or v.get("state"), len(v.get("jobs") or v.get("checks") or []))
    if v["kind"] == "pr":
        m.ght_files(t, 1)
    if v["kind"] == "run":
        for j in v["jobs"]:
            if j["st"] not in ("skipped",) and (j["st"] in m.GHT_BAD or j is v["jobs"][-1] or j["name"].startswith("Deploy")):
                m.ght_log(v["repo"], j["id"], True)
