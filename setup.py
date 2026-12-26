"""What pyproject.toml can't say: cffi's module, and the library a wheel
bundles.

MITSUAMI_BUNDLE names a folder whose content goes in mitsuami/_lib, where
the loader looks first. scripts/build_wheel.py sets it; without it (an
editable install, a distribution's package) none is bundled and the
system's library is used.
"""

import os
import shutil
from pathlib import Path
from typing import override

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildPy(build_py):
    @override
    def run(self) -> None:
        super().run()
        if self.editable_mode:
            return
        bundled = Path(self.build_lib, "mitsuami", "_lib")
        # setuptools keeps build/ between builds: an earlier one's library
        # would go in this wheel.
        shutil.rmtree(bundled, ignore_errors=True)
        bundle = os.environ.get("MITSUAMI_BUNDLE")
        if bundle is not None and bundle != "":
            shutil.copytree(bundle, bundled)


# cffi's build hook takes its module from setup().
setup(cffi_modules=["ffi/build.py:ffibuilder"], cmdclass={"build_py": BuildPy})
