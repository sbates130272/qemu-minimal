"""Tests for CONTAINER_USER, which is how this stack stays off root.

The setting used to be opt-in, and in practice that meant root: the value
cannot be committed (it differs per host), so "set it in an overlay" was the
only on-ramp and the committed stacks shipped as uid 0. The reference is now
emitted unconditionally and `qemu-tool compose` supplies the caller's own
uid:gid -- so the tests below split into "the render always asks" and "the
tool always answers".

Four failures are worth a test each, because none of them looks like a
permissions problem when it happens.

The first is a stack that LOOKS configured and is not. The uid never enters
the generated YAML -- compose resolves it at `up` -- and every cheap spelling
of that reference degrades to root silently: an unset variable interpolates to
the empty string, `user: ":"` is not an error to Docker, and the container
runs as uid 0 with one warning line as the evidence. So the emitted reference
has to be the :? form.

The second is a half-migration. rocjitsu does not chmod its vfio-user socket,
so it stays 0755 owned by its creator and connect(2) needs write on the inode:
a qemu on a different uid than rocjitsu cannot attach the GPU at all. The
reverse direction happens to work, because root ignores the mode -- which is
what makes it a trap rather than an obvious breakage.

The third is the tool quietly overriding a choice. Compose resolves a variable
from the process environment before anything else; if _apply_identity wrote
over a value set there, qemu-tool and the containers would disagree about it.

The fourth is a capability set nobody looked at. A non-root uid is not an
empty cap set -- a container can be uid 1000 and still hold NET_RAW -- so
`user:` alone proves nothing about privilege.

Stdlib unittest, like the rest of tests/. Run with:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import contextlib
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent

_STAMP = "20260925.g12f12f8"
_VFU = "vfu.8039244"
_BASE_XML = f"""\
<fleet xmlns="http://qemu-tool/fleet/1.0">
  <vm-count>2</vm-count>
  <vm-name-prefix>fleet</vm-name-prefix>
  <vm-vcpus>4</vm-vcpus>
  <vm-vmem>8192</vm-vmem>
  <ernic-tap>true</ernic-tap>
  <qemu-ref>example/qemu:{_STAMP}-qemu11.1.1-{_VFU}</qemu-ref>
  <ernic-ref>example/ernic:{_STAMP}-ernic.0b48aa1-{_VFU}</ernic-ref>
  <rocjitsu-ref>example/rocjitsu:{_STAMP}-rocjitsu.c85bb75</rocjitsu-ref>
  <backing-ref>example/qcow2:{_STAMP}-vm.resolute-qm.e73a1e6-qcow2</backing-ref>
</fleet>
"""


def _load_package():
    pkg = REPO_ROOT / "qemu" / "qemu-tool"
    spec = importlib.util.spec_from_file_location(
        "qemu_tool", pkg / "__init__.py", submodule_search_locations=[str(pkg)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["qemu_tool"] = module
    spec.loader.exec_module(module)
    return module


_load_package()
from qemu_tool import compose as compose_mod  # noqa: E402
from qemu_tool import gen_compose  # noqa: E402
from qemu_tool.fleet_xml import FleetXml  # noqa: E402


def _render() -> str:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "fleet.xml"
        path.write_text(_BASE_XML)
        spec = gen_compose.plan(FleetXml.parse(path))
        return gen_compose.render_compose(spec, ["fleet.xml"], "0" * 64)


def _blocks(body: str) -> dict[str, list[str]]:
    """Split the rendered compose file into top-level mapping blocks.

    Keyed by the mapping's own name -- the anchors (x-qemu-common) and each
    service (qemu-1) alike -- so a test can ask what one service got without
    matching text that belongs to its neighbour. Comment and blank lines are
    kept: an exemption is expressed as a comment and is worth asserting on.
    """
    out: dict[str, list[str]] = {}
    current: list[str] | None = None
    pending: list[str] = []
    in_services = False
    for line in body.splitlines():
        top = re.match(r"^(\S+?):", line)
        if top:
            # The x- anchors indent their bodies two spaces, exactly like a
            # service name, so a service block may only be opened inside the
            # services section.
            in_services = top.group(1) == "services"
            current = out.setdefault(top.group(1), [])
            current += pending
            pending = []
            current.append(line)
            continue
        sub = re.match(r"^  (\S+?):", line) if in_services else None
        if sub:
            current = out.setdefault(sub.group(1), [])
            current += pending
            pending = []
            current.append(line)
            continue
        if current is None:
            continue
        # A comment may introduce the NEXT block rather than close this one,
        # so hold it until the block boundary is known.
        if line.strip().startswith("#") or not line.strip():
            pending.append(line)
            continue
        current += pending
        pending = []
        current.append(line)
    return out


# Where `user:` is written. The per-VM services get theirs by merging an
# anchor, which test_rocjitsu_and_qemu_cannot_diverge checks separately. The
# set is written out rather than derived, because the point of the test is to
# notice when it changes.
_EXPECTED_USER = {
    "x-ernic-common", "x-qemu-common",
    "prometheus", "loki", "grafana",
}
# ... and who inherits it, from which anchor.
_INHERITED_USER = {
    "ernic-1": "ernic-common", "ernic-2": "ernic-common",
    "rocjitsu-1": "ernic-common", "rocjitsu-2": "ernic-common",
    "qemu-1": "qemu-common", "qemu-2": "qemu-common",
}
# tapsetup cannot take a uid (Docker sets no ambient capabilities, so a
# non-root uid holds no effective NET_ADMIN). alloy must not: it mounts
# /var/run/docker.sock to ship container logs, and that socket is root's.
_EXEMPT = {"tapsetup-1", "tapsetup-2", "alloy"}
_PINNED_NOBODY = {"ernic-stats-exporter"}


class TestAlwaysEmitted(unittest.TestCase):
    """The render asks for a uid whatever the fleet XML says.

    This is the whole behaviour change. Gating it on the key being set made
    root the practical default, because the value cannot be committed and so
    there was nowhere natural to put it.
    """

    def setUp(self):
        self.body = _render()
        self.blocks = _blocks(self.body)

    def test_unset_still_renders_the_reference(self):
        self.assertIn("${CONTAINER_USER:?", self.body)

    def test_emitted_on_exactly_the_expected_services(self):
        got = {
            name for name, lines in self.blocks.items()
            if any(ln.strip().startswith("user:") for ln in lines)
        }
        self.assertEqual(got, _EXPECTED_USER | _PINNED_NOBODY)

    def test_reference_fails_loudly_rather_than_defaulting_to_root(self):
        """`:?`, not `:-` and not a bare `${}`.

        Measured on compose v5.3.1: an unset variable substitutes empty,
        `user: ":"` is accepted by Docker, and the container runs as root. A
        stack that silently ignored this would be worse than one that refuses
        to start -- and refusing is what a plain `docker compose up` against
        the committed file now does.
        """
        for name in _EXPECTED_USER:
            for line in self.blocks[name]:
                if line.strip().startswith("user:") and "CONTAINER_USER" in line:
                    self.assertIn("${CONTAINER_USER:?", line)
                    break
            else:
                self.fail(f"{name} has no CONTAINER_USER reference")

    def test_rocjitsu_and_qemu_cannot_diverge(self):
        """The half-migration that passes in one direction and fails in the
        other. rocjitsu's socket is 0755 and owned by its creator, so qemu
        must be the same uid to connect to it. Both reach the uid through an
        anchor, and neither overrides it.
        """
        for name, anchor in _INHERITED_USER.items():
            block = self.blocks[name]
            self.assertIn(f"    <<: *{anchor}", block, name)
            self.assertFalse(
                [ln for ln in block if ln.strip().startswith("user:")], name
            )

    def test_kvm_group_is_added_for_qemu_and_nulled_for_the_exporters(self):
        """A container given a uid holds no supplementary groups, and
        /dev/kvm is crw-rw---- root:kvm -- so accel=kvm fails without this.
        The gid is host-specific, so like the uid it stays a reference.
        """
        qemu = "\n".join(self.blocks["x-qemu-common"])
        self.assertIn("group_add:", qemu)
        self.assertIn("${CONTAINER_KVM_GID:?", qemu)
        # The exporters inherit that anchor and have no business in the kvm
        # group; they already null out the device it is for.
        for name in _PINNED_NOBODY:
            self.assertIn("    group_add: []", self.blocks[name])

    def test_exporters_keep_nobody(self):
        """CONTAINER_USER deliberately does not override them: they create
        nothing on the host, so there is no ownership to fix.
        """
        for name in _PINNED_NOBODY:
            users = [
                ln.strip() for ln in self.blocks[name]
                if ln.strip().startswith("user:")
            ]
            self.assertEqual(users, ['user: "65534:65534"'], name)

    def test_exempt_services_get_no_user_and_say_why(self):
        for name in _EXEMPT:
            block = "\n".join(self.blocks[name])
            self.assertNotIn("user:", block)
        self.assertIn("ambient", "\n".join(self.blocks["tapsetup-1"]))

    def test_tap_is_owned_by_the_uid_that_will_attach_to_it(self):
        """TUNSETIFF on a persistent tap needs a matching owner, and the
        ernic deliberately holds no capability. Owner 0 would give it EPERM
        and the guest no Ethernet.
        """
        self.assertIn(
            '      - "TAP_OWNER=${CONTAINER_USER:?set CONTAINER_USER=<uid>:<gid>}"',
            self.blocks["tapsetup-1"],
        )

    def test_qemu_tool_is_mounted_and_nothing_is_installed(self):
        """The containers run the qemu_tool package from a read-only mount.

        They used to build it from a mounted checkout or `pipx install` it
        from PyPI at every start: an unpinned version, and a guest lost
        whenever the index did not answer, since the qemu service is
        restart: "no".
        """
        mount = ('"${QEMU_TOOL_PKG:-../../qemu-tool}:'
                 '/opt/qemu-tool/qemu_tool:ro"')
        self.assertIn(f"    - {mount}", self.body)
        self.assertIn("        export PYTHONPATH=/opt/qemu-tool "
                      "PYTHONDONTWRITEBYTECODE=1\n"
                      "        exec python3 -m qemu_tool run-vm \\", self.body)
        for word in ("pipx", "pip install", "venv", "pypi", "QEMU_TOOL_SRC",
                     "/qemu-tool-src"):
            self.assertNotIn(word, self.body)

    def test_a_missing_mount_says_so_before_python_does(self):
        """Docker makes a missing bind source as an empty directory."""
        self.assertIn(
            "        if [ ! -f /opt/qemu-tool/qemu_tool/__init__.py ]; then",
            self.body)
        self.assertIn("Start this stack with 'qemu-tool compose', or set "
                      "QEMU_TOOL_PKG", self.body)


class TestHardening(unittest.TestCase):
    """A uid is not a capability set.

    A container can run as uid 1000 and still hold NET_RAW, because Docker's
    default permitted set is granted independently of the user. These two
    lines are what make "unprivileged" true rather than approximately true.
    """

    def setUp(self):
        self.blocks = _blocks(_render())

    def test_every_service_drops_all_capabilities(self):
        # Through an anchor for the per-VM services, inline for the rest.
        for name in ("x-ernic-common", "x-qemu-common", "prometheus", "loki",
                     "alloy", "grafana", "tapsetup-1"):
            block = "\n".join(self.blocks[name])
            self.assertIn("cap_drop", block, name)
            self.assertIn("no-new-privileges:true", block, name)

    def test_tapsetup_drops_before_it_adds(self):
        """cap_add alone leaves Docker's default set underneath it, which is
        what this ran with: NET_ADMIN was the only capability anyone had
        thought about and thirteen others came along for free.
        """
        block = self.blocks["tapsetup-1"]
        drop = block.index("    cap_drop: [ALL]")
        add = block.index("    cap_add: [NET_ADMIN]")
        self.assertLess(drop, add)
        self.assertIn("    read_only: true", block)

    def test_nothing_is_privileged(self):
        body = _render()
        self.assertNotIn("privileged:", body)

    def test_only_tapsetup_adds_a_capability(self):
        adders = {
            name for name, lines in self.blocks.items()
            if any(ln.strip().startswith("cap_add") for ln in lines)
        }
        self.assertEqual(adders, {"tapsetup-1", "tapsetup-2"})


class TestDockerSocket(unittest.TestCase):
    """Alloy mounts /var/run/docker.sock directly to ship container logs.

    Anything that connects to that socket is root on the host. Accepted in
    this lab stack: the alternative (dockerapi proxy) was removed because its
    haproxy access log flooded quick-start output at ~10 lines per container
    per 5 s. Alloy runs with cap_drop: [ALL] and no-new-privileges; it holds
    no capabilities beyond the socket itself.
    """

    def setUp(self):
        self.body = _render()
        self.blocks = _blocks(self.body)

    def test_alloy_holds_the_socket(self):
        block = "\n".join(self.blocks["alloy"])
        self.assertIn("docker.sock", block)

    def test_exactly_one_service_holds_the_socket(self):
        holders = {
            name for name, lines in self.blocks.items()
            if any("docker.sock" in ln for ln in lines)
        }
        self.assertEqual(holders, {"alloy"})

    def test_alloy_uses_unix_socket_not_proxy(self):
        block = "\n".join(self.blocks["alloy"])
        self.assertNotIn("DOCKER_HOST=tcp://", block)


class TestCallerIdentity(unittest.TestCase):
    """The tool answers what the render asks, without overriding a choice."""

    def test_identity_is_the_real_uid_not_the_login_name(self):
        """getuid(), not getlogin() or $USER -- those answer "who owns the
        terminal", a different question under sudo, a systemd unit or CI.
        """
        ident = compose_mod._caller_identity()
        self.assertEqual(ident["CONTAINER_USER"],
                         f"{os.getuid()}:{os.getgid()}")

    def test_unset_is_filled_in(self):
        env: dict[str, str] = {}
        with mock.patch.dict(os.environ, {}, clear=True):
            compose_mod._apply_identity(env)
        self.assertEqual(env["CONTAINER_USER"],
                         f"{os.getuid()}:{os.getgid()}")

    def test_the_environment_wins(self):
        """Compose resolves the process environment first, so the tool must
        leave it alone, or the two disagree about the value.
        """
        env: dict[str, str] = {}
        with mock.patch.dict(os.environ, {"CONTAINER_USER": "7:7"}, clear=True):
            compose_mod._apply_identity(env)
        self.assertNotIn("CONTAINER_USER", env)

    def test_an_empty_environment_value_is_not_a_choice(self):
        """`CONTAINER_USER=` exported empty is not someone asking for root."""
        env: dict[str, str] = {}
        with mock.patch.dict(os.environ, {"CONTAINER_USER": ""}, clear=True):
            compose_mod._apply_identity(env)
        self.assertEqual(env["CONTAINER_USER"],
                         f"{os.getuid()}:{os.getgid()}")


class TestTeardown(unittest.TestCase):
    """Teardown enables every profile, and reports survivors.

    Prompted by a fleet found with prometheus, grafana and the stats exporter
    still running 41 hours after a `down --remove-orphans` that completed
    successfully.

    The obvious explanation -- that profile-gated services are filtered out
    of `down` -- was TESTED and is false: on compose v5.3.1, `up --profile
    metrics` followed by a plain `down`, `down --remove-orphans` or `stop`
    removes the gated container every time. So `--profile "*"` here is
    belt-and-braces rather than the fix, and the survivor check is the part
    that catches the symptom whatever causes it.
    """

    def test_teardown_verbs_enable_every_profile(self):
        for args in (["down"], ["down", "--remove-orphans"], ["stop"]):
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(
                    compose_mod._all_profiles_for_teardown(args),
                    ["--profile", "*"], args)

    def test_other_verbs_are_untouched(self):
        """`up` must NOT get every profile -- that would start the metrics
        services on a plain `up`, which is the opposite of what
        profiles are for."""
        for args in (["up", "-d"], ["ps"], ["logs", "-f"], ["config"]):
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(
                    compose_mod._all_profiles_for_teardown(args), [], args)

    def test_an_explicit_profile_is_respected(self):
        """`down --profile metrics` is someone scoping the teardown
        deliberately; overriding it would make the flag a lie."""
        for args in (["--profile", "metrics", "down"],
                     ["--profile=metrics", "down"]):
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(
                    compose_mod._all_profiles_for_teardown(args), [], args)

    def test_compose_profiles_env_counts_as_explicit(self):
        """It is how compose itself is told, so a tool that ignored it would
        disagree with a plain `docker compose` run beside it."""
        with mock.patch.dict(os.environ, {"COMPOSE_PROFILES": "metrics"}):
            self.assertEqual(
                compose_mod._all_profiles_for_teardown(["down"]), [])

    def test_survivors_are_reported(self):
        err = io.StringIO()
        with mock.patch.object(compose_mod.subprocess, "run") as run, \
             contextlib.redirect_stderr(err):
            run.return_value = mock.Mock(stdout="proj-grafana-1\nproj-prometheus-1\n")
            compose_mod._warn_about_survivors(["docker", "compose"],
                                              Path("/tmp"), {})
        self.assertIn("still running", err.getvalue())
        self.assertIn("proj-grafana-1", err.getvalue())
        self.assertIn("proj-prometheus-1", err.getvalue())

    def test_a_clean_teardown_says_nothing(self):
        err = io.StringIO()
        with mock.patch.object(compose_mod.subprocess, "run") as run, \
             contextlib.redirect_stderr(err):
            run.return_value = mock.Mock(stdout="")
            compose_mod._warn_about_survivors(["docker", "compose"],
                                              Path("/tmp"), {})
        self.assertEqual(err.getvalue(), "")

    def test_a_failed_probe_is_not_a_finding(self):
        """`docker ps` not answering is not evidence of survivors, and a
        teardown must not start reporting phantoms when the daemon is busy.
        """
        err = io.StringIO()
        with mock.patch.object(compose_mod.subprocess, "run",
                               side_effect=OSError("no daemon")), \
             contextlib.redirect_stderr(err):
            compose_mod._warn_about_survivors(["docker", "compose"],
                                              Path("/tmp"), {})
        self.assertEqual(err.getvalue(), "")


class TestDataDirs(unittest.TestCase):
    """The data directories are read back from the rendered stack."""

    def _stack(self, *volumes: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cdir = Path(tmp.name)
        (cdir / "docker-compose.yml").write_text(
            "services:\n  x:\n    volumes:\n"
            + "".join(f"      - {v}\n" for v in volumes))
        return cdir

    _LOKI = "/var/lib/qemu-tool/loki-data:/loki"

    def test_every_shipped_stack_names_all_three(self):
        """rocm-golden.xml sets neither <prom-data-dir> nor <grafana-data-dir>;
        the render still mounts a default for each, and Docker creates a
        missing one root-owned."""
        for stack in compose_mod._STACKS:
            with self.subTest(stack=stack):
                got = dict(compose_mod._data_dirs(compose_mod._compose_dir(stack)))
                self.assertEqual(
                    sorted(got),
                    ["grafana-data-dir", "loki-data-dir", "prom-data-dir"])
                for path in got.values():
                    self.assertTrue(path.is_absolute(), path)

    def test_a_read_only_asset_mount_is_not_a_data_dir(self):
        cdir = self._stack(
            "./grafana/dashboards:/var/lib/grafana/dashboards:ro",
            "/srv/g:/var/lib/grafana", "prom-vol:/prometheus")
        self.assertEqual(compose_mod._data_dirs(cdir),
                         [("grafana-data-dir", Path("/srv/g"))])

    def test_a_directory_with_no_compose_file_has_none(self):
        self.assertEqual(compose_mod._data_dirs(Path("/nonexistent-stack")), [])

    def test_an_uncreatable_data_dir_names_the_fix(self):
        """/var/lib/qemu-tool is root-owned on every host that ever ran this
        as root, so this fires for an operator doing nothing wrong -- and a
        bare "Permission denied" leaves them to work out the remedy.
        """
        err = io.StringIO()
        with mock.patch.object(compose_mod.Path, "mkdir",
                               side_effect=PermissionError(13, "Permission denied")), \
             contextlib.redirect_stderr(err):
            compose_mod._precreate_data_dirs(self._stack(self._LOKI))
        msg = err.getvalue()
        self.assertIn("<loki-data-dir> at /var/lib/qemu-tool/loki-data", msg)
        self.assertIn("sudo mkdir -p", msg)
        self.assertIn(f"sudo chown {os.getuid()}:{os.getgid()}", msg)

    def test_it_degrades_rather_than_failing(self):
        """The service that needs it may not be in the profiles being
        started -- loki is not in `metrics` -- so a stack that is otherwise
        fine must still come up."""
        with mock.patch.object(compose_mod.Path, "mkdir",
                               side_effect=PermissionError(13, "nope")), \
             contextlib.redirect_stderr(io.StringIO()):
            compose_mod._precreate_data_dirs(self._stack("/nope:/loki"))
        # no raise

    def test_a_stack_that_mounts_none_creates_none(self):
        cdir = self._stack("vfu-sockets:/run/vfu:ro")
        with mock.patch.object(compose_mod.Path, "mkdir") as mkdir:
            compose_mod._precreate_data_dirs(cdir)
        mkdir.assert_not_called()

    def test_a_mount_inside_a_data_dir_gets_its_mount_point(self):
        """Seen on a quick-start stack: `grafana-data/dashboards`, root:root
        0755, because the runtime makes a missing mount point itself and the
        dashboards are mounted inside the Grafana data directory."""
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "grafana-data"
            cdir = self._stack(
                "./grafana/provisioning:/etc/grafana/provisioning:ro",
                "./grafana/dashboards:/var/lib/grafana/dashboards:ro",
                f"{data}:/var/lib/grafana")
            self.assertEqual(compose_mod._nested_mount_points(cdir),
                             [data / "dashboards"])
            compose_mod._precreate_data_dirs(cdir)
            self.assertTrue((data / "dashboards").is_dir())
            self.assertEqual((data / "dashboards").stat().st_uid, os.getuid())

    def test_every_shipped_stack_has_that_one_nested_mount(self):
        for stack in compose_mod._STACKS:
            with self.subTest(stack=stack):
                cdir = compose_mod._compose_dir(stack)
                grafana = dict(compose_mod._data_dirs(cdir))["grafana-data-dir"]
                self.assertEqual(compose_mod._nested_mount_points(cdir),
                                 [grafana / "dashboards"])

    def test_quick_start_makes_it_too(self):
        """quick-start builds its own `docker compose` command and never
        goes through compose.run, so it has to make the call itself."""
        source = (REPO_ROOT / "qemu/qemu-tool/quick_start.py").read_text()
        body = source.split("def generate_stack(", 1)[1].split("\ndef ", 1)[0]
        self.assertLess(body.index("gen_compose_run("),
                        body.index("_precreate_data_dirs(state.stack_dir)"))

    def test_a_root_owned_data_dir_is_named(self):
        cdir = self._stack("/usr:/prometheus")
        err = io.StringIO()
        with mock.patch.object(compose_mod.os, "getuid", return_value=54321), \
             contextlib.redirect_stderr(err):
            compose_mod._warn_about_root_artifacts(None, cdir)
        self.assertIn("<prom-data-dir>", err.getvalue())


class TestRejectedValues(unittest.TestCase):
    def _refused(self, value: str) -> str:
        with mock.patch.dict(os.environ, {"CONTAINER_USER": value}):
            with self.assertRaises(SystemExit) as ctx:
                compose_mod.resolve_identity()
        return str(ctx.exception)

    def test_user_name_is_refused(self):
        """The images carry no passwd entry for the invoking uid; only
        nobody has one. Docker resolves a name against the image and fails at
        container create.
        """
        msg = self._refused("stebates")
        self.assertIn("CONTAINER_USER", msg)
        self.assertIn("<uid>:<gid>", msg)
        self.assertIn("the environment", msg)

    def test_bare_uid_is_refused(self):
        self.assertIn("numeric", self._refused("1000"))

    def test_shell_variable_spelling_is_refused(self):
        """The spelling people try first: bash exports neither UID nor GID,
        so a literal that survives to compose becomes ":", which Docker runs
        as root.
        """
        msg = self._refused("${UID}:${GID}")
        self.assertIn("bash exports neither", msg)


if __name__ == "__main__":
    unittest.main()
