# systemd user drop-ins for baton

`tokenbaton-board-web.service.d/cpu-weight.conf` (`CPUWeight=500`, 2026-12-22): only for tokenbaton-board-web.service.

Install (restarts baton):

    install -Dm644 ops/systemd/tokenbaton-board-web.service.d/cpu-weight.conf ~/.config/systemd/user/tokenbaton-board-web.service.d/cpu-weight.conf
    systemctl --user daemon-reload && systemctl --user restart tokenbaton-board-web

Revert (restarts baton):

    rm ~/.config/systemd/user/tokenbaton-board-web.service.d/cpu-weight.conf
    systemctl --user daemon-reload && systemctl --user restart tokenbaton-board-web

Check: `cat /sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/tokenbaton-board-web.service/cpu.weight`

Limit: a weight only counts against siblings, here the other units in `app.slice`: services, the tmux server and, since
the server got a scope of its own (2026-12-22), the panes of the Claude sessions. `artac.slice` (1000), panes left over from
an older tmux server and Docker's containers (`system.slice`) are outside it: against those baton shares app.slice's weight.

`tmux-spawn-.scope.d/cpu-weight.conf` (`CPUWeight=20`) and `tokenbaton-tmux-server.scope.d/cpu-weight.conf`
(`CPUWeight=100`), 2026-12-22: the agent sessions and the tmux server, below baton's 500. tmux gives every pane a scope of
its own (`tmux-spawn-<uuid>.scope`), so a weight on the server's scope alone does nothing for the sessions; the first
directory is a prefix drop-in, which systemd applies to every pane, those running and those to come.

Install (restarts nothing, ends no session):

    for d in tmux-spawn-.scope.d tokenbaton-tmux-server.scope.d; do install -Dm644 ops/systemd/$d/cpu-weight.conf ~/.config/systemd/user/$d/cpu-weight.conf; done
    systemctl --user daemon-reload

Revert (restarts nothing, ends no session):

    rm ~/.config/systemd/user/{tmux-spawn-.scope.d,tokenbaton-tmux-server.scope.d}/cpu-weight.conf
    systemctl --user daemon-reload

Check: `systemctl --user show 'tmux-spawn-*.scope' tokenbaton-tmux-server.scope -p Id,CPUWeight`

No slice of its own for baton: next to the panes at 20 each it doesn't need one, and moving it takes a restart. It would only
help against the units outside `app.slice`, and of those `artac.slice` is meant to win.

`tokenbaton-board-web.service.d/stop.conf` (`KillMode=mixed`, 2026-12-22): a stop signals only baton, which lets its running
cards and copilot turns finish (at most 25 s, `TOKENBATON_STOP_S`) before what is left is killed. Without it systemd ends the
copilot's process and any tmux command a card is running in the same instant: nothing is lost (messages and updates come back
from `copilot/wakeq.json` after the start), but the turn is done over. Install (takes effect without a restart):

    install -Dm644 ops/systemd/tokenbaton-board-web.service.d/stop.conf ~/.config/systemd/user/tokenbaton-board-web.service.d/stop.conf
    systemctl --user daemon-reload

Revert: `rm` that file, then `systemctl --user daemon-reload`.

`batontests.slice` (`CPUWeight=5`, `IOWeight=5`, 2026-12-22): where `bin/tokenbaton-board-test` runs test servers, their
tmux servers and panes. At most 3 test servers run at once (`TOKENBATON_TEST_MAX`), counted across checkouts;
`tokenbaton-board-test slots` lists them. Without the file systemd makes the slice up with the default weight.

Install (restarts nothing; a slice already in use needs the daemon-reload to take the weight):

    install -Dm644 ops/systemd/batontests.slice ~/.config/systemd/user/batontests.slice
    systemctl --user daemon-reload

Revert (running tests go on, at the default weight):

    rm ~/.config/systemd/user/batontests.slice
    systemctl --user daemon-reload

Check: `cat /sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/batontests.slice/cpu.weight` (while a test runs)
