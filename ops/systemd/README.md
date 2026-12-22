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
