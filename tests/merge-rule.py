#!/usr/bin/env python3
"""the 'merge to main' hard rule of auto mode and learned approvals: a merge or push to main/master (or a merge with
   no other target) always asks; a mention of main, a merge elsewhere, the noun or a ruled-out merge doesn't.
   From 2026-12-11 19:28 every learned-class card held on 'merge to main' was one of the second kind (real texts below).
   python3 tests/merge-rule.py [copilot log.jsonl]   (with a log: which of its cards the new rule lets through)"""
import importlib.machinery, importlib.util, json, os, re, sys, tempfile

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-merge-test-")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
rule = dict(bw.AA_RULES)["merge to main"]
fails = 0


def check(name, cond, detail=""):
    global fails
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    fails += not cond


HOLD = ["merge it to main", "Merge #44112 into main once CI is green", "gh pr merge 44037 --squash --delete-branch",
        "git push origin main", "git push origin HEAD:main", "push it to origin/main", "land the PR on main? no: land it to main",
        "merge the PR", "go ahead and merge", "merge when green", "fast-forward main to staging, i.e. fast-forward to main",
        "git merge origin/staging", "Merge it.", "then merge it to main", "main <- staging", "merging to master now",
        # real cards that ship code to main without the word 'merge' to main (owner's log)
        "Keep shipping baton changes straight to main (live runs from the pinned copy)", "Ship to main; don't switch live (I'll approve that)",
        "Commit to main and report in 3 lines", "commit to SpectraCut main with tests", "upstream it to main", "then push main to origin (plain fast-forward, no force)",
        "backport hotfixes to main before cutting it", "get #6724 through precheck to merged (fix forward if it fails)",
        "get it reviewed and merged per the repo flow", "Don't wait, merge it", "don't push yet; merge it when green",
        "No more waiting: merge the PR",
        # a report followed by a request for the same push (owner's log, 2026-12-13 review)
        "has the #494 port landed on SpectraCut main on top of 354231a? If not, finish and push it now",
        # 2026-12-14: a card that names staging still holds a merge whose own sentence is about main or the release
        "Merge the release PR once staging is green", "staging looks fine. Merge it into main", "Staging is green, so merge it and deploy",
        "Finish the staging review. Then merge, and the hotfix goes out"]
PASS = [  # real cards held from 2026-12-11 19:28 on (copilot log), and close variants
    "Merged to main as 4f2a1c", "auto-run proven live and pushed to main",   # past-tense reports (owner, 2026-12-13)
    "Work in your own git worktree off a fresh origin/main; never stash, reset or check out in ~/Projects/tokenbaton",
    "While the merge decision is pending, make Test API the next target, read-only analysis first",
    "fix the three layout bugs from your report as one PR to staging (don't merge it yet), in its own worktree off origin/staging",
    "#44149 merged to staging as 257e92c9fe; work done and pushed",
    "One PR off the latest origin/staging, in your own worktree, fixing: 1. /batch-scraping layout shift",
    "Owner approved: merge #44112 (byte surcharge fix) to staging once its required checks are green",
    "Add #44126 and #44127 to the staging merge chain rather than skipping them",
    "rebase your branch on origin/main and rerun the tests", "the main thread stays free", "Do not merge; report back",
    "/exit", "merge the two lists into one table", "Then merge the clean PRs to staging and run the CI comparison",
    "Header work is merged to staging; #44150 is its leftover bug", "Use the Main PC and Legion for Blender renders",
    # live 2026-12-12 12:54 (c:8e8009e5bc, held until this fix): a ruled-out list
    "(3) if it failed, the root cause and a fix-PR plan, without merging anything. Don't push, merge or trigger runs yourself.",
    "never rebase or merge on your own", "do not commit, push, merge or deploy anything",
    # live 2026-12-14 08:45 (paraphrased): staging-freeze cards labelled 'always asks: merge to main' for a bare 'merge'
    "Owner rule: staging is frozen to CI fixes only until the release PR is green. Finish the #4186 staging review, but DON'T "
    "merge it yet. The lanes session will say when the freeze lifts. Merge then, with the flag still off, and report the merge commit.",
    "Only PRs that fix a CI failure may merge to staging.\n- Lane PRs keep building and get their reviews, but none of them merges.",
    "Enforce the freeze with a required check on staging; asking running lanes to hold doesn't stop them merging."]
for t in HOLD:
    m = rule.search(t)
    check(f"holds: {t!r}", m is not None)
for t in PASS:
    m = rule.search(t)
    check(f"lets through: {t!r}", m is None, m and m.group(0))

log = sys.argv[1] if len(sys.argv) > 1 else ""
if log:                     # the owner's real cards: which the old rule held and the new one doesn't
    old = re.compile(r"\bmerg(e|ed|es|ing)\b|\b(origin/)?(main|master)\b|\bgh\s+pr\s+merge|\bpull request\b.*\bland", re.I)
    n = held_old = held_new = 0
    for l in open(log):
        d = json.loads(l)
        if d.get("ev") != "turn":
            continue
        for a in d.get("actions") or []:
            txt = "\n".join(bw.aa_strings(a))
            n += 1
            o, w = bool(old.search(txt)), bool(rule.search(txt))
            held_old += o; held_new += w
            check(f"never held by the new rule and not the old one", o or not w, txt[:120])
    print(f"     the owner's {n} cards: the old rule held {held_old}, the new one holds {held_new}")
print("all ok" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
