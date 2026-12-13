# The compiled module (ffi/build.py). mitsuami.raw types what it holds.
from typing import Any

# A compiled module's ffi is the backend's, not cffi.FFI (the builder's).
from _cffi_backend import FFI

ffi: FFI
lib: Any
