#!/usr/bin/env python3
"""A working session for the freeze tests: prints like Claude Code does while it works (a few lines at a time, a spinner
   line and a footer redrawn below them).   stream-pane.py <n> [lines per second, default 2]"""
import random, sys, time
n, rate = int(sys.argv[1]), float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
r, W, i, t0 = random.Random(n), 118, 0, time.time()
WORDS = "the migration ran on staging first and every table checked out against row counts while two indexes were rebuilt so the slow query on the usage page dropped from".split()
while True:
    i += 1
    k = r.random()
    line = f"\x1b[32m●\x1b[0m \x1b[1mBash\x1b[0m(npm test -- shard {i})" if k < .15 else f"  ⎿  \x1b[2m{i} passed ({r.randint(1, 900)} ms)\x1b[0m" if k < .4 else f"  see https://example.com/runs/{i}" if k < .45 else "  " + " ".join(r.choice(WORDS) for _ in range(r.randint(6, 16)))
    foot = ["", f"\x1b[35m✢ Working… ({int(time.time() - t0)}s · ↓ {i / 10:.1f}k tokens)\x1b[0m", "─" * W, "❯ ", "─" * W, "  account 1 · 5h 20% · 7d 41%", "  ⏵⏵ bypass permissions on · esc to interrupt"]
    sys.stdout.write("\r\x1b[J" + line[:W + 20] + "\n" + "\n".join(foot) + f"\x1b[{len(foot) - 1}A\r"); sys.stdout.flush()
    time.sleep(r.uniform(.5, 1.5) / rate)
