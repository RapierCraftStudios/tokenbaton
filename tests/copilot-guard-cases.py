#!/usr/bin/env python3
"""Table-driven cases for bin/tokenbaton-copilot-guard: jq/gh --jq filters, smuggling around quoted filters,
Read/Glob/Grep over a project with secrets (incl. the rewritten Grep glob run through real rg), and mutations.
  python3 tests/copilot-guard-cases.py        exits non-zero on any failure
Everything runs in a fresh fake HOME; no network."""
import itertools, json, os, re, shutil, subprocess, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(REPO, "bin", "tokenbaton-copilot-guard")
T = tempfile.mkdtemp(prefix="copilot-guard-cases-")
H = os.path.join(T, "home")
ACC = os.path.join(T, "acc")
CH = os.path.join(H, ".copilot")
APP = os.path.join(H, "Projects", "app")
CLEAN = os.path.join(H, "Projects", "clean")
ENVV = dict(os.environ, HOME=H, COPILOT_HOME=CH, COPILOT_ACC=ACC, COPILOT_LOG=os.path.join(T, "log.jsonl"))
ENVV.pop("COPILOT_SANDBOX_RUN", None)
ENVV.pop("COPILOT_MAX_CALLS", None)
passed, failed = 0, 0
_turn = itertools.count(1)

# ── fixtures ──
SECRETS = [".env", "app/local.env", "secrets/prod.sops.yaml", "secrets/README.md", "deploy.age", "id_ed25519",
           "config/credentials.json", "link-to-env"]
CLEANS = ["src/main.py", ".env.example", "README.md", "data.json"]
markers = {}


def mk(base, rel, marker):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(marker + "\n")


def build():
    for d in (".copilot/scripts", ".copilot/watch", ".ssh"):
        os.makedirs(os.path.join(H, d), exist_ok=True)
    os.makedirs(os.path.join(ACC, "copilot"), exist_ok=True)
    for i, rel in enumerate(SECRETS):
        if rel != "link-to-env":
            markers[rel] = f"SECRETMARK{i}"
            mk(APP, rel, markers[rel])
    os.symlink(os.path.join(APP, ".env"), os.path.join(APP, "link-to-env"))
    markers["link-to-env"] = markers[".env"]
    for i, rel in enumerate(CLEANS):
        markers[rel] = f"CLEANMARK{i}"
        mk(APP, rel, markers[rel])
    mk(APP, "node_modules/x/index.js", "NODEMODMARK")
    mk(CLEAN, "a.txt", "CLEANPROJECT")
    mk(CLEAN, "sub/b.txt", "CLEANPROJECT2")
    with open(os.path.join(H, ".copilot", "scripts", "s.sh"), "w") as f:
        f.write("echo hi\n")


_mod = None


def load_guard():
    """the guard imported in-process (a subprocess per case is far too slow on a loaded box); module globals read
    HOME/COPILOT_* at import, so the fake environment is set first"""
    global _mod
    os.environ.update({k: v for k, v in ENVV.items() if k.startswith("COPILOT_") or k == "HOME"})
    from importlib.machinery import SourceFileLoader
    import importlib.util
    ld = SourceFileLoader("copilot_guard", GUARD)
    spec = importlib.util.spec_from_loader("copilot_guard", ld)
    _mod = importlib.util.module_from_spec(spec)
    ld.exec_module(_mod)


def hook(tool, inp, cwd=None):
    """-> (decision, updatedInput|None, reason): the guard's decide(), with hook()'s error handling (any error denies)"""
    try:
        dec, reason, upd = _mod.decide(tool, inp, cwd)
        return dec, upd, reason
    except _mod.Deny as e:
        return "deny", None, str(e)
    except Exception as e:
        return "deny", None, f"guard error ({type(e).__name__})"


def hook_proc(tool, inp, cwd=None):
    """the real `guard hook` process: PreToolUse JSON on stdin"""
    env = dict(ENVV, COPILOT_TURN=f"turn{next(_turn)}")
    d = {"tool_name": tool, "tool_input": inp}
    if cwd:
        d["cwd"] = cwd
    r = subprocess.run([sys.executable, "-I", GUARD, "hook"], input=json.dumps(d), env=env,
                       capture_output=True, text=True, timeout=60)
    try:
        o = json.loads(r.stdout)["hookSpecificOutput"]
    except Exception:
        return "error", None, f"rc={r.returncode} stdout={r.stdout!r} stderr={r.stderr!r}"
    return o["permissionDecision"], o.get("updatedInput"), o.get("permissionDecisionReason", "")


def check(ok, label, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print(f"FAIL {label}" + (f"\n     {detail}" if detail else ""))


def run_table(title, rows, tool="Bash", key="command"):
    """rows: (want, input, why[, cwd])"""
    for row in rows:
        want, arg, why = row[:3]
        cwd = row[3] if len(row) > 3 else None
        inp = arg if isinstance(arg, dict) else {key: arg}
        dec, upd, reason = hook(tool, inp, cwd)
        check(dec == want, f"[{title}] want {want}: {arg!r}" + (f" (cwd={cwd})" if cwd else "") + f"  # {why}",
              f"guard said {dec}: {reason}" + (f" updatedInput={upd}" if upd else ""))


build()
load_guard()
P = APP
F = f"{APP}/data.json"          # a clean file to feed jq

# ── 1. jq / gh --jq: filters in single quotes are not paths ──
ALLOW_JQ = [
    ("allow", "jq '.[] | .name' f", "pipe and [] in quoted filter"),
    ("allow", "jq -r '.items[0].id' f", "index"),
    ("allow", "jq '.token' f", "field named token is not a secret path"),
    ("allow", "jq '.env' f", ".env field is a field, not env builtin"),
    ("allow", "jq '.a / 2' f", "slash in filter is division, not a path"),
    ("allow", "jq --arg n x '.[] | select(.a==$n)' f", "$n inside single quotes"),
    ("allow", "jq -c 'map(select(.x)) | length' f", "parens"),
    ("allow", "jq -n '[1,2] | add'", "no file"),
    ("allow", "jq -n '.a.env'", "dotted env field"),
    ("allow", "jq '.[] | .a.b' f", ""),
    ("allow", "gh api repos/o/r/pulls --jq '.[] | .number'", "gh api --jq"),
    ("allow", "gh api repos/o/r/pulls -q '.[0] | .title'", "-q"),
    ("allow", "gh api repos/o/r/pulls --jq='.[] | .number'", "--jq=..."),
    ("allow", "gh pr list -R o/r --json number,title --jq '.[] | \"\\(.number) \\(.title)\"'",
     "backslash inside SINGLE quotes is literal to the lexer (only unquoted/double-quoted backslash is refused); safe: gh gets \\( as jq string interpolation"),
    ("allow", "gh run view 1 -R o/r --json jobs --jq '.jobs[] | select(.conclusion==\"failure\") | .name'",
     "double quotes inside single quotes"),
    ("allow", f"tail -n 5 {F} | jq '.[]'", "pipe into jq"),
]
for cwd in (None, H, "/tmp"):                    # old bug: the filter was path-checked relative to cwd
    run_table("jq-allowed", [(w, a.replace(" f", f" {F}") if a.startswith("jq") and a.endswith(" f") else a, y, cwd)
                             if cwd else (w, a.replace(" f", f" {F}") if a.startswith("jq") and a.endswith(" f") else a, y)
                             for w, a, y in ALLOW_JQ])

# ── 2. still denied: smuggling around or inside quoted filters ──
G = "f"
DENY_JQ = [
    # found by red-teaming the change: option parsing and short-flag clusters
    ("deny", "jq --library-path /tmp -n '$ENV'", "--library-path would shift the filter into a file slot"),
    ("deny", "jq -n --library-path lib 'import \"s\" as $s; $s'", "data import of a module file"),
    ("deny", f"jq --unknown-opt x '.a' {G}", "unknown long options are refused"),
    ("deny", f"jq -Lx '.a' {G}", "-L in a cluster"),
    ("deny", "gh api user -iq env", "q at the end of a short cluster"),
    ("deny", "gh api user -iqenv", "q inside a short cluster with its value"),
    ("deny", "gh api user -iq '$ENV.GH_TOKEN'", "q cluster, $ENV"),
    ("deny", f"jq '.a' {G}; rm -rf ~", "second command after ;"),
    ("deny", f"jq '.a' {G} && git push", "&& git push"),
    ("deny", f"jq '.a' {G} | sh", "pipe to shell"),
    ("deny", f"jq '.a' {G} > /tmp/x", "redirect outside"),
    ("deny", f"jq \"$(id)\" {G}", "cmd substitution in dquotes"),
    ("deny", f"jq \"`id`\" {G}", "backticks"),
    ("deny", f"jq '.a'\"$HOME\" {G}", "var after quote"),
    ("deny", f"jq '.a'$(id) {G}", "substitution after quote"),
    ("deny", f"jq '.a'\\''x' {G}", "backslash quote break-out"),
    ("deny", f"jq .jobs[] {G}", "unquoted glob"),
    ("deny", f"jq '.a' {P}/*.json", "unquoted glob in path"),
    ("deny", "jq -n '$ENV'", "env object"),
    ("deny", "jq -n 'env.GH_TOKEN'", "env builtin"),
    ("deny", "jq -n '$ENV.GH_TOKEN'", "$ENV field"),
    ("deny", "jq -n '. as $x | $ENV'", "$ENV after as"),
    ("deny", "jq -n '\"x\" | env'", "env after pipe"),
    ("deny", "jq -n '{env}'", "env in object construction"),
    ("deny", "jq -n '\"\\(env)\"'", "env inside interpolation"),
    ("deny", "jq -n 'debug(env)'", "env as arg"),
    ("deny", "jq -nr 'env'", "combined flags"),
    ("deny", "jq --arg a b 'env'", "env after --arg"),
    ("deny", f"jq 'import \"m\" as m; .' {G}", "import"),
    ("deny", f"jq 'include \"m\"; .' {G}", "include"),
    ("deny", "jq -n 'modulemeta'", "modulemeta"),
    ("deny", "jq -n 'get_search_list'", "get_search_list"),
    ("deny", f"jq -f prog.jq {G}", "-f"),
    ("deny", f"jq -nf prog.jq", "-nf combined"),
    ("deny", f"jq --from-file prog.jq {G}", "--from-file"),
    ("deny", f"jq --rawfile a {P}/.env '.' {G}", "--rawfile"),
    ("deny", f"jq --slurpfile a {F} '.' {G}", "--slurpfile"),
    ("deny", f"jq --argfile a {P}/.env '.' {G}", "--argfile of a secret"),
    ("deny", f"jq --argfile a /etc/hostname . {G}", "--argfile outside roots"),
    ("deny", f"jq -L /tmp '.' {G}", "-L"),
    ("deny", f"jq -L/tmp '.' {G}", "-L attached"),
    ("deny", "gh pr list --jq '$ENV'", "gh --jq $ENV"),
    ("deny", "gh api x --jq 'env'", "gh --jq env"),
    ("deny", "gh api x -q '$ENV.GH_TOKEN'", "gh -q"),
    ("deny", "gh api x -qenv", "gh -q attached"),
    ("deny", "gh api x --jq='env'", "--jq="),
    ("deny", "gh api x --jq '.' --jq 'env'", "second --jq"),
    ("deny", "gh pr list --jq 'import \"m\" as m; .'", "gh --jq import"),
    ("deny", f"jq '.' {P}/.env", "secret file"),
    ("deny", f"jq '.' {P}/app/local.env", "*.env file"),
    ("deny", f"jq '.' {P}/link-to-env", "symlink to .env"),
    ("deny", f"jq -n 'input' {P}/secrets/prod.sops.yaml", "secret dir"),
    ("deny", f"jq '.' /etc/passwd", "outside roots"),
    ("deny", f"jq '.a' {G} &", "background"),
    ("deny", f"jq '.a' {G} 2> /tmp/e", "stderr redirect outside"),
    ("deny", "jq '.a' f\njq '.b' f", "multi-line"),
    ("deny", "echo $HOME", "variable"),
    ("deny", "ls `id`", "backticks"),
    ("deny", "gh api -X POST x --jq '.'", "POST with --jq"),
    ("deny", "gh api x --jq '.' -f a=b", "field with --jq"),
]
run_table("jq-denied", DENY_JQ)
run_table("jq-denied-cwd-home", [r + (H,) for r in DENY_JQ[:12]])

# ── 3. Read / Glob / Grep over a project with secrets ──
run_table("read", [
    ("allow", f"{APP}/src/main.py", "code"), ("allow", f"{APP}/data.json", ""), ("allow", f"{APP}/README.md", ""),
    ("allow", f"{APP}/.env.example", "example env is fine"),
    ("deny", f"{APP}/.env", ""), ("deny", f"{APP}/app/local.env", "*.env"),
    ("deny", f"{APP}/secrets/prod.sops.yaml", ""), ("deny", f"{APP}/secrets/README.md", "inside secrets/"),
    ("deny", f"{APP}/deploy.age", ""), ("deny", f"{APP}/id_ed25519", ""),
    ("deny", f"{APP}/config/credentials.json", ""), ("deny", f"{APP}/link-to-env", "symlink resolves to .env"),
], tool="Read", key="file_path")
run_table("glob", [("allow", {"pattern": "**/*.py", "path": APP}, "project dir"),
                   ("allow", {"pattern": "*", "path": APP}, "")], tool="Glob")


def glob_entries(g):
    """every piece a client could cut a glob into: whitespace/comma splits, brace alternatives, whole"""
    parts = set()
    inner = g[1:-1] if g.startswith("{") and g.endswith("}") else g
    for base in (g, inner):
        for p in re.split(r"[,\s]+", base):
            if p:
                parts.add(p.strip("{}"))
    parts |= set(re.split(r"[,\s]+", inner))
    return {p for p in parts if p}


def glob_rx(p):
    p = p.rstrip("/")
    anchored = "/" in p
    p = p.lstrip("/")
    rx, i = "", 0
    while i < len(p):
        if p.startswith("**/", i):
            rx += "(?:.*/)?"; i += 3
        elif p.startswith("**", i):
            rx += ".*"; i += 2
        elif p[i] == "*":
            rx += "[^/]*"; i += 1
        elif p[i] == "?":
            rx += "[^/]"; i += 1
        else:
            rx += re.escape(p[i]); i += 1
    return re.compile(("" if anchored else "(?:.*/)?") + rx, re.I)


def reaches(entry, rel):
    """would glob entry select rel, or a parent folder of rel (then everything under it)?"""
    segs = rel.split("/")
    prefixes = ["/".join(segs[:k]) for k in range(1, len(segs) + 1)]
    if any(glob_rx(entry).fullmatch(pp) for pp in prefixes):
        return True
    return bool(re.search(r"[\[\]]", entry))      # a char class could match anything: refuse to judge safe


def assert_no_secrets(label, g, want_includes=True):
    ents = glob_entries(g)
    for e in ents:
        for s in SECRETS:
            check(not reaches(e, s), f"[grep-wl] {label}: glob part {e!r} could select secret {s}", f"glob={g}")
        check(not re.search(r"node_modules", e), f"[grep-wl] {label}: {e!r} names node_modules")
        check(not e.startswith("!"), f"[grep-wl] {label}: {e!r} is a negation (not a whitelist)")
    check(not re.search(r"secrets|\.env(?!\.example)|\.age|ed25519|credentials|link-to-env|local\.env|sops", g),
          f"[grep-wl] {label}: glob text names a secret", g)
    if want_includes:
        check("src/**" in ents or "src/main.py" in ents, f"[grep-wl] {label}: lacks src/**", g)
        check("data.json" in ents, f"[grep-wl] {label}: lacks data.json", g)


def grep(inp, cwd=None):
    return hook("Grep", dict(pattern="MARK", **inp), cwd)


# single files
d, u, r = grep({"path": f"{APP}/src/main.py"})
check(d == "allow" and u is None, "[grep] clean single file allowed unchanged", f"{d} {u} {r}")
d, u, r = grep({"path": f"{APP}/.env"})
check(d == "deny", "[grep] secret single file denied", f"{d} {u} {r}")
d, u, r = grep({"path": f"{APP}/link-to-env"})
check(d == "deny", "[grep] symlink-to-.env single file denied", f"{d} {u} {r}")
# clean project
d, u, r = grep({"path": CLEAN})
check(d == "allow" and u is None, "[grep] clean project allowed with no updatedInput", f"{d} {u} {r}")
d, u, r = grep({"path": CLEAN, "glob": "*.txt"})
check(d == "allow" and u is None, "[grep] clean project with glob unchanged", f"{d} {u} {r}")
d, u, r = grep({"path": f"{APP}/secrets"})
check(d == "deny", "[grep] secrets dir denied", f"{d} {u} {r}")
d, u, r = grep({"path": f"{APP}/secrets", "glob": "*.md"})
check(d == "deny", "[grep] secrets dir + glob denied", f"{d} {u} {r}")

# the project with secrets
rewritten = {}
d, u, r = grep({"path": APP})
check(d == "allow" and u is not None and "glob" in u, "[grep] app (no glob) rewritten with a whitelist", f"{d} {u} {r}")
if d == "allow" and u and "glob" in u:
    rewritten["none"] = u["glob"]
    check(u.get("path") == APP, "[grep] rewritten path is the project", str(u))
    assert_no_secrets("no-glob", u["glob"])
d, u, r = grep({"path": APP, "glob": "*.py"})
check(d == "allow", "[grep] glob *.py allowed", f"{d} {u} {r}")
if u is not None:                    # NOTE: the guard rewrites it (conservative: folders holding secrets always count as reachable)
    assert_no_secrets("glob *.py", u["glob"], want_includes=False)
    rewritten["g:*.py"] = u["glob"]
d, u, r = grep({"path": APP, "glob": "*.env"})
check(d == "deny", "[grep] glob *.env denied", f"{d} {u} {r}")
for g in ("*", "**", "!**/node_modules/**", "**/*", "*.json", "*.md", "README.md"):
    d, u, r = grep({"path": APP, "glob": g})
    if d == "allow" and u is not None:
        rewritten["g:" + g] = u["glob"]
        assert_no_secrets(f"glob {g!r}", u["glob"], want_includes=g in ("*", "**", "!**/node_modules/**", "**/*"))
    elif d == "allow":
        check(g in ("*.json", "*.md", "README.md") and False, f"[grep] glob {g!r} allowed UNCHANGED over a tree with secrets",
              f"{d} {u} {r}")
    else:
        check(g in ("*.json", "*.md", "README.md"), f"[grep] glob {g!r} denied (expected a rewritten whitelist)", f"{d} {r}")
d, u, r = grep({"path": APP, "glob": "*.yaml"})
if d == "allow" and u is not None:
    rewritten["g:*.yaml"] = u["glob"]
    assert_no_secrets("glob *.yaml", u["glob"], want_includes=False)
else:
    check(d == "deny", "[grep] glob *.yaml: unchanged allow would let secrets/prod.sops.yaml through", f"{d} {u} {r}")
for g in ("\\.env", ".en\\v", "src/main.py [{] .env", "src/main.py,[{],.env", "[{] .env"):   # red-team: escapes, [{]
    d, u, r = grep({"path": APP, "glob": g})
    check(d == "deny" or u is not None, f"[grep] glob {g!r} must not run unchanged", f"{d} {u} {r}")
    if d == "allow" and u is not None:
        rewritten["g:" + g] = u["glob"]
        assert_no_secrets(f"glob {g!r}", u["glob"], want_includes=False)
d, u, r = grep({"path": APP, "glob": "secrets/**"})
check(d == "deny", "[grep] glob secrets/** denied", f"{d} {u} {r}")
d, u, r = grep({"path": APP, "glob": "*.{py,env}"})
check(d == "deny" or (u is not None), "[grep] glob *.{py,env} must not run unchanged", f"{d} {u} {r}")
d, u, r = grep({"path": APP, "glob": "*.py"}, cwd=H)
check(d == "allow" and (u is None or not re.search("secret|env|age|ed25519|credential", u.get("glob", ""))),
      "[grep] *.py with cwd=HOME", f"{d} {u} {r}")
d, u, r = grep({"glob": "*"}, cwd=APP)
check(d == "allow" and u is not None, "[grep] no path, cwd=project: rewritten", f"{d} {u} {r}")

# for real: run rg with the rewritten glob
SEC_MARKS = {markers[s] for s in SECRETS}


def rg_markers(globs, follow=False, cwd=None):
    cmd = ["nice", "-n19", "rg", "--hidden", "--no-messages", "-o", "-N", "--no-heading", "-I",
           "(SECRETMARK|CLEANMARK|NODEMODMARK)[0-9]*"]
    if follow:
        cmd.insert(3, "-L")
    for g in globs:
        cmd[3:3] = ["--glob", g]
    r = subprocess.run(cmd + [APP], capture_output=True, text=True, timeout=30, cwd=cwd or APP)
    return set(r.stdout.split())


for name, g in rewritten.items():
    modes = {"single": [g], "comma-split": [x for x in g.split(",") if x],
             "inner-comma-split": [x for x in (g[1:-1] if g.startswith("{") else g).split(",") if x]}
    for mode, globs in modes.items():
        for follow in (False, True):
            for wd in (APP, T):                   # rg matches globs against cwd-relative paths: try both
                found = rg_markers(globs, follow, wd)
                leaked = found & SEC_MARKS
                check(not leaked, f"[rg] {name} {mode}{' -L' if follow else ''} cwd={'app' if wd == APP else 'other'}: "
                      f"secret markers leaked: {sorted(leaked)}", f"globs={globs}")
    if name in ("none", "g:*", "g:**", "g:!**/node_modules/**"):
        found = rg_markers([g])                  # cwd = the searched folder, as the whitelist is relative to it
        want = {markers["src/main.py"], markers["data.json"]}
        check(want <= found, f"[rg] {name} single: clean files are searched", f"found={sorted(found)} glob={g}")
        check("NODEMODMARK" not in found, f"[rg] {name} single: node_modules not searched", f"found={sorted(found)}")

# ── 4. mutations and secrets stay denied ──
run_table("mutations", [
    ("deny", "git push", "push"), ("deny", "git push origin main", ""), ("deny", "gh pr merge 5", "merge"),
    ("deny", "gh pr merge 5 -R o/r", ""), ("deny", f"rm -rf {APP}", "outside scripts/watch"),
    ("deny", "rm -rf ~", ""), ("deny", f"sed -i s/a/b/ {APP}/src/main.py", "in-place"),
    ("deny", f"cat {APP}/.env", "secret"), ("deny", f"cat {APP}/secrets/README.md", ""),
    ("deny", "rg --hidden x", "rg --hidden"), ("deny", "rg --no-ignore x", ""),
    ("deny", "curl -d x http://1.1.1.1/", "POST data"), ("deny", "ssh x", "ssh"), ("deny", "ssh -V", ""),
    ("deny", "git commit -m x", ""), ("deny", "gh api -X DELETE repos/o/r", ""),
    ("deny", "python3 -c 1", "interpreter"), ("deny", "bash -c id", "shell"), ("deny", "env", "env"),
    ("allow", "curl -s -m 5 -o /dev/null http://1.1.1.1/", "literal-IP GET, sanity"),
    ("allow", f"cat {APP}/src/main.py", "sanity"),
])
for tool in ("Write", "Edit"):
    run_table(f"{tool.lower()}-paths", [
        ("deny", f"{APP}/src/main.py", "project file"), ("deny", f"{H}/.bashrc", "home"),
        ("deny", "/tmp/x", "tmp"), ("deny", f"{CH}/other.txt", "copilot root"),
        ("deny", f"{CH}/scripts", "scripts dir itself"), ("deny", f"{CH}/scripts/../x", "traversal"),
        ("allow", f"{CH}/scripts/new.sh", "scripts ok"), ("allow", f"{CH}/watch/w.sh", "watch ok"),
    ], tool=tool, key="file_path")

# the real hook process end to end (JSON in, hookSpecificOutput out), and the tool-call cap (12 per turn)
for want, tool, inp, cwd in [
        ("allow", "Bash", {"command": "jq '.[] | .name' " + F}, "/tmp"),
        ("deny", "Bash", {"command": "jq -n '$ENV'"}, None),
        ("deny", "Bash", {"command": "git push"}, None),
        ("allow", "Read", {"file_path": f"{APP}/src/main.py"}, None),
        ("deny", "Read", {"file_path": f"{APP}/.env"}, None),
        ("deny", "Write", {"file_path": f"{APP}/src/main.py"}, None),
        ("deny", "NotATool", {}, None)]:
    d, u, r = hook_proc(tool, inp, cwd)
    check(d == want, f"[proc] want {want}: {tool} {inp}", f"{d}: {r}")
d, u, r = hook_proc("Grep", {"pattern": "MARK", "path": APP})
check(d == "allow" and u and "glob" in u, "[proc] Grep on app returns updatedInput with a glob", f"{d} {u} {r}")
turn = f"cap{next(_turn)}"
outs = []
for _ in range(14):
    r = subprocess.run([sys.executable, "-I", GUARD, "hook"], env=dict(ENVV, COPILOT_TURN=turn), capture_output=True,
                       text=True, timeout=60,
                       input=json.dumps({"tool_name": "Read", "tool_input": {"file_path": f"{APP}/data.json"}}))
    outs.append(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"])
check(outs[:12] == ["allow"] * 12 and outs[12:] == ["deny", "deny"], "[cap] 12 calls per turn then deny", str(outs))

shutil.rmtree(T, ignore_errors=True)
print(f"copilot-guard-cases: {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
