#!/usr/bin/env python3
"""Synthetic GitHub API replies for the gh tile tests, shaped like real ones (recorded with tests/ghtiles/record.py,
which stays local: real repos can be private). An invented repo, acme/shop, with a blue-green deploy workflow:
  check → detect, preflight → build (matrix: api, web, worker), test-api, test-web → deploy → smoke → notify
and a release PR (#88) whose checks come from a CI run. States, each a folder of replies:
  running   deploy in progress (two steps done, one running), smoke and notify queued; PR checks running
  failed    smoke failed: an annotation, a pytest log with two failing tests; PR checks red (the required one too)
  success   everything green; PR merged
tests/ghtiles/make_fixtures.py <out dir>   writes <out dir>/<state>/*.json"""
import hashlib, importlib.machinery, importlib.util, json, os, re, sys, tempfile, base64

out = sys.argv[1]
os.environ.update(TOKENBATON_HOME=tempfile.mkdtemp(), TOKENBATON_COPILOT_HOME=tempfile.mkdtemp(), TOKENBATON_TMUX_SOCKET="ght-fx-none")
L = importlib.machinery.SourceFileLoader("bw", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../bin/tokenbaton-board-web"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L)); L.exec_module(m)

R, RID, CI, PR, SHA = "acme/shop", 7001, 7002, 88, "5be4c2d0a1f3e9b8c7d6e5f4a3b2c1d0e9f8a7b6"
WF = """name: Deploy to Production (Blue-Green)
on: {push: {branches: [main]}}
jobs:
  check:
    name: Check Skip Conditions
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
  detect:
    name: Detect Changes
    needs: check
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
  preflight:
    name: Production Preflight
    needs: [check]
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
  build:
    name: Build ${{ matrix.svc }}
    needs: detect
    strategy: {matrix: {svc: [api, web, worker]}}
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
  test-api:
    name: Test API
    needs: detect
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
  test-web:
    name: Test Web
    needs: detect
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
  deploy:
    name: Deploy to Production
    needs: [build, test-api, test-web, preflight]
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
  smoke:
    name: Post-Deploy Smoke Tests
    needs: deploy
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
  notify:
    name: Send Notification
    needs: [deploy, smoke]
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
"""
T0 = 1797200000                       # 2026-12-14 ~05:33 UTC
iso = lambda t: None if t is None else __import__("datetime").datetime.fromtimestamp(t, __import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
STEPS = {"check": ["Set up job", "Check skip conditions", "Complete job"],
         "detect": ["Set up job", "Checkout code", "Detect changed paths", "Complete job"],
         "preflight": ["Set up job", "Checkout code", "Verify production secrets", "Check disk and backups", "Complete job"],
         "build": ["Set up job", "Checkout code", "Set up Docker Buildx", "Build and push image", "Complete job"],
         "test-api": ["Set up job", "Checkout code", "Install dependencies", "Run pytest", "Complete job"],
         "test-web": ["Set up job", "Checkout code", "Install dependencies", "Run vitest", "Complete job"],
         "deploy": ["Set up job", "Checkout code", "Pull images on green", "Run migrations", "Switch traffic to green", "Drain blue", "Complete job"],
         "smoke": ["Set up job", "Checkout code", "Run smoke suite", "Complete job"],
         "notify": ["Set up job", "Post to chat", "Complete job"]}
# (key, display name, start offset, length) in run order
JOBS = [("check", "Check Skip Conditions", 0, 8), ("detect", "Detect Changes", 10, 17), ("preflight", "Production Preflight", 10, 95),
        ("build", "Build api", 30, 70), ("build", "Build web", 30, 320), ("build", "Build worker", 30, 66),
        ("test-api", "Test API", 30, 210), ("test-web", "Test Web", 30, 180),
        ("deploy", "Deploy to Production", 352, 260), ("smoke", "Post-Deploy Smoke Tests", 615, 90), ("notify", "Send Notification", 708, 9)]


def job(i, key, name, s0, ln, state):
    """state: running | failed | success → this job's status at that moment"""
    t0, t1 = T0 + s0, T0 + s0 + ln
    now = {"running": T0 + 452, "failed": T0 + 760, "success": T0 + 760}[state]
    if t0 > now:
        st, co, started, ended = "queued", None, None, None
    elif t1 > now:
        st, co, started, ended = "in_progress", None, t0, None
    else:
        st, co, started, ended = "completed", "success", t0, t1
    if state == "failed" and key == "smoke":
        co = "failure"
    if state == "failed" and key == "notify":
        co = "success"
    steps, n = [], len(STEPS[key])
    for k, sn in enumerate(STEPS[key]):
        a, b = t0 + ln * k // n, t0 + ln * (k + 1) // n
        if st == "queued" or (st == "in_progress" and a > now):
            steps.append({"name": sn, "status": "queued", "conclusion": None, "number": k + 1, "started_at": None, "completed_at": None})
        elif st == "in_progress" and b > now:
            steps.append({"name": sn, "status": "in_progress", "conclusion": None, "number": k + 1, "started_at": iso(a), "completed_at": None})
        else:
            c = "failure" if (co == "failure" and sn == "Run smoke suite") else "skipped" if (co == "failure" and k > 2 and sn != "Complete job") else "success"
            steps.append({"name": sn, "status": "completed", "conclusion": c, "number": k + 1, "started_at": iso(a), "completed_at": iso(b)})
    jid = 900000 + i
    return {"id": jid, "run_id": RID, "name": name, "status": st, "conclusion": co, "started_at": iso(started), "completed_at": iso(ended),
            "html_url": f"https://github.com/{R}/actions/runs/{RID}/job/{jid}", "steps": steps, "head_sha": SHA, "run_attempt": 1}


def put(d, path, body, etag, status=200):
    f = os.path.join(d, re.sub(r"[^A-Za-z0-9_.-]+", "_", path).strip("_")[:200] + ".json")
    json.dump({"status": status, "etag": etag, "body": body if isinstance(body, str) else json.dumps(body)}, open(f, "w"), indent=0)


SMOKE_LOG = "\n".join([f"2026-12-14T05:43:{s:02d}.1000000Z {l}" for s, l in enumerate([
    "##[group]Run smoke suite", "python -m pytest tests/smoke -q", "##[endgroup]",
    "============================= test session starts ==============================",
    "collected 24 items", "", "tests/smoke/test_checkout.py ....F..                                 [ 29%]",
    "tests/smoke/test_login.py ......F                                     [ 58%]",
    "tests/smoke/test_search.py ..........                                 [100%]", "",
    "=================================== FAILURES ===================================",
    "______________________ test_checkout_total_matches_cart _______________________",
    "    def test_checkout_total_matches_cart(client):", ">       assert r.json()[\"total\"] == 42.0",
    "E       AssertionError: assert 41.5 == 42.0", "tests/smoke/test_checkout.py:31: AssertionError",
    "____________________________ test_login_redirects _____________________________",
    "E       AssertionError: expected 302, got 500", "=========================== short test summary info ============================",
    "FAILED tests/smoke/test_checkout.py::test_checkout_total_matches_cart - AssertionError: assert 41.5 == 42.0",
    "FAILED tests/smoke/test_login.py::test_login_redirects - AssertionError: expected 302, got 500",
    "========================= 2 failed, 22 passed in 41.20s =========================",
    "##[error]Smoke tests failed on green: 2 of 24 (checkout total, login redirect). Traffic stays on blue.",
    "##[error]Process completed with exit code 1.", "Cleaning up orphan processes"])])
OK_LOG = "\n".join(f"2026-12-14T05:40:{s:02d}.0000000Z {l}" for s, l in enumerate(["##[group]Run deploy", "pulling images", "switched traffic to green", "##[endgroup]", "done"]))


# the PR's description as GitHub renders it (body_html), with what a sanitiser must drop: a script, an event handler, a
# javascript: link, an iframe, a style, an image on another host; and what it keeps: a repo image, a task list, a table
BODY = ('<p dir="auto">Release <strong>2026-12-14</strong>: staging -&gt; main.</p>'
        '<p><img src="https://github.com/acme/shop/blob/design/captures/cart-after.png?raw=true" alt="cart after" style="max-width:100%"></p>'
        '<ul class="contains-task-list"><li class="task-list-item"><input type="checkbox" class="task-list-item-checkbox" checked disabled> migrations rehearsed</li></ul>'
        '<table><tr><th align="left">lane</th><th>PR</th></tr><tr><td>checkout</td><td><a href="/acme/shop/pull/81">#81</a></td></tr></table>'
        '<script>window.__pwned = 1</script><img src="x" onerror="window.__pwned = 2"><a href="javascript:window.__pwned=3">click</a>'
        '<iframe src="https://evil.example"></iframe><p style="position:fixed;inset:0" onclick="window.__pwned=4">styled</p>'
        '<img src="https://evil.example/track.png" alt="tracker"><svg><script>window.__pwned=5</script></svg>')
TIMELINE = [{"event": "committed", "sha": "a" * 40, "message": "feat: cart totals\n\nlong body", "author": {"name": "dev", "date": iso(T0 - 3500)}},
            {"event": "committed", "sha": "b" * 40, "message": "fix: login redirect", "author": {"name": "dev", "date": iso(T0 - 3400)}},
            {"event": "labeled", "actor": {"login": "owner"}, "label": {"name": "release"}, "created_at": iso(T0 - 3300)},
            {"event": "commented", "user": {"login": "carol"}, "created_at": iso(T0 - 3000), "body_html": "<p>Looks good, one question about <code>cart.py</code>.</p>", "html_url": "https://github.com/acme/shop/pull/88#issuecomment-1"},
            {"event": "reviewed", "user": {"login": "dave"}, "submitted_at": iso(T0 - 2000), "state": "CHANGES_REQUESTED", "body_html": "<p>The total rounds wrong.</p>"},
            {"event": "reviewed", "user": {"login": "erin"}, "submitted_at": iso(T0 - 1000), "state": "APPROVED", "body_html": ""},
            {"event": "cross-referenced", "actor": {"login": "dev"}, "created_at": iso(T0 - 900), "source": {"issue": {"number": 81, "title": "Cart total rounding", "state": "open", "html_url": "https://github.com/acme/shop/issues/81", "repository": {"full_name": "acme/shop"}}}}]
FILES = [{"filename": "app/cart.py", "status": "modified", "additions": 3, "deletions": 1, "blob_url": "https://github.com/acme/shop/blob/x/app/cart.py",
          "patch": "@@ -10,4 +10,6 @@ def total(items):\n     s = sum(i.price for i in items)\n-    return round(s, 1)\n+    # round half up to cents\n+    return round(s, 2)\n+\n     # done"},
         {"filename": "app/login.py", "previous_filename": "app/auth.py", "status": "renamed", "additions": 1, "deletions": 0, "blob_url": "https://github.com/acme/shop/blob/x/app/login.py",
          "patch": "@@ -1,2 +1,3 @@\n import os\n+import time\n x = 1"},
         {"filename": "assets/logo.png", "status": "added", "additions": 0, "deletions": 0, "blob_url": "https://github.com/acme/shop/blob/x/assets/logo.png"}]


def checks(state):
    ck = []
    for i, (key, name, s0, ln) in enumerate(JOBS[:8]):
        j = job(i, key, name, s0 - 0, ln, "running" if state == "running" else "success")
        c = {"__typename": "CheckRun", "name": name, "conclusion": (j["conclusion"] or None) and j["conclusion"].upper(), "status": j["status"].upper(),
             "startedAt": j["started_at"], "completedAt": j["completed_at"], "detailsUrl": f"https://github.com/{R}/actions/runs/{CI}/job/{800000 + i}",
             "databaseId": 800000 + i, "isRequired": False, "checkSuite": {"workflowRun": {"databaseId": CI, "workflow": {"name": "CI"}}}}
        ck.append(c)
    gate = {"__typename": "CheckRun", "name": "CI", "conclusion": None if state == "running" else ("FAILURE" if state == "failed" else "SUCCESS"),
            "status": "IN_PROGRESS" if state == "running" else "COMPLETED", "startedAt": iso(T0), "completedAt": None if state == "running" else iso(T0 + 400),
            "detailsUrl": f"https://github.com/{R}/actions/runs/{CI}/job/800099", "databaseId": 800099, "isRequired": True,
            "checkSuite": {"workflowRun": {"databaseId": CI, "workflow": {"name": "CI"}}}}
    if state == "failed":
        ck[6]["conclusion"] = "FAILURE"
    sc = {"__typename": "StatusContext", "context": "ci/lint-report", "state": "SUCCESS" if state != "running" else "PENDING",
          "description": "lint report", "targetUrl": "https://ci.example.com/acme/shop/88", "createdAt": iso(T0), "isRequired": False}
    return [gate] + ck + [sc]


for state in ("running", "failed", "success"):
    d = os.path.join(out, state)
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    js = [job(i, *x[:4], state) for i, x in enumerate(JOBS)]
    done = state != "running"
    run = {"id": RID, "name": "Deploy to Production (Blue-Green)", "display_title": "Merge pull request #88 from acme/release/2026-12-14",
           "run_number": 412, "run_attempt": 1, "head_branch": "main", "head_sha": SHA, "event": "push", "actor": {"login": "release-bot"},
           "status": "completed" if done else "in_progress", "conclusion": None if not done else ("failure" if state == "failed" else "success"),
           "run_started_at": iso(T0), "created_at": iso(T0), "updated_at": iso(T0 + (760 if done else 452)),
           "html_url": f"https://github.com/{R}/actions/runs/{RID}", "path": ".github/workflows/deploy.yml", "workflow_id": 55}
    put(d, f"repos/{R}/actions/runs/{RID}", run, f'W/"run-{state}"')
    put(d, f"repos/{R}/actions/runs/{RID}/jobs?per_page=100&page=1", {"total_count": len(js), "jobs": js}, f'W/"jobs-{state}"')
    put(d, f"repos/{R}/contents/.github/workflows/deploy.yml?ref={SHA}", {"content": base64.b64encode(WF.encode()).decode(), "encoding": "base64"}, 'W/"wf"')
    for j in js:
        if j["conclusion"] == "failure":
            put(d, f"repos/{R}/check-runs/{j['id']}/annotations", [
                {"path": ".github", "start_line": 40, "annotation_level": "failure", "title": "", "message": "Smoke tests failed on green: 2 of 24 (checkout total, login redirect). Traffic stays on blue."},
                {"path": ".github", "start_line": 41, "annotation_level": "failure", "title": "", "message": "Process completed with exit code 1."},
                {"path": ".github", "start_line": 2, "annotation_level": "warning", "title": "", "message": "Node.js 20 is deprecated."}], f'W/"ann-{j["id"]}"')
            put(d, f"repos/{R}/actions/jobs/{j['id']}/logs", SMOKE_LOG, "")
        elif j["status"] == "completed":
            put(d, f"repos/{R}/actions/jobs/{j['id']}/logs", OK_LOG, "")
    # the PR (GraphQL: the file name is the query's hash, as baton asks it)
    q = m._GHT_PR_Q.format(o=json.dumps("acme"), n=json.dumps("shop"), num=PR, req=f" isRequired(pullRequestNumber: {PR})")
    pr = {"data": {"repository": {"pullRequest": {
        "number": PR, "state": "MERGED" if state == "success" else "OPEN", "title": "Release 2026-12-14: staging -> main", "isDraft": False,
        "url": f"https://github.com/{R}/pull/{PR}", "baseRefName": "main", "headRefName": "release/2026-12-14", "mergedAt": iso(T0) if state == "success" else None,
        "author": {"login": "release-bot"},
        "commits": {"nodes": [{"commit": {"oid": SHA, "statusCheckRollup": {"state": {"running": "PENDING", "failed": "FAILURE", "success": "SUCCESS"}[state],
                                                                            "contexts": {"nodes": checks(state)}}}}]}}}}}
    put(d, "graphql_" + hashlib.sha1(q.encode()).hexdigest()[:12], pr, "")
    # a merged PR's merge commit and the runs on it (the merge watch that opens deploy runs)
    put(d, f"repos/{R}/pulls/{PR}", {"number": PR, "merge_commit_sha": SHA if state == "success" else None, "base": {"ref": "main"},
        "body_html": BODY, "labels": [{"name": "release", "color": "0e8a16"}], "additions": 120, "deletions": 14, "changed_files": 3, "commits": 4,
        "created_at": iso(T0 - 3600), "merged_at": iso(T0) if state == "success" else None, "merged_by": {"login": "owner"} if state == "success" else None,
        "requested_reviewers": [{"login": "carol"}], "assignees": [{"login": "release-bot"}], "milestone": {"title": "December"}}, f'W/"pull-{state}"')
    put(d, f"repos/{R}/issues/{PR}/timeline?per_page=100&page=1", TIMELINE, 'W/"tl"')
    put(d, f"repos/{R}/pulls/{PR}/files?per_page=100&page=1", FILES, 'W/"files"')
    # an issue the PR fixes (phase 3), and #88 asked as an issue (it's a PR: the PR view)
    put(d, f"repos/{R}/issues/81", {"number": 81, "title": "Cart total rounding", "state": "closed" if state == "success" else "open", "state_reason": "completed" if state == "success" else None,
        "user": {"login": "carol"}, "created_at": iso(T0 - 86400), "closed_at": iso(T0) if state == "success" else None, "comments": 1,
        "body_html": '<p>Totals are off by <strong>5 cents</strong>.</p><ol start="2"><li>add 3 items</li></ol><script>window.__pwned = 9</script>',
        "labels": [{"name": "bug"}, {"name": "checkout"}], "milestone": {"title": "December"}, "assignees": [{"login": "dev"}],
        "html_url": f"https://github.com/{R}/issues/81"}, f'W/"issue81-{state}"')
    put(d, f"repos/{R}/issues/81/timeline?per_page=100&page=1", [
        {"event": "commented", "user": {"login": "dev"}, "created_at": iso(T0 - 7200), "body_html": "<p>On it.</p>"},
        {"event": "cross-referenced", "actor": {"login": "dev"}, "created_at": iso(T0 - 3600), "source": {"issue": {"number": 88, "title": "Release 2026-12-14: staging -> main", "state": "closed" if state == "success" else "open",
            "pull_request": {"merged_at": iso(T0) if state == "success" else None}, "html_url": f"https://github.com/{R}/pull/88", "repository": {"full_name": R}}}},
        {"event": "cross-referenced", "actor": {"login": "dev"}, "created_at": iso(T0 - 3500), "source": {"issue": {"number": 90, "title": "Discussion", "state": "open", "html_url": f"https://github.com/{R}/issues/90", "repository": {"full_name": R}}}},
        {"event": "assigned", "actor": {"login": "owner"}, "assignee": {"login": "dev"}, "created_at": iso(T0 - 3400)}] + ([{"event": "closed", "actor": {"login": "release-bot"}, "created_at": iso(T0)}] if state == "success" else []), 'W/"tl81"')
    put(d, f"repos/{R}/issues/{PR}", {"number": PR, "title": "Release 2026-12-14: staging -> main", "pull_request": {"url": "x"}, "state": "open"}, 'W/"i88"')
    # phase 4: a commit, a compare, a README (with GitHub's HTML of it), a folder, a code file
    put(d, f"repos/{R}/commits/{SHA}?per_page=100&page=1", {"sha": SHA, "html_url": f"https://github.com/{R}/commit/{SHA}", "author": {"login": "dev"},
        "commit": {"message": "fix: cart totals round to cents\n\nThe smoke suite caught 41.5 vs 42.0.\n<script>window.__pwned=7</script>", "author": {"name": "dev", "date": iso(T0 - 600)}},
        "parents": [{"sha": "c" * 40}], "stats": {"additions": 4, "deletions": 1, "total": 5}, "files": FILES[:2]}, 'W/"c1"')
    put(d, f"repos/{R}/compare/main...feature/x?per_page=100", {"status": "ahead", "ahead_by": 2, "behind_by": 0, "total_commits": 2,
        "html_url": f"https://github.com/{R}/compare/main...feature/x", "files": FILES,
        "commits": [{"sha": "a" * 40, "author": {"login": "dev"}, "commit": {"message": "feat: cart totals\nbody", "author": {"name": "dev"}}},
                    {"sha": SHA, "author": None, "commit": {"message": "fix: cart totals round to cents", "author": {"name": "Dev Person"}}}]}, 'W/"cmp"')
    put(d, f"repos/{R}/contents/docs/README.md?ref=main", {"type": "file", "size": 120, "encoding": "base64", "content": base64.b64encode(b"# Shop\n\nSee ![arch](arch.png)\n").decode(),
        "html_url": f"https://github.com/{R}/blob/main/docs/README.md", "download_url": "x"}, 'W/"rd"')
    put(d, f"repos/{R}/contents/docs/README.md?ref=main@html", '<div id="file"><article class="markdown-body"><h1>Shop</h1><p>See <img src="arch.png" alt="arch"> and <a href="../app/cart.py">the cart</a>.</p><script>window.__pwned=8</script></article></div>', 'W/"rdh"')
    put(d, f"repos/{R}/contents/app?ref=main", [{"name": "cart.py", "type": "file", "size": 812}, {"name": "templates", "type": "dir", "size": 0}, {"name": "auth.py", "type": "file", "size": 20480}], 'W/"dir"')
    put(d, f"repos/{R}/contents/app/cart.py?ref=main", {"type": "file", "size": 812, "encoding": "base64",
        "content": base64.b64encode("\n".join(f"line {i} <b>&amp;</b>" for i in range(1, 41)).encode()).decode(), "html_url": f"https://github.com/{R}/blob/main/app/cart.py"}, 'W/"cart"')
    put(d, f"repos/{R}/actions/runs?head_sha={SHA}&per_page=50", {"workflow_runs": [
        {"id": RID, "name": "Deploy to Production (Blue-Green)", "head_branch": "main"},
        {"id": 7003, "name": "Sync OpenAPI Spec", "head_branch": "main"},
        {"id": 7004, "name": "Deploy preview", "head_branch": "feature/x"}]}, 'W/"runs-sha"')
    print(state, len(os.listdir(d)), "replies")
