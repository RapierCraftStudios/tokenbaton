#!/usr/bin/env python3
"""'waiting on job' detection: a finished turn that only waits on the session's own CI run, check, background job or
monitor is not 'your move'.   python3 tests/job-state.py"""
import importlib.machinery, importlib.util, os, sys, tempfile, types

os.environ["TOKENBATON_HOME"] = tempfile.mkdtemp(prefix="baton-job-test-")
HERE = os.path.dirname(os.path.realpath(__file__))
L = importlib.machinery.SourceFileLoader("bw", os.path.join(HERE, "..", "bin", "tokenbaton-board-web"))
bw = importlib.util.module_from_spec(importlib.util.spec_from_loader("bw", L))
L.exec_module(bw)
fails = 0


def sess(text, foot="", state="idle"):
    return types.SimpleNamespace(id="%1", state=state, body=["● earlier work", ""] + [l for l in text.split("\n")], foot=foot)


def check(name, text, want, foot=""):
    global fails
    got = bw.job_reason(sess(text, foot))
    ok = bool(got) == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + (f"  (got {got!r})" if not ok or got else ""))


# waiting on its own job
check("status line after the reply (seen live)", "● Pushed the fix to branch demo-ci.\n  Waiting on the CI run to finish before merging.\n\n✻ Brewed for 10s · done 9:08 PM", True)
check("waiting for CI", "● Pushed the fix to #44080. Waiting for CI to finish; I'll report back when the checks pass.", True)
check("monitor armed", "● The monitor is running: it will wake me when the deploy lands.", True)
check("background run", "● Started the test suite in the background. I'll check the results once it finishes.", True)
check("once the batch completes", "● Lanes are going on marcode2. Once the batch completes I'll post the summary.", True)
check("footer shells only", "● Waiting on the e2e run before the next step.", True, foot="⏵⏵ bypass permissions on · 2 shells")
# your move: it asks or waits on the user
check("waits on the user (real %38 tail)", "● #44037 is not merged or deployed. Still waiting on you: the design:approved label on #44052, "
      "the merge method, and Go.", False)
check("question", "● CI is green. Should I merge it now?", False)
check("asks approval while CI runs", "● CI is running; once it passes, want me to deploy?", False)
check("plain finish", "● Done. All 24 tests pass and the branch is pushed.", False)
check("mentions CI but not waiting", "● Fixed the CI config and the build passes locally.", False)
check("wait phrase, no job, no background", "● I'll continue when you're back.", False)
# only idle sessions qualify
s = sess("● Waiting for CI to finish.")
s.state = "busy"
ok = bw.job_reason(s) == ""
fails += not ok
print(("ok   " if ok else "FAIL ") + "a working session is never 'waiting on job'")

print(f"\n{'all passed' if not fails else str(fails) + ' failed'}")
sys.exit(1 if fails else 0)
