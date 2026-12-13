"""Builds mitsuami._mimi, the compiled module under mitsuami.raw.

cffi's out-of-line API mode: the module is compiled against the ABI's
headers in include/mitsuami/ (copied with the registry by
scripts/update-registry.sh), from the cdef and the source mitsuami-gen
writes into ffi/. It doesn't link libmitsuami: mitsuami.raw loads it.
"""

from pathlib import Path

from cffi import FFI

HERE = Path(__file__).parent
ROOT = HERE.parent

ffibuilder = FFI()
ffibuilder.cdef((HERE / "cdef.h").read_text(encoding="utf-8"))
ffibuilder.set_source(
    "mitsuami._mimi",
    (HERE / "source.c").read_text(encoding="utf-8"),
    include_dirs=[str(ROOT / "include")],
    # One module for every Python from 3.12: pyproject.toml tags the wheel.
    py_limited_api=True,
)

if __name__ == "__main__":
    ffibuilder.compile(tmpdir=str(ROOT / "build" / "ffi"), verbose=True)
