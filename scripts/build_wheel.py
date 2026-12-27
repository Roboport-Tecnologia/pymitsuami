"""Builds a wheel with libmitsuami in it.

    uv run --group wheel scripts/build_wheel.py <folder> [--out dist]

<folder> has a libmitsuami build (../libmitsuami/target/release) or an
install's libraries (<prefix>/lib; on Windows <prefix>/bin). The library
goes in mitsuami/_lib, under the name the loader looks for, and its plug-ins
in mitsuami/_lib/mitsuami/extensions, where the library looks for them. The
licences of what the library contains go in mitsuami/_lib/licenses: a wheel
without them can't be built.

The platform's tool then checks what they link and tags the wheel for the
oldest system they run on:

- Linux: auditwheel. The toolkits stay the system's (SYSTEM below): GTK in
  the wheel would be a second one, without the desktop's theme, settings and
  input methods. Anything else that isn't the system's fails the build.
- macOS: delocate. AppKit is the system's.
- Windows: no tool. The DLL needs the system's, and the Visual C++ runtime,
  which Python itself needs and brings. WinUI is the Windows App Runtime's,
  installed on the system and loaded as an app starts.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# What GTK's library links, from the system: GTK 4 and libadwaita, and what
# comes with them. Qt isn't linked: the library loads its Kirigami shim, and
# Qt with it, only as an app starts on Kirigami.
SYSTEM = [
    "libadwaita-1.so.0",
    "libgtk-4.so.1",
    "libpango-1.0.so.0",
    "libcairo.so.2",
    "libgraphene-1.0.so.0",
    "libgio-2.0.so.0",
    "libgobject-2.0.so.0",
    "libglib-2.0.so.0",
]


# mitsuami's own, and the notices of the Rust crates in the library.
LICENSES = ["LICENSE-MIT", "LICENSE-APACHE", "THIRD-PARTY-NOTICES.txt"]


def api_major() -> str:
    """The major of the C API the bindings are generated for."""
    header = (ROOT / "include/mitsuami/mitsuami.h").read_text(encoding="utf-8")
    found = re.search(r"MIMI_CURRENT_API_VERSION\s+MIMI_MAKE_VERSION\((\d+)", header)
    if found is None:
        sys.exit("mitsuami.h doesn't say its API version")
    return str(found[1])


def names(major: str) -> tuple[list[str], str, str]:
    """The library's file names, best first, the one it's bundled as, and
    the pattern of a plug-in's."""
    if sys.platform == "win32":
        return ["mitsuami.dll"], "mitsuami.dll", "mitsuami_*.dll"
    if sys.platform == "darwin":
        name = f"libmitsuami.{major}.dylib"
        return [name, "libmitsuami.dylib"], name, "libmitsuami_*.dylib"
    name = f"libmitsuami.so.{major}"
    return [name, "libmitsuami.so"], name, "libmitsuami_*.so"


def stage(folder: Path, bundle: Path) -> None:
    """Lays out mitsuami/_lib as an install lays out its libraries."""
    found, name, pattern = names(api_major())
    library = next((folder / n for n in found if (folder / n).is_file()), None)
    if library is None:
        sys.exit(f"no {' or '.join(found)} in {folder}")
    shutil.copy(library, bundle / name)
    # An install has the plug-ins in their folder, a build beside the library.
    installed = folder / "mitsuami" / "extensions"
    extras = pattern.replace("*", "extras")
    source = installed if installed.is_dir() else folder
    if not (source / extras).is_file():
        sys.exit(f"no {extras} in {source}: build libmitsuami with its extras")
    extensions = bundle / "mitsuami" / "extensions"
    extensions.mkdir(parents=True)
    shutil.copy(source / extras, extensions / extras)
    # An install's, else the checkout's whose target/<profile> this is.
    places = [folder.parent / "share/licenses/mitsuami", folder.parent.parent]
    licenses = next(
        (p for p in places if all((p / n).is_file() for n in LICENSES)), None
    )
    if licenses is None:
        sys.exit(
            f"no {', '.join(LICENSES)} in {' or '.join(str(p) for p in places)}: "
            "the library's crates ask for their notices"
        )
    (bundle / "licenses").mkdir()
    for name in LICENSES:
        shutil.copy(licenses / name, bundle / "licenses" / name)


def run(*command: str | Path, **env: str) -> None:
    subprocess.run(command, check=True, cwd=ROOT, env={**os.environ, **env})


def repair(wheel: Path, out: Path) -> None:
    """Checks what the wheel links, and tags it for where it runs."""
    if sys.platform == "linux":
        excluded = [f"--exclude={name}" for name in SYSTEM]
        run("auditwheel", "repair", *excluded, "--wheel-dir", out, wheel)
    elif sys.platform == "darwin":
        run("delocate-wheel", "--wheel-dir", out, wheel)
    else:
        shutil.copy(wheel, out)


def check_architectures(contents: zipfile.ZipFile) -> None:
    """The module is Python's architecture and the library Cargo's: a Mac may
    have an Intel Python that uv prefers, and delocate doesn't say."""
    found: dict[str, frozenset[str]] = {}
    with tempfile.TemporaryDirectory() as work:
        for name in contents.namelist():
            if name.endswith((".so", ".dylib")):
                file = contents.extract(name, work)
                archs = subprocess.check_output(["lipo", "-archs", file], text=True)
                found[name] = frozenset(archs.split())
    if len(set(found.values())) != 1:
        listed = "; ".join(f"{n}: {' '.join(sorted(a))}" for n, a in found.items())
        sys.exit(
            f"the wheel's files are for different architectures ({listed}): choose "
            "the Python with UV_PYTHON, as cpython-3.12-macos-aarch64-none"
        )


def check(wheel: Path) -> None:
    """The tools add what they find missing: a wheel must have only ours."""
    with zipfile.ZipFile(wheel) as contents:
        grafted = [
            n
            for n in contents.namelist()
            if n.startswith("mitsuami.libs/") or "/.dylibs/" in n
        ]
        if sys.platform == "darwin":
            check_architectures(contents)
    if grafted:
        wheel.unlink()
        sys.exit(f"libraries that aren't mitsuami's were added: {', '.join(grafted)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Builds a wheel with libmitsuami.")
    parser.add_argument("folder")
    parser.add_argument("--out", default=str(ROOT / "dist"))
    args = parser.parse_args()
    source, out = Path(str(args.folder)).resolve(), Path(str(args.out)).resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        bundle, plain, repaired = (Path(work, n) for n in ("lib", "plain", "repaired"))
        for folder in (bundle, plain, repaired):
            folder.mkdir()
        stage(source, bundle)
        run("uv", "build", "--wheel", "--out-dir", plain, MITSUAMI_BUNDLE=str(bundle))
        repair(next(plain.glob("*.whl")), repaired)
        wheel = next(repaired.glob("*.whl"))
        check(wheel)
        shutil.copy(wheel, out)
    print(out / wheel.name)


if __name__ == "__main__":
    main()
