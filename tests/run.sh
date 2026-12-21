#!/bin/sh
# Run after rebuilding the Flatpak. No desktop capture or LAN access.
set -eu
cd "$(dirname "$0")/.."
test -f build/flatpak/metadata || { echo 'Build the Flatpak first.' >&2; exit 1; }
for module in src/*.py; do
    cmp "$module" "build/flatpak/files/share/screenannex/screenannex/${module##*/}" || {
        echo 'Rebuild the Flatpak to include the latest code.' >&2
        exit 1
    }
done

# Use installed modules for integration and the same dependencies for unit tests.
flatpak build --runtime --unshare=network --filesystem="$PWD:ro" --build-dir="$PWD" \
    build/flatpak python3 -B -m unittest discover -s tests -v

run_isolated() {
    flatpak build --runtime --unshare=network --device=dri --env=PYTHONPATH=/app/share/screenannex \
        build/flatpak python3 -u - "$@"
}

run_isolated < tests/discovery.py
xvfb-run -a flatpak build --runtime --socket=x11 --share=ipc --unshare=network --device=dri \
    --env=GDK_BACKEND=x11 --env=GTK_A11Y=none --env=GSK_RENDERER=cairo \
    --env=PYTHONPATH=/app/share/screenannex build/flatpak python3 -u - < tests/gtk_smoke.py
run_isolated --software --width 1280 --height 720 --fps 60 < tests/loopback.py
if [ "${1:-}" = "--144" ]; then
    run_isolated < tests/variable_rate.py
    run_isolated --width 1920 --height 1080 --minimum-fps 142.56 < tests/loopback.py
    run_isolated --width 2560 --height 1440 --minimum-fps 142.56 < tests/loopback.py
fi
