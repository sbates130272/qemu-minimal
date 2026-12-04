---
title: Quick Start
---

# Quick Start

Getting a host ready and a stack running with `qemu-tool` from PyPI, then
walk-throughs of a running stack: what to type, and what to expect back.

| Page | Stack | What it shows |
| --- | --- | --- |
| [Fresh Ubuntu Host](install.md) | `quick-start`: two guests, each with a GPU, an RDMA NIC, an NVMe drive and an SDXI device | Every apt and uv step from a base Ubuntu 26.04 install to a tested stack |
| [Helios Tray](helios.md) | `quick-start --flavor helios`: one guest with four GPUs, eight RDMA NICs, an SDXI device and six NVMe drives | Probing the GPUs, a HIP program on all four, an SDXI copy, fio on an NVMe drive, and an RDMA bandwidth run |

The [User Guide](../guide/quick-start.md) has every flag of the
`quick-start` command itself.
