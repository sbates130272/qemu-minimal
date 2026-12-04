"""Tests for `qemu-tool check-system`.

Two things are worth pinning here, and neither is "does it print".

The first is the exit status. This command exists to be run from a script and
from CI, so the difference between "this host cannot run the stacks" and
"this host is merely tight" has to be mechanical, not a matter of reading the
output. A warn that failed the command would get it disabled; a FAIL that
did not would make it pointless.

The second is that quick-start and this command share one implementation.
The repo has been bitten by a documented path and its CI equivalent drifting
apart -- it is why `report-for-vm-rocm-golden` runs `qemu-tool quick-start`
itself rather than a copy of its steps -- and a preflight that slowly stops
matching the standalone checker is the same failure in miniature.

Stdlib unittest, like the rest of tests/. Run with:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent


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
from qemu_tool import check_system as cs  # noqa: E402
from qemu_tool.check_system import Result  # noqa: E402
from qemu_tool import quick_start  # noqa: E402


def _run(argv_env: list[Path] | None = None) -> tuple[str, int]:
    """Run the report, capturing stdout and the exit status."""
    buf = io.StringIO()
    code = 0
    try:
        with redirect_stdout(buf):
            cs.run(argv_env)
    except SystemExit as exc:
        code = exc.code or 0
    return buf.getvalue(), code


def _groups(*statuses: str) -> list[tuple[str, list[Result]]]:
    """A synthetic report with exactly the statuses named."""
    return [("Synthetic", [Result(f"check {n}", s) for n, s in enumerate(statuses)])]


class TestExitStatus(unittest.TestCase):
    """The FAIL/warn -> exit-status policy, against synthetic results.

    Deliberately NOT against this host. The first version of these tests
    asserted "a clean host exits 0" by running the real checks, which is not
    a property of this code: a GitHub runner has no usable KVM,
    check-system correctly calls that blocking, and both tests went red on a
    PR that had not touched them. What is being tested is the mapping from
    results to exit status, so the results are supplied.
    """

    def test_a_fail_exits_nonzero(self):
        self.assertEqual(cs.report(_groups(cs._FAIL)), 1)

    def test_a_warning_alone_exits_zero(self):
        """Otherwise the command gets disabled in whatever runs it.

        A host that is merely oversubscribed still boots a fleet; it loses
        guests to the mesh manager's heartbeat, which is worth saying and not
        worth refusing over.
        """
        self.assertEqual(cs.report(_groups(cs._WARN, cs._WARN)), 0)

    def test_warnings_do_not_mask_a_failure(self):
        self.assertEqual(cs.report(_groups(cs._WARN, cs._FAIL, cs._OK)), 1)

    def test_all_clear_exits_zero(self):
        self.assertEqual(cs.report(_groups(cs._OK, cs._OK, cs._SKIP)), 0)

    def test_the_tally_counts_each_kind(self):
        groups = _groups(cs._OK, cs._WARN, cs._FAIL, cs._WARN, cs._SKIP)
        self.assertEqual(cs.tally(groups), (1, 2))

    def test_the_summary_line_says_which(self):
        out = io.StringIO()
        with redirect_stdout(out):
            cs.report(_groups(cs._FAIL, cs._WARN))
        self.assertIn("1 blocking problem(s), 1 warning(s)", out.getvalue())


class TestRealHost(unittest.TestCase):
    """That `collect()` runs here at all, whatever this host's answers are.

    No assertion on the verdict: on a runner it is a failure (no KVM) and on
    a workstation it is usually a pass, and neither is a fact about this
    code.
    """

    def test_every_section_is_reported(self):
        titles = [title for title, _ in cs.collect([])]
        self.assertEqual(titles, ["Tools", "Docker", "Virtualisation",
                                  "Container identity", "Settings",
                                  "Capacity", "Images"])

    def test_a_sub_floor_vcpu_count_is_blocking_anywhere(self):
        """Below 4 vCPU ionic_rdma never probes, and the only symptom is a
        line in a guest log nobody is reading. Host-independent: this is a
        settings fact, so it must be a FAIL on any machine.
        """
        with tempfile.TemporaryDirectory() as tmp:
            layer = Path(tmp) / "fleet.xml"
            layer.write_text(
                "<fleet xmlns='http://qemu-tool/fleet/1.0'>"
                "<vm-count>2</vm-count><vm-vcpus>2</vm-vcpus></fleet>\n")
            groups = cs.collect([layer])
        floor = [r for _, rs in groups for r in rs if r.name == "<vm-vcpus> floor"]
        self.assertEqual([r.status for r in floor], [cs._FAIL])



class TestSettingsValidity(unittest.TestCase):
    """A settings file that is not valid fleet XML is a blocking failure.

    Host-independent for the same reason the vCPU floor is: it is a fact
    about the file. The report names the file and the element, and still
    runs to the end rather than dying on the first unparsable layer.
    """

    NS = "xmlns='http://qemu-tool/fleet/1.0'"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def _layer(self, name: str, body: str) -> Path:
        path = self.tmp / name
        path.write_text(f"<fleet {self.NS}>{body}</fleet>\n")
        return path

    def _settings(self, layers: list[Path]) -> list[Result]:
        groups = dict(cs.collect(layers))
        return [r for r in groups["Settings"] if "valid fleet XML" in r.name]

    def test_a_valid_file_gets_an_ok_line(self):
        results = self._settings([self._layer("fleet.xml", "<vm-count>2</vm-count>")])
        self.assertEqual([r.status for r in results], [cs._OK])

    def test_the_committed_default_is_valid(self):
        default = REPO_ROOT / "qemu" / "stacks" / "rocm-golden.xml"
        self.assertEqual([r.status for r in self._settings([default])], [cs._OK])

    def test_an_unknown_element_fails_naming_file_and_element(self):
        layer = self._layer("fleet.xml", "<vm-vcpu>4</vm-vcpu>")
        (result,) = self._settings([layer])
        self.assertEqual(result.status, cs._FAIL)
        self.assertIn(str(layer), result.detail)
        self.assertIn("unknown element <vm-vcpu>", result.detail)
        self.assertIn("did you mean <vm-vcpus>?", result.detail)

    def test_a_repeated_element_fails(self):
        layer = self._layer("fleet.xml",
                            "<vm-count>2</vm-count><vm-count>3</vm-count>")
        (result,) = self._settings([layer])
        self.assertEqual(result.status, cs._FAIL)
        self.assertIn("<vm-count> appears more than once", result.detail)

    def test_each_layer_is_judged_and_the_bad_one_is_named(self):
        base = self._layer("fleet.xml", "<vm-count>2</vm-count>")
        overlay = self._layer("overlay.xml", "<logs-enabled>false</logs-enabled>")
        results = self._settings([base, overlay])
        self.assertEqual([r.status for r in results], [cs._OK, cs._FAIL])
        self.assertIn(str(overlay), results[1].detail)
        self.assertNotIn(str(base), results[1].detail)

    def test_every_problem_gets_its_own_line(self):
        layer = self._layer("fleet.xml",
                            "<vm-vcpu>4</vm-vcpu><vm-count>many</vm-count>")
        results = self._settings([layer])
        self.assertEqual([r.status for r in results], [cs._FAIL, cs._FAIL])

    def test_xml_that_is_not_well_formed_fails_and_the_report_finishes(self):
        layer = self.tmp / "fleet.xml"
        layer.write_text(f"<fleet {self.NS}><vm-count>2</vm-cout></fleet>")
        groups = cs.collect([layer])
        self.assertEqual([title for title, _ in groups][-1], "Images")
        (result,) = [r for r in dict(groups)["Settings"]
                     if "valid fleet XML" in r.name]
        self.assertEqual(result.status, cs._FAIL)
        self.assertIn("XML parse error", result.detail)

    def test_an_invalid_file_sets_the_exit_status(self):
        layer = self._layer("fleet.xml", "<vm-vcpu>4</vm-vcpu>")
        out, code = _run([layer])
        self.assertEqual(code, 1)
        self.assertIn("[ FAIL ]   valid fleet XML", out)
        self.assertIn("unknown element <vm-vcpu>", out)

    def test_the_validity_check_is_the_parser_itself(self):
        """Identity, as with quick-start's preflight: check must not grow a
        second opinion about what a valid fleet file is."""
        from qemu_tool.fleet_xml import FleetXml

        self.assertIs(cs.FleetXml, FleetXml)
        self.assertIs(quick_start.FleetXml, FleetXml)


class TestIdentity(unittest.TestCase):
    """The uid is reported even when it is fine.

    "Which uid did my fleet run as" used to have a surprising answer -- every
    stack ran as root -- so stating it is the point rather than noise.
    """

    def test_the_caller_is_reported(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            out, _ = _run([])
        self.assertIn("container identity", out)
        self.assertIn(f"{os.getuid()}:{os.getgid()}", out)

    def test_a_bad_value_is_a_blocking_failure(self):
        """And caught HERE, not at `docker compose up`.

        By then the quickstart has pulled a ~2 GB image and written a stack
        directory, and the error is a compose interpolation message that does
        not name the env var's source.
        """
        with mock.patch.dict(os.environ, {"CONTAINER_USER": "nobody"}):
            out, code = _run([])
        self.assertEqual(code, 1)
        self.assertIn("FAIL", out)
        self.assertIn("numeric", out)

    def test_the_source_is_named(self):
        """Three places can set this, and which one did is the useful half."""
        with mock.patch.dict(os.environ, {"CONTAINER_USER": "4242:4242"}):
            out, _ = _run([])
        self.assertIn("4242:4242 (from the environment)", out)


class TestSharedWithQuickStart(unittest.TestCase):
    """One implementation, two callers.

    Identity, not equality: quick_start must be calling *these* functions,
    not its own copies that happen to agree today.
    """

    def test_quick_start_uses_this_kvm_check(self):
        self.assertIs(quick_start._kvm_usable, cs.kvm_usable)

    def test_quick_start_uses_this_compose_check(self):
        self.assertIs(quick_start._docker_compose_ok, cs.docker_compose_ok)

    def test_quick_start_uses_this_free_space_helper(self):
        self.assertIs(quick_start._free_gb, cs.free_gb)

    def test_the_tool_lists_are_deliberately_different(self):
        """Not an oversight, so it gets a test rather than a comment alone.

        quick-start needs oras, ansible-playbook and ssh outright: it pulls a
        published qcow2, provisions the guests and reaches them. check-system
        cannot assume any of that, because a host that only runs `qemu-tool
        compose` against an image it already has needs none of them -- so
        there they are optional and failing the host for their absence would
        be wrong.
        """
        self.assertIn("oras", quick_start._TOOL_HINTS)
        self.assertNotIn("oras", cs._REQUIRED_TOOLS)
        self.assertIn("oras", cs._OPTIONAL_TOOLS)
        # docker is the one neither can do without.
        self.assertIn("docker", cs._REQUIRED_TOOLS)


class TestFreshHost(unittest.TestCase):
    """What a base Ubuntu 26.04 host with a PyPI install is told.

    From one run on a new EC2 instance, 2026-12-04: the check named every
    missing tool, and its advice was a URL, a Galaxy install nobody needed
    and no word that the tests want a checkout.
    """

    def test_quick_start_looks_for_the_checkout_with_this_function(self):
        self.assertIs(quick_start.find_checkout, cs.find_checkout)
        self.assertIs(quick_start.checkout_hint, cs.checkout_hint)

    def test_a_checkout_is_found_from_inside_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "ansible" / "playbooks").mkdir(parents=True)
            (root / "ansible" / "playbooks" / "vm-quickstart.yml").touch()
            (root / "qemu").mkdir()
            (root / "qemu" / "pyproject.toml").touch()
            deep = root / "qemu" / "qemu-tool"
            deep.mkdir()
            self.assertEqual(cs.find_checkout(deep), root)
            self.assertIsNone(cs.find_checkout(root.parent))

    def test_no_checkout_is_a_warning_that_says_how_to_get_one(self):
        with mock.patch.object(cs, "find_checkout", return_value=None):
            (result,) = cs._check_checkout()
        self.assertEqual(result.status, cs._WARN)
        self.assertIn("runs no test", result.detail)
        self.assertIn("git clone", result.hint)
        self.assertIn("--repo-root", result.hint)

    def test_the_checkout_line_is_in_the_report(self):
        names = [r.name for _, rs in cs.collect() for r in rs]
        self.assertIn("checkout for the playbooks", names)

    def test_the_hints_name_packages_and_uv(self):
        for hints in (cs._REQUIRED_TOOLS["docker"],
                      quick_start._TOOL_HINTS["docker"]):
            self.assertIn("docker.io docker-compose-v2", hints)
        for hint in (cs._OPTIONAL_TOOLS["oras"][1],
                     quick_start._TOOL_HINTS["oras"]):
            self.assertIn("apt install oras", hint)
            # Ubuntu 26.04's 1.3.0 pulled the image and its keypair.
            self.assertNotIn("1.3.4", hint)
        for hint in (cs._OPTIONAL_TOOLS["ansible-playbook"][1],
                     quick_start._TOOL_HINTS["ansible-playbook"]):
            self.assertIn("uv tool install", hint)
            self.assertNotIn("apt install ansible", hint)
            # The default quick-start test passed with no collection.
            self.assertNotIn("ansible-galaxy", hint)

    def test_a_kvm_failure_says_which_group_and_how(self):
        with mock.patch.object(cs, "kvm_usable",
                               return_value=(False, "cannot be opened")):
            (result,) = cs._check_kvm()
        self.assertIn("usermod -aG kvm", result.hint)
        self.assertIn("log out and back in", result.hint)


class TestReadOnly(unittest.TestCase):
    """It must be safe on a host you have not decided to use yet."""

    def test_a_missing_images_dir_is_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nope"
            layer = Path(tmp) / "fleet.xml"
            layer.write_text(
                "<fleet xmlns='http://qemu-tool/fleet/1.0'>"
                f"<vm-images-dir>{target}</vm-images-dir></fleet>\n")
            out, _ = _run([layer])
            self.assertFalse(target.exists())
        self.assertIn("does not exist", out)


class TestLayersMerge(unittest.TestCase):
    """What only shows when layers are laid over each other is reported too."""

    NS = TestSettingsValidity.NS
    BLOCK = ("<devices><server type='ernic' id='n'/>"
             "<server type='rocjitsu' id='g'/></devices>")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def _layer(self, name: str, body: str) -> Path:
        path = self.tmp / name
        path.write_text(f"<fleet {self.NS}>{body}</fleet>\n")
        return path

    def _merge(self, layers: list[Path]) -> list[Result]:
        groups = dict(cs.collect(layers))
        return [r for r in groups["Settings"] if "layers merge" in r.name]

    def test_layers_that_merge_add_no_line(self):
        self.assertEqual(self._merge([
            self._layer("a.xml", "<ernic-per-vm>2</ernic-per-vm>"),
            self._layer("b.xml", self.BLOCK)]), [])

    def test_an_id_given_two_types_fails_naming_the_layer(self):
        late = self._layer("b.xml", "<devices><server type='rocjitsu' id='n'/></devices>")
        (result,) = self._merge([self._layer("a.xml", self.BLOCK), late])
        self.assertEqual(result.status, cs._FAIL)
        self.assertIn(str(late), result.detail)
        self.assertIn("id='n'", result.detail)

    def test_a_count_after_a_block_fails_naming_the_layer(self):
        late = self._layer("b.xml", "<sdxi-per-vm>1</sdxi-per-vm>")
        (result,) = self._merge([self._layer("a.xml", self.BLOCK), late])
        self.assertEqual(result.status, cs._FAIL)
        self.assertIn(str(late), result.detail)
        self.assertIn("<sdxi-per-vm>1 has no effect", result.detail)


if __name__ == "__main__":
    unittest.main()
