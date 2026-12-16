"""--version needs no dist-info.

A stack's containers mount the qemu_tool directory alone, so the version
cannot come from importlib.metadata. It is a literal in _version.py, which
scripts/release.sh stamps with pyproject's.
"""

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "qemu" / "qemu-tool"


def pyproject_version() -> str:
    text = (REPO / "qemu" / "pyproject.toml").read_text()
    return re.search(r'^version = "(.*)"$', text, re.M).group(1)


class PackageVersion(unittest.TestCase):
    def test_the_literal_is_pyprojects_version(self):
        text = (PACKAGE / "_version.py").read_text()
        found = re.search(r'^__version__ = "(.*)"$', text, re.M)
        self.assertEqual(found.group(1), pyproject_version())

    def test_a_bare_copy_of_the_package_prints_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(PACKAGE, Path(tmp) / "qemu_tool",
                            ignore=shutil.ignore_patterns("__pycache__"))
            done = subprocess.run(
                [sys.executable, "-I", "-m", "qemu_tool", "--version"],
                cwd=tmp, env={"PYTHONPATH": tmp, "PATH": "/usr/bin:/bin"},
                capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), f"qemu-tool {pyproject_version()}")


if __name__ == "__main__":
    unittest.main()
