"""mitsuami-gen: writes the binding's generated files from the registry.

    mitsuami-gen            regenerate, in this repository
    mitsuami-gen --check    fail if a generated file is stale

Run from the repository's root (or give --root). The registry is
registry/mimi.xml with the fragments beside it, and the headers
include/mitsuami/, both as scripts/update-registry.sh copies them.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import cffi_writer, raw_writer
from .api_writer import ApiWriter
from .extension_writer import ExtensionWriter, module_name
from .registry import Registry


def _ruff(args: list[str], text: str, filename: Path, root: Path) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "ruff", *args, "--stdin-filename", str(filename), "-"],
        input=text,
        capture_output=True,
        text=True,
        cwd=root,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"ruff couldn't format {filename}:\n{result.stderr}")
    return result.stdout


def _format_python(text: str, filename: Path, root: Path) -> str:
    """Imports sorted and ruff's format, with the project's settings: what's
    committed is what the hooks would leave."""
    text = _ruff(["check", "--select", "I", "--fix", "--quiet"], text, filename, root)
    return _ruff(["format"], text, filename, root)


def _headers(root: Path) -> list[str]:
    folder = root / "include" / "mitsuami"
    names = sorted(p.name for p in folder.glob("mitsuami_*.h"))
    return ["mitsuami.h", *names]


def generate(root: Path) -> dict[Path, str]:
    registry_dir = root / "registry"
    registry = Registry.load(
        registry_dir / "mimi.xml", sorted(registry_dir.glob("mimi_*.xml"))
    )
    package = root / "src" / "mitsuami"
    raw = package / "raw"
    api = ApiWriter(registry)
    files = {
        root / "ffi" / "cdef.h": cffi_writer.write_cdef(registry),
        root / "ffi" / "source.c": cffi_writer.write_source(registry, _headers(root)),
        raw / "_api.py": raw_writer.write_api(registry),
        raw / "_api.pyi": raw_writer.write_stub(registry),
        package / "_enums.py": api.write_enums(),
        package / "_nodes.py": api.write_nodes(),
    }
    for extension in registry.extensions:
        module = ExtensionWriter(api, extension).write()
        if module is not None:
            files[package / f"{module_name(extension)}.py"] = module
    return {
        path: _format_python(text, path, root)
        if path.suffix in (".py", ".pyi")
        else text
        for path, text in files.items()
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mitsuami-gen", description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--check",
        action="store_true",
        help="write nothing; fail if a generated file differs",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not (root / "registry" / "mimi.xml").is_file():
        parser.error(f"no registry/mimi.xml in {root}")

    stale: list[Path] = []
    for path, text in generate(root).items():
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old == text:
            continue
        stale.append(path)
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    if args.check and stale:
        for path in stale:
            print(f"stale: {path.relative_to(root)}", file=sys.stderr)
        print("run mitsuami-gen to regenerate them", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
