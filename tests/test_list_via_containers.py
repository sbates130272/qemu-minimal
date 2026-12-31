# Copyright (c) Advanced Micro Devices, Inc. All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# `qemu-tool list` on a host whose /proc does not hold the containers'
# processes.
#
# Docker Desktop is the case: the engine is in a VM (a WSL distro of its own
# on Windows), `docker` reaches it over a forwarded socket, and a stack's
# guests run in a PID namespace this shell is not in. The stack is up, the
# guests answer SSH, and `list` -- which walked /proc and nothing else --
# said "No QEMU VMs running." `inspect`, `ssh`, `down` and the graceful
# shutdown all start from the same records, so they found nothing either,
# and a teardown hard-killed every guest.
#
# What has to stay true, and each has a test below:
#
#   - such a guest is listed, by asking its container;
#   - a host that sees every container makes no extra subprocess and lists
#     exactly what it listed before;
#   - no guest is listed twice, least of all when qemu-tool is itself in a
#     container that has the engine's socket (a CI job container), which is
#     how the first version of this failed in the smoke lane;
#   - a PID that belongs to a container is never looked up in this /proc,
#     where the same number is some other process.
#
# Stdlib unittest, like the rest of tests/. Run with:
#
#     python3 -m unittest discover -s tests -v
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from io import StringIO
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
from qemu_tool import identity, list_vms  # noqa: E402
from qemu_tool import inspect as inspect_mod  # noqa: E402
from qemu_tool import shutdown as shutdown_mod  # noqa: E402

_REAL_RUN = subprocess.run


def cid(letter: str) -> str:
    return letter * 64


def qemu_argv(name: str, port: int = 2222) -> list[str]:
    """A command line as run-vm writes one, markers included."""
    return [
        "/opt/qemu/bin/qemu-system-x86_64",
        "-smp", "cpus=8", "-m", "8192",
        "-machine", "q35,accel=kvm",
        "-netdev", f"user,id=n0,hostfwd=tcp::{port}-:22",
        "-chardev", f"socket,id=qga0,path=/tmp/qga-{name}-{port}.sock,"
                    "server=on,wait=off",
        "-device", json.dumps({"driver": "vfio-user-pci",
                               "socket": {"path": "/run/vfu/rocjitsu-1.sock",
                                          "type": "unix"}}),
    ] + identity.identity_args("run-vm", name)


def write_proc(root: Path, pid: int, argv: list[str], *, cgroup: str = "0::/\n",
               start_ticks: int = 0) -> None:
    """One process in a stand-in /proc."""
    d = root / str(pid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    (d / "cgroup").write_text(cgroup)
    # 19 fields between the ')' and the start time, which is the 20th.
    (d / "stat").write_text(
        f"{pid} (some (odd) name) S " + " ".join(["0"] * 18)
        + f" {start_ticks} 0 0\n")


class Container:
    """What the stand-in engine knows about one container."""

    def __init__(self, letter: str, name: str, *, engine_pid: int,
                 ports: str = "", command: str = "sleep infinity",
                 pid_mode: str = "", top: str | None = None,
                 proc: Path | None = None, python3: bool = True):
        self.cid = cid(letter)
        self.name = name
        self.engine_pid = engine_pid
        self.ports = ports
        self.command = command
        self.pid_mode = pid_mode
        self.top = top
        self.proc = proc
        self.python3 = python3


def top_output(*rows: tuple[int, str]) -> str:
    """`docker top` with no ps options, as Docker Desktop prints it."""
    head = ("UID                 PID                 PPID                C"
            "                   STIME               TTY                 TIME"
            "                CMD\n")
    return head + "".join(
        f"1000                {pid}               1                   30"
        f"                  Dec30               ?                   00:31:03"
        f"            {cmd}\n"
        for pid, cmd in rows)


class Engine:
    """Stands in for `docker`: answers ps, inspect, top and exec, and keeps
    every command it was given."""

    def __init__(self, containers: list[Container], *, inspect_works: bool = True):
        self.containers = {c.cid: c for c in containers}
        self.by_name = {c.name: c for c in containers}
        self.inspect_works = inspect_works
        self.calls: list[list[str]] = []

    def made(self, verb: str) -> list[list[str]]:
        return [c for c in self.calls if c[:2] == ["docker", verb]]

    def run(self, cmd, **kwargs):
        self.calls.append(list(cmd))
        done = lambda rc, out="": mock.Mock(returncode=rc, stdout=out, stderr="")
        if cmd[:2] == ["docker", "ps"]:
            return done(0, "".join(
                f"{c.cid}\t{c.name}\t{c.ports}\tstack_fleet\n"
                for c in self.containers.values()))
        if cmd[:2] == ["docker", "inspect"]:
            if not self.inspect_works:
                return done(1)
            return done(0, "".join(
                f"\x1e{c.cid}\t{c.engine_pid}\t{c.pid_mode}\t"
                f"stack_fleet=172.31.3.{n} \t{c.command} \n"
                for n, c in enumerate(self.containers.values(), 1)))
        if cmd[:2] == ["docker", "top"]:
            c = self.containers[cmd[2]]
            return done(1) if c.top is None else done(0, c.top)
        if cmd[:2] == ["docker", "exec"]:
            c = self.containers.get(cmd[2]) or self.by_name.get(cmd[2])
            if c is None or not c.python3 or c.proc is None:
                return done(127)
            if cmd[3:6] != ["python3", "-I", "-c"]:
                return done(1)  # the QMP and agent probes: not what is tested
            # The real script, against this container's own /proc.
            script = cmd[6].replace("PROC = '/proc'", f"PROC = {str(c.proc)!r}")
            return _REAL_RUN([sys.executable, "-I", "-c", script],
                             capture_output=True, text=True, timeout=30)
        raise AssertionError(f"unexpected command: {cmd}")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.host_proc = self.root / "host-proc"
        self.host_proc.mkdir()
        (self.host_proc / "uptime").write_text("1000.00 0.00\n")
        for table in (list_vms._CONTAINER_PROCS, list_vms._VIA_ARGV,
                      list_vms._DEVICE_ARGV):
            table.clear()
            self.addCleanup(table.clear)

    def container_proc(self, label: str, *procs) -> Path:
        """A container's own /proc, holding the given (pid, argv) pairs."""
        proc = self.root / f"proc-{label}"
        proc.mkdir()
        (proc / "uptime").write_text("5000.00 0.00\n")
        self_dir = proc / "self"
        self_dir.mkdir()
        (self_dir / "cgroup").write_text("0::/\n")
        for pid, argv in procs:
            write_proc(proc, pid, argv, start_ticks=400 * os.sysconf("SC_CLK_TCK"))
        return proc

    def collect(self, engine: Engine) -> list[dict]:
        with mock.patch.object(list_vms, "_PROC", self.host_proc), \
                mock.patch.object(list_vms.subprocess, "run", engine.run):
            return list_vms.collect()

    def desktop(self) -> Engine:
        """A two-guest stack as Docker Desktop shows it: every process is in
        the engine's VM, and this /proc has none of them."""
        guests = []
        for n, letter, engine_pid in ((1, "a", 11348), (2, "b", 11773)):
            name = f"storage-{n}"
            guests.append(Container(
                letter, f"stack-qemu-{n}-1", engine_pid=engine_pid,
                ports=f"127.0.0.1:{2221 + n}->2222/tcp",
                command="/bin/sh -c exec python3 -m qemu_tool run-vm",
                top=top_output((engine_pid, "/opt/qemu/bin/qemu-system-x86_64 "
                                            "-cpu EPYC,vendor=AuthenticAMD")),
                proc=self.container_proc(letter, (1, qemu_argv(name)))))
        server = Container(
            "c", "stack-rocjitsu-1-1", engine_pid=10021,
            command="rocjitsu --config /cfg/gfx1250_mi455x.json "
                    "--vfio-socket /run/vfu/rocjitsu-1.sock",
            top=top_output((10021, "rocjitsu --config /cfg/gfx1250_mi455x.json")),
            proc=self.container_proc("c"))
        return Engine(guests + [server])


class DockerDesktop(Base):
    """The engine's processes are not in this /proc."""

    def test_both_guests_are_listed(self):
        vms = self.collect(self.desktop())
        self.assertEqual([v["name"] for v in vms], ["storage-1", "storage-2"])

    def test_a_guest_found_this_way_has_no_pid_here(self):
        for vm in self.collect(self.desktop()):
            self.assertIsNone(vm["pid"])
            self.assertEqual(vm["container_pid"], 1)

    def test_the_record_says_what_a_native_one_says(self):
        first, second = self.collect(self.desktop())
        self.assertEqual(first["source"], "qemu-tool")
        self.assertEqual(first["role"], "run-vm")
        self.assertEqual(first["container"], "stack-qemu-1-1")
        self.assertEqual((first["vcpus"], first["memory_mib"]), (8, 8192))
        self.assertTrue(first["kvm"])
        # 2222 inside every container; what docker published is the answer.
        self.assertEqual((first["ssh_port"], first["ssh_port_host"]), (2222, 2222))
        self.assertEqual((second["ssh_port"], second["ssh_port_host"]), (2222, 2223))
        self.assertEqual(first["ssh_host"], "localhost")
        self.assertEqual(first["networks"], ["fleet=172.31.3.1"])
        self.assertEqual(first["gpus"], ["gfx1250"])
        # The agent socket is in the container; configured is what is known.
        self.assertTrue(first["ga_available"])
        self.assertEqual(first["ga_socket"], "/tmp/qga-storage-1-2222.sock")

    def test_uptime_and_owner_come_from_the_container(self):
        vm = self.collect(self.desktop())[0]
        # The container's /proc: up 5000 s, and the process started at 400 s.
        self.assertEqual(vm["uptime_seconds"], 4600)
        self.assertEqual(vm["user"], list_vms._user_name(os.getuid()))

    def test_only_a_container_with_a_qemu_is_entered(self):
        engine = self.desktop()
        self.collect(engine)
        self.assertEqual(sorted(c[2] for c in engine.made("top")),
                         [cid("a"), cid("b"), cid("c")])
        entered = {c[2] for c in engine.made("exec")
                   if c[3:6] == ["python3", "-I", "-c"]}
        self.assertEqual(entered, {cid("a"), cid("b")})

    def test_a_stray_process_with_the_engines_pid_is_not_the_container(self):
        # PIDs are per namespace: 11348 here is somebody's shell.
        write_proc(self.host_proc, 11348, ["bash"], cgroup="0::/init.scope\n")
        vms = self.collect(self.desktop())
        self.assertEqual([v["name"] for v in vms], ["storage-1", "storage-2"])

    def test_a_local_guest_is_listed_beside_them_and_first(self):
        write_proc(self.host_proc, 4242, qemu_argv("on-the-host", 2300),
                   start_ticks=100 * os.sysconf("SC_CLK_TCK"))
        vms = self.collect(self.desktop())
        self.assertEqual([(v["name"], v["pid"]) for v in vms],
                         [("on-the-host", 4242), ("storage-1", None),
                          ("storage-2", None)])
        self.assertIsNone(vms[0]["container_pid"])

    def test_a_container_with_no_python3_costs_only_itself(self):
        engine = self.desktop()
        engine.containers[cid("b")].python3 = False
        self.assertEqual([v["name"] for v in self.collect(engine)],
                         ["storage-1"])

    def test_a_container_that_stopped_before_top_costs_only_itself(self):
        engine = self.desktop()
        engine.containers[cid("a")].top = None
        self.assertEqual([v["name"] for v in self.collect(engine)],
                         ["storage-2"])

    def test_guests_are_ordered_as_a_person_counts(self):
        guests = [
            Container(letter, f"stack-qemu-{n}-1", engine_pid=20000 + n,
                      top=top_output((20000 + n, "qemu-system-x86_64 -m 1")),
                      proc=self.container_proc(letter, (1, qemu_argv(f"g-{n}"))))
            for n, letter in ((10, "a"), (2, "b"), (1, "c"))]
        vms = self.collect(Engine(guests))
        self.assertEqual([v["name"] for v in vms], ["g-1", "g-2", "g-10"])

    def test_two_qemus_in_one_container_are_two_guests(self):
        proc = self.container_proc("a", (7, qemu_argv("one", 2222)),
                                   (9, qemu_argv("two", 2223)))
        engine = Engine([Container(
            "a", "job", engine_pid=30000, proc=proc,
            top=top_output((30007, "qemu-system-x86_64"),
                           (30009, "qemu-system-x86_64")))])
        vms = self.collect(engine)
        self.assertEqual([(v["name"], v["container_pid"]) for v in vms],
                         [("one", 7), ("two", 9)])


class InsideAContainer(Base):
    """qemu-tool in a container that has the engine's socket, which is how a
    CI job runs it. The container's first process is not in its own /proc
    under the engine's number, so the container looks out of view; asked
    what QEMUs it has, it reports the /proc we are reading.

    This is the smoke lane's failure: the guest was listed once from /proc
    and once from the container, and `inspect --json NAME` returned two
    records where the caller reads one."""

    def job(self, *siblings: Container) -> Engine:
        argv = qemu_argv("qemu-tool-smoke-test")
        write_proc(self.host_proc, 345, argv,
                   start_ticks=100 * os.sysconf("SC_CLK_TCK"))
        return Engine([Container(
            "a", "68b65c922a0f_job", engine_pid=20000,
            command="tail -f /dev/null",
            top=top_output((20000, "tail -f /dev/null"),
                           (24001, " ".join(argv))),
            # Its /proc is ours.
            proc=self.host_proc), *siblings])

    def test_the_guest_is_listed_once(self):
        vms = self.collect(self.job())
        self.assertEqual([(v["name"], v["pid"]) for v in vms],
                         [("qemu-tool-smoke-test", 345)])

    def test_it_is_the_record_from_proc_that_is_kept(self):
        vm = self.collect(self.job())[0]
        self.assertIsNone(vm["container_pid"])
        self.assertEqual(vm["uptime_seconds"], 900)

    def test_a_named_guest_is_one_record_for_inspect(self):
        # What `inspect NAME` and `ssh NAME` do with the listing.
        vms = self.collect(self.job())
        self.assertEqual(
            len([v for v in vms if v["name"] == "qemu-tool-smoke-test"]), 1)

    def test_a_sibling_containers_guest_is_still_found(self):
        # A stack beside the job container: not in our /proc. Its guest is
        # PID 345 in its own container too, with another command line.
        sibling = Container(
            "b", "stack-qemu-1-1", engine_pid=30000,
            ports="127.0.0.1:2222->2222/tcp",
            top=top_output((30000, " ".join(qemu_argv("rocm-golden-1")))),
            proc=self.container_proc("b", (345, qemu_argv("rocm-golden-1"))))
        vms = self.collect(self.job(sibling))
        self.assertEqual(
            [(v["name"], v["pid"], v["container_pid"]) for v in vms],
            [("qemu-tool-smoke-test", 345, None), ("rocm-golden-1", None, 345)])

    def test_a_sibling_with_the_very_same_command_line_is_another_guest(self):
        # Two copies of one stack have guests with one name and one command
        # line. The command line alone does not say which process it is.
        argv = qemu_argv("qemu-tool-smoke-test")
        sibling = Container(
            "b", "copy-qemu-1-1", engine_pid=31000,
            top=top_output((31000, " ".join(argv))),
            proc=self.container_proc("b", (1, argv)))
        vms = self.collect(self.job(sibling))
        self.assertEqual(
            [(v["pid"], v["container_pid"], v["container"]) for v in vms],
            [(345, None, None), (None, 1, "copy-qemu-1-1")])

    def test_a_second_guest_in_the_job_container_is_not_invented(self):
        engine = self.job()
        write_proc(self.host_proc, 400, qemu_argv("second", 2300))
        vms = self.collect(engine)
        self.assertEqual(sorted(v["name"] for v in vms),
                         ["qemu-tool-smoke-test", "second"])
        self.assertTrue(all(v["pid"] is not None for v in vms))


class NativeHost(Base):
    """The engine's PIDs are this host's: nothing new may happen."""

    def native(self) -> Engine:
        scope = f"0::/system.slice/docker-{cid('a')}.scope\n"
        write_proc(self.host_proc, 500, qemu_argv("native-1"), cgroup=scope,
                   start_ticks=100 * os.sysconf("SC_CLK_TCK"))
        write_proc(self.host_proc, 600, ["rocjitsu"],
                   cgroup=f"0::/system.slice/docker-{cid('c')}.scope\n")
        return Engine([
            Container("a", "stack-qemu-1-1", engine_pid=500,
                      ports="127.0.0.1:2222->2222/tcp",
                      top=top_output((500, "qemu-system-x86_64"))),
            Container("c", "stack-rocjitsu-1-1", engine_pid=600,
                      command="rocjitsu --vfio-socket /run/vfu/rocjitsu-1.sock",
                      top=top_output((600, "rocjitsu"))),
        ])

    def test_no_container_is_asked_anything(self):
        engine = self.native()
        self.collect(engine)
        self.assertEqual(engine.made("top"), [])
        self.assertEqual(engine.made("exec"), [])

    def test_the_guest_is_listed_once_with_its_pid(self):
        vms = self.collect(self.native())
        self.assertEqual([(v["name"], v["pid"], v["container"]) for v in vms],
                         [("native-1", 500, "stack-qemu-1-1")])
        self.assertIsNone(vms[0]["container_pid"])
        self.assertEqual(vms[0]["uptime_seconds"], 900)

    def test_a_cgroup_v1_path_counts_as_the_container(self):
        write_proc(self.host_proc, 700, ["sleep"],
                   cgroup=f"12:memory:/docker/{cid('d')}\n1:name=systemd:/docker/{cid('d')}\n")
        engine = Engine([Container("d", "other", engine_pid=700)])
        self.collect(engine)
        self.assertEqual(engine.made("top"), [])

    def test_a_cgroup_with_no_id_does_not_list_the_guest_twice(self):
        # Rootless with no cgroup delegation: the engine's PIDs are ours but
        # nothing in /proc ties them to a container. The walk has the guest.
        write_proc(self.host_proc, 500, qemu_argv("native-1"),
                   cgroup="0::/user.slice/user-1000.slice/session-3.scope\n")
        engine = Engine([Container(
            "a", "stack-qemu-1-1", engine_pid=500,
            top=top_output((500, " ".join(qemu_argv("native-1")))),
            proc=self.container_proc("a", (1, qemu_argv("native-1"))))])
        vms = self.collect(engine)
        self.assertEqual([(v["name"], v["pid"]) for v in vms],
                         [("native-1", 500)])

    def test_what_ps_prints_for_the_command_plays_no_part(self):
        # ps cuts a long command and writes "?" for a byte it will not
        # print. The engine's PID and the container's own account of its
        # command line are what is compared.
        write_proc(self.host_proc, 500, qemu_argv("native-1"),
                   cgroup="0::/user.slice/user-1000.slice/session-3.scope\n")
        engine = Engine([Container(
            "a", "stack-qemu-1-1", engine_pid=500,
            top=top_output((500, "qemu-system-x86_64 -smp cpus=8 -m ?? [cut")),
            proc=self.container_proc("a", (1, qemu_argv("native-1"))))])
        self.assertEqual([(v["name"], v["pid"]) for v in self.collect(engine)],
                         [("native-1", 500)])

    def test_two_stacks_with_one_guest_name_are_two_guests_and_no_more(self):
        # The same command line in two containers, both in this /proc.
        argv = qemu_argv("rocm-golden-1")
        loose = "0::/user.slice/user-1000.slice/session-3.scope\n"
        write_proc(self.host_proc, 500, argv, cgroup=loose)
        write_proc(self.host_proc, 600, argv, cgroup=loose)
        engine = Engine([
            Container(letter, f"{stack}-qemu-1-1", engine_pid=pid,
                      top=top_output((pid, " ".join(argv))),
                      proc=self.container_proc(letter, (1, argv)))
            for letter, stack, pid in (("a", "one", 500), ("b", "two", 600))])
        self.assertEqual([(v["name"], v["pid"]) for v in self.collect(engine)],
                         [("rocm-golden-1", 500), ("rocm-golden-1", 600)])

    def test_an_engine_pid_that_is_a_local_qemus_number_hides_nobody(self):
        # Numbers repeat across namespaces. PID 500 here is a guest started
        # by hand; PID 500 in the engine's numbering is another guest, in a
        # container this /proc does not show.
        write_proc(self.host_proc, 500, qemu_argv("mine", 2400))
        engine = Engine([Container(
            "a", "stack-qemu-1-1", engine_pid=40000,
            top=top_output((500, " ".join(qemu_argv("theirs")))),
            proc=self.container_proc("a", (1, qemu_argv("theirs"))))])
        vms = self.collect(engine)
        self.assertEqual([(v["name"], v["pid"]) for v in vms],
                         [("mine", 500), ("theirs", None)])

    def test_a_failed_docker_inspect_adds_nothing(self):
        write_proc(self.host_proc, 500, qemu_argv("native-1"))
        engine = Engine([Container("a", "stack-qemu-1-1", engine_pid=500)],
                        inspect_works=False)
        vms = self.collect(engine)
        self.assertEqual([v["name"] for v in vms], ["native-1"])
        self.assertEqual(engine.made("top"), [])

    def test_no_docker_at_all_is_the_old_listing(self):
        write_proc(self.host_proc, 500, qemu_argv("native-1"))

        def no_docker(cmd, **kwargs):
            raise FileNotFoundError("docker")

        with mock.patch.object(list_vms, "_PROC", self.host_proc), \
                mock.patch.object(list_vms.subprocess, "run", no_docker):
            vms = list_vms.collect()
        self.assertEqual([(v["name"], v["pid"]) for v in vms],
                         [("native-1", 500)])


class NeverThisProc(Base):
    """A container's PID is a number in another namespace. Here it is PID 1,
    or a stranger."""

    def test_a_decoy_at_the_same_pid_is_not_read(self):
        # The guest is PID 1 in its container; this /proc has a PID 1 too,
        # in another container's cgroup, started at another time.
        write_proc(self.host_proc, 1, ["/sbin/init"],
                   cgroup=f"0::/system.slice/docker-{cid('f')}.scope\n",
                   start_ticks=1)
        decoy = Container("f", "decoy", engine_pid=1,
                          ports="0.0.0.0:9999->2222/tcp")
        engine = self.desktop()
        engine.containers[decoy.cid] = decoy
        vm = self.collect(engine)[0]
        self.assertEqual(vm["container"], "stack-qemu-1-1")
        self.assertEqual(vm["ssh_port_host"], 2222)
        self.assertEqual(vm["uptime_seconds"], 4600)

    def test_argv_of_reads_the_record_not_proc(self):
        write_proc(self.host_proc, 1, ["/sbin/init"])
        engine = self.desktop()
        vm = self.collect(engine)[0]
        with mock.patch.object(list_vms, "_PROC", self.host_proc):
            self.assertEqual(list_vms.argv_of(vm), qemu_argv("storage-1"))
            self.assertEqual(inspect_mod._vm_argv(vm), qemu_argv("storage-1"))

    def test_argv_of_a_local_guest_is_its_cmdline(self):
        write_proc(self.host_proc, 4242, qemu_argv("on-the-host"))
        with mock.patch.object(list_vms, "_PROC", self.host_proc):
            self.assertEqual(
                list_vms.argv_of({"pid": 4242, "container": None,
                                  "container_pid": None}),
                qemu_argv("on-the-host"))
            self.assertEqual(list_vms.argv_of({"pid": 9}), [])

    def test_argv_of_an_unknown_record_is_empty(self):
        self.assertEqual(
            list_vms.argv_of({"pid": None, "container": "gone",
                              "container_pid": 1}), [])

    def test_two_stacks_with_one_guest_name_keep_their_own_command_lines(self):
        guests = [
            Container(letter, f"{stack}-qemu-1-1", engine_pid=40000 + n,
                      top=top_output((40000 + n, "qemu-system-x86_64")),
                      proc=self.container_proc(
                          letter, (1, qemu_argv("rocm-golden-1", port))))
            for n, (letter, stack, port) in enumerate(
                (("a", "one", 2222), ("b", "two", 2299)))]
        first, second = self.collect(Engine(guests))
        self.assertEqual(list_vms.argv_of(first), qemu_argv("rocm-golden-1", 2222))
        self.assertEqual(list_vms.argv_of(second), qemu_argv("rocm-golden-1", 2299))


class SharedPidNamespace(Base):
    """A container that shares somebody's PID namespace sees their QEMUs."""

    def shared(self, pid_mode: str) -> Engine:
        proc = self.container_proc("a", (1, qemu_argv("mine")))
        write_proc(proc, 50, qemu_argv("somebody-elses"),
                   cgroup="0::/../docker-other.scope\n")
        return Engine([Container(
            "a", "job", engine_pid=50000, pid_mode=pid_mode, proc=proc,
            top=top_output((50000, "qemu-system-x86_64")))])

    def test_host_pid_mode_keeps_to_the_containers_own_cgroup(self):
        vms = self.collect(self.shared("host"))
        self.assertEqual([v["name"] for v in vms], ["mine"])

    def test_another_containers_pid_namespace_is_treated_the_same(self):
        vms = self.collect(self.shared("container:" + cid("z")))
        self.assertEqual([v["name"] for v in vms], ["mine"])

    def test_a_private_namespace_is_not_filtered(self):
        # Every QEMU a private namespace shows is the container's, whatever
        # cgroup it moved itself into.
        vms = self.collect(self.shared(""))
        self.assertEqual(sorted(v["name"] for v in vms),
                         ["mine", "somebody-elses"])


class DockerTop(unittest.TestCase):
    def pids(self, stdout: str, rc: int = 0) -> list[int]:
        proc = mock.Mock(returncode=rc, stdout=stdout, stderr="")
        with mock.patch.object(list_vms.subprocess, "run", return_value=proc):
            return list_vms._engine_qemu_pids(cid("a"))

    def test_a_qemu_is_found_by_its_binary(self):
        self.assertEqual(
            self.pids(top_output((11348, "qemu-system-x86_64 -cpu EPYC"))),
            [11348])

    def test_a_path_in_front_of_the_binary_does_not_hide_it(self):
        self.assertEqual(
            self.pids(top_output((7, "/opt/qemu/bin/qemu-system-aarch64 -m 1"))),
            [7])

    def test_other_processes_are_not_qemus(self):
        self.assertEqual(self.pids(top_output(
            (1, "/bin/sh -c exec python3 -m qemu_tool run-vm"),
            (9, "rocjitsu --config qemu-system-notes.json"),
            (12, "tail -f /var/log/qemu-system-x86_64.log"))), [])

    def test_a_shell_and_its_qemu(self):
        self.assertEqual(self.pids(top_output(
            (100, "sleep infinity"), (140, "qemu-system-x86_64 -m 512"))), [140])

    def test_the_short_form_some_engines_print(self):
        # `ps -o pid,comm`: two columns, the name cut at 15 characters.
        self.assertEqual(self.pids("PID   COMMAND\n11348 qemu-system-x86\n"),
                         [11348])

    def test_output_with_no_pid_column_is_no_answer(self):
        self.assertEqual(self.pids("USER  COMMAND\nroot  qemu-system-x86_64\n"), [])

    def test_a_failure_is_no_answer(self):
        self.assertEqual(self.pids("", rc=1), [])
        with mock.patch.object(list_vms.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired("docker", 10)):
            self.assertEqual(list_vms._engine_qemu_pids(cid("a")), [])


class TheScript(Base):
    """The program that runs in the container, run here on a stand-in."""

    def run_script(self, proc: Path, own_only: bool = False) -> list[dict]:
        script = (list_vms._VIA_SCRIPT
                  .replace("__PROC__", repr(str(proc)))
                  .replace("__OWN_ONLY__", repr(own_only)))
        out = _REAL_RUN([sys.executable, "-I", "-c", script],
                        capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_it_reports_qemus_and_nothing_else(self):
        proc = self.container_proc(
            "x", (1, qemu_argv("guest")), (8, ["python3", "-m", "http.server"]))
        (proc / "not-a-pid").mkdir()
        found = self.run_script(proc)
        self.assertEqual([p["pid"] for p in found], [1])
        self.assertEqual(found[0]["argv"], qemu_argv("guest"))
        self.assertEqual(found[0]["uid"], os.getuid())
        self.assertEqual(found[0]["uptime"], 4600)

    def test_arguments_keep_their_spaces(self):
        # The reason the container is asked and `docker top` is not parsed:
        # ps joins the words with spaces, and a -device is JSON with spaces.
        argv = qemu_argv("guest")
        self.assertIn(" ", next(a for a in argv if a.startswith("{")))
        proc = self.container_proc("x", (1, argv))
        self.assertEqual(self.run_script(proc)[0]["argv"], argv)

    def test_a_process_with_no_cmdline_is_skipped(self):
        proc = self.container_proc("x", (1, qemu_argv("guest")))
        (proc / "77").mkdir()
        self.assertEqual([p["pid"] for p in self.run_script(proc)], [1])

    def test_a_missing_stat_costs_the_uptime_only(self):
        proc = self.container_proc("x", (1, qemu_argv("guest")))
        (proc / "1" / "stat").unlink()
        found = self.run_script(proc)
        self.assertEqual((found[0]["pid"], found[0]["uptime"]), (1, None))

    def test_no_uptime_file_costs_the_uptime_only(self):
        proc = self.container_proc("x", (1, qemu_argv("guest")))
        (proc / "uptime").unlink()
        self.assertIsNone(self.run_script(proc)[0]["uptime"])

    def test_own_only_drops_another_cgroups_qemu(self):
        proc = self.container_proc("x", (1, qemu_argv("mine")))
        write_proc(proc, 50, qemu_argv("theirs"), cgroup="0::/../other\n")
        self.assertEqual([p["pid"] for p in self.run_script(proc, True)], [1])
        self.assertEqual(sorted(p["pid"] for p in self.run_script(proc)), [1, 50])

    def test_own_only_with_no_cgroup_to_compare_keeps_everything(self):
        proc = self.container_proc("x", (1, qemu_argv("mine")))
        (proc / "self" / "cgroup").unlink()
        self.assertEqual([p["pid"] for p in self.run_script(proc, True)], [1])

    def test_it_is_started_isolated_and_by_container_id(self):
        proc = mock.Mock(returncode=0, stdout="[]", stderr="")
        with mock.patch.object(list_vms.subprocess, "run",
                               return_value=proc) as run:
            list_vms._container_qemu(cid("a"))
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:6], ["docker", "exec", cid("a"), "python3", "-I", "-c"])
        self.assertIn("PROC = '/proc'", cmd[6])
        self.assertIn("OWN_ONLY = False", cmd[6])

    def test_an_answer_that_is_not_the_scripts_is_no_answer(self):
        for stdout in ("", "not json", '{"pid": 1}', '[{"pid": 1}]',
                       '[{"pid": 1, "argv": []}]', "[7]"):
            proc = mock.Mock(returncode=0, stdout=stdout, stderr="")
            with mock.patch.object(list_vms.subprocess, "run", return_value=proc):
                self.assertEqual(list_vms._container_qemu(cid("a")), [], stdout)

    def test_fields_of_the_wrong_type_are_dropped_not_trusted(self):
        answer = json.dumps([{"pid": "1; rm", "argv": ["qemu-system-x86_64"],
                              "uid": None, "uptime": "soon"}])
        proc = mock.Mock(returncode=0, stdout=answer, stderr="")
        with mock.patch.object(list_vms.subprocess, "run", return_value=proc):
            found = list_vms._container_qemu(cid("a"))
        self.assertEqual(found, [{"argv": ["qemu-system-x86_64"], "pid": None,
                                  "uid": None, "uptime": None}])


class TheTable(Base):
    def test_no_pid_prints_as_a_dash(self):
        out = StringIO()
        vms = self.collect(self.desktop())
        with mock.patch("sys.stdout", out):
            list_vms._print_table(vms)
        row = out.getvalue().splitlines()[1].split()
        self.assertEqual(row[:3], ["storage-1", "-", "qemu-tool/run-vm"])

    def test_json_carries_both_numbers(self):
        out = StringIO()
        engine = self.desktop()
        with mock.patch.object(list_vms, "_PROC", self.host_proc), \
                mock.patch.object(list_vms.subprocess, "run", engine.run), \
                mock.patch("sys.stdout", out):
            list_vms.run(as_json=True)
        first = json.loads(out.getvalue())[0]
        self.assertIsNone(first["pid"])
        self.assertEqual(first["container_pid"], 1)

    def test_inspect_names_the_container_where_there_is_no_pid(self):
        out = StringIO()
        record = {"name": "storage-1", "pid": None, "container_pid": 1,
                  "container": "stack-qemu-1-1", "ssh_cmd": None,
                  "ssh_port": None}
        with mock.patch("sys.stdout", out):
            try:
                inspect_mod._print_human([record])
            except KeyError:
                pass  # the first line is what is asked; the rest wants a full record
        self.assertEqual(out.getvalue().splitlines()[0],
                         "VM: storage-1  (pid 1 in stack-qemu-1-1)")

    def test_inspect_still_prints_a_local_pid(self):
        out = StringIO()
        record = {"name": "on-the-host", "pid": 4242, "container_pid": None,
                  "container": None, "ssh_cmd": None, "ssh_port": None}
        with mock.patch("sys.stdout", out):
            try:
                inspect_mod._print_human([record])
            except KeyError:
                pass
        self.assertEqual(out.getvalue().splitlines()[0],
                         "VM: on-the-host  (pid 4242)")


class Teardown(Base):
    """`down` powers guests off through the agent before it stops their
    containers. With no guest found it stopped the containers at once."""

    def test_the_guests_of_a_stack_are_found_for_shutdown(self):
        engine = self.desktop()
        out = StringIO()
        with mock.patch.object(list_vms, "_PROC", self.host_proc), \
                mock.patch.object(list_vms.subprocess, "run", engine.run), \
                mock.patch("sys.stdout", out):
            shutdown_mod.run(None, dry_run=True, stack_filter="stack")
        self.assertEqual(out.getvalue().splitlines(), [
            "would shut down storage-1 via /tmp/qga-storage-1-2222.sock",
            "would shut down storage-2 via /tmp/qga-storage-2-2222.sock",
        ])

    def test_the_request_goes_through_the_container(self):
        vm = self.collect(self.desktop())[0]
        proc = mock.Mock(returncode=0, stdout=json.dumps({"ok": True}), stderr="")
        with mock.patch.object(shutdown_mod.subprocess, "run",
                               return_value=proc) as run:
            name, ok, _ = shutdown_mod._request_shutdown(vm)
        self.assertEqual((name, ok), ("storage-1", True))
        self.assertEqual(run.call_args.args[0][:4],
                         ["docker", "exec", "stack-qemu-1-1", "python3"])


if __name__ == "__main__":
    unittest.main()
