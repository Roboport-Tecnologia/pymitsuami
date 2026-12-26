#!/bin/sh
# The binding's tests: the generated files are fresh, the code is formatted,
# linted and type-checked, the module builds, and pytest passes. On Linux the
# tests run on a private Broadway display (GTK's in-memory one), so nothing
# opens on the desktop.
#
#   MITSUAMI_LIBRARY=/path/to/libmitsuami.so tests/run.sh [pytest's arguments]
#
# Without MITSUAMI_LIBRARY, the installed libmitsuami.so.1 is used. The
# tests' library is Linux's gtk-kde one, which links GTK and not Qt and
# loads its Kirigami shim as an app starts on it, with its extras plug-in
# and the headers and registry (libmitsuami-files), in libmitsuami:
#   cargo build --release -p libmitsuami -p libmitsuami-files \
#       -p mitsuami-extras-ffi --no-default-features --features extras,gtk-kde
# GTK is asked for; MITSUAMI_BACKEND=kirigami QT_QPA_PLATFORM=offscreen runs
# the suite on Kirigami instead.
set -e
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"

uv run --package mitsuami-gen mitsuami-gen --check
# The module is compiled from what the generator wrote: build it again.
uv sync --quiet --reinstall-package mitsuami
uv run ruff format --check .
uv run ruff check .
uv run ty check

# A build's plug-ins (libmitsuami_extras) sit beside its library, where an
# install puts them in mitsuami/extensions: the library looks there itself.
if [ -n "$MITSUAMI_LIBRARY" ] && [ -z "$MIMI_EXTENSION_PATH" ]; then
    built="$(dirname "$MITSUAMI_LIBRARY")"
    if ls "$built"/*mitsuami_extras* >/dev/null 2>&1; then
        export MIMI_EXTENSION_PATH="$built"
    fi
fi

if [ "$(uname -s)" = Linux ]; then
    # A runtime folder of its own for each run, where Broadway puts its
    # socket. In the user's, a second daemon on a display another run holds
    # (this project's or another's) replaces that run's socket and deletes it
    # as it quits. Its HTTP side is a socket there too: it takes no port.
    runtime="$(mktemp -d)"
    broadway=
    # `|| true`: under set -e, the killed daemon's status would end the trap.
    trap '[ -z "$broadway" ] || { kill "$broadway"; wait "$broadway"; } 2>/dev/null || true
        rm -rf "$runtime"' EXIT
    export XDG_RUNTIME_DIR="$runtime"
    gtk4-broadwayd --unixsocket "$runtime/http" :5 >"$runtime/log" 2>&1 &
    broadway=$!
    # Display :5's socket is broadway6.socket.
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
        [ -S "$runtime/broadway6.socket" ] && break
        kill -0 "$broadway" 2>/dev/null || break
        sleep 0.25
    done
    [ -S "$runtime/broadway6.socket" ] || {
        cat "$runtime/log" >&2
        echo "gtk4-broadwayd didn't start" >&2
        exit 1
    }
    export GDK_BACKEND=broadway BROADWAY_DISPLAY=:5
    # A library with both of Linux's toolkits (libmitsuami's default since
    # e1f253c) would choose Kirigami in a KDE session: GTK, on this display,
    # unless the run asks for another.
    export MITSUAMI_BACKEND="${MITSUAMI_BACKEND:-gtk}"
    # Qt, where a test starts it (the other toolkit, in a new process), is
    # offscreen too: nothing opens on the desktop.
    export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
fi
# A test that hangs ends the run. macOS has no timeout(1).
if command -v timeout >/dev/null; then
    timeout 300 uv run pytest "$@"
else
    uv run pytest "$@"
fi
