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

# A runtime folder of its own for each run, as run.sh's: the compositor's
# socket is the only one there, so runs side by side can't take each other's.
runtime="$(mktemp -d)"
sway=
# `|| true`: under set -e, the killed compositor's status would end the trap.
trap '[ -z "$sway" ] || { kill "$sway"; wait "$sway"; } 2>/dev/null || true
    rm -rf "$runtime"' EXIT
export XDG_RUNTIME_DIR="$runtime"
: > "$runtime/config"
WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WAYLAND_DISPLAY= \
    sway -c "$runtime/config" >"$runtime/log" 2>&1 &
sway=$!
display=
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    display="$(ls "$runtime" | grep -E '^wayland-[0-9]+$' | head -n 1)"
    [ -n "$display" ] && break
    kill -0 "$sway" 2>/dev/null || break
    sleep 0.25
done
[ -n "$display" ] || { cat "$runtime/log" >&2; echo "headless sway didn't start" >&2; exit 1; }
export GDK_BACKEND=wayland WAYLAND_DISPLAY="$display"
# A library with both of Linux's toolkits (libmitsuami's default since
# e1f253c) would choose Kirigami in a KDE session: GTK, on this display,
# unless the run asks for another.
export MITSUAMI_BACKEND="${MITSUAMI_BACKEND:-gtk}"
unset DISPLAY
[ $# -gt 0 ] || set -- tests/test_surface.py
timeout 300 uv run pytest "$@"
