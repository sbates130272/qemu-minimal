#!/usr/bin/env python3
"""What a published image must not carry, and who can reach a bake.

The golden image is published with its account's password in the
vm-info.json beside it, and the account has passwordless sudo. Three
things follow, and these tests hold them:

- the bake ends with sshd refusing a password, asserted on what sshd will
  do and again on the booted guest;
- the private half of the key DKMS signed the image's modules with is not
  in the image;
- the guest gen-vm boots to run a playbook in is forwarded on this host
  only, and run-vm can be told the same.
"""

from __future__ import annotations

import importlib.util
import os
import re
import stat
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

from qemu_tool import list_vms, ports, run_vm  # noqa: E402
from qemu_tool.config import VMConfig  # noqa: E402

PLAYBOOKS = REPO / "ansible" / "playbooks"
SLIM = PLAYBOOKS / "roles" / "image_slim"
GOLDEN = PLAYBOOKS / "vm-rocm-golden.yml"
CHECK = REPO / "qemu" / "checks" / "rocm-golden.sh"


def _yaml(path: Path):
    import yaml
    return yaml.safe_load(path.read_text())


def _block() -> str:
    text = CHECK.read_text()
    return text[text.index("# begin: image security"):
                text.index("# end: image security")]


class Role(unittest.TestCase):
    """image_slim: the switch, the file and the check of what sshd will do."""

    @classmethod
    def setUpClass(cls):
        cls.defaults = _yaml(SLIM / "defaults/main.yml")
        cls.tasks = {t["name"]: t for t in _yaml(SLIM / "tasks/main.yml")}

    def test_a_local_guest_keeps_its_password_and_the_golden_image_does_not(self):
        self.assertIs(self.defaults["image_slim_ssh_password_login"], True)
        (slim,) = [p for p in _yaml(GOLDEN)
                   if p.get("name") == "Slim the baked image"]
        self.assertIs(slim["vars"]["image_slim_ssh_password_login"], False)

    def test_the_file_is_read_before_cloud_inits(self):
        """sshd keeps the first value it reads; cloud-init's file says yes."""
        name = Path(self.defaults["image_slim_ssh_dropin"]).name
        self.assertEqual(Path(self.defaults["image_slim_ssh_dropin"]).parent,
                         Path("/etc/ssh/sshd_config.d"))
        self.assertTrue(name.endswith(".conf"))
        self.assertLess(name, "50-cloud-init.conf")

    def test_both_ways_of_asking_for_a_password_are_off(self):
        body = self.tasks["Turn password login over SSH off"][
            "ansible.builtin.copy"]["content"]
        self.assertIn("PasswordAuthentication no\n", body)
        self.assertIn("KbdInteractiveAuthentication no\n", body)

    def test_it_is_asserted_on_what_sshd_will_run_with(self):
        read = self.tasks["Read the configuration sshd will run with"]
        self.assertEqual(read["ansible.builtin.command"]["argv"],
                         ["sshd", "-T"])
        that = self.tasks["Check sshd refuses a password"][
            "ansible.builtin.assert"]["that"]
        self.assertEqual(len(that), 2)
        for keyword in ("passwordauthentication no",
                        "kbdinteractiveauthentication no"):
            self.assertTrue(any(keyword in line for line in that), keyword)

    def test_the_signing_key_is_removed_by_default(self):
        self.assertIs(self.defaults["image_slim_remove_mok_key"], True)
        task = self.tasks["Remove the module-signing private key DKMS left"]
        self.assertEqual(task["ansible.builtin.file"]["state"], "absent")
        self.assertEqual(self.defaults["image_slim_mok_key"],
                         "/var/lib/shim-signed/mok/MOK.priv")

    def test_they_run_before_the_blocks_are_discarded(self):
        names = list(self.tasks)
        for name in ("Turn password login over SSH off",
                     "Remove the module-signing private key DKMS left"):
            self.assertLess(names.index(name),
                            names.index("Discard freed blocks back to the image"))


class GuestCheck(unittest.TestCase):
    """The block of rocm-golden.sh, against stand-ins for sudo and sshd."""

    def _run(self, sshd: str, key: bool):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            root = tmp / "root"
            mok = root / "var/lib/shim-signed/mok"
            mok.mkdir(parents=True)
            if key:
                (mok / "MOK.priv").write_text("key\n")
            (tmp / "sshd.out").write_text(sshd)
            sudo = tmp / "sudo"
            # sudo -n <command...>: sshd -T prints the stand-in's answer,
            # anything else is run as given.
            sudo.write_text(
                "#!/bin/sh\nshift\n"
                f'if [ "$1" = sshd ]; then cat "{tmp}/sshd.out"; exit 0; fi\n'
                'exec "$@"\n')
            sudo.chmod(sudo.stat().st_mode | stat.S_IXUSR)
            return subprocess.run(
                ["bash", "-c", "set -euo pipefail\n" + _block()],
                env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}",
                     "IMAGE_SECURITY_CHECK_ROOT": str(root)},
                capture_output=True, text=True)

    GOOD = ("port 22\npasswordauthentication no\n"
            "kbdinteractiveauthentication no\npubkeyauthentication yes\n")

    def test_a_guest_that_takes_a_key_only_passes(self):
        done = self._run(self.GOOD, key=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("sshd takes a key and no password", done.stdout)

    def test_a_guest_that_takes_a_password_is_refused(self):
        for keyword in ("passwordauthentication",
                        "kbdinteractiveauthentication"):
            with self.subTest(keyword=keyword):
                done = self._run(
                    self.GOOD.replace(f"{keyword} no", f"{keyword} yes"),
                    key=False)
                self.assertEqual(done.returncode, 1)
                self.assertIn(keyword, done.stderr)

    def test_an_sshd_that_cannot_be_asked_is_refused(self):
        """No answer is not a pass."""
        done = self._run("", key=False)
        self.assertEqual(done.returncode, 1)

    def test_a_signing_key_in_the_image_is_refused(self):
        done = self._run(self.GOOD, key=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("MOK.priv", done.stderr)

    def test_the_check_asks_sshd_and_not_a_file(self):
        self.assertIn("sshd -T", _block())
        self.assertNotIn("sshd_config", _block())


class Forward(unittest.TestCase):
    """The host address the SSH forward listens on."""

    def _netdev(self, **kw) -> str:
        cfg = VMConfig(vm_name="vm1", **kw)
        return " ".join(run_vm._netdev_args(cfg))

    def test_run_vm_is_every_interface_unless_told(self):
        """What a stack's qemu container needs: Docker forwards to its
        address, not to its loopback."""
        self.assertIn("hostfwd=tcp::2222-:22", self._netdev())

    def test_run_vm_can_be_kept_to_this_host(self):
        self.assertIn("hostfwd=tcp:127.0.0.1:2222-:22",
                      self._netdev(ssh_bind_addr="127.0.0.1"))

    def test_no_generated_stack_passes_the_flag(self):
        """A stack's run-vm is the one in its container, which may be an
        older release that has no such option."""
        for compose in sorted((REPO / "qemu/compose").glob("*/docker-compose.yml")):
            self.assertNotIn("--ssh-bind-addr", compose.read_text(), compose)

    def test_only_an_ipv4_literal_is_an_address(self):
        self.assertEqual(ports.ssh_bind_address(" 127.0.0.1 "), "127.0.0.1")
        self.assertEqual(ports.ssh_bind_address(""), "")
        for bad in ("localhost", "::1", "127.0.0.1:22", "0.0.0.0/0"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ports.ssh_bind_address(bad)

    def test_the_port_is_read_back_with_or_without_an_address(self):
        for rule, port in (("hostfwd=tcp::2222-:22", "2222"),
                           ("hostfwd=tcp:127.0.0.1:2301-:22", "2301")):
            with self.subTest(rule=rule):
                found = list_vms._HOSTFWD_RE.search(f"user,id=net0,{rule}")
                self.assertEqual(found.group(1), port)

    def test_the_refusal_gen_vm_watches_for_names_the_address(self):
        self.assertEqual(
            ports.ssh_hostfwd_refused(2222),
            b"Could not set up host forwarding rule 'tcp::2222-:22'")
        self.assertEqual(
            ports.ssh_hostfwd_refused(2301, "127.0.0.1"),
            b"Could not set up host forwarding rule 'tcp:127.0.0.1:2301-:22'")

    def test_a_bake_is_forwarded_on_this_host_only(self):
        source = (PKG / "gen_vm.py").read_text()
        start = source[source.index("def _start_qemu("):]
        start = start[:start.index("\ndef ")]
        self.assertIn('ssh_bind_addr="127.0.0.1"', start)
        self.assertIn("if not boot.ssh_bind_addr:", start)
        self.assertRegex(
            start, re.compile(r"_WatchedQemu\(cmd, boot\.ssh_port, "
                              r"boot\.ssh_bind_addr\)"))


if __name__ == "__main__":
    unittest.main()
