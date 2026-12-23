"""`qemu-tool check-system` -- is this host able to run the stacks?

Every failure this reports has been seen in the wild, and most of them
present somewhere other than where they are caused: a missing kvm group looks
like slow guests, an unreadable /dev/net/tun looks like a worker bug, a
CONTAINER_USER typo looks like a stack that will not start for reasons the
error does not name. The point of this command is to ask all of it up front,
cheaply, before anything has been pulled or written.

It is the same code `qemu-tool quick-start` runs in its preflight, not a copy
of it -- quick_start imports from here. The repo has been bitten before by a
documented path and its CI equivalent drifting apart, so there is one
implementation and two callers.

Nothing here writes anything or needs sudo. Read-only by construction, so it
is safe to run on a host you have not decided to use yet.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import settings
from .compose import resolve_identity
from .fleet_xml import FleetConfig, FleetXml
from .ports import is_loopback

# Exit codes. A WARN does not fail the command: a host that is merely tight
# still works, and a check-system that cried wolf would stop being run.
_OK, _WARN, _FAIL, _SKIP = "ok", "warn", "FAIL", "skip"

_MARK = {_OK: "  ok  ", _WARN: " warn ", _FAIL: " FAIL ", _SKIP: " skip "}


@dataclass
class Result:
    name: str
    status: str
    detail: str = ""
    # What to do about it. Only read for warn/FAIL, where "this is broken" is
    # worth much less than "this is broken, here is the package".
    hint: str = ""


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

# Split by what actually needs them, because a host that only ever runs
# `qemu-tool compose` against a published image does not need oras or
# ansible, and failing it for their absence would be wrong.
_REQUIRED_TOOLS = {
    "docker": "apt install docker.io docker-compose-v2, or Docker Engine "
              "with the compose plugin (https://docs.docker.com/engine/install/)",
}
_OPTIONAL_TOOLS = {
    "oras": ("pulls the published guest qcow2 for gen-vm and quick-start",
             "apt install oras where the archive has it (Ubuntu 26.04 "
             "does), else https://oras.land/docs/installation"),
    "ansible-playbook": ("provisions guests (vm-rocm-golden.yml, vm-quickstart.yml)",
                         "uv tool install --with-executables-from "
                         "ansible-core ansible"),
    "ssh": ("reaches guests; qemu-tool ssh and every playbook need it",
            "apt install openssh-client"),
    "qemu-img": ("creates and compacts the overlay qcow2s in gen-vm",
                 "apt install qemu-utils"),
    "sudo": ("only run-vm's --mgmt-nic path, which configures a host "
             "bridge and dnsmasq",
             "apt install sudo"),
}


def _check_tools() -> list[Result]:
    out: list[Result] = []
    for tool, hint in _REQUIRED_TOOLS.items():
        found = shutil.which(tool)
        out.append(Result(f"{tool} on PATH",
                          _OK if found else _FAIL,
                          found or "not found", "" if found else hint))
    for tool, (what, hint) in _OPTIONAL_TOOLS.items():
        found = shutil.which(tool)
        out.append(Result(
            f"{tool} on PATH", _OK if found else _WARN,
            found or f"not found -- {what}", "" if found else hint))
    return out


# ---------------------------------------------------------------------------
# Docker
# ---------------------------------------------------------------------------

def docker_compose_ok() -> bool:
    try:
        return subprocess.run(["docker", "compose", "version"],
                              stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode == 0
    except OSError:
        return False


# The first Docker Engine that keeps a port published on a loopback address
# to this host. Before it a machine on the same L2 segment could reach one,
# and could route straight to a container's bridge address (the 28.0.0
# release notes, moby/moby#49325). <publish-bind-addr>127.0.0.1 is only
# "this host only" from here up.
LOOPBACK_SAFE_ENGINE = (28, 0)


def loopback_publish_is_local(version: str) -> bool | None:
    """Whether Docker Engine `version` keeps a loopback publish to this host.

    None when the text does not start with major.minor: a daemon that could
    not be asked, or a version string this does not know how to read.
    """
    parts = version.strip().split(".")
    try:
        return (int(parts[0]), int(parts[1])) >= LOOPBACK_SAFE_ENGINE
    except (ValueError, IndexError):
        return None


def _engine_version() -> str:
    try:
        return subprocess.run(
            ["docker", "version", "--format", "{{.Server.Version}}"],
            capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def engine_result(version: str) -> Result:
    """The `docker engine` line: the version, and what it means for loopback."""
    local = loopback_publish_is_local(version)
    if local is None:
        return Result("docker engine", _SKIP,
                      "the daemon did not report a version")
    if local:
        return Result("docker engine", _OK, version)
    floor = ".".join(str(n) for n in LOOPBACK_SAFE_ENGINE)
    return Result(
        "docker engine", _WARN,
        f"{version}: a port published on 127.0.0.1 is reachable from "
        f"machines on this host's network segment",
        f"Docker Engine {floor} is the first to keep a loopback publish to "
        f"the host; upgrade, or firewall the stack's SSH and Grafana ports")


def _check_docker() -> list[Result]:
    if shutil.which("docker") is None:
        return [Result("docker compose plugin", _SKIP, "docker not on PATH")]
    out = [Result(
        "docker compose plugin",
        _OK if docker_compose_ok() else _FAIL,
        "", "`docker compose version` failed: the plugin is missing (apt "
            "install docker-compose-v2), or this user cannot reach the daemon")]
    # Separated from the plugin check because the fix is different and the
    # symptom is identical -- "permission denied while trying to connect to
    # the Docker daemon socket" is what both look like from here.
    try:
        import grp

        docker_gid = grp.getgrnam("docker").gr_gid
        in_group = docker_gid in os.getgroups() or os.getuid() == 0
        out.append(Result(
            "docker group membership",
            _OK if in_group else _WARN,
            f"gid {docker_gid}" + ("" if in_group else " -- you are not in it"),
            "" if in_group else
            f"sudo usermod -aG docker {os.environ.get('USER', '$USER')}, "
            "then log out and back in"))
    except KeyError:
        # No docker group at all. Rootless Docker and a socket owned another
        # way are both legitimate, so this is only worth a line if the daemon
        # is also unreachable -- which the check above already said.
        out.append(Result("docker group membership", _SKIP,
                          "no docker group on this host"))
    out.append(engine_result(_engine_version()))
    return out


# ---------------------------------------------------------------------------
# KVM and the container identity
# ---------------------------------------------------------------------------

def kvm_usable() -> tuple[bool, str]:
    """The ioctl, not the node.

    A device node can exist and still be non-functional, and QEMU falls back
    to TCG without saying so. Guests under TCG will not finish inside any
    timeout worth setting, so this presents as "the fleet is hanging".
    """
    if not Path("/dev/kvm").exists():
        return False, "/dev/kvm is missing"
    try:
        import fcntl

        fd = os.open("/dev/kvm", os.O_RDWR)
    except OSError as exc:
        return False, (f"/dev/kvm cannot be opened ({exc.strerror}) -- "
                       "are you in the kvm group?")
    try:
        fcntl.ioctl(fd, 0xAE00, 0)
    except OSError as exc:
        return False, (f"/dev/kvm is present but KVM_GET_API_VERSION failed "
                       f"({exc.strerror})")
    finally:
        os.close(fd)
    return True, ""


def _check_kvm() -> list[Result]:
    ok, why = kvm_usable()
    return [Result("/dev/kvm usable", _OK if ok else _FAIL, why,
                   "" if ok else "without KVM the guests run under TCG and "
                                 "never finish; check virtualisation is "
                                 "enabled in firmware (on a cloud instance, "
                                 "nested virtualisation) and that you are in "
                                 "the kvm group: sudo usermod -aG kvm "
                                 f"{os.environ.get('USER', '$USER')}, then "
                                 "log out and back in")]


def _check_identity() -> list[Result]:
    """Who the containers will run as, stated outright.

    Worth a line of its own even when it is fine, because "which uid did my
    fleet run as" used to have a surprising answer: every stack ran as root
    until the reference became unconditional. Printing it makes the new
    default visible rather than merely true.
    """
    try:
        ident, source = resolve_identity()
    except SystemExit as exc:
        return [Result("container identity", _FAIL, str(exc).splitlines()[0],
                       "CONTAINER_USER must be numeric <uid>:<gid>, or unset")]
    out = [Result("container identity", _OK,
                  f"{ident['CONTAINER_USER']} (from {source})")]
    gid = ident.get("CONTAINER_KVM_GID")
    out.append(Result(
        "kvm gid for containers", _OK if gid else _FAIL,
        gid or "could not determine the gid that owns /dev/kvm",
        "" if gid else "a container given a uid holds no supplementary "
                       "groups, so QEMU could not open /dev/kvm. Set "
                       "CONTAINER_KVM_GID explicitly."))
    return out


def _check_tun() -> list[Result]:
    """/dev/net/tun, which only an <ernic-tap> fleet needs.

    A warning and not a failure: a fleet with <ernic-tap> off never
    touches it. But without it a tap fleet has no guest
    Ethernet at all -- ARP goes unanswered and ib_send_bw cannot do its
    out-of-band exchange -- and that presents as an RDMA failure, nowhere
    near the missing device node.
    """
    path = Path("/dev/net/tun")
    if not path.exists():
        return [Result("/dev/net/tun", _WARN, "missing",
                       "needed only by <ernic-tap> fleets, which cannot do "
                       "inter-node RDMA without it: modprobe tun")]
    return [Result("/dev/net/tun", _OK, "")]


# ---------------------------------------------------------------------------
# Capacity
# ---------------------------------------------------------------------------

def _mem_total_mb() -> int:
    try:
        kb = next(int(line.split()[1])
                  for line in Path("/proc/meminfo").read_text().splitlines()
                  if line.startswith("MemTotal:"))
        return kb // 1024
    except (OSError, StopIteration):
        return 0


def free_gb(path: Path) -> float:
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return shutil.disk_usage(probe).free / 1024 ** 3


def _check_capacity(fleet: FleetConfig | None) -> list[Result]:
    cores = os.cpu_count() or 1
    mem_mb = _mem_total_mb()
    out = [Result("cpu", _OK, f"{cores} cores"),
           Result("memory", _OK, f"{mem_mb // 1024} GiB")]

    # The vCPU budget, against the fleet this host's settings describe. Not a
    # failure: an oversubscribed host still boots, it just loses guests to the
    # mesh manager's untunable 20 s heartbeat, which presents as
    # "vfio-user: timed out waiting for reply" (AGENTS.md issue 14).
    # One value for every guest, or one for each. A list of another length
    # is the generator's to refuse; here it is summed as it stands.
    each = fleet.vm_vcpus if fleet else (0,)
    count = fleet.count if fleet else 0
    total = each[0] * count if len(each) == 1 else sum(each)
    vcpus = min(each)
    if all(each) and count:
        budget = cores * 5 // 4
        over = total > budget
        shape = (f"{count} x {vcpus}" if len(each) == 1
                 else " + ".join(str(v) for v in each))
        out.append(Result(
            "vCPU budget", _WARN if over else _OK,
            f"{shape} vCPU = {total} against {cores} cores",
            "expect heartbeat evictions and lost guests (AGENTS.md issue 14); "
            "reduce <vm-count> or <vm-vcpus>" if over else ""))
        if vcpus < 4:
            out.append(Result(
                "<vm-vcpus> floor", _FAIL, f"{vcpus}",
                "below 4 vCPU ionic_rdma never probes, and the only symptom "
                "is a line in a guest log nobody is reading"))

    # /dev/shm is NOT where guest RAM is accounted -- a memfd is anonymous and
    # charged to the cgroup as shmem -- but shm_size must still be >= <vm-vmem>
    # or QEMU refuses to allocate the backend, so the mount has to be big
    # enough to cap it.
    try:
        shm_gb = shutil.disk_usage("/dev/shm").total / 1024 ** 3
        out.append(Result("/dev/shm", _OK, f"{shm_gb:.0f} GiB total"))
    except OSError:
        out.append(Result("/dev/shm", _WARN, "not readable"))
    return out


def _check_images_dir(fleet: FleetConfig | None) -> list[Result]:
    raw = fleet.vm_images_dir if fleet else ""
    if not raw:
        return [Result("<vm-images-dir>", _SKIP, "not set in any settings file")]
    path = Path(raw)
    if not path.is_dir():
        return [Result("<vm-images-dir>", _WARN, f"{path} does not exist",
                       "gen-vm will create it, or point <vm-images-dir> "
                       "somewhere that exists")]
    out = [Result("<vm-images-dir>", _OK, str(path))]
    writable = os.access(path, os.W_OK | os.X_OK)
    out.append(Result("  writable by you", _OK if writable else _FAIL,
                      "" if writable else f"{path} is not writable",
                      "" if writable else "gen-vm writes the overlay qcow2s "
                                          "here"))
    gb = free_gb(path)
    # The published backing qcow2 is ~2 GB compressed and ~8.5 GB unpacked
    # (20261117.g481c892: 8,379,301,888 bytes, 7.8 GiB, pulled;
    # 20261117.g80c17f8 unpacked to 8,422,096,896), plus an overlay per
    # guest. 30 is the figure quick-start warns at, not a recommendation.
    out.append(Result("  free space", _OK if gb >= 30 else _WARN,
                      f"{gb:.0f} GiB free",
                      "" if gb >= 30 else "a published backing image unpacks "
                                          "to ~8 GiB before any overlay"))

    # The root-era artifacts. Same check `qemu-tool compose up` makes, said
    # here before anything has been started: a root-owned NVMe qcow2 is 0644
    # and QEMU opens a drive read-write, so the guest does not boot at all
    # rather than merely owning the wrong file.
    uid = os.getuid()
    try:
        stale = [p for p in sorted(path.glob("*-nvme*.qcow2"))
                 if p.stat().st_uid != uid]
    except OSError:
        stale = []
    if stale:
        out.append(Result(
            "  ownership", _WARN,
            f"{len(stale)} NVMe qcow2 not owned by uid {uid} "
            f"(e.g. {stale[0].name})",
            "left by a root-era run; delete them, they are scratch"))
    else:
        out.append(Result("  ownership", _OK, f"everything is uid {uid}"))
    return out


def _check_settings(layers: list[Path]) -> list[Result]:
    """Which settings file qemu-tool would actually read, and whether it parses.

    Printed because the search path has five entries and the answer surprises
    people -- a stale fleet.xml in the working directory outranks the system
    one, and a fleet then runs with half-remembered values.

    Validity is FleetXml.problems(), the same strict parse every subcommand
    enforces, so a file this passes is a file they accept. One FAIL line per
    problem: a misspelt element names itself and its file.
    """
    if not layers:
        return [Result("settings file", _WARN, "none found on the search path",
                       "quick-start needs none: it runs its flavor's own "
                       "file. For the other commands pass --xml")]
    out: list[Result] = []
    for index, path in enumerate(layers):
        out.append(Result("  overlay" if index else "settings file", _OK,
                          str(path)))
        problems = FleetXml.problems(path)
        if not problems:
            out.append(Result("  valid fleet XML", _OK, ""))
        for problem in problems:
            out.append(Result(
                "  valid fleet XML", _FAIL, problem,
                "every subcommand refuses this file until it is fixed; the "
                "elements are listed in qemu-tool(1) and qemu/stacks/rocm-golden.xml"))
    for problem in FleetXml.layer_problems(list(layers)):
        out.append(Result(
            "  layers merge", _FAIL, problem,
            "every subcommand refuses these layers together; a <devices> "
            "entry keeps its type, and the block replaces the per-VM counts"))
    return out


def _check_exposure(fleet: FleetConfig | None) -> list[Result]:
    """Which host address a stack's ports are published on, and who that lets in.

    Every guest's SSH port and Grafana's bind to <publish-bind-addr>. A guest
    from the published image accepts a key and a password that are both
    public, as a user with sudo, and Grafana has anonymous admin on, so any
    address but loopback is a root shell in every guest for whoever can reach
    this host. A warning and not a failure: on a lab network it is sometimes
    exactly what is wanted, and it stops nothing starting.
    """
    addr = ((fleet.publish_bind_addr if fleet else "")
            or FleetConfig.publish_bind_addr)
    try:
        local = is_loopback(addr)
    except ValueError:
        # Only a FleetConfig built in code can hold this; the parser refuses it.
        return [Result("<publish-bind-addr>", _FAIL, f"{addr!r}",
                       "not an IPv4 or IPv6 address")]
    if local:
        return [Result("<publish-bind-addr>", _OK,
                       f"{addr}: guest SSH and Grafana answer on this host only")]
    return [Result(
        "<publish-bind-addr>", _WARN,
        f"{addr}: guest SSH and Grafana are reachable from other machines",
        "a guest from the published image takes a public key and password "
        "as a user with sudo, and Grafana has anonymous admin; "
        "127.0.0.1 keeps both to this host")]


def find_checkout(*starts: Path) -> Path | None:
    """The qemu-minimal checkout above one of `starts`, or None.

    Two things live only in a checkout: the playbooks, which configure and
    test the guests, and the qemu/ source tree a stack can mount into its
    containers. Neither ships in the wheel.
    """
    for start in starts:
        for candidate in (start, *start.parents):
            if (candidate / "ansible" / "playbooks" / "vm-quickstart.yml").is_file() \
                    and (candidate / "qemu" / "pyproject.toml").is_file():
                return candidate
    return None


def checkout_hint() -> str:
    """How to get the checkout that goes with this install."""
    from . import __version__

    tag = f"v{__version__}" if __version__[:1].isdigit() else "<the release tag>"
    return (f"git clone --depth 1 --branch {tag} "
            "https://github.com/sbates130272/qemu-minimal.git, then "
            "qemu-tool quick-start --repo-root qemu-minimal test")


def _check_checkout() -> list[Result]:
    """Whether quick-start will find the playbooks, which are not in the wheel.

    A warning: an install from PyPI boots the guests of every flavor without
    one. What it cannot do is configure and test them, and quick-start then
    exits 0 having run no test.
    """
    found = find_checkout(Path(__file__).resolve(), Path.cwd().resolve())
    if found:
        return [Result("checkout for the playbooks", _OK, str(found))]
    return [Result(
        "checkout for the playbooks", _WARN,
        "none found -- quick-start boots the guests and runs no test",
        checkout_hint())]


def _check_qemu_tool() -> list[Result]:
    """Which qemu-tool is on PATH, which is not always this one.

    The CI images ship a qemu-tool of their own, and a pipx install does not
    replace it unless PIPX_BIN_DIR says so. Running a check from one copy and
    a fleet from another is a confusing afternoon.
    """
    found = shutil.which("qemu-tool")
    if not found:
        return [Result("qemu-tool on PATH", _WARN, "not found",
                       "this is fine when running as `python3 -m qemu_tool`")]
    return [Result("qemu-tool on PATH", _OK, found)]


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def collect(xml: list[Path] | None = None) -> list[tuple[str, list[Result]]]:
    """Every check, grouped by area, with nothing printed and nothing exited.

    Split from run() so the exit-status POLICY can be tested without
    depending on the machine the tests run on. The first version of the
    tests asserted "a clean host exits 0" against the real host, which is
    not a property of this code at all: a GitHub runner has no usable KVM,
    check-system correctly calls that a blocking failure, and two tests went
    red on a PR that had not touched them.
    """
    layers = settings.find(xml)
    try:
        fleet = settings.load_fleet(layers) if layers else None
    except SystemExit:
        # A settings file this tool cannot parse is itself the finding, and
        # _check_settings reports it; better than dying halfway through.
        fleet = None

    return [
        ("Tools", _check_tools()),
        ("Docker", _check_docker()),
        ("Virtualisation", _check_kvm() + _check_tun()),
        ("Container identity", _check_identity()),
        ("Settings", _check_settings(layers) + _check_exposure(fleet)
         + _check_qemu_tool() + _check_checkout()),
        ("Capacity", _check_capacity(fleet)),
        ("Images", _check_images_dir(fleet)),
    ]


def tally(groups: list[tuple[str, list[Result]]]) -> tuple[int, int]:
    """(blocking failures, warnings) across every group."""
    failed = sum(1 for _, rs in groups for r in rs if r.status == _FAIL)
    warned = sum(1 for _, rs in groups for r in rs if r.status == _WARN)
    return failed, warned


def report(groups: list[tuple[str, list[Result]]]) -> int:
    """Print the report and return the exit status.

    A FAIL sets 1; a warning does not. That asymmetry is the whole policy: a
    checker that failed on a merely tight host would be disabled in whatever
    runs it, and then catch nothing.
    """
    for title, results in groups:
        print(f"\n{title}")
        for r in results:
            line = f"  [{_MARK[r.status]}] {r.name}"
            if r.detail:
                line += f": {r.detail}"
            print(line)
            if r.hint and r.status in (_FAIL, _WARN):
                print(f"            {r.hint}")

    failed, warned = tally(groups)
    print()
    if failed:
        print(f"{failed} blocking problem(s), {warned} warning(s). "
              "The stacks will not run until the failures are fixed.")
        return 1
    if warned:
        print(f"No blocking problems, {warned} warning(s). "
              "Everything above marked 'warn' limits what this host can do, "
              "but nothing stops a stack starting.")
        return 0
    print("This host can run the stacks.")
    return 0


def run(xml: list[Path] | None = None) -> None:
    code = report(collect(xml))
    if code:
        sys.exit(code)
