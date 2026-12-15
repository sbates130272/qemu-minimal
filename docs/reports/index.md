---
title: Reports
---

What the report lanes said on their latest run. Each page is the
markdown the lane wrote, as it wrote it, with the run and the commit
it came from. The numbers the lanes track over time are on the
[performance page](../perf/index.md).

| Report | What It Covers | Latest Run | Result |
| --- | --- | --- | --- |
| [Storage Stack](storage.md) | `quick-start --flavor storage`: a GPU client and a storage server, and a write, read-back and compare over every storage path between them. | - | not published |
| [xio Stack](xio.md) | `quick-start --flavor xio test --xio-test`: rocm-xio built in a guest with two emulated GPUs, and its tests driving the test endpoint, NVMe, NVMe Key Value and SDMA from GPU kernels. | - | not published |
| [rocm-golden Stack](rocm-golden.md) | `quick-start` on the default stack: two guests from the published rocm-golden image, the GPU, RDMA and NVMe tests, and the guest each benchmark ran on. | - | not published |
| [vm-basic Guest](vm-basic.md) | One guest baked with `vm-basic.yml` and booted with `run-vm`: what the guest reports about itself. | - | not published |

A page keeps the last report that was published when its lane's
artifact has expired, so a date here can be older than the site.
