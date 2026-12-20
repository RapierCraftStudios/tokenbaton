#!/usr/bin/env bash
# Install and enable tokenbaton-tmux.service (user unit). It never starts a second tmux server: with a server already
# on the default socket, enabling + starting the unit only marks it active and leaves that server alone.
#   bin/tmux/install.sh           install, enable, start (a no-op when tmux already runs)
#   bin/tmux/install.sh --check   only report lingering, KillUserProcesses and where the running server lives
set -u
here=$(cd "$(dirname "$0")" && pwd)
dst=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
need_root=0

linger=$(loginctl show-user "$(id -u)" -p Linger --value 2>/dev/null)
if [ "$linger" = yes ]; then echo "lingering: on (the user manager outlives every logout)"
else
    echo "lingering: OFF. The owner must run (root):  sudo loginctl enable-linger $(id -un)"; need_root=1
fi
kup=$(busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager KillUserProcesses 2>/dev/null | awk '{print $2}')
if [ "$kup" = false ]; then echo "logind KillUserProcesses: no"
else
    echo "logind KillUserProcesses: ${kup:-unknown}. Units of the user manager are not affected by it, but to be sure the owner can run (root):"
    echo "  printf '[Login]\nKillUserProcesses=no\n' | sudo tee /etc/systemd/logind.conf.d/90-keep-user-processes.conf"
fi

if [ "${1:-}" != --check ]; then
    mkdir -p "$dst"
    bin=$(cd "$here/.." && pwd)/tokenbaton-tmux
    sed -e "s|^ExecStart=.*|ExecStart=$bin start|" \
        ${TOKENBATON_HOME:+-e "s|^\[Service\]|[Service]\nEnvironment=TOKENBATON_HOME=$TOKENBATON_HOME|"} \
        "$here/tokenbaton-tmux.service" >"$dst/tokenbaton-tmux.service.new" &&
        mv "$dst/tokenbaton-tmux.service.new" "$dst/tokenbaton-tmux.service"
    echo "installed $dst/tokenbaton-tmux.service (ExecStart=$bin start)"
    systemctl --user daemon-reload
    systemctl --user enable tokenbaton-tmux.service
    systemctl --user start tokenbaton-tmux.service       # no-op on a running server: see tokenbaton-tmux start
    systemctl --user --no-pager status tokenbaton-tmux.service | sed -n '1,4p'
fi
"$here/../tokenbaton-tmux" status
st=$?
[ $st = 2 ] && echo "The running server stays exposed until it is next started fresh: at the next reboot, or a planned
restart (end every session, tmux kill-server, then: systemctl --user restart tokenbaton-tmux)."
exit $need_root
