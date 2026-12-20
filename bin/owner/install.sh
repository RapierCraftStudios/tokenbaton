#!/usr/bin/env bash
# Install, enable and start tokenbaton-owner-keeper.service (user unit): the in-memory keeper of paired owner devices.
# It changes nothing by itself: owner pairing stays off until root creates /etc/tokenbaton/owner-pairing.
#   bin/owner/install.sh            install + enable + start the keeper, then print the state
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin=$(cd "$here/.." && pwd)/tokenbaton-owner
dst=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
mkdir -p "$dst"
sed -e "s|^ExecStart=.*|ExecStart=$bin keeper|" "$here/tokenbaton-owner-keeper.service" >"$dst/tokenbaton-owner-keeper.service.new"
mv "$dst/tokenbaton-owner-keeper.service.new" "$dst/tokenbaton-owner-keeper.service"
systemctl --user daemon-reload
systemctl --user enable --now tokenbaton-owner-keeper.service
for _ in $(seq 20); do "$bin" status >/dev/null 2>&1 && break; sleep 0.2; done
"$bin" status
