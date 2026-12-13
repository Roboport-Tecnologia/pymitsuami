# cffi's build hook takes its module from setup(): pyproject.toml has the
# rest.
from setuptools import setup

setup(cffi_modules=["ffi/build.py:ffibuilder"])
