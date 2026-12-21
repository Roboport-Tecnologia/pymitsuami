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
    # Broadway serves its display over HTTP, without a password: only to
    # this machine. A display another run holds makes the daemon quit, so
    # the next one is tried.
    broadway=
    for n in 0 1 2 3 4 5 6 7 8; do
        display=:$((110 + ($$ + n) % 9))
        gtk4-broadwayd --address 127.0.0.1 "$display" >/dev/null 2>&1 &
        broadway=$!
        sleep 1
        kill -0 "$broadway" 2>/dev/null && break
        broadway=
    done
    [ -n "$broadway" ] || { echo "gtk4-broadwayd didn't start on :110 to :118" >&2; exit 1; }
    trap 'kill $broadway 2>/dev/null' EXIT
    export GDK_BACKEND=broadway BROADWAY_DISPLAY="$display"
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
