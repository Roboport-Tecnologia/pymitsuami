#!/bin/sh
# The tests against an installed wheel, as a user has it: a new environment,
# the library in the wheel, and nothing of this checkout but the tests and
# what they use: the examples, the registry and the generator's reader of it.
#
#   tests/run-wheel.sh dist/mitsuami-<version>-<tags>.whl [pytest's arguments]
#
# A source package does as well (dist/mitsuami-<version>.tar.gz): it's compiled,
# and the library is the system's.
#
# On Windows, run it in Git Bash. On macOS and Windows, windows open on the
# desktop as it runs, and the clipboard's text is replaced. Keep the screen
# unlocked: a locked Mac takes four times as long, and locked Windows lets no
# program at the clipboard, whose test then fails. On Linux it needs a
# display's daemon (gtk4-broadwayd), the system's GTK, and a monospace font,
# which a bare container lacks: text is measured in it.
set -e
wheel="$(realpath "${1:?usage: $0 <wheel> [pytest arguments]}")"
shift
root="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"
broadway=
# `|| true`: under set -e, the killed daemon's status would end the trap.
trap '[ -z "$broadway" ] || { kill "$broadway"; wait "$broadway"; } 2>/dev/null || true
    rm -rf "$work"' EXIT

# A copy: setuptools builds in the folder it is given.
cp -r "$root/gen" "$work/gen"
uv venv --quiet --python "${PYTHON:-3.12}" "$work/venv"
uv pip install --quiet --python "$work/venv" "$wheel" "pytest>=9.2" "$work/gen"
# Windows (Git Bash) has it elsewhere.
python="$work/venv/bin/python"
[ -x "$python" ] || python="$work/venv/Scripts/python.exe"
mkdir "$work/checkout" "$work/runtime"
chmod 700 "$work/runtime"
cp -r "$root/tests" "$root/examples" "$root/registry" "$work/checkout/"
# Its settings, without the source tree they name.
printf '[pytest]\ntestpaths = tests\npythonpath = examples\n' >"$work/checkout/pytest.ini"
cd "$work/checkout"
# The wheel's own library and plug-ins, or the test says nothing.
unset MITSUAMI_LIBRARY MIMI_EXTENSION_PATH PYTHONPATH LD_LIBRARY_PATH

if [ "$(uname -s)" = Linux ]; then
    export XDG_RUNTIME_DIR="$work/runtime"
    gtk4-broadwayd --unixsocket "$work/runtime/http" :5 >"$work/log" 2>&1 &
    broadway=$!
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
        [ -S "$work/runtime/broadway6.socket" ] && break
        kill -0 "$broadway" 2>/dev/null || break
        sleep 0.25
    done
    [ -S "$work/runtime/broadway6.socket" ] || {
        cat "$work/log" >&2
        echo "gtk4-broadwayd didn't start" >&2
        exit 1
    }
    export GDK_BACKEND=broadway BROADWAY_DISPLAY=:5
    export MITSUAMI_BACKEND="${MITSUAMI_BACKEND:-gtk}"
    export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
fi
"$python" -c '
import mitsuami.raw as raw
print("library:", raw.library_path)
'
"$python" -m pytest "$@"
