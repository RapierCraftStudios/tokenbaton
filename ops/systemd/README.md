# systemd user drop-ins for baton

`tokenbaton-board-web.service.d/cpu-weight.conf` (`CPUWeight=500`, 2026-12-22): only for tokenbaton-board-web.service.

Install (restarts baton):

    install -Dm644 ops/systemd/tokenbaton-board-web.service.d/cpu-weight.conf ~/.config/systemd/user/tokenbaton-board-web.service.d/cpu-weight.conf
    systemctl --user daemon-reload && systemctl --user restart tokenbaton-board-web

Revert (restarts baton):

    rm ~/.config/systemd/user/tokenbaton-board-web.service.d/cpu-weight.conf
    systemctl --user daemon-reload && systemctl --user restart tokenbaton-board-web

Check: `cat /sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/tokenbaton-board-web.service/cpu.weight`

Limit: a weight only counts against siblings, here the other services in `app.slice`. The tmux scopes the Claude sessions
run in are siblings of `app.slice` itself, and Docker's containers are under `system.slice`: against those baton still
shares app.slice's own default weight.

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
