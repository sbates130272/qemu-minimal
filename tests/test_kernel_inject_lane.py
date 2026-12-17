#!/usr/bin/env python3
"""The kernel inject lane: by dispatch only, and its kernel is the pin's.

qemu-minimal-kernel-inject-test.yml boots a guest on a kernel a fleet file
names, which is quick-start's kernel-only run of vm-rocm-golden.yml. These
tests hold the lane's overlay to the playbook's pin, so the pin has no
second copy, and the lane to never running on a pull request or a push.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PKG = REPO / "qemu" / "qemu-tool"
spec = importlib.util.spec_from_file_location(
    "qemu_tool", PKG / "__init__.py", submodule_search_locations=[str(PKG)])
sys.modules.setdefault("qemu_tool", importlib.util.module_from_spec(spec))
spec.loader.exec_module(sys.modules["qemu_tool"])

from qemu_tool import config  # noqa: E402
from qemu_tool.fleet_xml import FleetXml  # noqa: E402

SCRIPT = REPO / "scripts" / "kernel-inject-overlay.py"
PINNED = REPO / "qemu" / "bake" / "rocm-golden-dma-buf.xml"
WORKFLOW = REPO / ".github/workflows/qemu-minimal-kernel-inject-test.yml"
SHA = "ab" * 32  # pre-commit: ignore


def _yaml(path: Path):
    import yaml
    return yaml.safe_load(path.read_text())


class Overlay(unittest.TestCase):

    def _run(self, **env):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name) / "overlay.xml"
        clean = {k: v for k, v in os.environ.items()
                 if not k.startswith("KERNEL_")}
        done = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(PINNED), str(out)],
            env={**clean, **env}, capture_output=True, text=True)
        return done, out

    def test_with_no_input_the_kernel_is_the_dma_buf_images(self):
        """Read out of the image's settings file, so the pin has one copy:
        an artifact by digest, which the published image does not have."""
        done, out = self._run()
        self.assertEqual(done.returncode, 0, done.stderr)
        pin = FleetXml.parse(PINNED)
        fleet = FleetXml.parse(out)
        self.assertEqual(fleet.bake_kernel_release, pin.bake_kernel_release)
        self.assertEqual(fleet.bake_kernel_ref, pin.bake_kernel_ref)
        self.assertRegex(fleet.bake_kernel_ref, r"@sha256:[0-9a-f]{64}$")
        self.assertEqual(fleet.bake_kernel_url, "")
        self.assertEqual(fleet.bake_kernel_sha256, "")
        self.assertEqual(fleet.count, 1)
        self.assertIn(f"WANT_RELEASE={pin.bake_kernel_release}\n",
                      done.stdout)
        self.assertIn("WEAK_FORM=no\n", done.stdout)

    def test_the_overlay_names_a_kernel_the_tool_accepts(self):
        done, out = self._run()
        fleet = FleetXml.parse(out)
        self.assertIsNone(config.kernel_problem(
            fleet.bake_kernel_url, fleet.bake_kernel_sha256,
            fleet.bake_kernel_debs, fleet.bake_kernel_release,
            fleet.bake_kernel_ref))

    def test_three_inputs_name_another_kernel(self):
        done, out = self._run(KERNEL_URL="https://example.org/k.tar",
                              KERNEL_SHA256=SHA,
                              KERNEL_RELEASE="7.2.6-other")
        self.assertEqual(done.returncode, 0, done.stderr)
        fleet = FleetXml.parse(out)
        self.assertEqual(fleet.bake_kernel_release, "7.2.6-other")
        self.assertEqual(fleet.bake_kernel_url, "https://example.org/k.tar")
        self.assertEqual(fleet.bake_kernel_ref, "")
        self.assertIn("WEAK_FORM=no\n", done.stdout)

    def test_some_inputs_and_not_all_are_refused(self):
        done, out = self._run(KERNEL_URL="https://example.org/k.tar")
        self.assertEqual(done.returncode, 1)
        self.assertIn("kernel-sha256", done.stderr)
        self.assertFalse(out.exists())

    def test_a_value_that_is_not_one_is_refused(self):
        for bad in ({"KERNEL_SHA256": "nope"},
                    {"KERNEL_RELEASE": "7.2.6 x"},
                    {"KERNEL_URL": "file:///k.tar"}):
            with self.subTest(bad=bad):
                env = {"KERNEL_URL": "https://example.org/k.tar",
                       "KERNEL_SHA256": SHA, "KERNEL_RELEASE": "7.2.6-o"}
                done, out = self._run(**{**env, **bad})
                self.assertEqual(done.returncode, 1)
                self.assertFalse(out.exists())


class Lane(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text()
        cls.flow = _yaml(WORKFLOW)

    def test_it_runs_by_dispatch_and_nothing_else(self):
        # PyYAML reads the key `on` as True.
        triggers = self.flow.get("on", self.flow.get(True))
        self.assertEqual(list(triggers), ["workflow_dispatch"])

    def test_it_names_no_kernel_itself(self):
        """The pin is the dma-buf image's settings file; the lane reads it."""
        self.assertNotIn("golden-kernel-", self.text)
        self.assertNotIn("@sha256:", self.text)
        self.assertIn("scripts/kernel-inject-overlay.py \\\n"
                      "          qemu/bake/rocm-golden-dma-buf.xml", self.text)

    def test_it_drives_the_stack_through_the_action(self):
        """The playbook is not in an installed qemu-tool: the action runs
        quick-start from this checkout, whose tree it hands over."""
        step = next(x for x in self.flow["jobs"]["kernel-inject"]["steps"]
                    if x.get("id") == "fleet")
        self.assertEqual(step["uses"], "sbates130272/qemu-tool-action@v2.5.0")
        w = step["with"]
        self.assertEqual(w["qemu-tool-source"], "./qemu")
        self.assertEqual(w["stack-name"], "kernel-inject")
        self.assertEqual(w["xml-overlay"], "${{ env.OVERLAY }}")
        self.assertEqual(str(w["run-as"]), "1000")
        self.assertEqual(str(w["vm-count"]), "1")
        self.assertEqual(w["teardown"], "never")
        self.assertEqual(w["extra-args"],
                         "--repo-root ${{ github.workspace }}")
        for gone in ("nonroot-user", "docker network connect"):
            self.assertNotIn(gone, self.text)

    def test_the_guest_is_asked_which_kernel_it_runs(self):
        self.assertIn('[ "$RUNNING" = "$WANT_RELEASE" ]', self.text)

    def test_it_publishes_nothing(self):
        self.assertEqual(self.flow["permissions"], {"contents": "read"})
        self.assertNotIn("upload-artifact", self.text)


if __name__ == "__main__":
    unittest.main()
