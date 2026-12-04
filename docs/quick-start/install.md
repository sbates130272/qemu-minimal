---
title: Fresh Ubuntu Host
---

# A Fresh Ubuntu 26.04 Host

Every step needed to take a base Ubuntu 26.04 machine to a running,
tested stack, with `qemu-tool` installed from PyPI. Each command here was
run on 2026-12-04 on a new AWS EC2 instance, once, in this order, and the
nightly
[Getting Started from PyPI](https://github.com/sbates130272/qemu-minimal/actions/workflows/qemu-minimal-getting-started-pypi.yml)
lane runs the same steps on a hosted Ubuntu 26.04 runner.

## What It Was Run On

| | |
| --- | --- |
| Instance | AWS EC2 `m8i.2xlarge`, us-west-2: 8 vCPU, 32 GiB, Intel Xeon 6975P-C |
| Image | Canonical's Ubuntu Server 26.04.1 LTS amd64 AMI, kernel `7.0.0-1018-aws` |
| Disk | 120 GB gp3 root volume |
| KVM | nested virtualization turned on at launch (below) |
| qemu-tool | 3.0.0, from PyPI |

The base image has `python3`, `git`, `curl`, `ssh` and `sudo`, and none of
Docker, QEMU, Ansible, `oras` or `uv`.

## 1. A Host with KVM

The guests need `/dev/kvm`. A bare-metal machine or a workstation has it.
An ordinary EC2 instance does not: nested virtualization is available only
on the 8th generation Intel types (`c8i`, `m8i`, `r8i` and their flex
variants) and only when asked for at launch:

```bash
aws ec2 run-instances \
    --image-id "$(aws ssm get-parameters \
        --names /aws/service/canonical/ubuntu/server/26.04/stable/current/amd64/hvm/ebs-gp3/ami-id \
        --query 'Parameters[0].Value' --output text)" \
    --instance-type m8i.2xlarge \
    --cpu-options NestedVirtualization=enabled \
    --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=120,VolumeType=gp3}' \
    --key-name <your key pair> --security-group-ids <a group that allows SSH from you>
```

Size: the default stack is two guests of 4 vCPU and 8 GiB each, so 8 cores
and 32 GiB is the practical minimum. After the run below the root volume
held 24 GB, 9.1 GB of it guest images.

Log in as `ubuntu` and check:

```bash
ls -l /dev/kvm        # crw-rw---- root kvm
```

## 2. apt Packages

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 qemu-utils oras
```

| Package | Version installed | What needs it |
| --- | --- | --- |
| `docker.io` | 29.1.3 | every stack runs as containers |
| `docker-compose-v2` | 2.40.3 | `docker compose`, which starts the stack |
| `qemu-utils` | 10.2.1 | `qemu-img`, for the guests' overlay disks |
| `oras` | 1.3.0 | pulls the published guest image |

All four are in Ubuntu 26.04's own archive; no third-party apt repository
is needed. QEMU itself is not installed on the host: it runs in a
container.

## 3. Groups

```bash
sudo usermod -aG kvm,docker "$USER"
```

Then log out and back in. Without `kvm` the guests cannot use `/dev/kvm`,
and without `docker` every Docker command needs `sudo`.

## 4. uv, qemu-tool and Ansible

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"        # or log in again

uv tool install qemu-tool
uv tool install --with-executables-from ansible-core ansible
```

| Tool | Version installed |
| --- | --- |
| `uv` | 0.13.13 |
| `qemu-tool` | 3.0.0 |
| `ansible-core` | 2.22.1 |

Ansible configures and tests the guests after they boot. Nothing from
Ansible Galaxy was needed for the default quick start.

## 5. Check the Host

```bash
qemu-tool check
```

It should end `No blocking problems`. One warning is expected on a fresh
host, that no settings file was found: `quick-start` brings its own.
Releases after 3.0.0 add a second, that no checkout was found, which is
step 7.

Before steps 2 to 4 the same command reported two failures (`docker` not
found, `/dev/kvm` cannot be opened) and warnings for `oras`,
`ansible-playbook` and `qemu-img`. It is the quickest way to see what a
host still lacks.

## 6. Start the Stack

```bash
qemu-tool quick-start --yes
```

This pulls the guest image and the device-server images, boots two guests
(each with an emulated gfx1250 GPU, an RDMA NIC, an NVMe drive and an SDXI
device), and starts Prometheus and Grafana beside them. It took 3 minutes
53 seconds, pulls included. `--yes` takes every default; without it the
command shows its plan and asks.

Things it said along the way, none of which needs action:

- `/var/lib/qemu-tool/...` is not writable, so the stack, the key and the
  images went under `~/.local/state/qemu-tool` and
  `~/.local/share/qemu-tool`. No root is needed.
- `warning: 2 x 9216m does not fit /dev/shm`. The guests started and ran.
- `no checkout found, so the guests are up but not configured and no test
  ran`. That is step 7.

Log in to a guest:

```bash
qemu-tool list
qemu-tool ssh rocm-golden-1
```

Guest SSH and Grafana (port 3000) are bound to `127.0.0.1` on the host. To
reach Grafana from your own machine, tunnel:
`ssh -L 3000:localhost:3000 ubuntu@<host>`.

## 7. Run the Tests

The test playbook is not in the PyPI package, so it needs a checkout of
the repository at the tag that matches the installed version:

```bash
git clone --depth 1 --branch "v$(qemu-tool --version | awk '{print $2}')" \
    https://github.com/sbates130272/qemu-minimal.git
qemu-tool quick-start --yes --repo-root qemu-minimal test
```

In releases after 3.0.0, `qemu-tool check` prints the same clone command
with the tag filled in for as long as it finds no checkout. With 3.0.0 the
tests took 1 minute 14 seconds and exited 0:

| Test | Result |
| --- | --- |
| Ansible recap | `rocm-golden-1` ok=74 failed=0, `rocm-golden-2` ok=70 failed=0 |
| GPU | `vector_add` compiled and ran on both guests |
| RDMA between the guests | `ib_send_bw`, 65536 bytes x 1000: 1336.11 MiB/s average; ernic 1 moved 65,536,000 bytes |
| NVMe | write 49.0 MiB/s, read 486.0 and 515.0 MiB/s |

Afterwards both guests reported kernel `7.2.6-070206-generic`,
`amdgpu-probe --status` `loaded` and `systemctl is-system-running`
`running`. The host CPU is `GenuineIntel`; each guest's is `AuthenticAMD`,
family 23, as the stack intends.

Each figure is one run.

## 8. Stop

```bash
qemu-tool quick-start down
```

On EC2, terminate the instance when finished; it bills while it runs.

## The Whole Thing

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 qemu-utils oras
sudo usermod -aG kvm,docker "$USER"
curl -LsSf https://astral.sh/uv/install.sh | sh
# log out and back in
uv tool install qemu-tool
uv tool install --with-executables-from ansible-core ansible
qemu-tool check
qemu-tool quick-start --yes
git clone --depth 1 --branch "v$(qemu-tool --version | awk '{print $2}')" \
    https://github.com/sbates130272/qemu-minimal.git
qemu-tool quick-start --yes --repo-root qemu-minimal test
```

## Not Run

- The other flavors (`helios`, `mi355x`, `xio`, `storage`) and the
  optional tests (`--sdxi-test`, `--p4-test`, `--hipfile-test`,
  `--rocm-rdma-test`).
- `qemu-tool quick-start down`: the instance was terminated with the stack
  still up.
- Grafana in a browser.
- Any host other than this one instance type.
