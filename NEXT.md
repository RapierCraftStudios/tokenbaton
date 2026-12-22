# Background CPU: where this stands (22 Dec 2026)

Done, tested and on main: c8f01ce. It is not live until the batched deploy (it changes bin/tokenbaton-board-web, so it needs the restart).

## Found (10-minute trace before the change, 4 cores fully busy: 2409 of 2409 CPU-s)
- baton's test servers 484 CPU-s, the live server 209, agent sessions 243 and what they run about 220.
- `gh pr list --limit 1000` and `forgedock stats` were baton's own: each finished fetch rebuilt the Work view, which queued
  the next, with no page open, in every test server too. Up to 8 test servers ran at once.
- An idle test server's first minute: 8.5 CPU-s with the old code, 3.7 with the new.
- Second trace, 14:31 to 14:41, change on main but not live. The box was still full (2413 CPU-s). Side by side, idle for the
  same 10 minutes: a test server with the old code 42.4 CPU-s, with the new 11.7. Part of that gap may be the new one's low
  CPU weight; it still did its rounds (3128 process starts against 3689).
- Whole box, before and after: test servers 484 and 234, live server 209 and 167. NOT an effect of the change: neither the
  live server nor other sessions' test servers ran it yet, and what sessions were doing differed.

## Left
1. After the deploy, repeat the trace. `ops/cputrace/trace.sh after-live 600`, then `ops/cputrace/analyse.py after-live`
   (needs sudo and gcc; writes to ops/raw, which holds private command lines: never commit it).
2. Test servers started from checkouts older than c8f01ce ignore the limit and the slice: those worktrees need a rebase.
3. Not done: the live baton only outranks other services in app.slice. Each session's tmux scope has the same weight as all
   of app.slice, so sessions can still starve it. Giving baton a slice of its own (as artac.slice does, weight 1000) would
   fix that; it needs a baton restart and the owner's yes.
4. GitHub tiles still call gh directly (ETag requests, only while a tile is open), outside the shared cache.

The slice file is installed on the dev box (~/.config/systemd/user/batontests.slice); revert lines in ops/systemd/README.md.
Raw traces and the list of other projects' CPU are only on the dev box: ~/reports/baton-background-cpu-2026-12-22/.
