#!/usr/bin/env python3
"""Two published images: rocm-golden, and rocm-golden-dma-buf built on it.

rocm-golden boots the mainline build of the pinned kernel version: the
playbook pins no kernel build. rocm-golden-dma-buf is that bake with the
kernel qemu/bake/rocm-golden-dma-buf.xml names by digest, put into a
copy-on-write image of the bake by a kernel-only run and made standalone.
These tests hold the settings file, the kernel source it uses (an OCI
artifact pulled with oras), gen-vm's --derive-from, the guest check's two
modes and the order of the publish workflow.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
PKG = REPO / "qemu" / "qemu-tool"
spec = importlib.util.spec_from_file_location(
    "qemu_tool", PKG / "__init__.py", submodule_search_locations=[str(PKG)])
sys.modules.setdefault("qemu_tool", importlib.util.module_from_spec(spec))
spec.loader.exec_module(sys.modules["qemu_tool"])

from qemu_tool import gen_vm, settings  # noqa: E402
from qemu_tool.config import (  # noqa: E402
    VMConfig, kernel_problem, kernel_ref_parts)
from qemu_tool.fleet_xml import FleetXml  # noqa: E402

GOLDEN = REPO / "ansible" / "playbooks" / "vm-rocm-golden.yml"
FLEET = REPO / "qemu" / "stacks" / "rocm-golden.xml"
DMABUF = REPO / "qemu" / "bake" / "rocm-golden-dma-buf.xml"
CHECK = REPO / "qemu" / "checks" / "rocm-golden.sh"
PUBLISH = (REPO / ".github" / "workflows"
           / "qemu-minimal-publish-qcow-rocm-golden.yml")
DIGEST = "sha256:" + "ab" * 32
REF = f"registry.example/kernels/linux:7.2.6-x1-b1@{DIGEST}"


class Problem(unittest.TestCase):
    """An artifact is a third place a kernel can come from."""

    def test_a_ref_with_its_digest_and_a_release_is_a_kernel(self):
        self.assertIsNone(kernel_problem(None, None, None, "7.2.6-x1", REF))
        self.assertIsNone(kernel_problem(
            None, None, None, "7.2.6-x1",
            f"localhost:5000/kernels/linux@{DIGEST}"))

    def test_a_tag_alone_is_refused(self):
        for ref in (REF.split("@")[0], "registry.example/kernels/linux",
                    f"registry.example/kernels/linux@sha256:{'ab' * 31}",
                    f"registry.example/kernels/linux@{DIGEST} x",
                    f"linux@{DIGEST}"):
            with self.subTest(ref=ref):
                problem = kernel_problem(None, None, None, "7.2.6-x1", ref)
                self.assertIn("digest", problem or "")

    def test_it_is_one_source_and_takes_no_checksum(self):
        self.assertIn("one place", kernel_problem(
            "https://example.com/k.tar", "a" * 64, None, "7.2.6-x1", REF))
        self.assertIn("one place", kernel_problem(
            None, None, Path("/tmp/debs"), "7.2.6-x1", REF))
        self.assertIn("goes with", kernel_problem(
            None, "a" * 64, None, "7.2.6-x1", REF))

    def test_it_needs_the_release(self):
        self.assertIn("--kernel-release",
                      kernel_problem(None, None, None, None, REF))

    def test_the_parts(self):
        self.assertEqual(kernel_ref_parts(REF), (
            "registry.example/kernels/linux", "7.2.6-x1-b1", DIGEST))
        self.assertEqual(
            kernel_ref_parts(f"localhost:5000/a/b@{DIGEST}"),
            ("localhost:5000/a/b", "", DIGEST))


class Fetch(unittest.TestCase):
    """The artifact is pulled by digest, once, into a cache named for it."""

    ORAS = """#!/bin/sh
echo "$@" >> "$ORAS_LOG"
[ "$1" = pull ] || exit 2
while [ "$#" -gt 1 ]; do shift; done
for name in $ORAS_FILES; do : > "$1/$name"; done
exit "${ORAS_RC:-0}"
"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / "bin").mkdir()
        oras = root / "bin" / "oras"
        oras.write_text(self.ORAS)
        oras.chmod(0o755)
        self.log = root / "oras.log"
        env = {
            "PATH": f"{root / 'bin'}:{os.environ['PATH']}",
            "XDG_CACHE_HOME": str(root / "cache"),
            "ORAS_LOG": str(self.log),
            "ORAS_FILES": ("linux-image-7.2.6-x1_1_amd64.deb "
                           "linux-headers-7.2.6-x1_1_amd64.deb"),
        }
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def test_it_pulls_the_digest_and_not_the_tag(self):
        kept = gen_vm.fetch_kernel_ref(REF)
        self.assertEqual(kept.name, ("ab" * 32)[:16])
        self.assertTrue((kept / "linux-image-7.2.6-x1_1_amd64.deb").is_file())
        (line,) = self.log.read_text().splitlines()
        self.assertIn(f"pull registry.example/kernels/linux@{DIGEST} -o", line)
        self.assertNotIn("7.2.6-x1-b1", line)

    def test_a_second_run_pulls_nothing(self):
        first = gen_vm.fetch_kernel_ref(REF)
        self.assertEqual(gen_vm.fetch_kernel_ref(REF), first)
        self.assertEqual(len(self.log.read_text().splitlines()), 1)

    def test_an_artifact_with_no_kernel_image_is_refused_and_not_kept(self):
        with mock.patch.dict(os.environ, {"ORAS_FILES": "README"}):
            with self.assertRaises(SystemExit) as stop:
                gen_vm.fetch_kernel_ref(REF)
        self.assertIn("not an artifact of kernel packages", str(stop.exception))
        self.assertEqual(
            [p.name for p in (Path(os.environ["XDG_CACHE_HOME"])
                              / "qemu-tool" / "kernels").iterdir()], [])

    def test_a_pull_that_fails_stops_the_run(self):
        with mock.patch.dict(os.environ, {"ORAS_RC": "1"}):
            with self.assertRaises(SystemExit) as stop:
                gen_vm.fetch_kernel_ref(REF)
        self.assertIn("could not pull", str(stop.exception))

    def test_the_playbook_gets_a_directory_and_the_ref(self):
        cfg = VMConfig(vm_name="x", kernel_ref=REF, kernel_release="7.2.6-x1")
        flag, value = gen_vm._kernel_extra_vars(cfg)
        self.assertEqual(flag, "-e")
        given = json.loads(value)
        self.assertEqual(given["bake_kernel_ref"], REF)
        self.assertEqual(given["bake_kernel_release"], "7.2.6-x1")
        self.assertEqual(given["bake_kernel_url"], "")
        self.assertEqual(given["bake_kernel_sha256"], "")
        self.assertTrue(Path(given["bake_kernel_debs_dir"]).is_dir())


@unittest.skipUnless(shutil.which("qemu-img") and shutil.which("qemu-io"),
                     "needs qemu-img and qemu-io")
class Derive(unittest.TestCase):
    """--derive-from: a copy-on-write image of a bake, then one file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.images = Path(self.tmp.name)
        self.base = self.images / "rocm-golden-backing.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2",
                        str(self.base), "64M"], check=True)
        self._write(self.base, "0x11", "0")
        self.key = self.images / "keys" / "rocm-golden_id_rsa.pub"
        self.key.parent.mkdir()
        self.key.write_text("ssh-ed25519 AAAA test\n")
        (self.images / "rocm-golden.json").write_text(json.dumps(
            {"ssh_key_file": str(self.key), "ssh_key_generated": True}))
        self.backing = self.images / "rocm-golden-dma-buf-backing.qcow2"
        self.cfg = VMConfig(vm_name="rocm-golden-dma-buf", images=self.images,
                            derive_from=self.base, ansible_only=True)

    @staticmethod
    def _write(image: Path, pattern: str, at: str) -> None:
        subprocess.run(["qemu-io", "-c", f"write -P {pattern} {at} 4M",
                        str(image)], check=True, capture_output=True)

    def _state(self) -> tuple[int, int]:
        # Whole seconds, which is what the publish workflow compares:
        # gen-vm puts the base's mtime back after it makes an overlay, from
        # a float.
        stat = self.base.stat()
        return int(stat.st_mtime), stat.st_size

    def test_the_image_is_an_overlay_with_the_bases_key_and_not_generated(self):
        generated = gen_vm._derive_backing(self.cfg, self.images, self.backing)
        self.assertFalse(generated)
        self.assertEqual(Path(self.cfg.ssh_key_file), self.key)
        self.assertTrue(gen_vm._has_backing(self.backing))

    def test_compaction_makes_it_standalone_and_leaves_the_base_alone(self):
        before = self._state()
        gen_vm._derive_backing(self.cfg, self.images, self.backing)
        self._write(self.backing, "0x22", "8M")
        gen_vm._compact_backing(self.cfg, self.backing)
        self.assertFalse(gen_vm._has_backing(self.backing))
        read = subprocess.run(
            ["qemu-io", "-r", "-c", "read -P 0x11 0 4M",
             "-c", "read -P 0x22 8M 4M", str(self.backing)],
            capture_output=True, text=True, check=True).stdout
        self.assertNotIn("verification failed", read)
        self.assertEqual(read.count("read 4194304/4194304"), 2)
        self.assertEqual(self._state(), before)

    def test_an_earlier_image_and_its_records_are_replaced(self):
        stale = [self.backing, self.backing.with_suffix(".qcow2.image-ref"),
                 self.images / "rocm-golden-dma-buf.qcow2",
                 self.images / "rocm-golden-dma-buf.json"]
        for path in stale:
            path.write_text("stale")
        gen_vm._derive_backing(self.cfg, self.images, self.backing)
        self.assertTrue(gen_vm._has_backing(self.backing))
        for path in stale[1:]:
            self.assertFalse(path.exists(), path)

    def test_a_base_that_is_missing_or_is_the_image_itself_is_refused(self):
        self.cfg.derive_from = self.images / "nothing.qcow2"
        with self.assertRaises(SystemExit):
            gen_vm._derive_backing(self.cfg, self.images, self.backing)
        self.cfg.derive_from = self.base
        with self.assertRaises(SystemExit) as stop:
            gen_vm._derive_backing(self.cfg, self.images, self.base)
        self.assertIn("another name", str(stop.exception))


class Settings(unittest.TestCase):
    """qemu/bake/rocm-golden-dma-buf.xml, layered on the default fleet."""

    @classmethod
    def setUpClass(cls):
        cls.alone = FleetXml.parse(DMABUF)
        cls.fleet = FleetXml.parse_layers([FLEET, DMABUF])
        cls.clean = FleetXml.parse(FLEET)

    def test_it_parses_and_names_only_what_differs(self):
        self.assertEqual(FleetXml.problems(DMABUF), [])
        self.assertEqual(
            set(re.findall(r"^  <([a-z0-9-]+)>", DMABUF.read_text(), re.M)),
            {"bake-name", "bake-kernel-ref", "bake-kernel-release",
             "publish-ref", "publish-flavour"})

    def test_the_kernel_is_an_artifact_named_by_digest(self):
        fleet = self.fleet
        self.assertIsNone(kernel_problem(
            fleet.bake_kernel_url, fleet.bake_kernel_sha256,
            fleet.bake_kernel_debs or None, fleet.bake_kernel_release,
            fleet.bake_kernel_ref))
        self.assertEqual(fleet.bake_kernel_url, "")
        self.assertEqual(fleet.bake_kernel_debs, "")
        _repo, tag, digest = kernel_ref_parts(fleet.bake_kernel_ref)
        self.assertRegex(digest, r"^sha256:[0-9a-f]{64}$")
        # kernel-tools tags a build <release>-b<N>.
        self.assertRegex(
            tag, rf"^{re.escape(fleet.bake_kernel_release)}-b[0-9]+$")

    def test_the_release_is_of_the_pinned_kernel_version(self):
        pin = re.search(r"ionic_kernel_pin: &ionic_kernel_pin v(\S+)",
                        GOLDEN.read_text()).group(1)
        self.assertEqual(self.fleet.bake_kernel_release.split("-")[0], pin)

    def test_it_is_another_image_in_the_same_repository(self):
        """One repository of several images; the tags name the image."""
        self.assertEqual(self.fleet.bake_name, "rocm-golden-dma-buf")
        self.assertEqual(self.fleet.publish_ref, self.clean.publish_ref)
        self.assertNotIn("<publish-ref>", DMABUF.read_text().split("-->")[-1])
        self.assertEqual(self.fleet.publish_flavour, "rocm-golden-dma-buf")
        self.assertNotEqual(self.fleet.bake_name, self.clean.bake_name)

    def test_the_bake_gets_the_kernel_and_the_name(self):
        bake = settings.bake_overrides(self.fleet)
        self.assertEqual(bake["vm_name"], "rocm-golden-dma-buf")
        self.assertEqual(bake["kernel_ref"], self.fleet.bake_kernel_ref)
        self.assertEqual(bake["kernel_release"],
                         self.fleet.bake_kernel_release)
        self.assertNotIn("kernel_url", bake)

    def test_the_default_fleet_names_no_kernel(self):
        for field in ("bake_kernel_url", "bake_kernel_sha256",
                      "bake_kernel_debs", "bake_kernel_ref",
                      "bake_kernel_release"):
            self.assertEqual(getattr(self.clean, field), "", field)


class CleanImage(unittest.TestCase):
    """The playbook pins no kernel build: rocm-golden boots mainline."""

    @classmethod
    def setUpClass(cls):
        cls.text = GOLDEN.read_text()

    def test_the_three_pins_are_empty(self):
        for name in ("release", "url", "sha256"):
            with self.subTest(name=name):
                self.assertRegex(
                    self.text,
                    rf'(?m)^    golden_kernel_{name}: &golden_kernel_{name} ""$')

    def test_the_playbook_names_no_kernel_tools_build(self):
        code = "\n".join(line for line in self.text.splitlines()
                         if not line.lstrip().startswith("#"))
        self.assertNotIn("kernel-tools", code)
        self.assertNotIn("dmabuf", code)

    def test_the_slim_pass_keeps_a_kernel_nobody_named(self):
        self.assertIn("          - golden_kernel_release | length == 0\n"
                      "            or ansible_kernel == golden_kernel_release",
                      self.text)

    def test_a_given_ref_reaches_the_stamp(self):
        self.assertIn("golden_kernel_ref: \"{{ bake_kernel_ref | default('') }}\"",
                      self.text)
        self.assertIn("          golden_kernel_ref: "
                      "\"{{ golden_kernel_ref | default('') }}\"", self.text)


class GuestCheck(unittest.TestCase):
    """The check's dma-buf block says which of the two images it is on."""

    @classmethod
    def setUpClass(cls):
        text = CHECK.read_text()
        cls.block = text.split("# begin: dmabuf io_uring")[1].split(
            "# end: dmabuf io_uring")[0]

    def _run(self, expect: str | None, *, release: str, symbol: bool,
             uapi: bool = True) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "stamp.json").write_text(
                json.dumps({"golden_kernel_release": release}))
            build = root / "modules" / "7.2.6-test" / "build"
            (build / "include" / "uapi" / "linux").mkdir(parents=True)
            (build / "include" / "uapi" / "linux" / "io_uring.h").write_text(
                "enum { IO_REGBUF_TYPE_DMABUF };\n" if uapi else "\n")
            (root / "kallsyms").write_text(
                "0 T schedule\n"
                + ("0 T bdev_init_dma_buf_io_ctx\n" if symbol else ""))
            (root / "bin").mkdir()
            sudo = root / "bin" / "sudo"
            sudo.write_text(f'#!/bin/sh\nexec cat "{root}/kallsyms"\n')
            sudo.chmod(0o755)
            block = (self.block
                     .replace("/etc/rocm-golden-guest.json",
                              str(root / "stamp.json"))
                     .replace("/lib/modules/", f"{root}/modules/"))
            env = dict(os.environ, PATH=f"{root / 'bin'}:{os.environ['PATH']}")
            env.pop("ROCM_GOLDEN_EXPECT_DMABUF", None)
            if expect is not None:
                env["ROCM_GOLDEN_EXPECT_DMABUF"] = expect
            return subprocess.run(
                ["bash", "-c", "set -eu\n_kver=7.2.6-test\n" + block],
                env=env, capture_output=True, text=True)

    def test_the_default_is_the_clean_image(self):
        done = self._run(None, release="", symbol=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("mainline build, without the io_uring dma-buf series",
                      done.stdout)

    def test_the_clean_image_may_not_carry_the_series(self):
        done = self._run("no", release="", symbol=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("carries the io_uring dma-buf series", done.stderr)

    def test_the_clean_image_was_given_no_kernel(self):
        done = self._run("no", release="7.2.6-test", symbol=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("ROCM_GOLDEN_EXPECT_DMABUF=yes", done.stderr)

    def test_the_dma_buf_image_needs_the_series(self):
        done = self._run("yes", release="7.2.6-test", symbol=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("no bdev_init_dma_buf_io_ctx", done.stderr)
        done = self._run("yes", release="7.2.6-test", symbol=True, uapi=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("no IO_REGBUF_TYPE_DMABUF", done.stderr)

    def test_the_dma_buf_image_runs_the_kernel_it_was_given(self):
        done = self._run("yes", release="7.2.6-other", symbol=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("pinned to kernel '7.2.6-other'", done.stderr)

    def test_the_dma_buf_image_is_asked_for_the_feature_bit(self):
        """The probe is of the kernel the test runs on, which decides the
        answer: a pass names the bit, and a failure is about the bit or
        about io_uring_setup, never about the series."""
        done = self._run("yes", release="7.2.6-test", symbol=True)
        if done.returncode == 0:
            self.assertIn("IORING_FEAT_REGBUF_TYPES", done.stdout)
        else:
            self.assertRegex(done.stderr,
                             "IORING_FEAT_REGBUF_TYPES|io_uring_setup failed")
        self.assertIn("1 << 18", self.block)
        self.assertIn("syscall(425", self.block)

    def test_any_other_word_is_refused(self):
        done = self._run("maybe", release="", symbol=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("'yes' or 'no'", done.stderr)


class PublishWorkflow(unittest.TestCase):
    """The clean image goes out first, then the image built on it."""

    @classmethod
    def setUpClass(cls):
        cls.text = PUBLISH.read_text()
        cls.names = re.findall(r"(?m)^    - name: (.+)$", cls.text)

    def _step(self, name: str) -> str:
        """The step's lines, without the comments inside or after it."""
        body = self.text.split(f"    - name: {name}\n", 1)[1]
        body = body.split("\n    - name: ", 1)[0]
        return "\n".join(line for line in body.splitlines()
                         if not line.lstrip().startswith("#"))

    def test_the_order(self):
        order = ["Bake the guest", "Run the rocm-golden guest check",
                 "Publish the qcow2",
                 "Derive the dma-buf image from the bake",
                 "Run the rocm-golden guest check on the dma-buf image",
                 "Publish the dma-buf qcow2"]
        self.assertEqual([n for n in self.names if n in order], order)

    def test_the_clean_bake_names_no_kernel_and_its_check_no_mode(self):
        bake = self._step("Bake the guest")
        self.assertNotIn("qemu/bake/", bake)
        self.assertNotIn("--kernel", bake)
        self.assertNotIn("ROCM_GOLDEN_EXPECT_DMABUF",
                         self._step("Run the rocm-golden guest check"))
        publish = self._step("Publish the qcow2")
        self.assertNotIn("qemu/bake/", publish)
        self.assertNotIn("--key", publish)

    def test_the_image_is_derived_by_a_kernel_only_run(self):
        derive = self._step("Derive the dma-buf image from the bake")
        for word in ("--bake --ansible-only --ansible-tags kernel",
                     "--xml qemu/stacks/rocm-golden.xml",
                     "--xml qemu/bake/rocm-golden-dma-buf.xml",
                     '--derive-from "$VM_IMAGES_DIR/${VM_NAME}-backing.qcow2"',
                     "backing file:", "/tmp/base.stat"):
            self.assertIn(word, derive)
        self.assertNotIn("--no-compact", derive)
        self.assertNotIn("--cache-dir", derive)

    def test_its_check_is_told_which_image_it_is_and_is_fatal(self):
        check = self._step(
            "Run the rocm-golden guest check on the dma-buf image")
        self.assertIn("ROCM_GOLDEN_EXPECT_DMABUF=yes bash -s", check)
        self.assertIn("qemu/checks/rocm-golden.sh", check)
        self.assertIn("<bake-kernel-release>", check)
        self.assertNotIn("continue-on-error", check)
        self.assertNotIn("\n      if:", check)

    def test_it_is_published_under_its_own_name_with_the_bakes_key(self):
        publish = self._step("Publish the dma-buf qcow2")
        for word in ("--xml qemu/stacks/rocm-golden.xml",
                     "--xml qemu/bake/rocm-golden-dma-buf.xml",
                     '--key "$GUEST_KEY"',
                     "--guest-stamp guest-stamp-dmabuf.json",
                     '--tag "${DMABUF_NAME}-$tag" --tag "${DMABUF_NAME}-latest" '
                     '--tag "${DMABUF_NAME}-qm.$sha"',
                     "/tmp/dmabuf.stat", "$DRY_RUN"):
            self.assertIn(word, publish)
        self.assertNotIn("\n      if:", publish)

    def test_the_name_is_the_settings_files(self):
        name = re.search(r"(?m)^  DMABUF_NAME: (\S+)$", self.text).group(1)
        self.assertEqual(name, FleetXml.parse(DMABUF).bake_name)

    def test_a_change_to_the_settings_file_publishes(self):
        self.assertIn("      - 'qemu/bake/**'\n", self.text)


if __name__ == "__main__":
    unittest.main()
