#!/bin/sh
# The tests on a compositor: a private headless sway, for what Broadway
# can't show (GPU surfaces). Nothing opens on the desktop.
#
#   MITSUAMI_LIBRARY=/path/to/libmitsuami.so tests/run-wayland.sh [pytest's arguments]
#
# Without arguments, the GPU surface tests. The showcase's GPU page also
# renders, with wgpu-py, after `uv sync --group showcase`.
set -e
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"

if [ -n "$MITSUAMI_LIBRARY" ] && [ -z "$MIMI_EXTENSION_PATH" ]; then
    built="$(dirname "$MITSUAMI_LIBRARY")"
    if ls "$built"/*mitsuami_extras* >/dev/null 2>&1; then
        export MIMI_EXTENSION_PATH="$built"
    fi
fi

runtime="${XDG_RUNTIME_DIR:?sway needs XDG_RUNTIME_DIR}"
work="$(mktemp -d)"
: > "$work/config"
before="$(ls "$runtime" | grep -E '^wayland-[0-9]+$' || true)"
WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WAYLAND_DISPLAY= \
    sway -c "$work/config" >"$work/log" 2>&1 &
sway=$!
trap 'kill $sway 2>/dev/null; rm -rf "$work"' EXIT
# Its socket is the one that wasn't there before.
display=
for _ in 1 2 3 4 5 6 7 8 9 10; do
    sleep 0.5
    display="$(ls "$runtime" | grep -E '^wayland-[0-9]+$' | grep -vxF "$before" | head -n 1)"
    [ -n "$display" ] && break
done
[ -n "$display" ] || { cat "$work/log" >&2; echo "headless sway didn't start" >&2; exit 1; }
export GDK_BACKEND=wayland WAYLAND_DISPLAY="$display"
# A library with both of Linux's toolkits (libmitsuami's default since
# e1f253c) would choose Kirigami in a KDE session: GTK, on this display,
# unless the run asks for another.
export MITSUAMI_BACKEND="${MITSUAMI_BACKEND:-gtk}"
unset DISPLAY
[ $# -gt 0 ] || set -- tests/test_surface.py
timeout 300 uv run pytest "$@"
