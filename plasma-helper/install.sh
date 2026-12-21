#!/bin/sh
set -eu
name=io.github.joshjarm.ScreenAnnex.Plasma
target="$HOME/.local/libexec/screenannex/plasma_helper.py"
services="${XDG_DATA_HOME:-$HOME/.local/share}/dbus-1/services"
if [ "${1:-}" = --uninstall ]; then
    rm -f "$services/$name.service" "$target"
    exit 0
fi
test -x /usr/bin/kscreen-doctor
/usr/bin/python3 -c 'from gi.repository import Gio, GLib'
install -Dm755 "$(dirname "$0")/plasma_helper.py" "$target"
mkdir -p "$services"
printf '[D-BUS Service]\nName=%s\nExec="/usr/bin/python3" "%s"\n' "$name" "$target" > "$services/$name.service"
