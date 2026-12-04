---
title: Helios Tray
---

# Helios Tray

The helios flavor is one guest shaped like a Helios compute tray: four
emulated gfx1250 GPUs, eight rocm-ernic RDMA NICs, one SDXI device and six
NVMe drives. This page takes that guest from a fresh boot through a
workload on each kind of device. It suits a live demonstration: every step
is a few commands and prints something worth showing.

```bash
qemu-tool quick-start --flavor helios
```

The flavor boots the guest and runs no configure-and-test playbook, so
`quick-start --flavor helios test` reports that the guest is up and stops
there. Everything below is done by hand.

!!! note "Names and Ports"
    The guest is named `<vm-name-prefix>-1` and its SSH port is
    `<ssh-port-base>`, both from `qemu/stacks/helios-tray.xml`. The
    commands here use `helios-1`; `qemu-tool list` prints the name your
    stack has. `quick-start` moves a port that is taken and says so.

## Look at the Stack

On the host:

```bash
qemu-tool list
qemu-tool inspect helios-1
qemu-tool ssh helios-1
```

In the guest, the devices are all on the PCI bus before any driver is
asked to do anything:

```bash
lspci -nn | grep -c '1002:75c1'     # 4: the GPUs
lspci -nn | grep -c '1dd8:1002'     # 8: the RDMA NICs
lspci -nn | grep '1022:149f'        # the SDXI device
ibv_devinfo -l                      # 8 RDMA devices
lsblk -d -o NAME,SIZE,MODEL         # the NVMe drives
```

## Probe the GPUs

The guest image carries no GPU firmware on purpose: the discovery blob
belongs to the rocjitsu server that is serving the guest. So the order is
fixed: stage the blob from the host, then load the driver in the guest.
`amdgpu-probe --status` says where a guest is and changes nothing.

| Status | Meaning | What to do |
| --- | --- | --- |
| `nofirmware` | GPUs on the bus, no blob staged | Stage the blob (below) |
| `ready` | Blob staged, driver not loaded | `sudo amdgpu-probe` |
| `loaded` | Driver loaded and every GPU bound | Nothing |
| `unbound` | Driver loaded, a GPU has no driver | Stage the blob, then `sudo amdgpu-probe` again |
| `stranded` | Driver loaded with other parameters | Restart the guest |

On the host, write the blob in a rocjitsu container and copy it into the
guest:

```bash
C=$(docker ps --format '{{.Names}}' | grep rocjitsu | grep -v exporter | head -1)
docker exec "$C" rj-ip-discovery gfx1250 /tmp/ip_discovery.bin
docker cp "$C":/tmp/ip_discovery.bin /tmp/ip_discovery.bin
qemu-tool ssh helios-1 -- \
    'sudo tee /lib/firmware/amdgpu/ip_discovery.bin >/dev/null' \
    < /tmp/ip_discovery.bin
```

In the guest:

```bash
amdgpu-probe --status               # ready
sudo amdgpu-probe                   # loads amdgpu and binds the GPUs
amdgpu-probe --status               # loaded
ls /dev/dri/render*
rocminfo | grep -E 'Name|Marketing'
```

`rocminfo` then lists four gfx1250 agents. The first load of the driver
takes a while, so do this before an audience arrives.

!!! warning
    Never `rmmod amdgpu`. Unloading the module has crashed guests. A probe
    that did not bind every GPU is retried by running `sudo amdgpu-probe`
    again, which binds without a reload.

## Run a HIP Program on Every GPU

A vector add, compiled in the guest with the image's own `hipcc` and run
on each GPU in turn. Every HIP call that returns an error is checked, which
also keeps the compiler's unused-result warnings away.

```cpp title="/tmp/vadd.hip"
#include <hip/hip_runtime.h>
#include <cstdio>
#include <cstdlib>
#include <vector>

#define CHECK(call)                                                   \
    do {                                                              \
        hipError_t e = (call);                                        \
        if (e != hipSuccess) {                                        \
            fprintf(stderr, "%s failed: %s\n", #call,                 \
                    hipGetErrorString(e));                            \
            exit(1);                                                  \
        }                                                             \
    } while (0)

__global__ void add(const float* a, const float* b, float* c, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) c[i] = a[i] + b[i];
}

int main() {
    const int n = 1 << 16;
    const size_t bytes = n * sizeof(float);
    int count = 0;
    CHECK(hipGetDeviceCount(&count));
    printf("found %d GPUs\n", count);

    std::vector<float> a(n, 1.0f), b(n, 2.0f), c(n);
    for (int d = 0; d < count; d++) {
        CHECK(hipSetDevice(d));
        hipDeviceProp_t p;
        CHECK(hipGetDeviceProperties(&p, d));

        float *da, *db, *dc;
        CHECK(hipMalloc(&da, bytes));
        CHECK(hipMalloc(&db, bytes));
        CHECK(hipMalloc(&dc, bytes));
        CHECK(hipMemcpy(da, a.data(), bytes, hipMemcpyHostToDevice));
        CHECK(hipMemcpy(db, b.data(), bytes, hipMemcpyHostToDevice));

        add<<<n / 256, 256>>>(da, db, dc, n);
        CHECK(hipGetLastError());
        CHECK(hipMemcpy(c.data(), dc, bytes, hipMemcpyDeviceToHost));

        int bad = 0;
        for (int i = 0; i < n; i++) if (c[i] != 3.0f) bad++;
        printf("GPU %d (%s, %s): %s\n", d, p.name, p.gcnArchName,
               bad ? "FAILED" : "PASSED");
        CHECK(hipFree(da));
        CHECK(hipFree(db));
        CHECK(hipFree(dc));
    }
    return 0;
}
```

```bash
hipcc -O2 --offload-arch=gfx1250 /tmp/vadd.hip -o /tmp/vadd
/tmp/vadd
```

It prints one `PASSED` line for each GPU.

## Copy Through SDXI

`sdxi-cli copy` takes a source file and a destination file and has the
SDXI device move the bytes:

```bash
dd if=/dev/urandom of=/tmp/src bs=1M count=4
sdxi-cli -d /dev/sdxi0 copy /tmp/src /tmp/dst
cmp /tmp/src /tmp/dst && echo identical
```

The login user is in the `sdxi` group, so this needs no `sudo`.

## Run fio on an NVMe Drive

The drives are scratch disks. Check that nothing is mounted on the one you
pick, because the write run overwrites it raw:

```bash
lsblk -o NAME,SIZE,MOUNTPOINT /dev/nvme0n1
```

Write first. A drive is a sparse file on the host, and reading blocks that
were never written returns zeros at a rate no drive has.

```bash
sudo fio --name=seqwrite --filename=/dev/nvme0n1 --direct=1 \
    --ioengine=io_uring --rw=write --bs=1M --iodepth=8 \
    --size=1G --group_reporting

sudo fio --name=seqread --filename=/dev/nvme0n1 --direct=1 \
    --ioengine=io_uring --rw=read --bs=1M --iodepth=8 \
    --size=1G --group_reporting

sudo fio --name=randread --filename=/dev/nvme0n1 --direct=1 \
    --ioengine=io_uring --rw=randread --bs=4k --iodepth=32 \
    --size=1G --runtime=10 --time_based --group_reporting
```

If the `io_uring` engine is refused, use `--ioengine=libaio`.

## Run RDMA Traffic

One guest has no peer, so the server and the client both run in it. This
sends 64 KiB messages for 60 seconds on the first NIC, in one terminal:

```bash
ADDR=$(ip -4 -br addr show rocm-ernic0 | awk '{print $3}' | cut -d/ -f1)

ib_send_bw -d rocm-rdma-ernic0 -F -s 65536 -D 60 &
sleep 2
ib_send_bw -d rocm-rdma-ernic0 -F -s 65536 -D 60 "$ADDR"
wait
```

`-D 60` is the duration in seconds. `-F` keeps perftest from abandoning its
report when its CPU-frequency calibration is noisy on a busy host. While it
runs, the RDMA panels of the Grafana dashboard that `quick-start` printed
the address of show the bytes moving.

To send between two NICs, so that the traffic crosses the mesh between two
rocm-ernic servers, start the server on the second NIC:

```bash
ADDR1=$(ip -4 -br addr show rocm-ernic1 | awk '{print $3}' | cut -d/ -f1)

ib_send_bw -d rocm-rdma-ernic1 -F -s 65536 -D 60 &
sleep 2
ib_send_bw -d rocm-rdma-ernic0 -F -s 65536 -D 60 "$ADDR1"
wait
```

Try either with `-D 5` first.

!!! warning
    Let a perftest run finish. One that is killed part-way (Ctrl-C
    included) leaves the guest's RDMA device broken until the stack is
    recreated with `quick-start --flavor helios down` and `up`.

## Stop the Stack

```bash
qemu-tool quick-start --flavor helios down
```
