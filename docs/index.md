---
title: qemu-minimal
---

# qemu-minimal

Emulated AMD GPUs, RDMA NICs, SDXI devices and storage in QEMU guests, as
compose stacks that one command starts. `qemu-tool` bakes the guest images,
generates the stacks from one settings file, runs them and inspects what is
running. Nothing needs real hardware: the GPU is
[rocjitsu](https://github.com/ROCm/rocjitsu), the NIC is
[rocm-ernic](https://github.com/ROCm/rocm-ernic), and each reaches its guest
over vfio-user.

## Quick Start

On a base Ubuntu 26.04 machine with KVM, with `qemu-tool` from PyPI:

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 qemu-utils oras
sudo usermod -aG kvm,docker "$USER"    # then log out and back in

curl -LsSf https://astral.sh/uv/install.sh | sh
uv tool install qemu-tool
uv tool install --with-executables-from ansible-core ansible

qemu-tool check          # optional: asks every host question a stack depends on
qemu-tool quick-start    # two guests, each with a GPU, an NVMe, an RDMA NIC and SDXI
```

The [Quick Start](quick-start/index.md) pages go through each step and what
comes after it.

`quick-start` sizes the guests for the host, shows its plan and asks before
it does anything. The guest image and the device servers are pulled, not
built. The [README](https://github.com/sbates130272/qemu-minimal#quick-start)
has the requirements, the other flavors (`helios`, `mi355x`, `xio`,
`storage`) and what each test does.

## On This Site

| Section | What is there |
| --- | --- |
| [Quick Start](quick-start/index.md) | A fresh Ubuntu host to a tested stack with `qemu-tool` from PyPI, then walk-throughs of a running stack, a page a flavor. |
| [User Guide](guide/index.md) | Every `qemu-tool` command with its flags, the settings file, the environment and worked examples. It is the man page, a section a page. |
| [XML Schema](fleet-xml.md) | The fleet XML settings format: every element, and the RELAX NG and XSD schemas that go with it. |
| [Python API](api/index.md) | The modules of the tool, for people working on the code. |
| [Performance](perf/index.md) | The numbers CI measures every day, each against its baseline, with its trend. |
| [Reports](reports/index.md) | What each report lane said on its latest run: the storage tests, the rocm-golden stack, the vm-basic guest. |

## Tracked Numbers

The latest reading of each tracked number. A badge is green within 5% of
the mean of the last five distinct readings, amber within 20%, red below
that. The [performance page](perf/index.md) has the trends.

| GPU and hipFile | NIC and SDXI | Storage |
| --- | --- | --- |
| ![rocjitsu GEMM](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-gemm.json) | ![ernic P4 FP8 BW](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-ernic-p4-bw.json) | ![NVMe-oF in NIC](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-storage-nic-nvmeof.json) |
| ![rocjitsu hipFile](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-hipfile.json) | ![SDXI copy BW](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-sdxi-bw.json) | ![NVMe-oF RDMA](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-storage-nvmeof.json) |
| ![hipFile fio](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-hipfile-fio.json) | | ![NFS RDMA](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-storage-nfs.json) |
| | | ![hipFile NVMe-oF](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-storage-hipfile-nvmeof.json) |
| | | ![hipFile NFS RDMA](https://img.shields.io/endpoint?url=https%3A%2F%2Fsbates130272.github.io%2Fqemu-minimal%2Fperf%2Fbadge-storage-hipfile-nfs.json) |

The storage numbers are one small transfer each, timed once a run, and move
more between runs than the others.

## Source

[sbates130272/qemu-minimal](https://github.com/sbates130272/qemu-minimal) on
GitHub: the tool, the stacks, the playbooks that bake the guest, and the
[changelog](https://github.com/sbates130272/qemu-minimal/blob/main/CHANGELOG.md).
