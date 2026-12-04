#!/usr/bin/env python3
"""A bake's kernel, named by the fleet XML or a flag.

`gen-vm --bake` installs the kernel its playbook pins unless it is told
another: a tar file of packages by URL and sha256, or a directory of them
on this host, and the release they boot as. These tests hold the four
settings to one another, the refusals, what the playbook is handed, and
that vm-rocm-golden.yml reads it in every play that names the kernel.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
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

from qemu_tool import cli, gen_vm, quick_start as qs, settings  # noqa: E402
from qemu_tool.config import VMConfig, kernel_problem  # noqa: E402
from qemu_tool.fleet_xml import (  # noqa: E402
    KNOWN_ELEMENTS, FleetConfig, FleetXml)

GOLDEN = REPO / "ansible" / "playbooks" / "vm-rocm-golden.yml"
FLEET = REPO / "qemu" / "stacks" / "rocm-golden.xml"
SHA = "99a4ef251b048d744d82f5d561442359a7fd73c24c64b4053af2ee631205d59a"  # pre-commit: ignore
URL = "https://example.com/kernels/k-1.tar"
ELEMENTS = ("bake-kernel-url", "bake-kernel-sha256", "bake-kernel-debs",
            "bake-kernel-release")
VARS = ("bake_kernel_release", "bake_kernel_url", "bake_kernel_sha256",
        "bake_kernel_debs_dir", "bake_kernel_ref")


def _fleet(tmp: str, body: str) -> Path:
    path = Path(tmp) / "kernel.xml"
    path.write_text('<fleet xmlns="http://qemu-tool/fleet/1.0">\n'
                    f"{body}</fleet>\n")
    return path


class Problem(unittest.TestCase):
    """config.kernel_problem is the one check, for flags and elements."""

    def test_nothing_named_is_no_problem(self):
        self.assertIsNone(kernel_problem(None, None, None, None))
        self.assertIsNone(kernel_problem("", "", None, ""))

    def test_a_url_with_its_checksum_and_release_is_accepted(self):
        self.assertIsNone(kernel_problem(URL, SHA, None, "7.2.6-dmabuf"))

    def test_a_directory_with_its_release_is_accepted(self):
        self.assertIsNone(
            kernel_problem(None, None, Path("/k"), "7.2.6-070206-generic"))

    def test_each_mistake_is_refused_in_words(self):
        cases = {
            "one place": (URL, SHA, Path("/k"), "7.2.6-x"),
            "names no kernel": (None, None, None, "7.2.6-x"),
            "no kernel to install": (None, SHA, None, None),
            "needs --kernel-sha256": (URL, None, None, "7.2.6-x"),
            "64 lower-case": (URL, SHA.upper(), None, "7.2.6-x"),
            "not 64": (URL, "abc", None, "7.2.6-x"),
            "has no checksum": (None, SHA, Path("/k"), "7.2.6-x"),
            "is needed": (URL, SHA, None, None),
            "not a kernel release": (URL, SHA, None, "dmabuf"),
            "http or https URL": ("file:///k.tar", SHA, None, "7.2.6-x"),
            "URL of a file": ("https://example.com", SHA, None, "7.2.6-x"),
        }
        for words, args in cases.items():
            with self.subTest(words=words):
                problem = kernel_problem(*args)
                self.assertIsNotNone(problem)
                self.assertIn(words.replace("not 64", "is not 64"), problem)

    def test_a_release_may_not_carry_a_shell_or_a_space(self):
        for release in ("7.2.6 x", "7.2.6;x", "7.2.6$(x)", "7.2", "7.2.6/x"):
            with self.subTest(release=release):
                self.assertIsNotNone(kernel_problem(URL, SHA, None, release))


class Elements(unittest.TestCase):
    """<bake-kernel-*>: parsed, sparse, and read by a bake alone."""

    def test_the_four_are_known_and_sparse(self):
        for tag in ELEMENTS:
            self.assertIn(tag, KNOWN_ELEMENTS)
            self.assertNotIn(tag, FleetXml.emit(FleetConfig()))

    def test_they_parse_and_a_path_is_expanded(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _fleet(
                tmp,
                f"  <bake-kernel-url>{URL}</bake-kernel-url>\n"
                f"  <bake-kernel-sha256>{SHA}</bake-kernel-sha256>\n"
                "  <bake-kernel-release>7.2.6-dmabuf</bake-kernel-release>\n")
            cfg = FleetXml.parse_layers([path])
            self.assertEqual(cfg.bake_kernel_url, URL)
            self.assertEqual(cfg.bake_kernel_sha256, SHA)
            self.assertEqual(cfg.bake_kernel_release, "7.2.6-dmabuf")
            path = _fleet(tmp, "  <bake-kernel-debs>~/k</bake-kernel-debs>\n")
            self.assertEqual(FleetXml.parse_layers([path]).bake_kernel_debs,
                             str(Path.home() / "k"))

    def test_a_bake_takes_them_and_a_running_fleet_does_not(self):
        fleet = FleetConfig(bake_kernel_url=URL, bake_kernel_sha256=SHA,
                            bake_kernel_release="7.2.6-dmabuf")
        bake = settings.bake_overrides(fleet)
        self.assertEqual(bake["kernel_url"], URL)
        self.assertEqual(bake["kernel_sha256"], SHA)
        self.assertEqual(bake["kernel_release"], "7.2.6-dmabuf")
        self.assertNotIn("kernel_debs", bake)
        for key in settings.vm_overrides(fleet):
            self.assertFalse(key.startswith("kernel_"), key)
        debs = settings.bake_overrides(FleetConfig(bake_kernel_debs="/k"))
        self.assertEqual(debs["kernel_debs"], Path("/k"))

    def test_no_shipped_fleet_names_a_kernel(self):
        """A shipped file with one would change every bake that reads it."""
        for path in sorted((REPO / "qemu" / "stacks").glob("*.xml")):
            if path.name == "fleet.xml":
                continue
            text = path.read_text()
            for tag in ELEMENTS:
                self.assertNotIn(f"<{tag}>", text, path.name)
        cfg = FleetXml.parse_layers([FLEET])
        self.assertEqual((cfg.bake_kernel_url, cfg.bake_kernel_debs), ("", ""))


class ExtraVars(unittest.TestCase):
    """What gen-vm hands the playbook."""

    def cfg(self, **kw) -> VMConfig:
        return VMConfig(vm_name="vm1", **kw)

    def test_no_kernel_passes_nothing(self):
        self.assertEqual(gen_vm._kernel_extra_vars(self.cfg()), [])

    def test_a_url_goes_with_its_checksum_and_an_empty_directory(self):
        flag, value = gen_vm._kernel_extra_vars(self.cfg(
            kernel_url=URL, kernel_sha256=SHA, kernel_release="7.2.6-dmabuf"))
        self.assertEqual(flag, "-e")
        self.assertEqual(json.loads(value), {
            "bake_kernel_release": "7.2.6-dmabuf", "bake_kernel_url": URL,
            "bake_kernel_sha256": SHA, "bake_kernel_debs_dir": "",
            "bake_kernel_ref": ""})

    def test_a_directory_is_absolute_and_blanks_the_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "linux-image-7.2.6-x_1_amd64.deb").write_text("")
            _, value = gen_vm._kernel_extra_vars(self.cfg(
                kernel_debs=Path(tmp), kernel_release="7.2.6-x"))
            got = json.loads(value)
            self.assertEqual(got["bake_kernel_debs_dir"], tmp)
            self.assertEqual((got["bake_kernel_url"],
                              got["bake_kernel_sha256"]), ("", ""))
            self.assertEqual(sorted(got), sorted(VARS))

    def test_a_directory_with_no_kernel_image_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            for kw in ({"kernel_debs": Path(tmp) / "absent"},
                       {"kernel_debs": Path(tmp)}):
                with self.assertRaises(SystemExit) as stop:
                    gen_vm._kernel_extra_vars(
                        self.cfg(kernel_release="7.2.6-x", **kw))
                self.assertIn("--kernel-debs", str(stop.exception))

    def test_the_playbook_run_passes_them_ahead_of_the_callers(self):
        source = (PKG / "gen_vm.py").read_text()
        run = source[source.index("def _run_ansible("):]
        self.assertIn("_kernel_extra_vars(cfg)", run)
        self.assertLess(run.index("*private_key_extra]"),
                        run.index("ap_cmd += shlex.split(extra_args)"))


class Flags(unittest.TestCase):
    """The command line: refusals before anything is downloaded or booted."""

    def run_cli(self, *argv: str) -> str:
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, \
                contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as stop:
            cli.main(["gen-vm", "--images", tmp, *argv])
        return f"{stop.exception} {err.getvalue()}"

    def test_a_kernel_flag_needs_a_bake(self):
        for flag, value in (("--kernel-url", URL), ("--kernel-sha256", SHA),
                            ("--kernel-debs", "/k"),
                            ("--kernel-release", "7.2.6-x")):
            with self.subTest(flag=flag):
                said = self.run_cli("--vm-name", "x", flag, value)
                self.assertIn(f"{flag} needs --bake", said)

    def test_a_url_without_a_checksum_is_refused(self):
        said = self.run_cli("--bake", "--xml", str(FLEET), "--kernel-url", URL,
                            "--kernel-release", "7.2.6-x")
        self.assertIn("needs --kernel-sha256", said)

    def test_a_directory_flag_replaces_a_layers_url(self):
        """The command line outranks the settings file, source and all."""
        with tempfile.TemporaryDirectory() as tmp:
            layer = _fleet(
                tmp,
                f"  <bake-kernel-url>{URL}</bake-kernel-url>\n"
                f"  <bake-kernel-sha256>{SHA}</bake-kernel-sha256>\n"
                "  <bake-kernel-release>7.2.6-x</bake-kernel-release>\n")
            said = self.run_cli("--bake", "--xml", str(FLEET), "--xml",
                                str(layer), "--kernel-debs",
                                str(Path(tmp) / "absent"))
        self.assertNotIn("one place", said)
        self.assertIn("is not a directory", said)


class Playbook(unittest.TestCase):
    """vm-rocm-golden.yml reads what gen-vm passes, in every kind of run."""

    @classmethod
    def setUpClass(cls):
        import yaml
        cls.text = GOLDEN.read_text()
        cls.plays = [p for p in yaml.safe_load(cls.text)
                     if isinstance(p, dict) and "hosts" in p]
        cls.first = cls.plays[0]

    def test_every_variable_gen_vm_passes_is_read(self):
        for name in VARS:
            self.assertIn(name, self.text, name)

    def test_the_given_kernel_becomes_the_facts_the_pin_is_read_through(self):
        """A fact outranks the play var the pin is in each play, so the
        install, the stamp and the slim pass's purge all follow it."""
        self.assertEqual(self.first["tags"], ["always"])
        (fact,) = [t for t in self.first["tasks"]
                   if "ansible.builtin.set_fact" in t]
        self.assertEqual(sorted(fact["ansible.builtin.set_fact"]), [
            "golden_kernel_ref", "golden_kernel_release", "golden_kernel_sha256",
            "golden_kernel_url", "rocm_ernic_setup_kernel_debs_dir"])
        self.assertIn("bake_kernel_release | default('') | length > 0",
                      fact["when"])

    def test_it_runs_first_and_in_a_kernel_only_run_too(self):
        """`always`: --tags kernel skips every play tagged install alone."""
        self.assertFalse(self.first.get("gather_facts", True))
        names = [p["name"] for p in self.plays]
        self.assertLess(
            names.index(self.first["name"]),
            names.index("Install the ernic driver prerequisites"))

    def test_with_no_kernel_given_the_play_does_nothing(self):
        for task in self.first["tasks"]:
            self.assertIn("bake_kernel_release", str(task.get("when")))

    def test_the_release_is_held_to_the_drivers_kernel_version(self):
        kernel = (REPO / "ansible/playbooks/roles/rocm_ernic_setup/tasks"
                  / "kernel.yml").read_text()
        self.assertIn("Fail when the kernel release is not of the pinned "
                      "ref's version", kernel)
        self.assertLess(kernel.index("not of the pinned ref's version"),
                        kernel.index("Install the pinned mainline kernel\n"
                                     "  when:"))


class Certificate(unittest.TestCase):
    """--ca-cert with --ansible-only: there is no first boot to write it."""

    def test_an_ansible_only_run_installs_it_before_the_playbook(self):
        source = (PKG / "gen_vm.py").read_text()
        run = source[source.index("def _run_ansible("):]
        install = run.index("_install_ca_cert(cfg, vm_host, vm_port)")
        self.assertLess(install, run.index('print(f"Running Ansible playbook'))
        self.assertIn("if cfg.ansible_only and cfg.ca_cert_file is not None:",
                      run)

    def test_it_is_written_where_cloud_init_writes_it_and_trusted(self):
        seen = {}

        def ssh(cmd, **kw):
            seen["cmd"], seen["input"] = cmd, kw.get("input")
            return mock.Mock(returncode=0, stderr=b"")
        with tempfile.TemporaryDirectory() as tmp:
            cert = Path(tmp) / "corp-root.crt"
            cert.write_bytes(b"CERT")
            cfg = VMConfig(vm_name="vm1", username="ubuntu",
                           ca_cert_file=cert)
            with mock.patch.object(gen_vm.subprocess, "run", side_effect=ssh), \
                    contextlib.redirect_stdout(io.StringIO()):
                gen_vm._install_ca_cert(cfg, "localhost", 2229)
        self.assertEqual(seen["input"], b"CERT")
        self.assertIn("ubuntu@localhost", seen["cmd"])
        self.assertIn("2229", seen["cmd"])
        remote = seen["cmd"][-1]
        self.assertIn("/usr/local/share/ca-certificates/corp-root.crt", remote)
        self.assertIn("update-ca-certificates", remote)

    def test_a_file_name_that_is_not_a_plain_name_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            cert = Path(tmp) / "a b;c.crt"
            cert.write_bytes(b"CERT")
            cfg = VMConfig(vm_name="vm1", ca_cert_file=cert)
            with self.assertRaises(SystemExit), \
                    contextlib.redirect_stdout(io.StringIO()):
                gen_vm._install_ca_cert(cfg, "localhost", 2229)

    def test_a_failed_install_stops_the_run(self):
        no = mock.Mock(returncode=1, stderr=b"sudo: a password is required")
        with tempfile.TemporaryDirectory() as tmp:
            cert = Path(tmp) / "ca.crt"
            cert.write_bytes(b"CERT")
            cfg = VMConfig(vm_name="vm1", ca_cert_file=cert)
            with mock.patch.object(gen_vm.subprocess, "run", return_value=no), \
                    contextlib.redirect_stdout(io.StringIO()), \
                    self.assertRaises(SystemExit) as stop:
                gen_vm._install_ca_cert(cfg, "localhost", 2229)
        self.assertIn("a password is required", str(stop.exception))


class Tags(unittest.TestCase):
    """--ansible-tags, and which plays a kernel-only run reaches."""

    def test_gen_vm_passes_the_tags_to_ansible(self):
        source = (PKG / "gen_vm.py").read_text()
        run = source[source.index("def _run_ansible("):]
        self.assertIn('ap_cmd += ["--tags", ",".join(cfg.ansible_tags)]', run)

    def test_a_tag_list_that_is_not_names_is_refused(self):
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, \
                contextlib.redirect_stderr(err), \
                self.assertRaises(SystemExit) as stop:
            cli.main(["gen-vm", "--images", tmp, "--vm-name", "x",
                      "--ansible-tags", "kernel;rm -rf"])
        self.assertIn("--ansible-tags", f"{stop.exception}{err.getvalue()}")

    def _plays(self):
        import yaml
        return [p for p in yaml.safe_load(GOLDEN.read_text())
                if isinstance(p, dict) and "hosts" in p]

    def test_the_kernel_plays_are_the_ones_a_kernel_changes(self):
        """A kernel-only run installs the kernel and rebuilds each driver,
        records it and purges the old one, and builds nothing else."""
        tagged = [p["name"] for p in self._plays()
                  if "kernel" in (p.get("tags") or [])]
        self.assertEqual(tagged, [
            "Install the kernel a bake was given into a baked image",
            "Rebuild amdgpu for the kernel a bake was given",
            "Build SRQ + P4 ionic stack into the guest",
            "Install SDXI driver and CLI into guest image",
            "Save the compiler cache and take ccache out of the guest",
            "Record what was baked",
            "Slim the baked image",
        ])

    def test_the_two_plays_only_a_kernel_run_needs_are_off_in_a_bake(self):
        for play in self._plays():
            if play["name"].endswith("a bake was given into a baked image") \
                    or play["name"].startswith("Rebuild amdgpu"):
                self.assertEqual(sorted(play["tags"]), ["kernel", "never"])


@unittest.skipUnless(shutil.which("qemu-img"), "needs qemu-img")
class Derived(unittest.TestCase):
    """quick-start: guests on an image derived from the published one."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.images = self.tmp / "images"
        self.images.mkdir()
        self.debs = self.tmp / "debs"
        self.debs.mkdir()
        (self.debs / "linux-image-7.2.6-x_1_amd64.deb").write_text("a")
        (self.debs / "linux-headers-7.2.6-x_1_amd64.deb").write_text("b")
        repo = self.tmp / "repo"
        (repo / "ansible" / "playbooks").mkdir(parents=True)
        (repo / "ansible" / "playbooks" / "vm-rocm-golden.yml").write_text("[]\n")
        self.state = qs._State(
            fleet_file=FLEET, stack_dir=self.tmp / "stack",
            key_dir=self.tmp / "key", report_dir=None, repo_root=repo,
            in_network=False, metrics=False, assume_yes=True,
            size_from_host=False, artifacts=self.tmp / "art")
        self.state.fleet = FleetConfig(
            count=2, name_prefix="qk", vm_images_dir=str(self.images),
            backing_ref="docker.io/x/y:20261119.g2aea67d",
            bake_kernel_debs=str(self.debs), bake_kernel_release="7.2.6-x")
        self.state.username = "ubuntu"
        self.calls: list = []

    def _img(self, path: Path, backing: Path | None = None) -> None:
        cmd = ["qemu-img", "create", "-q", "-f", "qcow2"]
        if backing is not None:
            cmd += ["-F", "qcow2", "-b", str(backing)]
        subprocess.run([*cmd, str(path), *([] if backing else ["1M"])],
                       check=True)

    def _gen_vm(self, cfg):
        """What gen-vm does to the images directory, and nothing else."""
        self.calls.append(cfg)
        images = Path(cfg.images)
        if cfg.backing_image:
            self._img(images / f"{cfg.vm_name}-backing.qcow2")
            self._img(images / f"{cfg.vm_name}.qcow2",
                      images / f"{cfg.vm_name}-backing.qcow2")
        elif cfg.ansible_only:
            self._img(images / f"{cfg.vm_name}.qcow2",
                      images / f"{cfg.vm_name}-backing.qcow2")
        else:
            self._img(images / f"{cfg.vm_name}.qcow2", Path(cfg.backing_file))

    def _make(self):
        with mock.patch.object(qs, "gen_vm_run", side_effect=self._gen_vm), \
                contextlib.redirect_stdout(io.StringIO()):
            qs.make_overlays(self.state)

    def test_the_guests_are_overlays_of_the_derived_image(self):
        self._make()
        name = qs._kernel_image_name(self.state)
        derived = self.images / f"{name}-backing.qcow2"
        pulled = self.images / "qk-1-backing.qcow2"
        self.assertEqual(qs._backing_of(derived), pulled.resolve())
        for guest in ("qk-1", "qk-2"):
            self.assertEqual(qs._backing_of(self.images / f"{guest}.qcow2"),
                             derived.resolve())
        self.assertTrue(derived.with_suffix(".qcow2.kernel.json").is_file())
        self.assertFalse((self.images / f"{name}.qcow2").exists())

    def test_the_kernel_run_is_ansible_only_and_tagged(self):
        self._make()
        (rebake,) = [c for c in self.calls if c.ansible_only]
        self.assertEqual(rebake.ansible_tags, ("kernel",))
        self.assertFalse(rebake.compact)
        self.assertEqual(rebake.kernel_release, "7.2.6-x")
        self.assertEqual(rebake.kernel_debs, self.debs)
        self.assertEqual(rebake.username, "ubuntu")
        self.assertEqual(rebake.ansible_playbook,
                         self.state.repo_root / "ansible/playbooks/vm-rocm-golden.yml")

    def test_a_second_run_reuses_the_image_and_bakes_nothing(self):
        self._make()
        self.calls.clear()
        for guest in ("qk-1", "qk-2"):
            (self.images / f"{guest}.qcow2").unlink()
        self._make()
        self.assertEqual([c for c in self.calls if c.ansible_only], [])

    def test_another_kernel_is_another_image(self):
        before = qs._kernel_image_name(self.state)
        self.state.fleet.bake_kernel_release = "7.2.6-y"
        self.assertNotEqual(before, qs._kernel_image_name(self.state))

    def test_a_failed_kernel_run_leaves_no_image_to_reuse(self):
        def fail(cfg):
            if cfg.ansible_only:
                raise SystemExit("Error: Ansible playbook failed.")
            self._gen_vm(cfg)
        with mock.patch.object(qs, "gen_vm_run", side_effect=fail), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit):
            qs.make_overlays(self.state)
        name = qs._kernel_image_name(self.state)
        self.assertFalse((self.images / f"{name}-backing.qcow2").exists())
        self.assertFalse(
            (self.images / f"{name}-backing.qcow2.kernel.json").exists())

    def test_guest_disks_on_another_image_stop_the_run(self):
        """Disks made before the kernel was named are on the published image."""
        pulled = self.images / "qk-1-backing.qcow2"
        self._img(pulled)
        self._img(self.images / "qk-2.qcow2", pulled)
        err = io.StringIO()
        with mock.patch.object(qs, "gen_vm_run", side_effect=self._gen_vm), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(err), \
                self.assertRaises(SystemExit) as stop:
            qs.make_overlays(self.state)
        self.assertIn("--clean-overlays", f"{stop.exception}{err.getvalue()}")

    def test_no_kernel_named_is_the_run_it_always_was(self):
        self.state.fleet.bake_kernel_debs = ""
        self.state.fleet.bake_kernel_release = ""
        self._make()
        self.assertEqual([c for c in self.calls if c.ansible_only], [])
        self.assertEqual(self.calls[0].backing_image,
                         "docker.io/x/y:20261119.g2aea67d")
        self.assertEqual(self.calls[1].backing_file,
                         self.images / "qk-1-backing.qcow2")

    def test_the_certificate_goes_to_the_boot_that_installs_the_kernel(self):
        cert = self.tmp / "ca.crt"
        cert.write_text("-----BEGIN CERTIFICATE-----\n")
        self.state.ca_cert = cert
        self._make()
        (rebake,) = [c for c in self.calls if c.ansible_only]
        self.assertEqual(rebake.ca_cert_file, cert)

    def test_a_kernel_needs_a_checkout(self):
        self.state.repo_root = None
        with contextlib.redirect_stderr(io.StringIO()) as err, \
                self.assertRaises(SystemExit) as stop:
            qs._check_kernel(self.state)
        self.assertIn("needs a qemu-minimal checkout",
                      f"{stop.exception}{err.getvalue()}")

    def test_a_bad_kernel_is_refused_before_anything_is_pulled(self):
        self.state.fleet.bake_kernel_release = ""
        with contextlib.redirect_stderr(io.StringIO()) as err, \
                self.assertRaises(SystemExit) as stop:
            qs._check_kernel(self.state)
        self.assertIn("is needed", f"{stop.exception}{err.getvalue()}")


if __name__ == "__main__":
    unittest.main()
