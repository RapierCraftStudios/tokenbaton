#!/usr/bin/env bash
# The page baseline outside baton itself. Run it from the live checkout, again after bin/tokenbaton-reports,
# bin/pagebase.py or bin/page/page.css changed.
#   bin/page/install.sh files      put page.css and template.html in ~/reports/_page/ (new pages link ../_page/page.css)
#   bin/page/install.sh server     make reports-http.service serve with bin/tokenbaton-reports: a drop-in that keeps the
#                                  unit's own port, address and folder. Taken back by itself if the server doesn't answer
#   bin/page/install.sh remove     the report server as it was before (removes the drop-in)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
serve=$(cd "$here/.." && pwd)/tokenbaton-reports
reports=${TOKENBATON_REPORTS:-$HOME/reports}
unit=reports-http.service
base=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$unit
drop=$base.d/baseline.conf

restart() { systemctl --user daemon-reload; systemctl --user restart "$unit"; }
case "${1:-}" in
  files)
    mkdir -p "$reports/_page"
    for f in page.css template.html; do cp "$here/$f" "$reports/_page/.$f.new"; mv "$reports/_page/.$f.new" "$reports/_page/$f"; done
    echo "installed $reports/_page/page.css and template.html" ;;
  server)
    line=$(grep -m1 '^ExecStart=.* -m http\.server ' "$base") || { echo "$base does not run python's http.server: nothing changed" >&2; exit 1; }
    args=${line#* -m http.server }
    read -r port _ bind _ <<< "$args"
    [[ "$port" =~ ^[0-9]+$ && "$args" == "$port --bind $bind --directory "* ]] || { echo "can't read port and address from: $line" >&2; exit 1; }
    mkdir -p "$base.d"
    printf '[Service]\nExecStart=\n%s\n' "${line/-m http.server/$serve}" > "$drop"
    restart
    for _ in $(seq 20); do curl -sf -o /dev/null --max-time 5 "http://$bind:$port/" && { echo "$unit serves with $serve"; exit 0; }; sleep 0.5; done
    rm -f "$drop"; restart
    echo "it did not answer on http://$bind:$port/: taken back" >&2; exit 1 ;;
  remove) rm -f "$drop"; restart; echo "$unit is as it was" ;;
  *) sed -n 2,8p "$0"; exit 2 ;;
esac
