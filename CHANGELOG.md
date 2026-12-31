# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Changed

- The quickstart-boot and kernel-inject lanes drive their stacks through `qemu-tool-action@v2.5.0`; the `nonroot-user` action is removed.
- The fleets' `<backing-ref>` moves to `rocm-golden-20261216.g6247b2d`, the image baked from the batesste 4.3.0 collection.

- The default RDMA test passes `-F` to `ib_send_bw` on both sides, so a noisy CPU-frequency calibration no longer fails a run whose transfer completed.
- The xio tests build rocm-xio's example programs before the ctest stage counts (a cold HIP compile ran past the test's 120 s on a four-core runner) and raise the guest's `nvme_core.io_timeout` to 300 s before the NVMe stage (a starved read passed the kernel's 30 s and reset the controller).

- **The xio, storage and rocm-golden report lanes drive their stacks through `qemu-tool-action@v2.5.0`** (2.5.0),
  with this checkout's qemu-tool, where it had its own steps to install the
  tool, make a non-root user, start the stack, join its network, run the
  tests and take it down. quickstart-boot and the kernel-inject lane still
  have theirs.
- **Every server image, every job container and the golden kernel's
  pinned ref are pulled from `ghcr.io/sbates130272`**, not Docker Hub.
  Docker Hub answered CI's anonymous pulls with 429 and authentication
  errors, and GitHub's registry does not. Each ref is the same digest on
  both (checked for every ref a fleet or workflow names); only the registry
  in the name changed, so the five stacks were regenerated and nothing else
  about a render moved. The guest qcow2 (`<backing-ref>`, `<publish-ref>`)
  is still on Docker Hub, which is where a publish pushes it, and so are
  Grafana, Loki, Alloy, Prometheus and the `ubuntu` job image.

- **The batesste collection is 4.3.0**, from 4.1.0. Read between the two
  tags: nothing a bake does by default changes. The collection's old-kernel
  removal and its GPU memory limit are both off unless a host sets them, and
  no playbook here does. `python3-argcomplete` is installed by name, a
  `rocm-latest` lookup that comes back empty now fails the play before it
  can write a ROCm sources file with no version in it, and a ROCm sources
  file that breaks apt is dropped only when one of its own repositories is
  named in the error. The compiler cache starts cold once, since
  `requirements.yml` is in its key.

### Fixed

- **`qemu-tool list` finds a stack's guests under Docker Desktop**, and so
  do `inspect`, `ssh`, `down` and `qcow`, which start from the same
  listing. Docker Desktop keeps its engine in a VM of its own, so the
  guests' QEMU processes are not in the `/proc` that `list` walks: it said
  "No QEMU VMs running" beside a healthy stack, `ssh` and `inspect` found no
  guest by name, and `down` stopped the containers without powering the
  guests off first. `list` now also asks each container it cannot see into
  (`docker top`, then a `docker exec` that reads the QEMU command line
  there). Such a guest is listed with PID `-` (`"pid": null` in `--json`,
  with its PID inside the container as the new `container_pid`), and
  `list --summary` cannot measure its CPU or memory. On a host where the
  engine's processes are in `/proc` no container is asked anything and the
  listing is unchanged, apart from `container_pid`, which is `null` there.

## [v4.0.0] - 2026-12-16

### Breaking

Each of these is described in full under Changed.

- **A stack rendered by this version needs this version to run it, and a
  stack rendered by an earlier one should be rendered again.** The
  containers mount the `qemu_tool` package through `QEMU_TOOL_PKG`, which
  only this `qemu-tool compose` and `quick-start` supply; an earlier tool
  driving a new render leaves the containers stopped with a message that
  says so. `QEMU_TOOL_SRC` is no longer read.
- **`<qemu-tool-src>` changed meaning and default.** It was the checkout
  the containers built from, `../../..` by default; it is now empty by
  default, and when set names a checkout whose package is mounted in
  place of the running one. A fleet file that sets it to a path that is
  not a checkout stops its containers.
- **The published guest moved repository and tag shape**:
  `docker.io/sbates130272/qemu-tool-qcow-images:rocm-golden-<YYYYMMDD>.g<sha7>`,
  where it was `qemu-tool-rocm-golden:<YYYYMMDD>.g<sha7>`. Anything that
  pulls `qemu-tool-rocm-golden:latest` gets the last image published
  there, which will not move again.
- **`rocm-golden` has no dma-buf kernel.** It boots the mainline 7.2.6
  build; the io_uring dma-buf series is in `rocm-golden-dma-buf`.
- **The guest check refuses every image published before
  `rocm-golden-20261211`** in its default mode, and takes
  `ROCM_GOLDEN_EXPECT_DMABUF=yes` for the second image.
- **The shipped fleets need the peer-mmio QEMU image.** They no longer
  set `<vm-nvme-vram>` or `<vm-pci-mmio-bridge>`, and the fork images are
  gone from every fleet and workflow. A fleet of your own that names the
  `-sbates-fork` images still renders.

### Added

- **`quick-start --flavor xio test --xio-test` runs rocm-xio's tests**, and
  a new lane, `qemu-minimal-test-xio.yml`, runs it on main every day and on
  pull requests that change the xio stack. Six stages: `xio-tester
  test-ep` in six forms on both GPUs; rocm-xio's `ctest` tests that need no
  hardware; its SDMA unit tests; its NVMe tests on QEMU's emulated drive,
  where a GPU kernel rings the drive's doorbell; its NVMe Key Value tests
  on the SPDK controller; and one GPU copying to host memory through SDMA. Each test
  prints `xio test <name>: ok` or `FAIL` into the stack's
  `artifacts/xio.md`, and a failure fails the run. The role's rocm-xio pin
  moved to `fb388d5` (`feat/nvme-kv-ernic-rocjitsu`), the branch with
  rocm-xio's changes for an emulated GPU, built as `Release`.
- **One xio test is a known failure**: `sdma-to-host`, a GPU kernel ringing
  its own SDMA doorbell, which the emulator cannot yet deliver. It runs
  every time and is reported as `KNOWN FAILURE`, with a warning on the
  lane, and does not fail the run. `rocm_xio_setup_tests_known_failures`
  is the list.
- **The xio fleet sets `nvme.dbcs=off`, `nvme.ioeventfd=off` and
  `vfio-user-pci.x-no-posted-writes=on`** through `<vm-qemu-args>`. With
  QEMU's shadow doorbells on, a GPU kernel's store to the drive's doorbell
  is ignored; `run-vm` turned them off only with `--pci-mmio-bridge`, which
  the fleet no longer uses.

- **`<vm-peer-mmio>` and `run-vm --peer-mmio`** start every vfio-user
  device of a guest with QEMU's `x-peer-mmio` property, so one device's
  server can read and write another's memory: the NIC reaching a GPU
  buffer registered as a dma-buf. It needs the
  `qemu-libvfio-user-peer-mmio` image; `run-vm` asks the binary and leaves
  the property off when it has none. Every shipped fleet sets it.

- **A second published image, `rocm-golden-dma-buf`**: the `rocm-golden`
  bake with the io_uring dma-buf kernel in it, `7.2.6-dmabuf5`, which
  reports `IORING_FEAT_REGBUF_TYPES` as fio's dma-buf path requires. The
  publish workflow makes it from the clean bake of the same run and
  publishes it after `rocm-golden`. Its settings are
  `qemu/bake/rocm-golden-dma-buf.xml`; given to `quick-start` with the
  default fleet, the same file puts that kernel into a local stack's
  guests.

- **A kernel from an OCI artifact.** `<bake-kernel-ref>` and `gen-vm
  --kernel-ref` name an artifact of kernel packages by digest
  (`registry/repository[:tag]@sha256:...`); qemu-tool pulls it with `oras`
  and installs it as it does a directory of packages. A tag with no digest
  is refused.

- **`gen-vm --bake --ansible-only --derive-from FILE`** runs the playbook
  in a copy-on-write image of a baked image, which is left as it was, and
  makes the result a standalone image.

### Changed

- **Published images go to one repository,
  `docker.io/sbates130272/qemu-tool-qcow-images`**, and each tag begins
  with the image's name: `rocm-golden-<YYYYMMDD>.g<sha7>`,
  `rocm-golden-latest`, `rocm-golden-qm.<sha7>`, and the same for
  `rocm-golden-dma-buf`. `gen-compose` accepts a named dated tag as a pin
  and refuses the named rolling ones, and `publish-qcow-prune` keeps the
  newest tags of each image by itself. Images published before this stay
  in `docker.io/sbates130272/qemu-tool-rocm-golden`, under tags with no
  name in front.

- **Every fleet and workflow moved to the `20261209.gf1eefd7` server
  images**, and there is no fork pair any more: QEMU is
  `qemu-libvfio-user-peer-mmio` (`qemu.9ff9d82`, `vfu.9d0916c`), the NIC
  server `rocm-ernic` at `2bf1d19`, rocjitsu `c1beef0`, SDXI `fc99487` and
  SPDK `5e718ba`; the vfu-doorbell servers come from
  `batesste-ci-images-ubuntu-vfu-doorbell`, not from an image rocm-xio's CI
  builds. `ernic_source_pin` and `sdxi_source_pin` moved with them. The
  fleets pull `qemu-tool-qcow-images:rocm-golden-20261215.g22926c9`, the
  first guest image baked at those pins to be pinned. That QEMU has no NVMe
  `vram-dev` property and no `pci-mmio-bridge` device, so no shipped fleet
  sets `<vm-nvme-vram>` or `<vm-pci-mmio-bridge>` now; both elements
  remain for a QEMU that has them. A fleet of your own that names the
  `-sbates-fork` images still renders.

- **The workflows install with `uv`**, which the QEMU job image now
  carries, where they used `pipx`.

- **A stack's containers install nothing.** Each qemu container, and the
  stats exporter, used to build qemu-tool from a mounted checkout or, with
  none, run `pipx install qemu-tool` at every start: whatever version PyPI
  served that day, and a guest lost when the index did not answer. They
  now mount, read-only, the `qemu_tool` package of the `qemu-tool` that
  starts the stack and run it with the image's Python, so the `run-vm`
  that boots a guest is the version you are running. The variable `docker
  compose` interpolates is `QEMU_TOOL_PKG`, where it was `QEMU_TOOL_SRC`;
  `qemu-tool compose` and `quick-start` supply it. `<qemu-tool-src>` now
  defaults to empty, and when set names a checkout whose package is
  mounted in place of the running one, for a job container. A stack
  rendered by an earlier version keeps its old entrypoint until it is
  rendered again. Plain `docker compose` works unchanged in
  `qemu/compose/<stack>/` of a checkout; elsewhere export `QEMU_TOOL_PKG`.

- **`rocm-golden` boots the mainline 7.2.6 kernel again.** The playbook
  pins no kernel build; in 3.1.0 it pinned kernel-tools'
  `7.2.6-dmabuf`. An image published from this on has no dma-buf series:
  pull `qemu-tool-qcow-images:rocm-golden-dma-buf-<YYYYMMDD>.g<sha7>` for
  that.

- **The guest check tells the two images apart.** By default it is
  `rocm-golden`'s and fails a guest whose kernel carries the dma-buf
  series; with `ROCM_GOLDEN_EXPECT_DMABUF=yes` it requires the series and
  the feature bit.

### Fixed

- **Guests of a stack reach each other over Ethernet under Docker
  Desktop.** Docker Desktop reflects a frame back to the bridge port it
  came from, so the small bridge in each NIC container saw the guest's own
  broadcasts arrive from the shared network, took the guest to be out
  there, and dropped every unicast frame meant for it: ARP was never
  answered and the RDMA test between guests could not connect. The
  bridge's uplink port no longer learns addresses. The helper image that
  sets the bridge up is now `qemu-tool/ernic-tapsetup:2`, so a host that
  built `:1` builds it again at the next `up`.
- **A guest's emulated NIC keeps its address when systemd-networkd
  restarts.** networkd also claimed the NIC, through netplan's `en*` file,
  and a restart of it dropped the address the image's boot unit had set.
  An apt install that upgrades a library networkd uses restarts it, which
  is how the storage flavor's client lost its mesh address and failed to
  reach the server. The image's udev rules now mark the NIC as managed by
  something else (`ID_NET_MANAGED_BY`). The image the fleets pull has the
  rule; a guest of an image published before `rocm-golden-20261209` does
  not, and loses the address the same way.

- **The source builds fetch their pinned commit by its id, not a branch by
  name.** perftest, hipObject and rocm-xio were each fetched as a branch
  and then held to a commit, so a push upstream failed the build: the
  storage lane went red three times on hipObject's `develop`, and the
  perftest branch stopped existing when linux-rdma/perftest#419 was merged,
  which would have failed the next golden bake. The default ref of
  `perftest_setup`, `hipobject_setup` and `rocm_xio_setup` is now the
  commit, and perftest is fetched from `linux-rdma/perftest`, where the
  same commit is on `master`. What is built does not change. A ref given
  by name is still held to the commit.

## [v3.1.0] - 2026-12-04

### Added

- **`qemu-tool check` says when there is no checkout.** A new line,
  "checkout for the playbooks": a warning when none is found, since an
  install from PyPI then boots the guests and runs no test, with the
  `git clone` of the matching release tag and the `--repo-root` to pass.
  `quick-start` prints the same command where it used to say "clone it".

- **A nightly lane that follows the getting-started steps with the released
  package**, "Getting Started from PyPI": on a hosted Ubuntu 26.04 runner,
  the apt packages, the `kvm` and `docker` groups, uv, `uv tool install
  qemu-tool`, `qemu-tool check`, `quick-start`, and the tests from a clone
  of the installed version's tag. The site has the steps as a page, under a
  new Quick Start tab, with a walk-through of the helios guest.

- **A kernel of your own in the guests.** Three fleet elements name it,
  `<bake-kernel-url>` with `<bake-kernel-sha256>`, or `<bake-kernel-debs>`,
  and `<bake-kernel-release>`; `gen-vm` has `--kernel-url`,
  `--kernel-sha256`, `--kernel-debs` and `--kernel-release` for the same.
  `gen-vm --bake` installs that kernel in place of the one the playbook
  pins. `gen-vm --bake --ansible-only --ansible-tags kernel` puts it into
  an image already baked: the kernel is installed, amdgpu, the RDMA NIC
  driver, P4 and SDXI are built for it, and the old kernel is purged.
  `quick-start` does that for a fleet that names a kernel, in a
  copy-on-write image on top of the published one, once for each kernel,
  and boots the guests as overlays of it. The kernel has to be of the
  kernel version the image's drivers are built from and packaged as the
  kernel tree's `bindeb-pkg` makes it.

- **The golden image's kernel is v7.2.6 with the io_uring dma-buf storage
  series**, `7.2.6-dmabuf`, where it was the stock mainline 7.2.6. A guest
  can register a dma-buf with io_uring and do NVMe and XFS direct I/O into
  GPU memory. kernel-tools builds the kernel with the mainline build's
  config and publishes it; the bake fetches it by URL and sha256
  (`golden_kernel_release`, `golden_kernel_url` and `golden_kernel_sha256`
  in `vm-rocm-golden.yml`). `rocm_ernic_setup` can install a kernel from a
  checksummed tar file and be held to an exact kernel release, the slim
  pass no longer needs a separate `linux-modules` package, and the guest
  check refuses an image whose kernel lacks the series. In the next
  published image.
- **`quick-start --filesystem DIR`: a host directory in every guest, at
  `/mnt/host`, with ownership that suits both sides.** `--filesystem-readonly`
  shares it read-only, `run-vm` gains `--filesystem-readonly`, and a fleet
  file gains `<vm-filesystem-writable>`: a fleet's `<vm-filesystem>` stays
  read-only unless it says so. QEMU now shares with `security_model=none`
  when it is not root, so every host access is made as the user the stack
  runs as: what a guest writes is that user's file, with its real mode,
  whoever wrote it in the guest. A root QEMU uses `mapped-xattr` and applies
  no guest ownership to the host. The golden image gains a
  `qemu-tool-hostfs` unit that mounts the share with `cache=mmap` and, when
  the host user's uid is not the login user's, shows it through `bindfs`
  with the ids mapped. Guests of an image published before this mount it by
  hand; `quick-start` prints the command.
- **`/opt/rocm/include`, `llvm`, `amdgcn`, `libexec` and `share` in the
  golden image**, beside the `bin` and `lib` it already linked. They are
  the seven names upstream's `amdrocm-core` package registers under
  `/opt/rocm`, which the image's minimal install does not pull. In the next
  published image.

- **`quick-start --flavor storage`: a GPU client and a storage server, and
  a test of every storage path between them.** A fifth stack,
  `qemu/stacks/storage.xml`, of two guests that are not alike. The client
  has a rocjitsu GPU, an SDXI device, one emulated NVMe and three rocm-ernic
  NICs: one on the mesh, one whose server is an S3-over-RDMA object store,
  and one whose server is an NVMe-oF target with a block and a Key Value
  namespace. The server has one NIC on the mesh, an SDXI device, no GPU and
  24 emulated NVMe drives of 8 TiB, which are sparse files. `test` needs no
  switch: `vm-storage.yml` makes the server an NVMe-oF target over RDMA
  (`nvmet-rdma`) serving the first eight drives and an NFS-over-RDMA server
  exporting a filesystem on the next, builds
  [hipObject](https://github.com/ROCm/hipObject) on the client at a pinned
  commit under `/opt/hipobject`, connects the client to every store, and
  writes, reads back and compares data over each path: the client's own
  NVMe, the block and the Key Value namespace inside its NIC, the S3 store
  over HTTP and over RDMA through hipObject from host and from GPU memory,
  the server's first and last NVMe-oF namespace, and a file on the NFS
  mount, and the Key Value namespace of an SPDK NVMe controller on PCIe.
  Three more read a file into GPU memory through hipFile's direct path and
  check it: from the client's own drive, from one of the server's NVMe-oF
  namespaces, and from the NFS mount. They run with
  `HIPFILE_ALLOW_COMPAT_MODE=false`, so a read that cannot go direct fails
  where it would otherwise fall back to a bounce buffer in host memory and
  pass; the NFS read also runs with `HIPFILE_UNSUPPORTED_FILE_SYSTEMS=true`,
  without which hipFile refuses NFS the direct path. The guests are `storage-client-1` and `storage-server-1`.
  Every test runs and leaves one line; the run fails at the end if
  any failed, and a run that left no `storage:` result line is not a pass.
  Two new roles, `hipobject_setup` and `storage_setup`. Neither installs an
  rdma-core development package. The first `test` installs packages in both
  guests and fetches hipObject and its dependencies from GitHub. The drives
  are scratch and are written raw.

- **The GEMM hipFile bench honours `HIPFILE_ALLOW_COMPAT_MODE=false`.** It
  used to refuse to run with the variable set false. It now passes it on to
  hipFile, which then fails a read it cannot do directly, and prints
  `compat_allowed=no`. Unset, the bench still allows the fallback itself, so
  its other callers (the daily report and `quick-start --hipfile-test`) are
  unchanged.

- **`report-for-storage`, a daily lane on main for the storage flavor.** It
  runs `quick-start --flavor storage up` and `test`, writes a report of
  every test with `scripts/storage-report.py`, and uploads it
  (`report-storage`) with five tracked rates (`perf-storage`): the NVMe-oF
  target in the NIC, the server's NVMe-oF target, NFS over RDMA, and hipFile
  from the NVMe-oF namespace and from the NFS mount. The pages workflow
  fetches the rates onto the performance page, and the README has a badge
  for each and one for the lane. Each rate is a 16 or 32 MiB write and read
  back, or a 32 MiB hipFile read, timed once a run, so expect them to move.
  The lane has not run: nothing in it has been on a GitHub runner.

- **NFS statistics from both storage guests, with no new exporter.**
  node_exporter already exports the server's (`node_nfsd_*`) and the
  client's (`node_nfs_*`); the storage test turns on the client's per-mount
  collector, whose `node_mountstats_nfs_*` series say which transport a
  mount is on.

- **`<vm-roles>` gives each guest of a fleet a role**, one for each guest:
  `client,server`, or `client,client,server` with `<vm-count>` of 3. Guests
  are then named `<prefix>-<role>-K`, K counting the guests of that role
  from 1; a `<server>` may name a role in its `vm` attribute
  (`vm='client'`); and the generated inventory has a group `fleet_<role>`
  for each role and `fleet_guest_role` on each host. With no `<vm-roles>`,
  names and inventories are what they were.

- **A `<server>` of a `<devices>` block takes a `vm` attribute naming the
  guests that get the device**, so the guests of one fleet can differ:
  `vm='1'`, `vm='1,3'`, `vm='client'` or `vm='all'`: numbers from 1, and
  roles of `<vm-roles>`. Absent, every guest gets the device,
  and a fleet with no `vm` attribute renders byte for byte as before. A
  guest may then have no GPU, though each keeps at least one ernic and a
  fleet at least one GPU. Device ordinals, addresses and MACs run on across
  guests with no gap. A number above `<vm-count>` is refused, and so is `vm`
  together with `<vm-pcie-switch-width>`. A later layer's entry with the
  same id replaces the attribute, and `vm='all'` widens it again. When the
  guests of a fleet differ, the generated inventory says what each has:
  `fleet_guest_gpus`, `fleet_guest_sdxi`, `fleet_guest_nvme`, and each
  NIC's `id` and `backend` in `fleet_guest_nics`. Both schemas and the
  reference page carry the attribute.

- **`<vm-nvme>`, `<vm-vcpus>` and `<vm-vmem>` take one integer for each
  guest.** One value is every guest's, as before; a comma list of exactly
  `<vm-count>` values applies by position, and any other length is an error
  naming the element and both lengths. `<vm-nvme>1,24</vm-nvme>` gives the
  first guest one drive and the second 24. A `run-vm --xml` outside a stack
  ignores a list, since it cannot know which guest it is. With a list,
  `<vm-nvme-vram>` reaches the guests that have both a drive and a GPU, and
  `<vm-pci-mmio-bridge>` still wants a drive in every guest. The three
  `FleetConfig` fields are tuples now; a `FleetConfig` built in code may
  still be given one integer.

- **`<vm-nvme-size>` and `run-vm --nvme-size` set the size of each scratch
  NVMe drive.** A whole number and `K`, `M`, `G` or `T`, binary, so `8T` is
  8 TiB. The default is still 1024G and renders nothing. The files are
  sparse, and one that already exists keeps its size. Refused on a fleet
  with no guest that has a drive on a qcow2.

- **A NIC with a backend of its own gets no TAP.** With `<ernic-tap>` on,
  the tapsetup sidecar, the `l2` network and `-T tap0` now go to the NICs on
  the mesh only: guest Ethernet is for reaching other guests, and an `s3` or
  `nvmeof` NIC talks to a store inside its own server. No committed stack
  had both a TAP and a backend NIC, so none changed.

- **`<xio-ref>` and `<xio-commit>` name the rocm-xio branch the xio guest
  installs.** They go into the generated inventory as the `rocm_xio_setup`
  role's own variables, so `quick-start --flavor xio --xio-test` builds that
  branch instead of the role's pin. With no `<xio-commit>` the branch is built
  as pushed, and a commit without a ref is refused. A stack that sets neither
  renders as before.

- **`quick-start --flavor xio --vfu-doorbell` adds rocm-xio's vfu-doorbell
  rig to the xio guest, with no ansible to run by hand.** The rig is two more
  vfio-user devices in the guest: a ringee, whose BAR0 carries doorbell
  overlays with readable counters, and a ringer, which writes patterns to any
  guest physical address through `vfu_mmio_write`. On `up` and `all` the flag
  layers the two servers onto the stack; on `test` and `all` it installs
  rocm-xio from the branch that has the tools (so it implies `--xio-test`),
  builds `vfu-ring` and the `vfu-dma` DKMS module in the guest, installs
  `vfu-ring` and `vfu-driver-select`, requires both devices and runs
  `vfu-ring selftest`. It is refused on any other flavor, and `test` refuses a
  stack brought up without it. The result is one line, `vfu-doorbell: ready on
  xio-1: ringee=1de0:0001, ringer=1de0:0002, rocm-xio=<commit>, selftest
  passed`, and a run that was asked for it and left none fails.
  Two new `<server>` types, `vfu-ringee` and `vfu-ringer`, run the servers
  from rocm-xio's `tools/vfu-doorbell`, from one new setting,
  `<doorbell-image>`: rocm-xio's CI builds `vfu-doorbell` into it on the
  libvfio-user fork image (`vfu.3719c3a`, the revision the xio QEMU is built
  against) and pushes it to ghcr.io, so nothing is built or mounted on the
  host. Its tag names no `vfu.<sha>`, so render time cannot hold it to QEMU's
  as it does `<spdk-image>`. It runs from the `feat-vfu-doorbell` branch tag
  until that branch is merged.
  The servers' settings live in `qemu/overlays/vfu-doorbell.xml`, an overlay
  and not a fifth stack: in `xio.xml` itself a host that could not pull the
  image would find the default xio guest waiting on servers that never start.
  It is a new package of shipped data (`qemu_tool.share.overlays`, and
  `/usr/share/qemu-tool/overlays/` in the `.deb`), since the flag reads it from
  the install. To use it by hand, as a layer after `xio.xml`: `gen-compose
  --xml qemu/stacks/xio.xml --xml qemu/overlays/vfu-doorbell.xml --output-dir
  <dir>`. The guest half is the `doorbell` tasks of the `rocm_xio_setup` role,
  the third play of `vm-xio.yml`. The stack the flag does not touch renders as
  it did.
  Run by hand on 2026-11-25, on one guest: `quick-start --flavor xio
  --vfu-doorbell test`, twice, exit 0, ending `selftest passed`, with all
  twelve scenarios passing, the ringer's writes into the ringee included. That
  settles whether the pinned xio QEMU's `vfio_user_dma_write` dispatches to
  MMIO: it does. Not run: `up --vfu-doorbell` end to end (the layer is
  unit-tested and rendered through `generate_stack`), a translating IOMMU, and
  any lane.

- **A CI lane that boots a guest on an injected kernel**,
  `qemu-minimal-kernel-inject-test.yml`, run by hand: `quick-start up`
  with a fleet that names a kernel, then the guest is asked which kernel
  it runs and whether its drivers are built for it.

### Changed

- **The install advice is what a fresh Ubuntu 26.04 host needed.** The hints
  of `qemu-tool check` and `quick-start` name packages (`docker.io`,
  `docker-compose-v2`, `oras`, `qemu-utils`), install Ansible with uv and
  no longer send a reader to Ansible Galaxy, which the default quick start
  does not need; a `/dev/kvm` failure gives the `usermod` command. The
  "oras 1.3.4 or later" requirement is gone: Ubuntu's 1.3.0 pulls the image
  and its keypair. The README and the package's PyPI page install with uv
  from PyPI.

- **The fleets pull the guest image `20261202.gfa32148`** (was
  `20261119.g2aea67d`), in all five fleet files. It is the first published
  image with the 7.2.6-dmabuf kernel, the 4.1.0 collection's guest and the
  unit that mounts a `--filesystem` share, and the first whose sshd takes
  no password. A host that ran `quick-start`
  before this has guest disks on the old image: run it once with
  `--clean-overlays`.

- **`sbates130272.batesste` is pinned at 4.1.0** (was 3.4.0), with every
  new default taken. In the next golden image: `gh` comes from GitHub's
  APT repository, whose source the image now carries; ansible,
  ansible-core and ansible-lint are one uv tool environment, beside
  `pyspelling`, `codespell` and `yamllint`, and the apt `pipx` is gone;
  `rocm_setup` installs with state `latest`, runs `apt autoremove` after
  the ROCm install, and adds the `rocm-version` collector, which publishes
  `rocm_version_*` and `amdgpu_dkms_*` through node_exporter. `rocm_setup`
  also registers the versionless `/opt/rocm` paths and exports
  `ROCM_PATH`, so `rocjitsu_setup` checks them and no longer makes them.
  No bake has run with it.

- **The site has a user guide, and it is the man page.** Each section of
  `qemu-tool.1` is a page under "User guide": every subcommand with its
  options, the settings file, the environment, the examples. The pages are
  built from the man page when the site is built, so they cannot disagree
  with it. The "Documentation" page, which described the site and not the
  tool, is gone, and so is the "edit this page" link, which on most pages
  opened a placeholder.
- **The site's navigation is tabs across the top**, with a sidebar for the
  open tab only, and a plain landing page in place of the hero and cards.
  Headings across the site use Capitals as the First Letter.
- **The tracked numbers are named one way everywhere**: `rocjitsu GEMM`,
  `rocjitsu hipFile`, `hipFile fio` and `ernic P4 FP8 BW`, where the badges
  and the performance page had `Rocjitsu HipFile`, `HipFile Fio` and
  `Ernic P4 FP8 BW`.
- **The site has a Reports section again.** What each report lane wrote
  about its latest run is published as a page: the storage tests, the
  rocm-golden stack's tests and the guest each benchmark ran on, and the
  vm-basic guest. Each page names the run and the commit it came from, and
  keeps the last report when a lane's artifact has expired. The rocm-golden
  lane uploads its reports as a new artifact, `report-rocm-golden`; until it
  next runs that page is empty. `scripts/render-site-reports.py` writes the
  pages at publish.
- **The performance page is shorter and easier to read.** A summary table
  with a sparkline, the latest reading, its baseline and the verdict for
  each of the ten tracked numbers, then a tab for each group of metrics
  with its charts side by side. A chart's axis now starts at zero and plots
  each distinct reading by date, with the baseline and the dates at which
  what a metric measures changed.

### Fixed

- **The golden bake builds perftest at the branch's new head**,
  `6e33b8c`. The branch was rebased onto upstream, so the old pin was no
  longer its head and a bake would have stopped at the fetch. Upstream
  now prints the flag as `--data_validation[=async|sync]`; the role, the
  guest check and `quick-start --rocm-rdma-test` accept that and the
  older spelling.
- **A golden bake no longer fails at random with status 141** in "Confirm
  the overlay provider is what libibverbs resolves": `ldconfig -p | grep
  -q` under `pipefail` let `grep` leave early and `ldconfig` die of
  SIGPIPE.
- **A playbook's localhost tasks under `setpriv`.** `gen-vm` started with
  no `USER` or `LOGNAME` in an image that exports `USERNAME` ran its
  playbook's controller-side tasks as that name, which the controller did
  not have, and the run ended "unreachable" at the first one. `gen-vm`
  now names the user it runs as. Found by the kernel inject lane's first
  run.
- **A kernel-only run on an image baked at other pins.** `gen-vm --bake
  --ansible-only --ansible-tags kernel`, and so `quick-start` on a fleet
  that names a kernel, failed at "Check perftest was built at the pinned
  commit" when the playbook's perftest or fio pin had moved since the
  image was baked. Such a run builds neither, so it no longer checks them,
  and records the commits the image has.
- **Two builds of one kernel version, again.** A guest moved from
  `7.2.6-dmabuf` to `7.2.6-dmabuf2` kept both kernels and failed the slim
  pass: the old one's packages were read as the running kernel's. A
  package is the running kernel's when its name ends in the whole release,
  or in the release without its flavour.

- **Two bakes with different collection pins no longer break each other.**
  `gen-vm` installs the Ansible collections a `requirements.yml` names
  into one shared directory, and a bake started from another checkout
  replaced them under a playbook that was running, which then failed on a
  file that was gone. A run now holds the directory while its playbook
  reads from it; a run with other pins that finds it held installs into a
  directory of its own under `~/.cache/qemu-tool/collections`.

- **The golden image's sshd no longer accepts a password.** The image is
  published with its account's password beside it, and the account has
  passwordless sudo, so a guest's sshd was open to anyone who could reach
  it. The bake now ends with password and keyboard-interactive login off,
  and the guest check refuses an image that takes one. The published key,
  which `qemu-tool ssh` uses, is the way in; the password still works on
  the console. In the published image from `20261202.gfa32148`.
- **The module-signing private key is no longer in the golden image.**
  DKMS left `/var/lib/shim-signed/mok/MOK.priv` in the image it was
  published with. The slim pass removes it and the guest check refuses an
  image that has one.
- **`gen-vm` forwards the guest it bakes on `127.0.0.1`**, where it
  forwarded that guest's sshd on every interface while the guest still
  took a password. `run-vm` gains `--ssh-bind-addr ADDR` for a guest run
  on the host; its default is unchanged.

- **The storage flavor builds hipObject again.** Upstream's `develop`
  moved past the pinned commit, so the role refused to build it and the
  storage report lane failed before any test ran. The pin follows the
  branch; the commit between the two changes no code.

- **`gen-vm --ca-cert` now covers uv.** The flag put the certificate in
  the guest's system trust store, which uv ignores, so behind a
  TLS-inspecting proxy the `uv tool install` tasks of
  `sbates130272.batesste.fave_packages` failed with `UnknownIssuer`. A
  bake given the flag now passes the playbook
  `fave_packages_uv_system_certs=true`. Pass the flag with
  `--ansible-only` too. A bake given no certificate is unchanged.

- **`quick-start` waited for ever on healthy guests when an ssh-agent held
  six keys.** ssh offers an agent's keys before the one named with `-i`
  and the guest allows six attempts. Every ssh qemu-tool runs with a key
  now passes `IdentitiesOnly=yes`: the wait for the guests, `qemu-tool ssh`,
  the command `inspect` prints, `gen-vm`, and both playbook runs. The wait
  also reports what ssh said when it gives up, and stops at once when a
  guest's container has exited.
- **A second `quick-start up` destroyed a running stack.** It read the
  ports the stack's own guests publish as taken, moved them and let compose
  recreate the guests against device servers that serve one guest each. A
  stack's own ports are now its own, a rerun with the same flags changes
  nothing, and a rerun whose settings differ from the running stack's is
  refused with nothing started or stopped.
- **`run-vm --filesystem` attached a 2 GiB memory object nothing used**,
  and shared with `security_model=passthrough`, which wants a root QEMU.

- **`gen-vm` no longer requires `jmespath`.** Before it ran a playbook it
  checked that Ansible's Python could import `jmespath`, tried `pip
  install` when it could not, and stopped the bake when that failed. No
  playbook or role here, and neither collection they use, has needed the
  library since `sbates130272.batesste` 3.0.0 dropped `json_query`. The
  check failed a bake on an Ansible installed with `uv tool`, whose
  environment has no `pip`, and the command it then suggested could not
  work there either. The check is removed.

## [v3.0.0] - 2026-11-23

### Breaking

- **Seven fleet XML elements are removed, and a file that sets one no
  longer parses**: `<qemu-digest>`, `<ernic-digest>`, `<rocjitsu-digest>`,
  `<backing-digest>`, `<domain-pattern>`, `<prom-port>` and `<loki-port>`.
  No command read any of them. The four digests pinned nothing, no fleet
  code writes or reads a per-guest domain file, and Prometheus and Loki
  have no host port. Deleting the element from a fleet file is the whole
  migration and changes nothing a stack renders: the four shipped stacks
  are byte for byte what they were.
  - The error names the element and says it was removed. It does not offer
    the nearest known name, which for `<prom-port>` would have been
    `<prom-retention>`:

    ```
    Error: my-fleet.xml: <prom-port> was removed from the fleet format: no command ever read it; Prometheus has no host port and is asked inside its container. Delete the element.
    ```

    `qemu-tool check --xml` reports the same line, once for an element
    however often the file sets it, and both schemas refuse the element as
    an unknown one.
  - A misspelling of a removed element is not offered a setting either.
    When the closest name to an unknown element is one of the seven, the
    error names that removed element and gives its reason:

    ```
    Error: my-fleet.xml: unknown element <prom-prot>; it looks like <prom-port>, which was removed from the fleet format: no command ever read it; Prometheus has no host port and is asked inside its container. Delete the element.
    ```

    An unknown element in another case is compared in lower case when
    nothing is close as written, so `<PROM-PORT>` gets that message and
    `<VM-COUNT>` gets "did you mean `<vm-count>`?"; both used to get a bare
    "unknown element".
  - **A file written by `FleetXml.emit()` of v2.0.0, v2.1.0 or main before
    this change no longer parses.** `emit()` writes every element that is
    not sparse, set or not, and three of the seven were not sparse: it
    always wrote `<domain-pattern>`, `<prom-port>` and `<loki-port>`, at
    their defaults. The four digests were sparse and were written only when
    set. This reaches a caller that used the Python API to write a fleet
    file and kept it: no command, script or workflow of this repository
    calls `emit()`, only its tests, which write to temporary directories.
    Delete the three elements from such a file, or emit it again.
  - **A digest pin is written in the ref element itself.** `<backing-ref>`
    takes `name@sha256:...`, which `gen-compose` accepts as a ref that
    cannot move and `gen-vm` hands to `oras pull` as written. `<qemu-ref>`,
    `<ernic-ref>` and `<rocjitsu-ref>` are written to the compose file's
    `image:` as they stand, so `name@sha256:...` renders there too, but a
    digest carries no build stamp: `gen-compose` warns and leaves that
    image out of the comparison that holds the three servers to one build
    and one libvfio-user.
  - `FleetConfig` loses the seven fields, for a caller that builds one in
    code, and `gen_compose.plan()`'s result loses the keys `prom_port` and
    `loki_port`, with two more nothing read, `vm_images_dir` and `subnet`.
  - Two tests now fail a `FleetConfig` field that no module outside the
    table names, and a key of `plan()`'s result that no render reads.
- **Three more fleet XML elements are removed, and these were read**:
  `<vm-backing-shared>`, `<ernic-subnet>` and `<ernic-mac-prefix>`. That
  is ten removed in this version. A file that sets one no longer parses,
  with the same kind of error as the seven above, and for these three
  deleting the element is not always the whole migration.
  - **`<vm-backing-shared>`: a `run-vm` given `--xml` no longer turns image
    locking off.** The element's only reader was `run-vm` outside a stack,
    reading a fleet file named with `--xml` or found on the search path.
    All four shipped fleet files set it true, so
    `qemu-tool run-vm --xml qemu/stacks/rocm-golden.xml` used to add
    `file.locking=off,backing.file.locking=off` to the root drive and now
    does not. Pass `--backing-shared` where two running guests share a
    backing file; the flag is unchanged. The same goes for the hint
    `run-vm --xml ... --convert-to-libvirt` records.

    ```
    Error: my-fleet.xml: <vm-backing-shared> was removed from the fleet format: a generated stack always starts its guests with image locking off, whatever this said; for a run-vm outside a stack, pass --backing-shared. Delete the element.
    ```

    A generated stack is unchanged: `gen-compose` has always written
    `--backing-shared` for every guest and never read the element.
    `quick-start` and `gen-vm` never used it either.
  - **`<ernic-subnet>` and `<ernic-mac-prefix>` are fixed** at
    `192.168.100` and `72:6f:63:6d`, their defaults. The guest image
    addresses its NICs on that network at boot whatever the fleet file
    said, and the quick-start playbook finds a guest's NIC by that MAC
    prefix, so a fleet that set another value did not work. A file that set
    either to its default deletes the line and renders as before.

    ```
    Error: my-fleet.xml: <ernic-subnet> was removed from the fleet format: the guests' RDMA NICs are always on 192.168.100.0/24, the one network the guest image addresses them on at boot, so any other value put the fleet's addresses where no guest was. Delete the element.
    Error: my-fleet.xml: <ernic-mac-prefix> was removed from the fleet format: every emulated NIC's MAC address always starts 72:6f:63:6d, the one prefix the quick-start playbook finds a guest's NIC by, so any other value failed that playbook. Delete the element.
    ```

    The values are `gen_compose.ERNIC_SUBNET` and `ERNIC_MAC_PREFIX`, and
    a new test file, `tests/test_ernic_constants.py`, holds them to the
    role default `rocm_ernic_setup_nic_subnet`, to the address arithmetic
    of the guest's boot unit and to the MAC literal in `vm-quickstart.yml`.
  - **A file written by `FleetXml.emit()` of any earlier version no longer
    parses for these three as well.** None was sparse, so `emit()` always
    wrote all three, at `false`, `192.168.100` and `72:6f:63:6d` for a
    default `FleetConfig`. Delete the three lines, or emit the file again.
  - `FleetConfig` loses `vm_backing_shared`, `ernic_subnet` and
    `ernic_mac_prefix`, and `settings.vm_overrides()` and
    `bake_overrides()` no longer return a `backing_shared` key.
    `VMConfig.backing_shared` stays.
  - The four shipped fleet files lose their `<vm-backing-shared>true` line,
    so each stack's `xml-sha256` header changed and the four stacks were
    regenerated. One other line of a generated file differs: the comment
    on the `l2` network of the three stacks with a TAP said guests address
    each other over `<ernic-subnet>`, and now says `192.168.100.0/24`.
    The `rocm-golden` stack's README no longer tells a reader to set
    `<vm-backing-shared>true`, and gives the MAC prefix and the network as
    the values they are.
  - *Run:* the unit suite; `gen-compose --check` for the four stacks;
    `run-vm --dry-run` with and without `--backing-shared` and with
    `--xml qemu/stacks/rocm-golden.xml`. *Not run:* a guest or a stack.

### Added

- **The site has a Python API section**, built with mkdocstrings from the
  docstrings of the `qemu_tool` package: eight pages under "Python API"
  that cover every module but `__init__` and `__main__`, each with the
  module's docstring and its public classes, functions and constants, in
  source order, with signatures and folded source. Names that start with an
  underscore are left out. It is reference for people working on the code:
  `qemu-tool` is a command, and the index page says that nothing there is a
  library interface or promised to stay as it is.
  - Nothing the pages show is committed. `docs/api/*.md` name the modules
    and the text is read from the source when the site is built, so a page
    says what the code said at that commit.
  - The build finds the package, whose directory is `qemu/qemu-tool`,
    through a symlink, `.mkdocs/qemu_tool`, and installs nothing of
    qemu-tool. A griffe extension beside it, `.mkdocs/griffe_qemu_tool.py`,
    keeps element names such as `<vm-count>` in a docstring from being read
    as HTML and dropped, and makes the pages name each source file by its
    real path.
  - The Pages workflow installs `mkdocstrings[python]` and `ruff` beside
    `mkdocs-material`, and now also runs on a push to main that changes a
    Python source under `qemu/qemu-tool/` or anything under `.mkdocs/`.
  - The folded source is on the pages and not in the site search: two
    templates under `.mkdocs/templates/` wrap it in an element the search
    plugin skips. With the source indexed, the search index is 509 kB,
    three quarters of it function source; it is 198 kB.
  - `tests/test_api_docs.py` fails when a module of the package is on no
    page, or on two, and is not on the explicit list of modules left out,
    so a new module cannot be forgotten. A `:::` line on a page outside
    `docs/api/` fails it too, in a file of any suffix mkdocs renders. It
    needs no mkdocs.
  - A docstring is page text now, and the build is strict: two bracket
    pairs in a row outside backticks, such as `x[i][j]`, are read as a
    cross-reference to nothing and fail it. The same test fails on a
    docstring that has one, and Gen Compose Check now builds the site on
    every pull request with the publish workflow's packages and build
    flags, publishing nothing, so a docstring cannot break the publish job
    after the merge.
  - Eight modules that had no module docstring have a short one (`caps`,
    `cli`, `compose`, `config`, `identity`, `inspect`, `list_vms`,
    `run_vm`), so their sections on the pages say what the module is for.
    `FleetConfig`, `FleetXml` and `VMConfig` have a class docstring for the
    same reason.
  - Two docstrings changed so that their tables keep their columns on the
    page: the flag list of `qcow.py` and the endpoint list of
    `publish_prune.py` are indented by four spaces, not two.

  Built locally with `mkdocs build --strict`, with no warning. Neither
  workflow has run with it and no Pages deploy has been made from it.

- **Two schemas and a reference page for fleet XML, all generated from the
  parser.** `qemu-tool fleet-schema` writes a RELAX NG schema
  (`--format rng`, the default), an XML Schema (`--format xsd`, XSD 1.0) or
  a Markdown page that lists every element with its kind, its default and
  what it is for (`--format md`); `--output FILE` writes to a file, and `--output -` to standard output. The
  committed copies are `qemu/schema/fleet.rng` and `qemu/schema/fleet.xsd`,
  which the wheel carries and the `.deb` installs under
  `/usr/share/qemu-tool/schema/`, and `docs/fleet-xml.md`, a new page of
  the site.
  - All come from the tables the parser reads, in `fleet_xml.py`. Each
    setting, each server option and each backend type now has a line of
    help and a note on the form of its value there, and the settings are
    grouped into the sections the page prints. Nothing about what the parser
    accepts or what a stack renders changed.
  - **The parser is still the authority, and `qemu-tool check --xml` the
    check that counts.** Neither schema rejects a file the parser accepts.
    The RELAX NG schema refuses what a grammar can: an unknown or repeated element, an
    attribute, a nested element, the forms of a boolean, an integer, a port
    and an address, a control character in `<vm-qemu-args>`, and inside
    `<devices>` the server types, ids, the options each type takes, their
    shapes and the backend types. An integer's digits are `0-9` or any
    non-ASCII character that is not white space, not `\d`: libxml2 knows
    fewer decimal digits than Python's `int()` takes, and would have
    refused an integer the parser accepts.
  - **What it cannot check** is on the page: layers and the merge by id, two
    `<server>` entries with one id, a count beside a `<devices>` block that
    says another number, the per-VM comma lists, text between elements,
    quoting in `<vm-qemu-args>`, and every rule `gen-compose` holds between
    elements.
  - The page also lists the ten elements this version removes; see
    Breaking, above.
  - **The RELAX NG schema is the precise one; the XSD is for editors and
    tools that take only XSD.** It is written in Python from the same tables
    and uses the same patterns, not converted, and it rejects no file the
    RELAX NG schema accepts. It is looser in three ways, which its header
    and the page list and the tests hold a document for: a `<server>` may
    hold the children of another server type than its own (never of two at
    once), since XSD 1.0 cannot make content depend on an attribute;
    `<backend type='tcp'>` may hold option text; and `xsi:schemaLocation`
    and `xsi:noNamespaceSchemaLocation` pass on any element, as does
    `xsi:type` on a flat setting when it names the type the setting already
    has. No other `xsi:` attribute passes.
    Everything else is the same, including each flat setting at most once
    in any order and each once-only child of a `<server>` at most once.
  - **A fleet file cannot name its XSD with `xsi:schemaLocation`**: the
    parser refuses every attribute on `<fleet>`. The page shows the two
    ways that work, the editor's own association (`xml.fileAssociations`
    for the XML extension of VS Code) and an `xml-model` processing
    instruction.
  - `qemu-tool fleet-schema` with standard output closed (`>&-`) prints one
    line and exits 1; it ended in a traceback. An empty `--output`, or a
    directory, is refused by name.
  - `tests/test_fleet_schema.py` fails when a committed file is not what the
    generator writes, when a row has no help, when a schema and the parser
    disagree on a list of small documents, and when the XSD differs from
    the RELAX NG schema anywhere but on the documents listed as its
    looseness; it needs `lxml` or `xmllint`, skips without one and fails
    without one under `CI=true`. `Gen Compose Check` installs `lxml`.
  - *Run:* the five shipped fleet files and 332 small documents through the
    parser and both schemas with lxml, on libxml2 2.15.2; the four files and
    316 documents there were before the storage stack and the sixteen
    documents for the `vm` attribute and the per-guest lists, on 2.14.6 as
    well. By
    hand, in a local container and in no workflow, on the 257 documents
    there were
    before the last three elements were removed: the same files and
    documents through the RELAX NG schema with jing, which agreed with libxml2 on
    every one, and through the XSD with the JDK's own validator (Xerces),
    which compiled it and agreed with libxml2 on every one. `trang` converts
    the RELAX NG schema with two warnings; the XSD it writes takes more than
    the generated one in most places (a repeated setting, and any element as
    the root, pass it) and less in one (it has no named type for a string
    or a path setting, so an `xsi:type` naming one is refused). An earlier
    247 of the documents also went through both schemas with `xmllint`
    2.15.2, with the same answers; it was not run on the last ten.
    *Not run:* any editor against either schema, and a `.deb` build.

- **`qemu-tool quick-start --flavor xio`: a one-guest stack for rocm-xio
  development.** The guest has two rocjitsu GPUs, two rocm-ernic NICs,
  QEMU's own NVMe behind the fork QEMU's `pci-mmio-bridge`, and an SPDK
  vfio-user NVMe controller serving one NVMe-KV namespace. One NIC is on
  the server's loopback backend. The other serves NVMe-oF from inside the
  NIC's server, with a 1 GiB block namespace and a 256 MiB NVMe-KV
  namespace, which the guest reaches with `nvme connect` over RDMA. It is a
  fourth shipped stack, `qemu/stacks/xio.xml` and the generated
  `qemu/compose/xio/`, on the same QEMU, ernic, rocjitsu and guest images
  as the other three. Its devices are a `<devices>` block, so an overlay
  changes a NIC's backend by the entry's id.
  - `quick-start --flavor xio test` runs a new playbook, `vm-xio.yml`,
    which stages the GPU firmware and probes amdgpu.
  - **`--xio-test`** opens that playbook's second play, off by default:
    it installs rocm-xio in the guest and checks it. rocm-xio is not in the
    golden image. The play builds `xio-tester` and the `rocm-xio` kernel
    module with the new `rocm_xio_setup` role, loads the module, connects
    the guest to the NVMe-oF NIC, and requires two GPUs, `/dev/rocm-xio`,
    `/dev/xio-kv`, `/dev/xio-blk` and the NVMe-oF controller's block and KV
    namespaces. The switch is refused on any other flavor.
  - **`/dev/rocm-xio` is opened without sudo.** The module creates the node
    for root alone; the role gives it to a `rocm-xio` group, mode 0660, and
    adds the login user. The test opens it as that user.
  - rocm-xio is pinned to a branch and the commit that branch has to be:
    `feat/nvme-kv-ernic-rocjitsu` at `3f5a9920d3bf`. A branch that has moved
    fails the run before anything is built. The build is recorded in
    `/etc/rocm-xio.json`, and `xio-tester` is on `PATH`. A rebuild refuses
    to replace a source tree somebody has edited.
  - The other optional `quick-start` tests are plays of `vm-quickstart.yml`
    and are refused on this flavor.
  - Booted on the development host: the guest came up with every device,
    and `test --xio-test` passed from fresh overlays and again with nothing
    to rebuild. `xio-tester` has listed its endpoints and done no I/O. No
    CI lane boots the stack; `Gen Compose Check` renders it.
- **`<server type='spdk'>` in a `<devices>` block, and `<spdk-image>`.** An
  SPDK vfio-user NVMe controller per guest. Its `<namespaces>` and
  `<serial>` elements set the image's `NVME_NAMESPACES` and `SPDK_SERIAL`.
  A guest takes one. The image is not held to the other servers' build
  stamp; its `vfu.<sha>` has to be the `<qemu-ref>`'s, and a difference is
  refused at render time. `<cpumask>` sets the cores its reactor spins on.
- **`<vm-qemu-args>` and `run-vm --qemu-arg`: extra arguments for QEMU.**
  The fleet element holds words for every guest's QEMU command line,
  written as in a shell; a stack passes each to `run-vm` as
  `--qemu-arg=WORD`, and `run-vm` appends them after everything it writes
  itself and ahead of the guest's name and serial number. Nothing checks
  the words: one QEMU refuses stops the guest at its start, with the reason
  in that guest's log. A bake does not take them. Rendered and read back
  through `docker compose config` and `run-vm --dry-run`; no guest has been
  started with one.
- **`<vm-nvme-block-size>` and `run-vm --nvme-block-size`: 4096-byte
  blocks on the emulated NVMe.** One setting, `512` (the default, and
  QEMU's) or `4096`, for the logical and the physical block size of every
  NVMe namespace QEMU itself emulates for a guest; it is what a request for
  an "LBA format" comes to, since QEMU takes the format in use from the
  logical block size. Any other value is a parse error naming the two.
  - `run-vm` adds `logical_block_size=4096,physical_block_size=4096` to the
    device that holds the drive: the `nvme-ns` of each scratch qcow2, and
    the `nvme` controller of each null_blk device (a negative `--nvme`). On
    a controller with a separate `nvme-ns` QEMU 10.2.1 and the fork's 11.1.3
    both accept the properties and leave the namespace at 512, so they are
    never written there. A literal `--nvme` string is left alone, with a
    note. `--convert-to-libvirt` writes and reads the same.
  - `gen-compose` renders `--nvme-block-size` on each guest's `run-vm` only
    for a value that is not the default, so the four shipped stacks are
    byte for byte what they were, and refuses 4096 on a fleet with no
    emulated NVMe (`<vm-nvme>0`). `run-vm --xml` gets it from the file.
  - It does not reach an SPDK controller or an `nvmeof` backend, which set
    their own (`lba:malloc:SIZE:BLOCK`, 4096 by default; `bs=`, 512 by
    default).
  - Nothing on an existing scratch disk is converted. Changing from 512 to
    4096 under data, on a guest: a GPT is not found, XFS and ext4 with
    1024-byte blocks do not mount, ext4 with 4096-byte blocks does.
  - Run on one guest of the default fleet on the fork QEMU, with
    `<vm-nvme-vram>`: the guest reported 4096-byte logical and physical
    blocks and LBA Format 4 in use, and `quick-start test` and
    `--hipfile-test` passed at 4096 and at 512 with rates inside each
    other's spread. Not run: null_blk devices, the bridge and more than one
    NVMe a guest on a guest, and any CI lane.
- **`<ernic-mtu>`: the MTU of a guest's emulated NICs, and an RDMA MTU of
  4096.** One setting, 1500 (the default, and the device's) to 9198, the
  most the device takes; any other value is a parse error. A guest's RDMA
  port takes its `active_mtu` from the NIC's MTU, which nothing raised, so
  every fleet ran RDMA at an MTU of 1024 and `-m 4096` was clamped to it.
  From `<ernic-mtu>4192` up the port reports 4096.
  - **No new guest image is needed.** `gen-compose` adds two `--qemu-arg`
    words to each guest's `run-vm`: an SMBIOS type 11 string that systemd
    reads as the credential `udev.rules.70-qemu-tool-ernic-mtu`, holding
    one udev rule that matches the emulated NIC by its four PCI fields and
    sets its MTU. The guest's `systemd-udev-load-credentials.service`
    installs it under `/run/udev/rules.d`. Seen on guests of
    `20261119.g2aea67d`; nothing is written to the disk and no playbook
    takes part. `qemu/checks/rocm-golden.sh` now requires that unit to be
    loaded and to have run, so an image that could not take the rule is not
    published.
  - With `<ernic-tap>true` the `l2` network is created with
    `com.docker.network.driver.mtu` and each tapsetup sets its tap to the
    same MTU after `setup.sh`, by an `entrypoint` in the compose file: the
    tapsetup image and its tag are unchanged. Without a TAP only the guest
    words are rendered, with a note. A value under 4192 is noted too, with
    the `active_mtu` it gives.
  - The default renders nothing: the four shipped stacks are byte for byte
    what they were. A running stack does not take a changed value, since a
    Docker network keeps the MTU it was created with.
  - Refused: a `<vm-qemu-args>` that already passes a credential of that
    name. `run-vm --xml` outside a stack does not get the setting.
  - Run on two guests of the default fleet (4 vCPU, 3072 MiB each) at
    9000: NIC MTU 9000 and `active_mtu` 4096 at first login,
    `ping -M do -s 8972` between the guests 3 of 3 and `-s 8973` none,
    `quick-start test` passing with its `ib_send_bw` at `Mtu : 4096`. The
    same disks booted without the element: 1500 and 1024. Rates at 4096
    were inside the spread of those at 1024: the device does not use the
    path MTU. Not run: more than one NIC a guest, the other three fleets,
    a fleet with no TAP, nixl or UCX, and any CI lane.
- **`<vm-pci-mmio-bridge>`.** Renders `run-vm --pci-mmio-bridge` for every
  guest. Refused without an emulated NVMe (`<vm-nvme>` of at least 1), and
  warned about on a `<qemu-ref>` that is not the fork.

- **A `<devices>` block in fleet XML: one `<server>` entry per vfio-user
  server a guest gets.** It is the first element of the format with
  structure, and what lets two servers of one type differ:

  ```xml
  <devices>
    <server type='ernic' id='kv'>
      <backend type='nvmeof'>kv=1,size=256M</backend>
      <log-level>info</log-level>
    </server>
    <server type='ernic' id='mesh'/>
    <server type='rocjitsu' id='gpu0'><cpu-thread-budget>2</cpu-thread-budget></server>
    <server type='rocjitsu' id='gpu1'><config>gfx1250_mi455x.json</config></server>
  </devices>
  ```

  - With a block, `<ernic-per-vm>`, `<rocjitsu-per-vm>` and `<sdxi-per-vm>`
    are what it lists. One of them set beside the block, or in a later
    layer, to another number is an error, not a setting that silently does
    nothing. A fleet with no block renders exactly as before, and no shipped
    fleet has one.
  - Each child other than `<backend>` and `<config>` is one command-line
    option of that server, named after its long option. The options are a
    fixed list per type; the README's "Settings file" section has it.
    Options the generator derives (socket, MAC, stats file, TAP, P4) are not
    in the list and cannot be set.
  - `<backend type='...'>` sets one NIC's RDMA backend: `none`, `loopback`,
    `tcp`, `nvmeof` or `s3`. A NIC with any backend but `tcp` is off the
    generated TCP mesh: no manager or worker role, no place in the start
    order, and a health check that is the server listening on its vfio-user
    socket. The mesh is derived over the NICs that name no backend.
  - Layers merge by `id`: a later file's entry changes what it names and
    keeps the rest, and a new id adds a device. A layer cannot remove one.
  - Every guest gets the same devices, and `id` does not rename containers.
  - `quick-start test` on a fleet of more than one guest refuses to start
    when the guests' first NIC is off the mesh, since the RDMA test between
    guests runs on it.

  Started by hand on the development host: three NICs of one guest on
  `nvmeof`, the mesh and `loopback`, two GPUs with different thread budgets
  and an SDXI server with `--verbose` all came up healthy with the intended
  command lines. No guest has been booted against a `<devices>` fleet.

### Fixed

- **A guest is an AMD machine on an Intel host too.** `run-vm` started
  amd64 guests with `-cpu EPYC`, and under KVM QEMU gives every CPU model
  the host's CPUID vendor, so on an Intel host the guest was `GenuineIntel`
  with family 23. The guest kernel allows peer-to-peer DMA between devices
  that share no upstream bridge only on an AMD CPU ("cannot be used for
  peer-to-peer DMA as the client and provider (...) do not share an
  upstream bridge or whitelisted host bridge"). Reproduced on the AMD
  development host with a guest given the `GenuineIntel` vendor: hipFile's
  direct path fell back (amdgpu logged "AIS: P2P DMA not accessible") and
  read at about a twelfth of the rate, still verified; a direct NVMe read
  into GPU peer-to-peer pages failed with the kernel message above; the
  dma-buf RDMA test still passed. `run-vm` now writes
  `-cpu EPYC,vendor=AuthenticAMD`, with `,phys-bits=N` after it when one is
  set, on every host.
  - `<vm-cpu-vendor>` in a fleet file and `run-vm --cpu-vendor` change the
    vendor: exactly 12 printable ASCII characters with no comma, or empty.
    An empty element or `--cpu-vendor ''` states no vendor and leaves the
    host's; it is not the default. `gen-compose` renders the option only
    when a fleet says something other than `AuthenticAMD`, so the four
    shipped stacks are byte for byte what they were. Anything but
    `AuthenticAMD` prints a note on stderr at render and at `run-vm`.
  - Any other CPU property is a whole `-cpu` in `<vm-qemu-args>` or
    `--qemu-arg`. QEMU takes the last `-cpu` and nothing of an earlier one
    (checked on QEMU 10.2.1 and the pinned fork), so it must restate the
    vendor and any `phys-bits`, and stay an AMD model of family 23 or
    later: the guest kernel asks for the family too, and `host` and `max`
    take the host's.
  - `gen-vm`'s bake boots are unchanged: they pass no `-cpu`.
  - `scripts/check-guest-cpu.sh` asserts the guest's vendor and family and
    prints the host's vendor; the `quickstart-boot` and daily report lanes
    run it. It also fails on the kernel's host-bridge refusal and warns on
    amdgpu's "AIS: P2P DMA not accessible", but nothing either lane runs
    makes the kernel print its refusal, so the vendor and family are the
    assertion that counts. **Not yet run on an Intel host**: on the AMD
    development host a stated `GenuineIntel` reached the guest's CPUID,
    which is the mirror image, and the first lane run that lands on an
    Intel runner is the proof. On an AMD runner the script passes with or
    without this change, and its notice and the "what this run shows" row
    of the step summary say so.
  - Read from the guest kernel's source, not run: on Intel hardware an
    AMD-vendor guest kernel reports itself not affected by the Intel-only
    CPU vulnerabilities (Meltdown, L1TF, MDS, MMIO stale data, BHI) and
    does not apply those mitigations inside the guest; it applies the AMD
    family 23 set instead. Benchmark figures from an Intel host shift
    against earlier ones from it.
  - Also read from source, not run, for Intel hosts. An AMD-vendor guest
    makes KVM hypercalls with `VMMCALL`, which an Intel host's KVM patches
    into the guest's read-only text, a page fault. The default EPYC guest
    makes none; `modprobe ptp_kvm` does, and so does a `-cpu host` or
    `-cpu max` with an AMD vendor in `<vm-qemu-args>`, during boot. And
    QEMU gives an AMD-vendor guest the reserved range below 1 TiB, moving
    RAM above 4 GiB to 1 TiB when the 64-bit PCI hole reaches it: a local
    fleet that fitted its `<vm-cpu-phys-bits>` on an Intel host before may
    be refused at start with `phys-bits too low`. The four shipped fleets
    fit. And QEMU gives an AMD-vendor guest no CPUID leaf 2 or 4, Intel's
    two cache leaves: its cache topology is in leaf `0x8000001D`, QEMU's
    own EPYC table, which is what the guest kernel's AMD code reads.
    `scripts/check-guest-cpu.sh` warns on a kernel oops in the guest's
    dmesg, and counts as an MSR line only one that names an MSR access.
  - `run-vm --convert-to-libvirt` still writes
    `<cpu mode='host-passthrough'/>`, which no vendor setting reaches, and
    now says so on stderr.
- **The ernic stats exporter gave every NIC of a guest one `ernic_id`.** On
  a fleet with several NICs a guest (`helios-tray`, `mi355x-server`) each
  sample was written once per NIC under the same labels. The id is now the
  whole suffix (`1-2` for guest 1's second NIC); a fleet with one NIC a
  guest keeps `1`, `2`, and so on. The `role` label is read from the backend
  each server's stats dump records, where it was "manager" for instance 1
  and "worker" for the rest.
- **`quick-start test` read the wrong container's byte counter on a fleet
  with several NICs a guest.** It looked for `ernic-<n>`, which exists only
  at one NIC a guest.
- **`qemu-tool list --summary` counted every NIC as a mesh node.** A NIC
  with a backend of its own is no longer counted against the mesh ceiling or
  in the "connected" figure.
- **The site's "edit this page" link named a branch called `master`.**
  `.mkdocs.yml` now sets `edit_uri: edit/main/docs/`.
- **The published branch had no `.nojekyll`.** GitHub Pages runs Jekyll
  over `gh-pages` without one, and Jekyll leaves out paths that start with
  an underscore. Nothing the site built had such a path until the Python
  API pages, whose stylesheet is `assets/_mkdocstrings.css`. `mkdocs build`
  does not write the file (`mkdocs gh-deploy` does, and the workflow does
  not use it), so the publish step now writes it into the branch after it
  syncs the built site. Run by hand against a scratch directory, not on a
  runner.
- **Three tests failed the 3.0.0 release, and only there.**
  `scripts/release.sh` retitles `[Unreleased]` and runs the unit suite on
  the result before it commits or tags. The tests that look for the
  `<ernic-mtu>` and `<vm-nvme-block-size>` entries, and the one that holds
  the schema corpus count in the notes, read the `[Unreleased]` section
  alone, which is empty by then, so the release stopped with nothing
  committed. They now read everything above the `[v2.1.0]` heading, as
  the older tests of that kind do, and a test in `tests/test_release_sh.py`
  fails any other test that slices the changelog at `[Unreleased]`.
  Run: the full suite on a copy of main stamped as the script stamps it
  (2571 tests), and the new test against the old form of one of the three.

## [v2.1.0] - 2026-11-19

A stack now publishes its guests' SSH ports and Grafana on the host's
loopback address, where 2.0.0 published them on every interface. Read
**Breaking** first if you reach a guest or Grafana from a machine other than
the one running the stack, and the first entry under **Fixed** if you have
run `vm-rocm-golden.yml --tags configure` on a guest. The rest is optional
`quick-start` tests, one of which reads from the NVMe into GPU memory
through hipFile (`--hipfile-test`), and changes to the golden guest:
a perftest built with ROCm memory support, fio with the `libhipfile` engine,
SDXI counters in Prometheus, one rdma-core to build against, and the
hostname the host gives it. Every shipped stack and
every workflow now runs the fork QEMU, which is the first entry under
**Changed**, and the default stack points its NVMe at the guest's GPU
(`<vm-nvme-vram>`, under **Added**), which moves the two hipFile badges by
about seventy times at the next daily run. The golden bake moves to ROCm
10.2 and amdgpu driver release 31.70, and nothing in a generated stack
restarts by itself any more, so a stack left up over a host reboot no
longer comes back half-started; both are under **Changed**. The guest
changes are in the image the fleet files now pull, `20261119.g2aea67d`,
published from main after all of them; the entry on `<backing-ref>` under
**Changed** says what that image is and what has been run on it.

### Breaking

- **A stack's guest SSH ports and Grafana are published on `127.0.0.1`
  unless `<publish-bind-addr>` says otherwise.** 2.0.0 published each
  guest's SSH port on every interface of the host, and by default Grafana's
  too. **Security**, below, says what that exposed.
  - *Who is affected:* anyone who reached a guest over SSH, or Grafana, from
    a machine other than the one running the stack. After this change those
    connections are refused.
  - *The way back:* `<publish-bind-addr>0.0.0.0</publish-bind-addr>` in a
    fleet XML overlay, then render the stack again (`quick-start` does so on
    every `up`). Read the README's Quick Start first for what that exposes;
    an SSH tunnel, or one address of the host in place of `0.0.0.0`,
    exposes less.
  - **A stack rendered by an earlier version keeps publishing on every
    interface until it is rendered again**, whatever the fleet file says:
    the ports are written into its `docker-compose.yml`. `qemu-tool compose
    up` now warns when the stack it starts publishes a port past loopback
    and names the services.
  - `gen-compose` binds every port it publishes, the guests' SSH ports and
    Grafana's, to `<publish-bind-addr>`, and the default is `127.0.0.1`.
    The three shipped fleet files state it. The element takes an IPv4 or
    IPv6 address and nothing else; a host name or an IPv6 zone
    (`fe80::1%eth0`, which docker refuses) is an error naming the element,
    and an empty element is the default, not every interface.
  - **Loopback means "this host only" on Docker Engine 28.0 and later.**
    Earlier engines let a machine on the host's network segment reach a
    port published on `127.0.0.1`; the 28.0.0 release notes list the fix.
    `qemu-tool check` reports the engine version and warns below 28.0.
  - `qemu-tool check` reports the address in force and warns when it is not
    loopback. `quick-start` prints who can reach the stack in its plan and
    its summary. `qemu-tool list`, `inspect` and `ssh`, and the generated
    Ansible inventory, reach a guest on the address its port is bound to,
    so a stack published on one particular address still works.
  - *Measured on a running stack* on 2026-11-17 (one guest, Docker 29.1.3,
    from inside WSL): docker published guest SSH and Grafana on `127.0.0.1`
    alone, both answered there, and both were refused on the host's other
    addresses. Prometheus and Loki had no host port. Not tried from another
    machine.

### Security

- **On a host other machines can reach, 2.0.0 gave them a root shell in
  every guest of a stack, beside a Grafana with anonymous admin.** Every
  generated stack published each guest's SSH port on all of the host's
  interfaces: the mapping was written with no address (`"2222:2222"`), and
  `<publish-bind-addr>`, the setting described as deciding who can reach a
  stack, was applied to Grafana's port alone and defaulted to `0.0.0.0`. And
  a guest made from the published image can be logged in to by anyone: its
  SSH key is published beside the image, the password of its `ubuntu`
  account is in the image's `vm-info.json` and the guest's sshd accepts it,
  and that account has sudo. The loopback default under **Breaking** keeps
  other machines away from those ports; it does not close the login.
  - **Not changed: the published image still accepts that password.**
    Confirmed on a booted guest of `20261117.g481c892` without submitting
    it: sshd offers `publickey,password`, `sshd -T` reports
    `passwordauthentication yes`, and the `ubuntu` account has a usable
    password and passwordless sudo. Closing the login needs a bake change
    and a new image.
  - *Not changed: `run-vm` outside a stack.* A guest run on the host by
    `run-vm`, and so the boot `gen-vm --bake` hands to Ansible, still
    forwards its SSH port on every interface (`hostfwd=tcp::<port>-:22`),
    and a baked image's account has the same public password.

### Added

- **`quick-start` can test the SDXI device and the NIC's P4 engine:
  `--sdxi-test` and `--p4-test`.** Both are off by default, both run with
  the `test` and `all` verbs, and both run in the guest as its login user
  with no sudo. Each is a play of `vm-quickstart.yml` that ends at its first
  task unless its extra var is true (`quickstart_sdxi_test`,
  `quickstart_p4_test`), so without the switches `ansible-playbook` is
  handed the arguments it always was.
  - *`--sdxi-test`:* on every guest, 4 MiB of random data is copied through
    `/dev/sdxi0` with `sdxi-cli` and compared with its source. A pass
    prints `<guest>: SDXI copy of 4194304 bytes verified`. It is a
    functional check and reports no rate; the daily lane's SDXI figure is a
    different measurement.
  - *`--p4-test`:* on the first guest only, `p4_fp8_client` loads the fp8 P4
    program into that guest's NIC and checks one reduction, and
    `p4_fp8_bench` times 2000 reductions of 262144 elements. A pass prints
    `<guest>: P4 FP8 reduction <rate> MB/s (262144 elements x 2000
    iterations)`. `--p4-iters N` times another count. One guest because
    the reduction is compute inside one NIC: no peer, nothing across the
    mesh. The RDMA device name is asked of the guest.
  - *The P4 program and its table entry stay in that NIC until its ernic
    server restarts.* A two-equal-operand RDMA WRITE on it is a reduction
    from then on; ordinary transfers are untouched.
  - *A fleet that cannot run one is refused before anything is started*,
    naming the element and the one settings file that set it:
    `<sdxi-per-vm>` of 0 for the first; `<p4-enable>` not true, or a
    `<p4-guest-scope>` other than `load`, for the second. The check reads
    the settings the command names, so a stack brought up from other
    settings is caught in the guest instead, which says whether it is the
    device, the driver or the group that is missing.
  - A verb that runs no test (`up`, `preflight`, `report`, `logs`, `down`)
    ignores these switches and says so on stderr. The closing summary
    of a full run names the switches the fleet can run. Both results are in
    the per-guest summary under the stack's `artifacts/` and in the report,
    and a test that was asked for and left no result fails the run.
  - *Measured on 2026-11-18* on the development host: two pulled guests of
    `20261117.g481c892`, one boot, each guest sized by `quick-start` to
    8 vCPU and 8192 MiB, five `quick-start test` runs, all exit 0. With
    `--sdxi-test --p4-test` the SDXI copy verified on both guests and the P4
    rate on the first was 194.1 MB/s (1.351 ms a reduction). The same again
    in that boot verified both copies and loaded the program over the one
    already in the NIC, 195.0 MB/s. `--p4-test --p4-iters 200` gave
    194.5 MB/s, reported as 200 iterations, with the SDXI play running its
    skip task only. A plain run before either switch ran both plays' skip
    task and nothing else, and `ib_send_bw` averaged 595.15 MiB/s; a plain
    run afterwards, the program left in the first guest's NIC, passed
    `ib_send_bw` between the guests at 572.93 MiB/s, and neither guest's
    summary had an SDXI or a P4 section.
  - *Not run:* the `all` verb with a switch, so the closing summary line
    naming the switches has not been seen live; the in-guest refusals,
    through the play, for a missing device, a driver that is not loaded or
    a user outside the group; and either test on 4 vCPU guests. The
    refusals before anything starts were measured through the CLI (exit 1
    in under 0.2 s, before the preflight). The suite,
    `tests/test_quickstart_optional_tests.py`, runs both plays against
    stand-ins for the guest's tools.

- **The SDXI device's counters reach Prometheus, and the home dashboard has
  an SDXI row.** The golden guest exports them through node_exporter's
  textfile collector, as it does the GPU presence metrics: `sdxi_setup`'s
  new `metrics` tasks install `/usr/local/bin/sdxi-textfile-metrics.py` and
  `sdxi-textfile-metrics.timer`, which every 15 s writes `sdxi_up` and
  `sdxi_<counter>_total{context="N"}` for the device's 14 counters to
  `/var/lib/prometheus/node-exporter/sdxi.prom`. The existing `fleet-node`
  job scrapes it; no port, scrape job or fleet setting changes.
  - *On today's published image:* `qemu-tool quick-start test` installs the
    same on a guest whose image was baked before this, so the row fills in
    after it has run once.
  - *The dashboard row*, in all three stacks: device up per VM, errors over
    the dashboard's range, copy throughput and copies/s, compress and
    decompress bytes/s and ops/s, and a fleet-total copy throughput beside
    "GPU Up". The rates are taken over a fixed 2 minutes, eight of the
    guest's 15 s writes. Worked through Prometheus's `rate()` arithmetic in
    a simulation and not measured on a guest: a steady workload then reads
    between 13% low and 2% high, where over Grafana's usual one-minute
    window the rate dips by a third each time the timer drifts across the
    scrape. Without Grafana:
    `sum by (vm_name) (rate(sdxi_bytes_moved_total{context="1"}[2m]))`.
  - *What the counters mean:* context 0 is the driver's admin ring and
    context 1 carries every client operation. `bytes_compressed` counts
    compress input and `bytes_decompressed` decompress output. The counters
    restart from zero with the SDXI server.
  - *Sampling takes the device's lock.* Each sample takes `sdxi_char`'s one
    lock for 28 register accesses per context, so an operation that arrives
    during one waits for it. `sudo systemctl stop
    sdxi-textfile-metrics.timer` in the guest stops the sampling.
  - Role variables `sdxi_setup_metrics` (true),
    `sdxi_setup_metrics_contexts` (`[0, 1]`) and
    `sdxi_setup_metrics_interval` (15). A guest with no node_exporter is
    skipped with a message. A guest with no SDXI device reports `sdxi_up 0`,
    which the row shows as a blue "no counters" tile, not a red one.
  - `qemu/checks/rocm-golden.sh` asserts it on the booted guest, with or
    without a device, and asks systemd whether the unit has run since boot
    and succeeded: the file itself is in the image from the bake.
  - *Not yet run on a guest:* the script's read path was proven by hand on
    a live guest; the role, the timer and the panels have run against
    stand-ins only.

- **The golden guest carries a perftest built with ROCm memory support.**
  Ubuntu's `perftest` is built without ROCm, so its `ib_send_bw` has no
  `--use_rocm`. A new role, `perftest_setup`, builds the tools from source
  against the guest's ROCm and installs them in `/usr/local/bin`, where a
  bare `ib_send_bw` finds them first; the archive's package stays in
  `/usr/bin`, and `vm-quickstart.yml`'s RDMA test, which names
  `/usr/bin/ib_send_bw`, runs what it always ran. The source is
  `sbates130272/perftest`, branch `feat/rocm-data-validation-legacy`, at
  `e68c74e`: the head of linux-rdma/perftest#419, which adds
  `--data_validation` for GPU memory to `ib_write_bw` and `ib_read_bw`.
  - *The repository, the ref and the commit are variables*
    (`perftest_setup_repo`, `_ref`, `_commit`), set by `vm-rocm-golden.yml`
    from `perftest_source_repo`, `perftest_source_ref` and
    `perftest_source_pin`. The fetch is compared with the commit before
    anything is compiled, so **a bake fails when the branch has moved**,
    naming both commits. An empty commit turns the check off, and the
    guest check then refuses the image. `perftest_source_pin` joins the
    bake's compiler-cache key.
  - *The tools are built for a GPU and a CPU the role names, not for the
    bake machine's.* A bake has no GPU to ask, and left to itself hipcc
    10.1 compiles for gfx906, so hipcc is told `gfx1250`
    (`perftest_setup_rocm_arch`). perftest's `configure` runs a program to
    ask the CPU for AVX2 and SSE4.2 and compiles the host-memory validator
    for what it finds, with no switch; a bake's guest has QEMU's default
    CPU model, which has neither, and the EPYC model every stack runs has
    both. So the role names the level, `perftest_setup_simd`, default
    `sse4.2`, which every CPU a fleet runs on has: `cross_compiling=yes` on
    the configure line stops the probes, and `SIMD_CFLAGS=` and
    `-DHAVE_SSE42=1` in `CPPFLAGS` give the level. Nothing in the tree is
    patched.
  - *What `sse4.2` costs against AVX2* is the rate of host-memory
    validation: 16 bytes a compare, not 32. The tools check the CPU they
    start on and refuse `--data_validation` on host memory where it lacks
    the level; an `sse4.2` build is refused only where the CPUID has no
    `sse4_2`, QEMU's default model included. `--use_rocm` validation is
    unaffected.
  - *The level is read back before and after the build.*
    `perftest-simd-check.sh` reads it from `config.h` and the flags the
    Makefile gives that object (`DEFS`, `CPPFLAGS`, `CFLAGS` and
    `SIMD_CFLAGS`, so a level written into a `CFLAGS=` is seen too) before
    anything is compiled and stops a build at another one, and the role
    then counts AVX instructions in the tool it built.
    `perftest_setup_configure_extra` takes no `CPPFLAGS=`, which the role
    writes; flags of the caller's go in `perftest_setup_cppflags`.
  - *`perftest_setup_mm_pause_workaround`*, on by default, adds `-include
    xmmintrin.h` so the tree compiles at any level, `none` included: with no
    level the pinned tree does not compile (`implicit declaration of
    function '_mm_pause'`: `src/host_validation.c` includes the header that
    declares it only with a SIMD level). It is a workaround for the pinned
    commit and is to be turned off when the pin moves to one with the fix;
    turned off while the tree still has the bug, the bake stops before the
    compile and says so, on a compiler that only warns about an implicit
    declaration as well as on one that refuses it.
  - *It is linked against the rdma-core the guest loads.* The published
    image has the archive's rdma-core 61 under `/usr` and rocm-ernic's 66
    under `/usr/local`; there the compiler reads the second one's headers
    and the linker's default is the first one's library. On two guests of
    that image, on 2026-11-17, the build with no library directory named
    failed to link (``undefined reference to `ibv_alloc_buf'``); with
    `LDFLAGS=-L/usr/local/lib` it built in 18.76 s on 8 vCPUs.
    `perftest-rdma-probe.sh` stops the build beforehand unless the headers,
    the library linked and the library loaded are one rdma-core.
  - *`perftest_setup_rdma_core` says which rdma-core that is.* `local`,
    which `vm-rocm-golden.yml` sets, installs no rdma-core package and sends
    the linker to `perftest_setup_rdma_lib_dir`; `archive`, the default,
    installs the archive's three development packages for a guest whose
    only rdma-core is the archive's, and is refused before it installs
    anything on a guest that has one in that directory.
  - `/etc/perftest-rocm.json` records the build, the SIMD level, whether
    the role named it and whether the workaround was applied (`simd`,
    `simd_forced`, `mm_pause_workaround`), and `~/WELCOME.md` describes it.
    `qemu/checks/rocm-golden.sh` asserts which copy a bare name runs in a
    non-login shell, a login shell and under sudo, that the help offers
    `--use_rocm` and `--data_validation`, that the tools link the image's
    ROCm, and that the libibverbs they load is the one they were linked
    against; it refuses an image whose level is not `sse4.2`, or was left
    to the bake machine, or whose `ib_write_bw` has an instruction on a
    `ymm` or `zmm` register.
  - *Measured on a guest and then in a bake*, on 2026-11-18. With the
    level named, the role built on a guest of the published image booted
    the way a bake boots it, with QEMU's default CPU model and no device,
    and built the same level on the EPYC model. The bake at `40eb051` ran
    this role before the level was named and stopped in the compiler; the
    bake at `a7b33fe` built it for `sse4.2` and passed. See the last entry
    under **Changed**.

- **The home dashboard shows what `quick-start test --p4-test` and
  `--sdxi-test` last measured.** A new **P4** row has the fp8 rate, the time
  per reduction, the size of the run and how long ago it was; the SDXI row
  gains "SDXI Copy Verified", the time since a copy was last compared
  equal. Neither test leaves anything a counter shows: the NIC's server
  counts no bytes for a reduction, and one 4 MiB copy reads as about
  35 kB/s for two minutes. So a new play of `vm-quickstart.yml`
  leaves each result in the guest for node_exporter's textfile collector,
  as `quickstart_p4_fp8_bytes_per_second`,
  `quickstart_p4_fp8_operation_seconds`, `quickstart_p4_fp8_elements`,
  `quickstart_p4_fp8_iterations`, `quickstart_p4_fp8_timestamp_seconds`,
  `quickstart_sdxi_copy_bytes` and `quickstart_sdxi_copy_timestamp_seconds`.
  The tiles read "no test run" until a test has passed, and are titled
  "(last pass)": a run that fails leaves the last pass's figure, and only
  its age shows it. The record stays on the guest's disk, so after a stack
  restart it can be older than the boot. *On two pulled guests,
  2026-11-18:* `p4 fp8 bench: 262144 elements x 2000 iters, avg 1.373 ms,
  191.0 MB/s`, nine `quickstart_*` series in Prometheus 45 s later with
  `node_textfile_scrape_error` 0, and Grafana 13.2.4 serving the panels
  as the file has them. *Not seen:* the tiles in a browser, and four edits
  made after that run (the titles, `clamp_min` on the two ages, the
  script's scratch file, the pinned query text).

- **`qemu-tool quick-start --rocm-rdma-test`: perftest with ROCm buffers and
  data validation between the two guests.** Off by default. It runs
  `ib_write_bw --use_rocm=0 --data_validation` from the first guest to the
  last and prints the rate and how many bytes were validated; the result and
  both sides' output are in `artifacts/rocm-rdma.md` and in the report. A
  play for this was already in `vm-quickstart.yml`, reachable only with
  `ansible-playbook -e quickstart_rocm_rdma=true`; this is its switch.
  - `--rocm-rdma-mode {host-alloc,dmabuf,vram}` says where the buffers are.
    The default, `host-alloc`, is host memory the GPU can address
    (`PERFTEST_ROCM_HOST_ALLOC=1`), not VRAM, and passes on any QEMU.
    `dmabuf` and `vram` put them in VRAM. `dmabuf` passes on the fork QEMU
    the shipped stacks now pin (the first entry under **Changed**) and is
    expected to fail on a stack whose `<qemu-ref>` names stock QEMU, with
    `remote access error` on the first work request; `quick-start` says so
    before it starts when the fleet does not pin the fork. `vram` is
    expected to fail on any QEMU, with `Couldn't allocate MR with
    error=14`. Such a failure is reported as the known limitation of the
    mode and the run still exits non-zero. An access error in `dmabuf` on a
    fleet that pins the fork is reported as a failure, not as the
    limitation.
  - It needs a guest image with the ROCm perftest
    (`/etc/perftest-rocm.json`). `20261119.g2aea67d`, which the fleet files
    pull, is the first published image with it; on a guest of an older
    image the test stops at its first check and says so.
  - Refused before anything starts on a fleet with one guest, for a flavor
    with no playbook, and for `--rocm-rdma-mode` without the test.
  - The bare extra var now runs `host-alloc`, where it ran the dma-buf
    form. The play variable `quickstart_rocm_rdma_dmabuf` is gone;
    `quickstart_rocm_rdma_mode=dmabuf` is that run.
  - The play passes `-F`, so a failed CPU-frequency calibration in
    perftest's report gives a validated run with no rate instead of an
    exit 1 with no verdict.
  - *On two pulled guests, 2026-11-18:* refused on the image as pulled;
    after the `perftest_setup` role was applied to both, `host-alloc`
    passed three times through the switch (580.63, 554.96 and 602.63
    MiB/s, each `VALIDATION: PASSED - 7 chunks, 58720256 bytes`) and once
    with live validation (490.11 MiB/s); `dmabuf` and `vram` ended in
    their known limitations and a plain `test` passed after each. That
    stack pinned stock QEMU, as the shipped fleet files then did. *Not
    seen:* a failed calibration under `-F`, and two edits made after that
    run: the server's journal read from this run's start only, and its log
    removed from the guest once read.
  - *On the fork QEMU, a later boot the same day:* `--rocm-rdma-mode
    dmabuf` passed twice through the switch on the default fleet, 486.26
    and 460.21 MiB/s, each `VALIDATION: PASSED - 7 chunks, 58720256 bytes`,
    host-staged, with no `note:` printed and no `could not gather` line
    from the NIC's server. `host-alloc` is still the default; `dmabuf`
    has not run with live validation through the switch, on the other two
    fleets, at 4 vCPU or in a lane.

- **The golden guest carries fio with the `libhipfile` ioengine.** Ubuntu's
  fio has no such engine, and until now the one that has it was built in
  the guest by the daily lane's fio step, on every run, from a fetch that
  timed out once on 2026-11-18. The bake builds fio 3.43, the first
  release with the engine, with the new `fio_hipfile_setup` role and
  installs it as `/opt/fio-hipfile/bin/fio`.
  - *A bare `fio` is still Ubuntu's.* The build is under a prefix of its
    own and on no PATH, so `vm-quickstart.yml`'s NVMe test and anyone who
    types `fio` run `/usr/bin/fio` as before. The role refuses `/usr` and
    `/usr/local` as a prefix, and the guest check asserts what a bare name
    resolves to in a non-login session, a login shell and under sudo.
  - *The pin:* `fio_source_repo`, `fio_source_ref` (`fio-3.43`) and
    `fio_source_pin`, the commit the tag peels to, in
    `vm-rocm-golden.yml`. The fetch is compared with the commit before
    anything is compiled, so a moved tag fails the bake naming both
    commits. The role's defaults, `FIO_COMMIT` in
    `scripts/vm-report/fio-hipfile-bench.sh` and a README badge follow the
    pin, and a test names whichever was missed.
  - *The build:* `./configure --prefix=/opt/fio-hipfile --disable-native
    --enable-libhipfile` with `ROCM_PATH` set to the image's ROCm tree,
    then `make` and `make install`. No CUDA. The role reads
    `config-host.mak` back before it compiles and stops unless the engine
    is on and `-march=native` is off. No package was added to the image
    for it: what the build needs was already there.
  - *What records it:* `/etc/fio-hipfile.json`, and the commit alone in
    `/opt/fio-hipfile/share/fio-commit.txt`, which is the file the
    benchmark script has always read to decide whether to build. The pin
    is also in `/etc/rocm-golden-guest.json` and in the compiler-cache key.
  - *Run:* the role baked in pull request #241's playbook-test lane and
    the guest check's fio block passed on that image. On a guest of an
    image baked by hand the engine read 340 to 520 MB/s through
    `quick-start test --hipfile-test`.
  - *Who is affected:* batesste-ci-images, whose `ubuntu-cuda-rocm-fio`
    image pins the master commit this repository built until now and wants
    the same move; and whoever runs the guest check against a published
    image, which the entry under **Changed** covers.

- **`qemu-tool quick-start --hipfile-test`: a file on each guest's NVMe
  read into GPU memory through hipFile, and checked.** Off by default, on
  the `test` and `all` verbs, on every guest. A play of `vm-quickstart.yml`
  that ends at its first task unless `quickstart_hipfile_test` is true, so
  without the switch `ansible-playbook` is handed the arguments it always
  was.
  - *Two reads.* The GEMM hipFile bench the daily lane runs, compiled in
    the guest with the image's `hipcc`: 32 MiB read through hipFile, a GEMM
    on the GPU over what was read, and the product compared with the
    host's. Then fio's `libhipfile` engine on a 64 MiB file, when the guest
    image has `/opt/fio-hipfile/bin/fio`; a guest without it reports
    `hipfile fio: not in this image`, and nothing is built in the guest. A
    pass prints `<guest>: hipFile read <rate> MB/s (<bytes> bytes,
    verified); fio <rate> MB/s`.
  - *The NVMe namespace is scratch.* The test makes a new filesystem on
    `/dev/nvme0n1` every run, mounts it on a mount point of its own
    (`/mnt/quickstart-hipfile`) and unmounts it in an `always` section. A
    namespace that is already mounted is refused, not formatted. The file
    is checked to be on an NVMe namespace before either read, by the check
    the report benches make.
  - *It takes root for five tasks:* the mkfs, the mount, the page cache
    drop, fio and the unmount. The bench runs as the login user. The SDXI
    and P4 tests still take none.
  - *Refused before anything is started* on a fleet whose `<vm-nvme>` is
    below 1, naming the settings file that set it, and for a flavor with no
    playbook. *Announced, not refused:* a fleet without
    `<vm-nvme-vram>true`, or whose `<qemu-ref>` is not the fork, where the
    read works at 11 to 13 MB/s as measured and not at hundreds. The test
    asserts a verified read at a rate above zero. A verb that runs no test
    ignores the switch and says so on stderr, like the others, and the
    closing summary offers no optional test on a flavor with no playbook,
    where each is refused.
  - *On the dashboard:* a **hipFile** row under the NVMe panels, three
    tiles a guest: the bench's rate, fio's rate and how long ago
    (`quickstart_hipfile_read_bytes_per_second`,
    `quickstart_hipfile_read_bytes`,
    `quickstart_hipfile_fio_bytes_per_second`,
    `quickstart_hipfile_timestamp_seconds`). Last pass, like the P4 and
    SDXI tiles. The fio tile reads "no fio result" on a guest whose image
    has no such fio.
  - *On today's fleet guests*, whose image predates the baked fio, the test
    runs the bench and reports fio as not in the image.
  - *Run:* by hand on two guests of a ROCm 10.2 image baked on the
    development host, four times in one boot, every run passing both
    reads on both guests; the entry on ROCm 10.2 under **Changed** has the
    rates. *Not run:* any of the refusals on a guest, and no CI lane.

- **`<vm-nvme-vram>`: a fleet's emulated NVMe may read and write the
  guest's GPU memory directly.** A new boolean fleet element, default
  false. With it, `gen-compose` gives each guest's `run-vm`
  `--nvme-vram-dev` naming that guest's first GPU (`rocjitsu-1` for guest
  1), which the fork QEMU turns into `vram-dev=` on the NVMe device.
  `qemu/stacks/rocm-golden.xml` sets it; `helios-tray.xml` and
  `mi355x-server.xml` do not, since it has not been run behind a PCIe
  switch.
  - *What it gives:* hipFile's direct NVMe-to-VRAM read stops going through
    QEMU's 4 KiB bounce buffer. That cause is inferred, not profiled; the
    rates are measured. On the default stack, two guests of the published
    image at 8 vCPU, 2026-11-18, by hand, one run each: the GEMM bench's
    hipFile read 831 MB/s and fio through hipFile 959 MB/s, where the same
    reads were 11.4 to 13.2 MB/s without it on either QEMU.
  - *Who is affected:* anyone reading the **Rocjitsu HipFile** and
    **HipFile Fio** badges or their trend lines. Both jump by roughly
    seventy times at the first daily run after this merges. That is this
    setting, not faster code, and the badges' comparison with their
    baseline will report it as an improvement. The perf page gains a
    "Changes to what is measured" table that dates it
    (`NOTES` in `scripts/render-site-perf.py`).
  - Refused at render time when `<vm-nvme>` is 0 or negative. An overlay
    on `rocm-golden.xml` that removes the NVMe therefore has to set
    `<vm-nvme-vram>false` as well, where it rendered before. A
    `<qemu-ref>` that is not the fork image gets a warning and renders:
    `run-vm` leaves the option off on a QEMU whose NVMe lacks the property,
    with no error, and the direct path then runs at its slow rate.
  - A `run-vm` outside a stack does not take it from a fleet file; pass
    `--nvme-vram-dev ID` there. The README's `run-vm` table now lists
    `--nvme-vram-dev` and `--nvme-vram-bar`, which already existed.
  - *Not run:* the daily lane or any CI lane with it, guests at 4 vCPU,
    more than one NVMe a guest, and `helios-tray` or `mi355x-server` with
    or without it. The guest scripts were sent by hand, not through the
    lane's own invocation of `generate-vm-report.sh`.

### Changed

- **Every shipped stack, and every workflow, runs the fork QEMU and the
  ernic server built with it.** `qemu/stacks/rocm-golden.xml` and
  `helios-tray.xml` now pin the `-sbates-fork` images `mi355x-server.xml`
  already pinned, as `<qemu-ref>` and `<ernic-ref>`; rocjitsu, the SDXI
  server and the guest image are unchanged. The fork QEMU hands each
  vfio-user server the other devices' memory, so the emulated NIC can read
  and write GPU memory.
  - *What it gives:* RDMA on a GPU buffer exported as a dma-buf works
    between guests. Measured by hand on the default fleet, two guests of
    the published image, 2026-11-18, with only those two refs changed:
    `ib_write_bw --use_rocm_dmabuf` 548.89 MiB/s; with `--data_validation`
    535.35 MiB/s host-staged and 515.71 MiB/s with the live GPU kernel,
    each `VALIDATION: PASSED - 7 chunks, 58720256 bytes`; `ib_read_bw`
    483.70 MiB/s validated; `ib_send_bw` 490.13 MiB/s. The NIC's server
    maps a 256 GiB `rocjitsu-vram` region there. On the stock pair, booted
    the same day, the same command failed at the first work request
    (`remote access error`), with no such mapping. A plain `quick-start test` passed on the fork stack.
  - *What it does not change:* plain `--use_rocm`, a GPU buffer registered
    by address, is refused at registration on both QEMUs. And
    `--rocm-rdma-test` still defaults to `host-alloc`.
  - *Who is affected:* anyone running a shipped stack pulls two new images
    on the next `up`. A fleet file of your own that names the stock images
    keeps working as it did, and `--rocm-rdma-mode dmabuf` still fails
    there. Both QEMU images are QEMU 11.1.3, with the same packages and
    tools; the fork adds the `pci-mmio-bridge` device and the P2P DMA patch.
  - The two travel as a pair: they are built against one libvfio-user
    (`vfu.3719c3a`), and `gen-compose` refuses a QEMU and an ernic server
    whose `vfu.<sha>` differ.
  - The move added no element to `rocm-golden.xml`. Its one 256 GiB GPU
    BAR per guest fits the machine's default 64-bit PCI hole, on either QEMU;
    `helios-tray.xml` and `mi355x-server.xml` already set
    `<vm-pci-hole64-size>` for their four and eight.
  - The workflows that boot a stack name the pair in `ERNIC_IMAGE` and
    `QEMU_IMAGE`, and the nine workflows whose jobs run inside the QEMU
    image, where `gen-vm` bakes and `run-vm` boots on its
    `qemu-system-x86_64`, now run inside the fork image. So the published
    guest is baked and qualified on the fork QEMU, and the tracked
    benchmarks, which run `rocm-golden.xml` unmodified, are measured on it
    from the next daily run: expect a step in the trend lines.
  - `Image Tag Consistency` and `tests/test_image_tag_consistency.py` now
    fail on any reference to the stock QEMU or ernic image in a fleet file,
    a generated stack, a workflow or an action, and hold the fork images to
    the one stamp the others share, where they had a count of their own.
  - *Not run:* no CI lane has run on the fork images, as a job container or
    as a stack, and `helios-tray` and `mi355x-server` were not booted.
    `quick-start --rocm-rdma-mode dmabuf` has since passed on the fork, and
    hipFile's direct path has been measured there; both are under
    **Added**.

- **The golden bake installs ROCm 10.2 and amdgpu driver release 31.70.**
  `rocm_line_pin` in `vm-rocm-golden.yml` is `10.2` (was `10.1`), so the
  ROCm tree in the guest is `/opt/rocm/core-10.2`, and
  `rocm_setup_amdgpu_driver_version` is `31.70` (was `31.60`), which is
  amdgpu-dkms 7.2.3 where 31.60 was 7.1.9. Both are in the package
  repositories as of 2026-11-19. The two pins are independent; they move
  together here by the owner's choice.
  - *The amdgpu patches* (`amdgpu-emu-patches.py`) are five now. 7.2.3
    carries its own port of the KFD ptrace gate, so `kfd_ptrace_gate` is
    not needed there and is skipped. A new one, `amd_vsdb_freesync`, guards
    four FreeSync fields the driver reads from a struct that has none of
    them on a mainline kernel; without it the driver does not compile. The
    image's stamp now lists the patches the source really carries
    (`amdgpu_patches`) and the ones the release has no use for
    (`amdgpu_patches_not_needed`), where it carried a list typed into the
    playbook.
  - *The guest check* accepts either the ptrace patch or the driver's own
    helper, and says so when it finds neither; that assertion used to fail
    the whole check with no message.
  - *A failed patch or driver build says why.* A patch whose target is gone
    prints the source it found, and a failed `dkms build` prints the
    compiler's errors from its log.
  - *The compiler cache:* the driver release is in its key, so the first
    bake after this compiles amdgpu from cold and saves a new entry.
  - *Who is affected:* nothing a fleet pulls changes until an image baked
    from this is published and `<backing-ref>` moves. The pinned rocjitsu
    server image and the published guests are still ROCm 10.1.
  - **Baked once, by hand, and not in one pass.** On the development host
    on 2026-11-19: a full bake that stopped at the ptrace patch, then
    reruns from the GPU play until it finished. Two guests of that image
    under `quick-start` on the default fleet passed `test`, `test
    --sdxi-test --p4-test --hipfile-test` and `test --rocm-rdma-test
    --rocm-rdma-mode dmabuf`: `vector_add` on the pinned rocjitsu server,
    `ib_send_bw` 568.98 MiB/s, P4 fp8 202.5 MB/s, hipFile 297.6 and
    307.5 MB/s with fio at 340.7 and 338.9 MB/s, and 656.57 MiB/s of
    validated RDMA on GPU memory. Those hipFile rates are with both
    guests reading at once; taken one guest at a time on the same boot
    they are 450 to 535 MB/s, and fio 439 to 520 MB/s. That is still
    below the 831 and 959 MB/s measured on ROCm 10.1, one guest at a
    time, and the difference is not explained.
  - **Then baked clean in CI.** Pull request #241's playbook-test lane
    baked from the cloud image at these pins (`ok=585 failed=0`), the
    guest check passed whole on the 7.2.3 image, and the configure,
    firmware and GPU stages passed behind a stack. The stamp's new fields
    were written there for the first time.
  - *Not run:* the other two fleets, guests at 4 vCPU, and the daily
    benchmarks on a 10.2 guest.

- **Nothing in a generated stack restarts by itself.** The device servers
  (mesh workers, rocjitsu, SDXI) and Prometheus, Grafana, Loki and Alloy
  were `restart: on-failure`; every service is `restart: "no"` now, as the
  guests and the mesh manager already were. Docker applies `on-failure`
  when its daemon starts to any container that exited non-zero, and a host
  shutdown kills most of them, so a stack left up over a reboot came back
  as servers with no manager and no guests. Seen on the development host.
  - *What it gives up:* a server that crashes stays down, shown as exited,
    where it used to be started again. For a mesh worker that retry served
    nobody: its guest does not restart, and each retry took a mesh node id
    and a descriptor at the manager.
  - *Who is affected:* a stack already running keeps the policy its
    containers were created with until `down` and `up`; `docker update
    --restart no <container>` changes one in place. The three shipped
    stacks are regenerated.
  - *Not run:* no stack has been started from the new render. The render
    and the committed stacks are held to it by a test.

- **Every Grafana dashboard refreshes on `auto`.** The home and fleet
  dashboards refreshed every 30 seconds and the node-exporter dashboard
  every minute, whatever time range was shown. All three now set
  `"refresh": "auto"`, in each stack. A stack already rendered keeps its
  copy until it is rendered again. Not seen in a browser.

- **A guest's hostname is the name the host calls it by.** A stack's guests
  were `rocm-golden-1` and `rocm-golden-2` in `qemu-tool list`, in the
  compose services and in Prometheus's `vm_name`, and `ernic-vm-1` and
  `ernic-vm-2` inside, named from the index in their NIC's MAC; the
  configure stage then made them `rocm-ernic-vm-1`.
  - *Who is affected:* anything that expects `ernic-vm-<n>` or
    `rocm-ernic-vm-<n>` as a guest's hostname. The second goes with this
    release: `--tags configure` no longer renames a guest, on today's image
    too. **The first is not yet anyone's problem:** the guest half is in the
    image and arrives with the next one published; with `20261117.g481c892`
    a guest is still `ernic-vm-<n>` inside.
  - *The host half:* `run-vm` passes the VM name to the guest in the SMBIOS
    system serial number (`-smbios type=1,serial=<name>`), on amd64, and
    `gen-vm --bake` passes the bake's name the same way. `--dry-run` shows
    it, and the dry-run workflow holds amd64 to it and arm64 and riscv64 to
    no `-smbios` at all.
  - *The guest half:* the rocm-golden image has a new boot unit,
    `qemu-tool-hostname.service`, that makes that name the hostname: lower
    case, anything outside `[a-z0-9-]` a hyphen, the last 63 characters of
    a longer one. It writes `/etc/hostname` and one `127.0.1.1 <name>` line
    in `/etc/hosts`, and tells cloud-init to leave the hostname alone while
    the host gives one.
  - **A stack needs both halves.** Its `run-vm` is the one inside each qemu
    container: built from the tree `QEMU_TOOL_SRC` names (`quick-start` from
    a checkout stages its own), and installed from PyPI when there is none.
    `2.0.0`, which is what PyPI serves, passes no name, so a stack run from
    an installed tool with no checkout keeps `ernic-vm-<n>` on the new image
    until this release is on PyPI. Either half without the other changes
    nothing, so the order they ship in does not matter.
  - `ernic-vm-<n>` is now only the name of a guest the host passed no name:
    one started by something other than `run-vm`, that has an emulated NIC.
    `vm-rocm-golden.yml --tags configure` no longer renames the guest or
    rewrites `/etc/hosts` (`ernic_set_hostname: false`).
  - A VM name that is itself a firmware placeholder is not passed through:
    `none`, `null`, `empty`, `unknown`, `invalid`, `oem`, `na`, all zeros,
    four or more of one character, `123456789`. The guest keeps the name it
    had, and `qemu/checks/rocm-golden.sh` fails it and says why. No stack
    makes such a name.
  - The publish workflow checks the rename before it pushes: its gate guest
    is `rocm-golden-1`, an overlay of an image baked as `rocm-golden`, and
    the hostname has to be the first.
  - *Measured* on one guest of the published image with the unit installed
    and no device attached: started as `Mixed_Case-Name-7` it was
    `mixed-case-name-7`, started again as `Second.Guest_02` it was
    `second-guest-02`, and with the argument removed it kept the name it
    had. *Not run:* a stack with two guests and their NICs, and the publish
    workflow's check.

- **The golden guest no longer carries Ubuntu's rdma-core development
  packages**: `libibverbs-dev`, `librdmacm-dev` and `libibumad-dev`. The
  image has two rdma-cores, the archive's 61 under `/usr` and rocm-ernic's
  66, built from source under `/usr/local`, which every tool loads. Both had
  headers and link libraries, and the toolchain took the headers from one
  and the library from the other, which is what failed the perftest link
  under Added. The archive's is now a runtime only, and a build in the guest
  finds one rdma-core with no flags: `gcc prog.c -libverbs` compiles
  against, links and loads the one in `/usr/local`.
  - *What a guest loses*: the verbs API man pages and static linking against
    rdma-core, for 3.1 MB. *What to avoid*: `apt install libibverbs-dev` in
    a golden guest restores the mix. A `vm-basic.yml` guest is unchanged.
  - *Not installed, and purged if present.* The three are out of
    `qemu/packages.d/rocm-golden.txt`, `rocm_ernic_setup_packages` and the
    perftest role's build dependencies. A new play, after everything that
    compiles and before the stamp, purges them from a guest that has them
    anyway (another manifest, an `--ansible-only` rerun on an older guest);
    it first asks apt what the purge would remove and stops unless it is
    those packages and nothing else, refuses when `/usr/local` has no
    rdma-core to take their place, and never autoremoves.
  - *The runtime stays*: `rdma-core`, `ibverbs-utils`, `ibverbs-providers`,
    `libibverbs1`, `librdmacm1t64`, `libibumad3`. Other packages are linked
    against them, `rdma-core` has the udev rules and units, and the
    quickstart RDMA test runs `/usr/bin/ib_send_bw` by path. `libnl-3-dev`
    and `libnl-route-3-dev` stay too.
  - *`/etc/rocm-golden-guest.json` names both rdma-cores.*
    `rdma_core_version` was the archive package's version, though 66 is
    what runs. It is kept, and beside it are `rdma_core_archive_version`,
    `rdma_core_local_version` (`66.0`) and `rdma_core_local_libibverbs`, the
    last two read off the libibverbs `ibv_devinfo` loads. `~/WELCOME.md`
    names both and says how to build against RDMA.
  - *`qemu/checks/rocm-golden.sh` has a block for it*, which the bake also
    runs as its last check: none of the three is installed, no rdma-core
    header set, link library or pkg-config file is outside `/usr/local`,
    pkg-config resolves there, and a program built with no flags reads,
    links and loads the `/usr/local` copy.
  - *Measured on a guest, not in a bake.* On a guest of
    `20261117.g481c892` the purge removed the three and nothing else, and
    with them gone perftest, the P4 client and benchmark, rocm-ernic's
    rdma-core itself, the `ionic-ernic` DKMS package and fio all built;
    perftest and the P4 pair ran against the NIC. The check block in its
    final form has run against stand-ins and the dev host's toolchain only.

- **`qemu/checks/rocm-golden.sh` refuses an image baked before this
  release**: every published image before `20261119.g2aea67d`. The check stops on any
  of five things about such an image: it has the three rdma-core
  development packages, and it has no ROCm perftest
  (`/etc/perftest-rocm.json`), no fio with the `libhipfile` engine
  (`/etc/fio-hipfile.json`), no SDXI exporter
  (`sdxi-textfile-metrics.timer`) and no hostname unit
  (`qemu-tool-hostname.service`). Only the lanes that bake run the check
  here, against a fresh bake. *Who is affected:* batesste-ci-images, which
  runs it against the published image and has to take this version of the
  check together with an image baked from this release.

- **The rocm-ernic Ansible collection is `rocm.ernic` now, and its pin no
  longer has to be the commit the guest's driver is built from.** Upstream
  renamed `sbates130272.rocm_ernic` to `rocm.ernic` and stopped publishing it
  to Galaxy. `ansible/requirements.yml` installs it from upstream commit
  `bd90234` (was `90434a2`); it lands under
  `ansible_collections/rocm/ernic`, at 0.3.0, and every role reference,
  test and the `Gen Compose Check` install step name it that way. A test
  fails any tracked file but the two changelogs that still carries the old
  name: on a host with the old collection installed, an un-renamed role
  resolves to the old roles and says nothing.
  - *If you bake by hand:* `gen-vm` installs the collection on its next
    run; a bare `ansible-playbook` run needs `ansible-galaxy collection
    install --no-deps -r ansible/requirements.yml` first. The old
    collection's directory is not removed by either.
  - *Two pins where there was one.* The collection pin is the **roles**.
    `ernic_source_pin` in `vm-rocm-golden.yml` is the **sources**: the
    checkout the SRQ and P4 series, the scripts that fetch and build them,
    the rdma-core provider series, the `ernic_p4` module and the P4 client
    are read out of. The two were required to be one commit. Now
    `ernic_source_pin` alone has to match the `ernic.<sha>` of every server
    image, and `tests/test_playbook_pins.py` holds the playbook to handing
    the SRQ, provider and P4 roles paths under that checkout, where it used
    to compare the two commits.
  - *Not moved:* `ernic_source_pin` stays at `90434a2`, and so does every
    `<ernic-ref>` and `ERNIC_IMAGE` (`ernic.90434a2`). The image a bake
    produces is built from the same sources against the same servers as
    before, and records the same `ernic_source_pin`. No fleet file or
    generated stack changes.
  - *Why the collection could move alone:* between the two commits no
    `.patch` file under the collection's `ansible/files/patches` differs,
    `setup-ionic-dkms.sh` is identical, and the SRQ, provider and P4 roles
    differ only in how they spell a fact (`ansible_facts['kernel']`). Read
    from the two commits in a clone of upstream, and tested against the
    collection installed from this pin.
  - *What changes in a bake:* `ernic_source` clones the sources with git
    commands of its own, blob-less and with no tags on the path a pinned
    commit takes, and converts the clone an earlier bake left on the
    controller; the first play's fetch of the ionic sources runs the newer
    `fetch-ionic-sources.sh`, which asks whether the repository answers
    before each fetch and, when a `git.kernel.org` repository never does,
    goes on to `kernel.googlesource.com`.
  - *The bake's commit check still holds the ionic sources to the GitHub
    mirror.* A bake reaches that mirror through a git rewrite of the first
    URL only, so with the mirror down the fetch now succeeds from Google;
    the commit check fails it on the origin, as a test now shows with the
    real script. It also removes a guest's tree it fails, which every rerun
    on the guest (`gen-vm --ansible-only`) would otherwise find "already
    there", fetch nothing over and fail on again. A controller's tree is
    not removed; the failure says to.
  - Three variables the playbook passed to `ernic_p4_dkms`
    (`ernic_p4_dkms_install`, `ernic_p4_dkms_reload`,
    `ernic_p4_dkms_fetch_on_controller`) are gone: no role read them at
    either commit. Every local workaround stays: the mirror rewrite, the
    commit check, the guard on the controller's clone and the naming rules.
  - The bake's compiler cache starts under a new key: its prefix hashes
    `requirements.yml`. The first bake under it restores an earlier entry
    through the fallback and saves once under the new prefix.

- **`sbates130272.batesste` is pinned at 3.4.0** (was 3.3.1). It is a
  provisioning-speed release: `rocm_setup` looks up every version with one
  `rocm-latest` call, `user_setup` writes its SSH client settings as one
  block, and `fave_packages` skips the `uv` install instead of failing the
  play when GitHub rate-limits the version lookup. `user_setup` still
  removes snapd without purging it, so `vm-basic.yml` keeps its purge.
  Read from the two release tarballs; the playbook-test run at `aff9955`,
  started on 2026-11-17, baked on it and passed.

- **The daily lane's fio metric is fio 3.43, and its bench source moved.**
  `FIO_COMMIT` in `scripts/vm-report/fio-hipfile-bench.sh` is the commit of
  the `fio-3.43` tag, where it was a master commit between 3.42 and 3.43,
  six commits earlier. On a guest whose image has the baked fio the script
  finds its stamp and builds nothing; on one whose image predates it, which
  is every fleet guest today, it builds that commit in the guest as before.
  The perf page's "Changes to what is measured" has the move. No figure
  has been taken with 3.43.
  - `gemm-hipfile-bench.hip` moved from `scripts/vm-report/` to
    `ansible/playbooks/roles/rocjitsu_setup/files/`, where the hipFile play
    finds it beside the playbook. `scripts/generate-vm-report.sh` and the
    `rocm-gemm-benchmark-compile` workflow read it from there.
  - `fio_source_pin` is in the compiler-cache key, so the first bake after
    this starts a new line of cache entries: it restores the last entry
    through the fallback and saves once under the new prefix.

- **Every change to the golden guest here but two has been through one
  complete bake in CI, and no published image has any of them yet.** The
  two are the fio build and the move to ROCm 10.2 and driver release
  31.70, both made after that bake; their own entries say what each has
  run against.
  - **The bake.** Pull request #240's playbook-test run at `a7b33fe` on
    2026-11-18 (run 44363648365) baked with all of it and passed: bake
    recap `ok=557 failed=0` in 13m29s on a warm compiler cache (1911 of
    2125 ccache invocations hit). `qemu/checks/rocm-golden.sh` then
    passed on the baked guest and reported, among the rest: one rdma-core
    to build against, with none of the three development packages to
    purge; perftest at the pinned commit, its host-memory validator built
    for `sse4.2` with no wider instruction in `ib_write_bw`;
    `apparmor.service` not failed; `sdxi-textfile-metrics.timer` enabled,
    with `sdxi_up 0` on the boot with no device and 14 counters for each
    of contexts 0 and 1 behind a stack; and the hostname the host passed.
    The configure stage ran after it and the lane's steps confirmed the
    baked SRQ + P4 driver still loaded and this repository's naming rules
    still installed. An earlier run, at `40eb051`, had stopped in the
    perftest build, before the role named a SIMD level.
  - **The fleet files pulled `20261117.g481c892`, baked before all of
    it, until `<backing-ref>` moved**; the next entry is that move.
  - **Still unproven:** no guest with eight NICs has been booted from any
    published image, and the SDXI row has been seen in Grafana with live
    series only on the development host.

- **`<backing-ref>` is `20261119.g2aea67d` in all three fleet files**, the
  image the publish workflow pushed from main at `2aea67d` on 2026-11-19.
  It is the first published image with everything this release changes
  in the guest: ROCm 10.2 and amdgpu-dkms 7.2.3, the ROCm perftest, fio
  with the `libhipfile` engine, one rdma-core to build against, the SDXI
  exporter and the hostname unit. The three stacks are regenerated and the
  README's guest badge follows.
  - *The image:* manifest `sha256:14b3785bee88...`, a 1,546,691,156-byte
    layer that unpacks to 7,993,294,848 bytes; `20261117.g481c892` was
    2,075,684,547 and 8,379,301,888.
  - *Run before the push,* in that publish run: the bake
    (`ok=585 failed=0`), the guest check on a boot with no device, and an
    overlay booted as the one guest of a rendered default stack, which
    took the name the stack gave it (`rocm-golden-1`) and passed the
    configure, GPU and SDXI gate.
  - *Who is affected:* a host that already ran `quick-start` has guest
    disks on the old image. `quick-start` stops and says so; run it with
    `--clean-overlays` to replace them. After that, `--rocm-rdma-test`
    runs with no role applied by hand and `--hipfile-test` runs fio as
    well as the bench. A guest is named by its stack inside only when the
    stack's qemu containers run a `qemu-tool` newer than 2.0.0, which a
    checkout gives them and PyPI does not until this release is there.
  - **Nothing has pulled it yet.** No lane and no hand run has booted the
    published artifact; `quickstart-boot` on the pull request that makes
    this move is the first. The daily benchmarks will read ROCm 10.2
    guests from their next run, and the hipFile figures there are expected
    lower than on 10.1: about 450 to 535 MB/s was measured by hand with
    one guest at a time.

### Fixed

- **`gen-vm --ansible-only` works after a failed bake.** A bake writes its
  sidecar only when it succeeds, and `--ansible-only` read the login key
  from the sidecar, so a rerun against the image a failed bake left offered
  the guest no key and waited ten minutes before blaming the guest. It now
  falls back to the keypair `gen-vm` generated for that image.

- **`gen-vm` no longer reinstalls the rocm-ernic collection on every run.**
  `ansible-galaxy` re-clones a git requirement each time, 37 seconds
  measured. `gen-vm` records the digest of `requirements.yml` after an
  install and skips galaxy while the file is unchanged; a moved pin
  installs again. Delete
  `~/.ansible/collections/ansible_collections/.qemu-tool-requirements.sha256`
  to force an install. It does not notice a collection changed by hand.

- **`vm-rocm-golden.yml --tags configure` no longer replaces the image's
  SRQ + P4 ionic driver.** The golden bake builds `ionic-ernic` from the
  kernel's ionic sources plus rocm-ernic's SRQ and P4 series. The configure
  stage, which the README gives for a live guest and which the playbook-test
  lane and the publish workflow both run, ran the collection's
  `ernic_guest_setup` with its driver build on. That build applies the base
  series only, and `setup-ionic-dkms.sh` removes and rebuilds
  `ionic-ernic/<kernel ref>` under the same name and version, after which
  the role reloads the modules. The published qcow2 was not affected: the
  stage runs on an overlay of it.
  - *If you ran `--tags configure` before this:* that guest's overlay holds
    the base driver. Make a new overlay on the baked image, which was not
    changed.
  - *Behaviour change:* `--tags configure` now fails, at its first task, on
    a guest `vm-rocm-golden.yml` did not bake. It used to build a base
    driver into one that had the pinned kernel and a toolchain.
  - *What the old stage left*, measured on 2026-11-17 on a guest booted
    from `20261117.g481c892`, which has `max_srq` 256 at boot. On a stack
    that offers the guest no P4, which is what both lanes render, it was
    green and left `max_srq` 0 with the port still active, so no shared
    receive queue and no `rc_verbs` through UCX, and an `ernic_p4` that no
    longer loads; every with-device step after it ran on that driver. On a
    stack that offers P4, which `rocm-golden.xml` does, it failed:
    `ernic_p4` holds `ionic`, so only `ionic_rdma` was unloaded, and the
    rebuilt one does not load against the baked `ionic`, which left the
    guest with no RDMA device at all. Two CI runs show the rebuild in that
    stage (19 s and 48 s), and nothing read `max_srq` after it.
  - *The stage as it is now*, on the same guest in both shapes: green, no
    DKMS build, `max_srq` 256 and the port active afterwards, the loaded
    modules still the baked ones. It runs the role with
    `ernic_install_driver: false`, so it builds nothing, fetches no kernel
    sources and reloads nothing. It loads the baked modules if they are not
    loaded, brings the emulated NICs up and assigns the address as before.
  - *It begins and ends by asking the guest whether its ionic driver is the
    baked one* (`rocm_ernic_setup`'s `driver_check` tasks, which run
    `files/ernic-driver-check.sh`): the loaded `ionic` and `ionic_rdma` are
    the DKMS build the bake recorded, `ionic_rdma` defines the SRQ verbs,
    `ionic` registers a P4 auxiliary device, `ernic_p4` loads against it,
    and every emulated NIC reports `max_srq` above zero. A failure names
    the cause. The last check runs when the role fails too, and loads
    nothing it does not unload again.
  - Both lanes send the same script to the guest straight after the stage,
    the publish workflow before it pushes. `/dev/ernic-p4` is asked for when
    the stack offers the guest the P4 engine; both lanes' stacks turn P4
    off, so neither asserts it.
  - The bake records the `srcversion` of `ionic`, `ionic_rdma` and
    `ernic_p4` in `/etc/ionic-srq-p4.json` and checks the record against the
    modules it installed, the P4 series included: the bake's earlier "P4
    symbol" check counted a symbol the base driver also exports.
  - *Run by hand against one live guest*, as above, with both lanes'
    assertion steps passing after the new stage and the driver step failing
    after the old one. The changes made after those runs (the check running
    when the role fails, its unload of `ernic_p4`, a record written on one
    line) are covered by the unit suite against a fabricated guest only.

- **`scripts/release.sh` runs the unit suite on the stamped tree before it
  commits and tags.** v2.0.0 was tagged and published with one failing
  test. The release commit writes new text, the `qemu/debian/changelog`
  stanza and the retitled changelog section, and nothing ran `tests/` on
  it: the only workflow that does runs on pull requests, and a release
  commit is pushed straight to main. The script now runs `python3 -m
  unittest discover -s tests` after it stamps the four files; a failure
  prints the tail of the output, keeps the full log, restores the four
  files and makes no commit and no tag. A dry run runs nothing, as before.
  - The test that failed scans `qemu/` for a kernel.org URL outside a
    comment, and the 2.0.0 stanza says where the ionic sources used to come
    from. The scan now passes over `qemu/debian/changelog`, which is
    release notes and not a bake path.
  - `tests/test_release_sh.py` runs the real script in a throwaway
    repository with a stand-in for the suite: a failing suite stops the
    release and leaves the tree clean, the suite sees the stamped versions,
    and a dry run changes and runs nothing. *Not run there:* the passing
    path, which ends in a signed tag and needs the releaser's key.
  - Those tests copied the real `CHANGELOG.md` into their throwaway
    repository, and on the tree the script has just stamped that file's
    `[Unreleased]` section is empty, so the script inside the test refused
    it and three tests failed. The first attempt to cut this release
    stopped there, with nothing committed or tagged. The tests now add an
    entry of their own, and one of them runs on a changelog stamped that
    way.

- **The home dashboard's panels line up.** Three bands of
  `quickstart.json` overlapped a row heading or the panels below, or
  filled half the width, and Grafana drew them pushed down. Every band of
  `quickstart.json` and `fleet.json` now fills the 24 columns at one
  height with no gap, the Fleet tiles are one width, and the four NIC
  status tiles share a line. No panel, title or query was removed;
  `fleet.json`'s panels gained ids.
  `tests/test_quickstart_dashboard.py` fails on an overlap, a short band,
  a gap or a duplicate id.

- **The hipFile benchmarks refuse a target that is not on an NVMe
  namespace.** A hipFile direct read of a file on a virtio disk can hang
  the guest for good: AIS accepts any PCI block device, and a virtio disk
  cannot DMA to a GPU BAR address. Seen once, by hand, with no NVMe volume
  mounted and the read aimed at the root disk: `virtio: bogus descriptor
  or out of resources`, and the guest never answered again. Both benches,
  the GEMM + hipFile step of `scripts/generate-vm-report.sh` and
  `scripts/vm-report/fio-hipfile-bench.sh`, now ask `findmnt` what the
  target is on and exit 1 with a message unless it is `/dev/nvme<N>n<M>`.
  - *Who is affected:* nobody running the daily lane, whose target is the
    scratch NVMe. A by-hand run against a guest with no NVMe, or with it
    unmounted, now stops with a reason where it could hang the guest.
  - *Run:* the check passed in both benches on two guests of the default
    stack (`/dev/nvme0n1`). *Not run:* the refusal on a guest; it is
    tested against a stand-in `findmnt`.

- **The hipFile benchmarks unmount what they mounted.** Both left
  `/mnt/nvme` mounted, and a `quick-start test` run after them failed at
  "Assert non-zero NVMe bandwidth" (write 0) until it was unmounted on
  each guest, since that test writes the device raw. Seen on 2026-11-18;
  the daily lane runs `test` first and did not meet it. Each bench now
  unmounts on any exit, from a trap set straight after its own `mount`; a
  mount that was already there when it started is left alone.
  - *Who is affected:* anyone running `scripts/generate-vm-report.sh`'s
    hipFile steps by hand and then `quick-start test`. A guest where an
    earlier checkout's bench already left `/mnt/nvme` mounted still needs
    `sudo umount /mnt/nvme` once.
  - *Not run on a guest:* tested against stand-ins for `mount`, `umount`
    and the rest, for a passing bench, a failing one, a mount that was
    already there and an unmount that fails.

## [v2.0.0] - 2026-11-17

Fleet XML is now the only settings format, and the stacks are renamed. Read
**Breaking** first if you have settings in an env-format file, a stack
rendered by an earlier version, a script that names a `vfio-user-*` stack or
passes `--env-file` or `--fleet-file`, a fleet file with `<lmcache-*>`
elements, or a guest you log in to with your own `~/.ssh/id_rsa`.

### Breaking

- **`gen-vm` no longer authorises `~/.ssh/id_rsa.pub` by default.** An image
  it bakes from the cloud image now gets a keypair generated for it, under
  `<images>/keys/<vm-name>_id_rsa`, and `gen-vm` prints where. Nothing is
  read from `~/.ssh` unless you name it, by the playbook either: `gen-vm`
  passes `user_setup_ssh_key_src_dir` and `user_setup_ssh_key_name` to
  `ansible-playbook`, so the `user_setup` role authorises the image's key
  where it used to add the controller's `~/.ssh/id_rsa.pub` whatever key was
  named. With `vm-basic.yml` run on its own, the private key that role
  copies into the guest is now the image's as well. The reason is `publish-qcow`: an
  image's key is published with it, and the default must not be a personal
  one.
  - *To log in:* `qemu-tool ssh <vm>`, which finds the key, or
    `ssh -i <images>/keys/<vm-name>_id_rsa -p <port> <user>@localhost`. A
    plain `ssh -p 2222 ubuntu@localhost` no longer offers a key the guest
    accepts.
  - *To keep the old behaviour:* `gen-vm --ssh-key-file ~/.ssh/id_rsa.pub`,
    or `<vm-ssh-key-file>~/.ssh/id_rsa.pub</vm-ssh-key-file>` in the fleet
    file. A key named either way is authorised as before and is never
    published unless `publish-qcow --key` names it too.
  - Baking again under the same name generates a new keypair and deletes
    the old one, whose image has just been overwritten. Naming a key on a
    re-bake deletes the old generated pair too, and every bake deletes
    `<images>/<vm-name>.json` when it starts, so a bake that fails leaves
    no record describing the image it replaced.
  - Guests that bake nothing are unchanged: an overlay made with
    `--backing-file` uses the key recorded for its backing image, and a
    guest on a pulled `--backing-image` uses the keypair pulled with it.
  - The sidecar `<images>/<vm-name>.json` gains `ssh_key_generated` and
    `ssh_key_fingerprint`, and its `ssh_key_file` is `null` when no key is known rather than a path under
    `~/.ssh`.
  - `publish-qcow --key` is optional: see `gen-vm --bake` under Added.

- **Env-format settings files are no longer read.** There is no `KEY=value`
  parser left: `$QEMU_TOOL_ENV`, `./.env`, `qemu/.env`,
  `~/.config/qemu-tool/env` and `/etc/qemu-tool/env` are ignored, and an
  env-format file given to `--xml` is an XML parse error. Settings are fleet
  XML elements — `<vm-images-dir>`, not `VM_IMAGES_DIR` — and layers are
  repeated `--xml`, later files winning element by element. With no `--xml`
  the search path is `$QEMU_TOOL_FLEET`, `./fleet.xml`,
  `qemu/stacks/fleet.xml` in a checkout, `$XDG_CONFIG_HOME/qemu-tool/fleet.xml`,
  `/etc/qemu-tool/fleet.xml`.
  - *If your settings are in an env file:* rewrite it as fleet XML.
    `qemu/stacks/rocm-golden.xml` is the annotated template and `qemu-tool man`
    lists every element; the name is the old key lower-cased with hyphens for
    most (`VM_VCPUS` is `<vm-vcpus>`), and the image keys became `<qemu-ref>`,
    `<ernic-ref>`, `<rocjitsu-ref>`, `<backing-ref>` and `<sdxi-image>`.
  - Keys with no element are flags only now: `VM_COMPACT`, `VM_CA_CERT_FILE`,
    `VM_PCI_HOSTDEV`, `VM_VFIO_USERDEV`, and the per-VM override lists
    `VM_NAMES`, `VM_SSH_PORTS`, `ERNIC_MACS` and `ERNIC_GUEST_IPS`, which are
    always derived.
  - `CONTAINER_USER` and `CONTAINER_KVM_GID` cannot be pinned in a settings
    file. Export them, or leave them unset and the caller's ids are used.
  - The `.deb` no longer installs `/etc/qemu-tool/env`, and seeds nothing in
    its place: `/etc/qemu-tool/fleet.xml` is a file an admin creates. A file
    there is the settings of every command given no `--xml`, so a copy of
    `rocm-golden.xml` would make a plain `gen-vm` pull that fleet's image and a
    plain `run-vm` take its NVMe and fixed port forwards. An old
    `/etc/qemu-tool/env` is left in place, unread.
  - `<vm-cpu-sockets>` and `<vm-cpu-phys-bits>` must be integers, checked
    when the file is parsed like every other integer element, and a `~` in a
    path element is expanded then too, so `docker compose` and `check` see
    the path `gen-vm` and `run-vm` do.

- **Fleet XML is parsed strictly.** An element the parser does not know, an
  element repeated within one file, an attribute on `<fleet>` or on a
  setting, a nested element and text directly under `<fleet>` are errors
  naming the file and the element; an unknown element also names the closest
  known one (`unknown element <vm-vcpu>; did you mean <vm-vcpus>?`). All of
  these used to be ignored, so a typo was a setting that silently kept its
  default, and of a repeated element the first quietly won. Every problem in
  a file is reported in one go. XML comments are still allowed.
  - *If a file that used to load is now refused:* the message names what to
    fix. Nothing that was being applied has changed meaning.

- **`qemu-tool fleet-to-env` is removed**, and qemu-tool no longer writes a
  temporary env file or passes `--env-file` to `docker compose`. The four
  variables a generated stack leaves for compose to interpolate —
  `CONTAINER_USER`, `CONTAINER_KVM_GID`, `VM_IMAGES_DIR`, `QEMU_TOOL_SRC` —
  are set in the environment of the `docker compose` process, and only where
  the caller's environment does not already set them. Plain `docker compose`
  against a stack needs the first two exported.

- **`qemu/xml/` is `qemu/stacks/`, with three files.** `helios-tray.xml` keeps
  its name, `mi355x-node.xml` is `mi355x-server.xml`, and `quickstart.xml` and
  `scale-out.xml` are replaced by the new `rocm-golden.xml`, which is what
  `quick-start` runs and the template to copy. `overlay-ci.xml`,
  `overlay-mi100.xml` and `fleet-example.xml` are deleted, and no overlay is
  committed any more.

- **Three stacks, each named after its fleet file.**
  - `vfio-user-ernic-rocjitsu-scale-out` is `rocm-golden`, now two guests
    rendered from `rocm-golden.xml`. It is the default stack.
  - `vfio-user-mi355x-node` is `mi355x-server`.
  - `vfio-user-helios-tray` is `helios-tray`.
  - `vfio-user-ernic-vm`, `vfio-user-rocjitsu-vm`,
    `vfio-user-ernic-rocjitsu-vm` and `vfio-user-ernic-2vm`, the hand-written
    stacks, are removed.

  `compose --stack` and `gen-compose --stack` accept only the three new
  names, and `compose` with no `--stack` runs `rocm-golden` — it used to run the
  hand-written single-VM stack. `compose --vm-name` and `--vm2-name` are
  gone with the stacks that read them. One guest is `rocm-golden.xml` plus an
  overlay setting `<vm-count>1`; a NIC-only or GPU-only guest is not
  expressible.
  - `gen-compose` infers the stack from the first `--xml` file, so
    `gen-compose --xml qemu/stacks/mi355x-server.xml` needs no `--stack`, and
    with no `--xml` and no `fleet.xml` on the search path it renders the
    stack's own file instead of exiting.
  - *If you have a stack rendered by an earlier version* (from `scale-out.xml`
    with or without an overlay, or by an older `quick-start`): re-render it.
    Its header says `# env-sha256:`, which this version does not recognise, so
    `qemu-tool down` does not find it and `qemu-tool compose` run from inside
    its directory falls through to the committed default stack. Put the
    overlay's values in a fleet XML of your own, run `gen-compose --xml
    qemu/stacks/rocm-golden.xml --xml yours.xml --output-dir DIR`, and stop
    containers the old version started with `docker compose -p <project>
    down`. The default fleet has an SDXI device, P4 and log collection that
    `scale-out.xml` did not; set `<sdxi-per-vm>0`, `<p4-enable>false` and
    `<logs-enable>false` in the overlay to keep the old shape.
  - `quick-start` guests are now `rocm-golden-1` and `-2`, not `quickstart-1`
    and `-2`, and each also has an SDXI device and P4. `--flavor default` is
    still the name of that flavor, and the state directories are still
    `quickstart` and `quickstart-key`. Overlays written by an
    older `quick-start` are orphaned, and `quick-start up` must be re-run
    before `quick-start test` against a stack an older version brought up.

- **Generated files carry `# xml-sha256:`**, not `# env-sha256:`, and
  `qemu-tool down` identifies a stack by that header alone, no longer by its
  directory name.

- **`--env-file` and `--fleet-file` are `--xml` on every subcommand.** Neither
  old spelling is accepted; see "Every subcommand takes its settings as
  `--xml`" under Changed.

- **`qemu-tool lmcache-stats` and the `<lmcache-*>` fleet XML elements are
  removed** with the rest of LMCache; see Removed. Under strict parsing a
  leftover `<lmcache-*>` element is an error, not ignored.

- **`helios-tray.xml` no longer carries one host's images directory.** It
  set `<vm-images-dir>` to a developer's checkout and now uses
  `/var/lib/qemu-tool/images` like the other two. Keep a local path in a
  `fleet.xml` of your own. The stack's checkout-only
  `docker-compose.override.yml` and the small-BAR rocjitsu config it mounted
  are deleted: a checkout now runs the large BAR the fleet file sizes for,
  as every other install already did.

### Added

- **The daily benchmark lane checks that every guest exporter the fleet
  forwards is up.** `scripts/check-guest-exporters.py` reads the fleet file
  and Prometheus's answer to `up`, and for each guest and each TCP port in
  `<vm-extra-hostfwd>` requires a target at the guest's container address
  and that port with a value of 1. It names every target that is down and
  every forwarded port no job scrapes, and the lane fails with those names.
  The lane used to ask only whether Prometheus answered a query, which it
  did with half its guest targets down.

- **`qemu-tool publish-qcow-prune`: retention for the published image's
  repository.** Keeps the 10 newest dated tags (`<YYYYMMDD>.g<sha7>`) and
  any pushed within 30 days, always keeps `latest`, every `qm.<sha7>` and
  every tag of another shape, and deletes the other dated tags; `--keep`
  and `--days` change the numbers. It prints its plan and deletes nothing
  unless given `--yes`. Docker Hub only — a repository on another registry
  is refused — with the repository from `--ref` or an `--xml` layer's
  `<publish-ref>`, and `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` read from
  the environment. A listing it cannot complete deletes nothing. The publish
  workflow runs it after a push, never on a dry run, so **the Docker Hub
  token now needs delete access**. A prune that fails there is a warning on
  the run, not a failure: the image is already published.
  - It removes tag names and nothing else. The image a deleted tag named,
    and the `vm-info.json` and keypair attached to it as a referrer, stay
    in the registry; every publish also carries a `qm.<sha7>` tag that is
    never deleted, so the image stays reachable too. This tidies the tag
    list and does not reclaim storage.
  - `--yes` is taken only spelled in full; the subcommand accepts no
    abbreviated option.

- **`qm.<sha7>`, a third tag on every published image**: the qemu-minimal
  commit alone, beside the dated tag and `latest`.

- **The golden image carries one kernel.** The Ubuntu release kernel the
  cloud image ships is purged at the end of the bake — about 370 MB, and the
  entry GRUB would fall back to, for which the image has no ionic, amdgpu or
  SDXI module. The slim play asserts the guest is running the pinned kernel
  first, `image_slim` asks apt what the purge would remove and stops if it
  is anything but kernels, and what the packages leave in `/lib/modules`,
  `/boot` and `/var/lib/dkms` is removed too. `image_slim_purge_old_kernels`
  is still off by default.
  - GRUB boots the pinned kernel by name: `rocm_ernic_setup` writes
    `GRUB_TOP_LEVEL` to `/etc/default/grub.d/99-rocm-ernic-kernel.cfg` when
    it installs the kernel, where the boot used to go to whichever kernel
    sorted first.
  - `qemu/checks/rocm-golden.sh` fails an image with a second kernel image,
    a kernel metapackage, another kernel's module tree or DKMS build, or a
    GRUB default that does not resolve to the running kernel.
  - Not yet run against a guest; both lanes boot the baked image and run
    that check before anything is published.

- **`--ssh-port auto` on `gen-vm` and `run-vm`, and `<bake-ssh-port>` in the
  fleet XML.** The tool no longer has to be told a free host port for the
  guest's SSH forward: `auto` takes the first port from 2222 up (to 2321)
  that can be bound on every address and on loopback, immediately before
  QEMU starts, and prints it. A bake on a WSL2 host died with `Could not set
  up host forwarding rule 'tcp::2222-:22'` because something on the Windows
  side held 2222; nothing in WSL listened on it, but a bind fails, which is
  what the probe does.
  - `gen-vm` starts QEMU again on the next free port, up to five times, if
    the probed one is taken before QEMU binds it. `run-vm` becomes QEMU and
    cannot retry. Only a refusal of the SSH forward itself is retried: a
    held `--extra-hostfwd` port stops the bake at once with QEMU's message,
    since no other SSH port would free it. An SSH answer on the port does
    not count as the guest if QEMU has exited by the time it arrives.
  - The management NIC MAC is derived from the default port in auto mode,
    not the chosen one, so every boot of an image presents the same MAC;
    `--mac` still wins. The guest agent and QMP socket paths follow the
    chosen port.
  - `qemu-tool ssh`, `list` and `inspect` already read the port from the
    running QEMU, so they find an auto port unaided.
  - `<bake-ssh-port>` (a number or `auto`) is read by `gen-vm --bake` only
    and loses to an `--ssh-port` flag. `rocm-golden.xml` sets it to `auto`,
    so `qemu-tool gen-vm --bake --xml qemu/stacks/rocm-golden.xml` no longer
    depends on 2222 being free.
  - A number behaves exactly as before, failure message included, except
    that `--ssh-port` now takes plain ASCII digits in 1-65535 only: `0`, a
    negative, anything above 65535 and spellings like `+22` are usage
    errors where they used to reach QEMU. A fleet's
    `<ssh-port-base>` does not take `auto`: its ports are written into the
    generated compose file, and `quick-start` already remaps them.
- `qemu-tool check` reports whether each settings file in force is valid
  fleet XML: one `FAIL` line per problem, naming the file and the element,
  where an unparsable layer used to leave the report with no fleet and no
  word about why.
- `tests/test_fleet_files.py` parses every `qemu/stacks/*.xml` and every
  fleet XML overlay a workflow writes inline, so a typo in either fails
  `Gen Compose Check` instead of surfacing in a guest boot.

- **`gen-vm --bake` and `publish-qcow --xml`.** `rocm-golden.xml` carries the
  rocm-golden image's bake and publish settings in new `<bake-name>`,
  `<bake-release>`, `<bake-size>`, `<bake-vcpus>`, `<bake-vmem>`,
  `<bake-packages>`, `<bake-playbook>`, `<bake-username>`,
  `<bake-password>`, `<publish-ref>` and
  `<publish-flavour>` elements. `gen-vm --bake --xml qemu/stacks/rocm-golden.xml`
  builds the image from the cloud image instead of pulling `<backing-ref>`,
  and `publish-qcow --xml` takes its ref, name and image path from the same
  file. Nothing else reads them. The baked account is separate from
  `<vm-username>`/`<vm-password>` because it is published. A missing
  `publish-qcow` argument now exits 1 naming the flag and the element, rather
  than as a usage error.
  - `publish-qcow` needs no `--key` for an image `gen-vm` baked with a
    key it generated: it publishes that keypair and prints which one. An
    image baked with a key you named, or one with no record, needs `--key`,
    which names the private key that gets published. The key is never taken
    from `<vm-ssh-key-file>` or from `~/.ssh`. The record is the one beside
    the image file, not one chosen by `--vm-name`, and it is believed only
    about `<images>/keys/<name>_id_rsa`: a record naming any other path, a
    symlink there, a pair that no longer has the fingerprint the bake
    recorded, or a record with no fingerprint is refused. It refuses a
    `--key` that is not the one `gen-vm` recorded baking into the image, a
    private key that is not the other half of its `.pub`, and an image
    `gen-vm` pulled rather than baked.
  - A bake leaves out the fleet's `<vm-extra-hostfwd>`: it runs QEMU on the
    host, where a forward whose port is taken stops it starting.
  - `<bake-packages>` and `<bake-playbook>` are resolved against the current
    directory. A missing one names the directory, and a missing manifest
    stops the bake before the cloud image is downloaded.


- **`gen-vm --bake` refuses a bake short of memory.** The bake's module
  builds run one compiler per vCPU, so under 1024 MiB per vCPU the guest's
  OOM killer ends the amdgpu build a quarter of an hour in, with an error
  that names dkms. The check names both numbers and what to change.
  `<bake-vmem>` sets a bake's memory beside `<bake-vcpus>`; a bake used to
  borrow the fleet guests' `<vm-vmem>`.
- **`qemu-tool compose --stack NAME` reads the stack's own
  `qemu/stacks/NAME.xml`** when no `--xml` is given and no `fleet.xml` is on
  the search path, as `gen-compose` does, so the images directory and the
  stale check have a source.

- **`qemu/stacks/rocm-golden.xml`, the default fleet.** Two guests from the
  published rocm-golden qcow2, each with a GPU, an NVMe, an ernic with P4 in
  guest scope and an SDXI device. It is the default stack, what `quick-start`
  runs, the template for a fleet of your own, and what every tracked
  benchmark runs against.

- **The SDXI server image is pulled, not built.** `<sdxi-image>` in
  `rocm-golden.xml` and `helios-tray.xml` names the published
  `batesste-ci-images-ubuntu-rocm-sdxi` tag. The
  generated `sdxi-N` services name `rocm-sdxi` as their entrypoint, because
  that image has none. `qemu/docker/sdxi/` and the `qemu-tool/sdxi:latest`
  tag are gone, and `quick-start` no longer asks for a build.

- **The device-side images share one build stamp except SDXI, which follows
  the guest's `sdxi_source_pin`.** `<sdxi-image>` is now
  `20261113.g379fbf6-sdxi.dfd76f2`, the server built from the commit the
  guest's driver is built from, while the rest of the fleet stays on
  `20261112.gdca6903`. `gen-compose` no longer compares the SDXI image's
  stamp with the fleet's; `tests/test_playbook_pins.py` requires the
  `sdxi.<sha7>` in every fleet file's `<sdxi-image>` to equal the first seven
  characters of `sdxi_source_pin`, as a live assertion rather than an
  expected failure, and the `Image Tag Consistency` workflow exempts
  `-sdxi.<sha>` refs from its stamp count and requires them to name one tag.
  A non-zero `<sdxi-per-vm>` with no `<sdxi-image>` is still refused.
  The pairing holds for a guest baked from this checkout, and for the guest
  `<backing-ref>` pulls: see "The fleet pulls the guest this repository
  publishes" under Changed.

- **The playbook-test and smoke-test lanes boot the fleet's SDXI device.**
  Their inline overlays no longer set `<sdxi-per-vm>0`, so each guest waits
  on its `sdxi-N` server being healthy. Both lanes pull the SDXI image named
  in `rocm-golden.xml` and include the SDXI servers in their health waits.

- **The `.deb` ships every stack whole** — `grafana/`, `logging/` and
  `tapsetup/` as well as the YAML, the helios stack and the fleet files — so `quick-start` works from a package install.

- **This repo publishes the rocm-golden qcow2.** batesste-ci-images stops
  building guests and pulls this one.
  - `qemu-tool publish-qcow` converts a baked qcow2 to a standalone image,
    compresses it with zstd and pushes it with `oras`, with `vm-info.json`
    and the guest keypair as a referrer. It is the artifact
    `gen-vm --backing-image` pulls, and the media types both sides use now
    live in one module, `vm_artifact.py`. An overlay is refused, and
    `--dry-run` builds everything and pushes nothing.
  - The `Publish - qcow-rocm-golden` workflow runs on pushes to main that
    touch the image's inputs, and by dispatch with a dry-run switch. It
    checks the guest pins against the server images, bakes, runs
    `qemu/checks/rocm-golden.sh` on a boot with no device, then the
    configure, firmware and test stages and an SDXI copy as the one guest
    of a rendered default stack, and publishes to
    `docker.io/sbates130272/qemu-tool-rocm-golden` as
    `<YYYYMMDD>.g<sha7>`, `latest` and `qm.<sha7>`, three names for one
    manifest with the dated one first, since the keypair referrer attaches
    to the first tag. The published disk is the bake, not the disk that was
    tested.
  - `gen-vm --packages` takes a manifest of bare names, one per line, as
    well as the YAML fragment it always took. `rocm-golden.txt` is the first
    kind, and pasted into the cloud-config unchanged it made the document
    invalid: cloud-init applied none of it and the bake waited two hours on
    a guest that would never power off. The generated cloud-config is now
    parsed before the guest boots, and a first boot under KVM is capped at
    30 minutes.
  - `sdxi_source_pin` moves to `dfd76f2`, where upstream `sdxi_char` builds
    on 7.2 unaided, and the carried io_uring patch is deleted.

- **`vm-rocm-golden.yml` bakes a publishable guest without a Docker
  daemon, and that guest passes `qemu/checks/rocm-golden.sh`.** The target is
  a bake inside a container build, with nothing but `gen-vm
  --ansible-playbook`. What that took:
  - Every bake play is tagged `install`. The SRQ + P4 and SDXI plays had no
    tag, so `--tags install` finished green without them. The live firmware
    play had none either, so it ran in every bake, needed Docker, and baked
    an `ip_discovery.bin` the caller had asked not to have. It is now
    `--tags firmware`, and replaces an existing blob instead of keeping it.
  - `-e rocjitsu_firmware_script=<path>` copies rocjitsu's
    `vfio_guest_firmware.py` to the guest and runs it there. The gap set goes
    beside the packaged blobs in `/lib/firmware/updates/amdgpu` with its
    manifest, a stub is never written over a packaged blob, and
    `/lib/firmware/amdgpu` is left empty for a consumer's `ip_discovery.bin`.
    `rocjitsu_firmware_ip_discovery` now defaults to false.
  - An `ionic-exclude` initramfs hook, and a regeneration of every initramfs
    after the SRQ + P4 build, so no image carries an ionic module older than
    the one `ionic_rdma` and `ernic_p4` were built against.
  - `sdxi_setup` builds `sdxi_perf` as well as `sdxi_char`, installs both
    under `updates/`, blacklists `sdxi_perf`, and fetches the pinned commit
    itself instead of the tip of a branch.
  - ROCm is pinned to the 10.1 line, with `ROCM_PATH` and `PATH` set for
    login and non-login shells, `/opt/rocm/bin` and `/opt/rocm/lib` symlinks,
    importable `amdsmi` bindings and `amdrocm-blas-dev`.
  - `amdgpu-probe --status` reports `absent`, `nofirmware`, `ready`,
    `loaded`, `unbound` or `stranded` instead of loading the driver, and a
    login hint reads it.
  - `/etc/rocm-golden-guest.json` and `~/WELCOME.md` record what was baked.
  - The playbook's defaults are the published image's: no dotfiles, no SSH
    private key, no GPG signing, no distro upgrade, no device metrics
    exporter. `unattended-upgrades` is purged before the first apt run.
  - `rocm_ernic_setup_kernel_debs_dir` installs the kernel from .debs already
    on the controller, and the mirror fetches retry 8 times.
  - The playbook-test lane bakes with those defaults and the
    `rocm-golden.txt` package manifest, then runs the check.
  - `tests/test_playbook_pins.py` compares the guest pins with the server
    image tags and asserts every play is a bake play or a live one.

- **The golden image bakes in the metrics exporters and the wait-online
  mask.** node_exporter with its amdgpu textfile collector, `rdma_exporter`
  (pinned to v0.7.5 by tarball checksum; enabled, not started, since a bake
  has no RDMA device) and the
  `systemd-networkd-wait-online` mask are now role tasks that
  `vm-rocm-golden.yml` runs. `vm-quickstart.yml` calls the same task files,
  so it loses about 140 inline lines and changes nothing on an image that
  already has them.

- **Three consolidated roles.** `rocjitsu_setup` (firmware, amdgpu, guest
  tools, live GPU tests), `rocm_ernic_setup` (image preparation, device naming,
  boot-time addressing) and `sdxi_setup`. Callers reach the parts with
  `tasks_from`. All four repo-local roles, `image_slim` included, are now
  linted at the `production` profile in CI; two were before.

- **Ernic P4 bandwidth on the performance page.** The metric was tracked but
  missing from the page's badges and its recent-runs table, which are now
  generated from the metric list rather than written out.

### Changed

- **The fleet pulls the guest this repository publishes.** `<backing-ref>` in
  `rocm-golden.xml`, `helios-tray.xml` and `mi355x-server.xml` became
  `docker.io/sbates130272/qemu-tool-rocm-golden:20261117.g80c17f8`, a dated
  tag of `<publish-ref>`, in place of the batesste-ci-images qcow2
  `20261112.gdca6903-...-qm.096ddfe`; it has since moved again, to
  `20261117.g481c892`, which is the next entry, and what follows here is
  about the first of the two. That older guest had no SDXI driver or
  CLI, no hipFile SDK and no P4 client, so the daily report lane failed all
  four of its benchmark steps against it. The new one was baked from
  `vm-rocm-golden.yml` at `80c17f8`, which installs all of them, one kernel,
  the ernic udev naming rules and the boot-time addressing unit, and
  publishes the image's own generated keypair beside it. Its account is
  `<bake-username>`, `ubuntu`, which is what the fleet files already log in
  as; `<vm-password>` never reaches a pulled guest.
  - *What has been seen:* the publish run baked it, ran
    `qemu/checks/rocm-golden.sh` against it and booted it behind a
    one-guest stack with an active RDMA port, the GPU tests and a copy
    through `/dev/sdxi0`, with P4 off. And one run by hand on the dev host,
    2026-11-17, from this tree: `quick-start up` and `test` on a fresh
    images directory, then the daily report lane's steps as the lane runs
    them. All exited 0. The artifact unpacked to 8,422,096,896 bytes; `up`
    took 2 m 5 s with the server images already cached and both guests
    answered SSH with the published key about 23 s later; `test` took
    1 m 38 s (`ib_send_bw` 559.27 MiB/s at 65536 B, NVMe about 118 MiB/s
    write and 288 read). Before any playbook each guest had one kernel
    (7.2.6), `/dev/sdxi0`, `/dev/ernic-p4` open to the `ernic-p4` group
    with the account in it, the P4 client and benchmark, `sdxi-cli`, the
    hipFile SDK, `rocm-ernic0` and `rocm-rdma-ernic0` by name, and the
    address `quick-start` expects. The benchmarks: GEMM 643 kFLOP/s,
    hipFile 13.3 MB/s, hipFile fio 12.3 MB/s, P4 FP8 206.7 MB/s with P4 on
    and no sudo, SDXI copy 2523.0 MB/s. Guests were 8 vCPU, not the lane's
    4, and this host installs a TLS-inspection CA into the guests, which
    the fio step's fetch from GitHub relied on here.
    *Since, in CI:* `quickstart-boot` passed on the pull request that
    pinned it, and the daily report lane passed against it on `main`, its
    first pass on an image published from here; the figures are in the next
    entry. `helios-tray` and `mi355x-server` have not been booted from it
    at all.
  - *Known wrong with that image:* `apparmor.service` is failed at boot and
    the system reports `degraded`. snapd is removed without being purged,
    and the profile it leaves in `/etc/apparmor.d` no longer parses.
    Nothing checked for failed units, so it was published. No lane step
    depends on it. The bake is fixed (see Fixed); that image is not, and
    its guests boot degraded. `20261117.g481c892`, which the fleet files
    now pull, was baked with the fix.
  - Prometheus's `amd-gpu` and `hsa-snoop` targets were down for golden
    guests: the bake disables both exporters, since neither can run
    against the emulated GPU. Their scrape jobs, forwards and panels are
    removed (see Removed), which needs no new image.
  - The image's naming rules are rocm-ernic's copy at the pinned commit
    (2928 bytes in the guest; this repository's file is 9647), whose
    Ethernet stanza names one NIC per guest. Fine for the default fleet,
    as measured above. The eight-NIC `helios-tray` and `mi355x-server`
    guests should have one renamed Ethernet device and seven under kernel
    names, and nothing replaces the rules there: their `quick-start`
    flavors run no playbook. Read from the rules file, not from a guest.
    Addresses do not depend on the names. The bake is fixed (see Fixed),
    and those guests get this repository's rules from `20261117.g481c892`.
  - *On a host that already ran `quick-start`:* the next run sees that the
    guest disks were made on another image, says which, and stops unless
    you answer yes at a terminal or pass `--clean-overlays`. See the
    `quick-start` entry under Fixed.

- **`<backing-ref>` is `20261117.g481c892` in all three fleet files**, the
  image the publish workflow baked on `main` at `481c892` and pushed after
  its guest check and its one-guest gate passed (manifest
  `sha256:72a0aa0c1ad4...`, 2.08 GB to pull, 8.38 GB unpacked by its
  annotation). It is the first published image with the bake fixes listed
  under Fixed: snapd purged so `apparmor.service` starts, this repository's
  NIC naming rules, the `amdgpu-probe` firmware guard with its `nofirmware`
  and `unbound` status words, and a record of which `rdma_exporter` is
  installed. The pins it was baked at are the ones `20261117.g80c17f8` had,
  so the server images do not move. All three stacks are regenerated.
  - *Seen, in that publish run:* the purge and the AppArmor restart in the
    bake; the bake's comparison of the installed naming rules with this
    repository's; both of the bake's probe assertions; and on the boot with
    no device, `apparmor: apparmor.service is not failed`, the naming-rules
    assertions and the probe's refusal against a scratch tree.
  - *Pulled and booted by hand, on the dev host, in one session:* the two-guest
    default fleet, `quick-start preflight`, `up`, `test` and `down` from
    this tree into a scratch directory, guests of 8 vCPU on 32 cores. The
    pull was the manifest the publish pushed and unpacked to 8,379,301,888
    bytes. On both guests before any playbook: no failed unit,
    `systemctl is-system-running` reading `running`, snapd gone and
    `apparmor.service` active; `amdgpu-probe --status` reading
    `nofirmware`, the login hint naming the host command at a real login,
    and `sudo amdgpu-probe` refusing with nothing loaded; the installed
    naming rules equal to this repository's file and the NIC and the IB
    device renamed; listeners on 9100 and 9879 only. `quick-start test`
    passed in 1m38s (ok=65 changed=17 and ok=61 changed=14, where
    `20261117.g80c17f8` gave 66/21 and 62/18): it left the naming rules
    and `rdma_exporter` alone, `vector_add` passed on both guests,
    `ib_send_bw` averaged 515.38 MiB/s, and NVMe write/read was 140/234 and
    143/215 MiB/s. Prometheus had all five targets up and no `amd-gpu` or
    `hsa-snoop` job. On guest 1, as the guest user, `p4_fp8_bench` gave
    208.0 MB/s and a timed SDXI copy 2702.0 MB/s. The recovery from a real
    failed probe was run both ways on fresh overlays, through `quick-start
    test` and through `sudo amdgpu-probe` after a blob staged by hand, and
    bound the GPU each time with no reload.
  - *Not seen:* any CI lane on the pulled image; `quickstart-boot` and the
    daily report lane will be the first. `helios-tray` and `mi355x-server`
    were not booted, so eight renamed NICs in one guest are expected and
    unobserved, and the lane's GEMM, hipFile and fio steps, `--in-network`
    and 4 vCPU guests were not run against this image.
  - *The daily report lane's first pass on a published image*, on `main`
    against `20261117.g80c17f8`, two guests of 4 vCPU on a 4-core GitHub
    runner: GEMM 484 kFLOP/s, hipFile 45.5 MB/s, hipFile fio 36.2 MB/s, P4
    FP8 80.3 MB/s, SDXI copy 737.7 MB/s, and its check that every forwarded
    exporter is up passed. Not comparable with the dev-host figures above,
    which were 8 vCPU guests on 32 cores.
  - *The compiler cache, measured:* the publish bake step took 18m25s with
    the cache against 25m08s without it the same morning, 1788 of 2053
    cacheable ccache calls hitting; a pull request's lane run starting from
    the entry `main` held baked in 13m26s against 30m42s cold, 1818 of 2053
    hitting.
  - *A warm bake no longer saves its cache again.* The role's threshold,
    `bake_ccache_save_misses`, was 100, and every warm bake seen missed
    235, 241 or 265 calls, so each saved another entry of about 390 MiB;
    six were stored in two days. It is now 500. A cold bake, or a new
    compiler in the archive, misses 1833 and still saves; a moved pin still
    saves through `--cache-replace`, whatever it missed.
  - *On a host that already ran `quick-start`:* as for the move before it,
    the next run stops and asks before it replaces the guest disks; pass
    `--clean-overlays` to say yes unattended.

- **`gen-compose` holds `<backing-ref>` to a rule of its own instead of the
  servers' build stamp.** The guest is published from here under this
  repository's stamp, the day and the commit it was baked from, which never
  equals the `<date>.<ci-sha>` of the batesste-ci-images build the three
  device-side images share; the old four-way comparison would have refused
  every fleet pulling it. Now, by the tag of the ref:
  - exactly `<YYYYMMDD>.g<sha7>`, the dated tag `publish-qcow` pushes: accepted
    and not compared;
  - no tag, `latest` or `qm.<sha7>`: **refused**. Those move, `gen-vm` and
    `quick-start` cache the image by the text of the ref, and a moved tag
    leaves each host on whatever it pulled first. `<image-allow-guest-lag>`
    does not excuse this;
  - a digest: accepted;
  - a tag that can only be a mistake for one of those: **refused**, where it
    used to render with a warning about an image with no build stamp. That
    is a near miss of the dated tag (`2026117.g80c17f8`, an eighth hex
    digit, upper case), `latest` in another case, `qm.` followed by anything
    but seven hex digits, and, when a layer sets `<publish-ref>`, any tag
    but the dated one in that repository, `stable` and `<stamp>-dirty`
    among them. `<image-allow-guest-lag>` does not excuse it;
  - `<stamp>-...`, a batesste-ci-images qcow2: the old rule, so a local fleet
    still pinning one is still checked against the servers' stamp;
  - anything else: warned about and left out, as before. With no
    `<publish-ref>` in force, which is every fleet not layered on
    `rocm-golden.xml`, a free-form tag in the publish repository is still
    here.
  `<qemu-ref>`, `<ernic-ref>` and `<rocjitsu-ref>` are compared exactly as
  they were. *If your fleet file names `latest` as its `<backing-ref>`,
  `gen-compose` and `quick-start` now stop; name the dated tag.*
  - What ties the pulled guest to the servers is checked in the test suite,
    which can see what `gen-compose` cannot: `tests/test_playbook_pins.py`
    reads `vm-rocm-golden.yml` at the commit the tag names and compares its
    `ernic_source_pin` and `sdxi_source_pin` with the `ernic.<sha>` and
    `sdxi.<sha>` each fleet file serves. A change that moves a pin has to
    set `<image-allow-guest-lag>true` in the fleet files until a guest at
    the new pin is published and `<backing-ref>` moves, and the test fails
    a fleet file that keeps the element after that. It needs git history:
    `Gen Compose Check` now checks out with `fetch-depth: 0`, and a shallow
    checkout skips it.
  - `tests/test_image_tag_consistency.py` and the `Image Tag Consistency`
    workflow gain a guest section: one `<backing-ref>` across the three
    fleet files, in `<publish-ref>`'s repository, by a dated tag, and no
    batesste-ci-images qcow2 named in any workflow, stack or fleet file.
    Their stamp counts never saw the new ref, since both match only
    `batesste-ci-images` names.
  - `quickstart-boot` warns, without failing, when the IB device it resolves
    is not `rocm-rdma-ernic*`.

- **`sbates130272.batesste` 3.2.1 to 3.3.1.** Picks up two fixes asked for
  from here: `check_platform` no longer falls back to top-level fact
  variables, which printed a deprecation warning for every role and stops
  working at ansible-core 2.24; and with dotfiles off, `user_setup` and
  `git_setup` now make `~/.bashrc` source the `~/.bashrc.d` snippets that
  3.3.0 moved their shell setup into. 3.3.0 also removed `ptop` from
  `fave_packages`. A baked guest gains `~/.bashrc.d/user_setup.sh` and a
  sourcing loop in `~/.bashrc`, and no longer has `ptop`.

- **Both workflows that bake the golden guest keep a compiler cache between
  runs and share it, the publish workflow included; the playbook-test lane
  no longer compacts the image it bakes.** The plays that build kernel
  modules are about fourteen minutes of that bake, and the inputs of those
  modules move only when a pin does. A bake given a cache
  directory — `qemu-tool gen-vm --bake --cache-dir DIR`, or
  `<bake-cache-dir>` in a fleet file — now puts
  ccache in front of every module build — amdgpu, both ionic-ernic builds,
  `ernic_p4` and SDXI — and carries the cache in and out of the guest as one
  tar file; the new `bake_ccache` role does it, and removes every trace
  before the image is finished. The lane and the publish workflow restore
  and save that directory with `actions/cache`, through two composite
  actions they share, `.github/actions/bake-ccache-restore` and
  `bake-ccache-save`, so both compute one key for one directory. The lane
  bakes with `--no-compact`, since nothing publishes its image; the publish
  workflow compacts, as before. There is no cache directory by default and
  `qemu/stacks/rocm-golden.xml` names none: a bake by hand compiles
  everything unless it is given one. The one thing every bake now runs is
  the role's removal, which is a no-op on a guest that never had the cache:
  it is what cleans up after a cached bake that failed part way, whatever
  the rerun was given. `qemu/checks/rocm-golden.sh` now fails an image that
  carries a ccache configuration, cache or compiler symlink.
  - **A kernel module in a published image may now be linked from objects
    compiled in an earlier run on `main`**, not in the run that published
    it. ccache reuses an object only for the same compiler, flags and
    source, and nothing compares a cached object with a fresh compile. The
    publish workflow runs `qemu/checks/rocm-golden.sh` before it pushes, so
    an image that still carried ccache would not be published. A run on
    `main` cannot read a cache a pull request saved; a publish dispatched by
    hand from another branch can read what dispatched runs on that branch
    saved.
  - The configuration a cached bake compiles under is the role's
    `/etc/ccache.conf` and nothing from the cache. ccache also reads a
    `ccache.conf` at the top of its cache directory, ahead of the system
    file, and that directory is the restored archive; the role now deletes
    one after unpacking and leaves it out of the archive it saves.
  - Both bake steps stop on an empty cache directory, and the save action
    fails on an empty directory or key once the bake has run. `gen-vm`
    takes `--cache-dir ""` for the current directory, so an action output
    that resolved to nothing was a green run that saved nothing.
  - The publish workflow also runs on a push to `main` that changes either
    composite action, so a change to the cache's key or directory is
    followed by the publish that saves the first entry under it.
  - Measured on one pull request: the lane took 27m27s cold and 17m46s on a
    later run, the amdgpu play going from 7m49s to 2m27s; that later run hit
    1812 of 2053 cacheable ccache calls. A later cold lane run on a slower
    runner took 35m01s. The publish workflow's bake step took 24m33s
    uncached. Its first run with the cache is in the `20261117.g481c892`
    entry above.
  - The cache is named by the flag or the element and by nothing in the
    environment. `gen-vm` creates the directory and passes it to the
    playbook as the extra var `bake_cache_dir`; it refuses `--cache-dir`
    without `--bake`, and a cache when the bake has no playbook.
  - The saved cache is replaced when the entry restored was saved for other
    pins (`gen-vm --cache-replace`), or when five hundred or more ccache
    invocations missed; otherwise it is left, since a cache entry cannot be
    overwritten.
  - The publish workflow runs on pushes to `main`, so `main` holds a cache
    that every pull request's lane run can read, and it is replaced when a
    merged pin bump is published. The lane no longer has to be run by hand
    on `main` to seed one.
  - The lane's `Report VM image size` step now reports an uncompacted
    backing image, 2.3–2.5x the published size.
  - The comment in `qemu/packages.d/rocm-golden.txt` described cache plumbing
    (`dkms_build_cached`, `probe-guest`) that this repository never had.

- **`report-for-vm-rocm-golden` is the one benchmark workflow.** It replaces
  `report-for-vm-rocjitsu` and absorbs the ernic P4 and SDXI benchmarks from
  `report-for-vm-ernic` and `report-for-helios`. It brings the stack up with
  `qemu-tool quick-start` from `rocm-golden.xml`, carries no settings in its
  `env:`, and uploads only `badge-*.json`, as `perf-rocjitsu`,
  `perf-hipfile-fio`, `perf-ernic` and `perf-helios`.

- **The published site carries documentation and performance trends only.**
  `publish-pages` fetches the four `perf-*` artifacts into a scratch directory
  and publishes nothing from them but the generated `perf/` page.
  `render-site-perf.py` takes `--input-dir` and no longer reads report pages.

- **Two image playbooks instead of seven.** `vm-rocm-golden.yml` imports
  `vm-basic.yml` once and carries the ernic, ROCm and rocjitsu plays itself;
  `--tags configure` and `--tags test` are its live-guest entry points.
  `vm-basic.yml` now runs once per bake rather than twice. The slim pass is a
  play in each playbook rather than an imported file.

- **The rocjitsu play is three role calls.** The four inline amdgpu source
  patches became one script, `amdgpu-emu-patches.py`, checked byte for byte
  against the heredocs it replaces. Firmware generation, which was written out
  in four places, is one task file; a live guest selects it with
  `rocjitsu_setup_firmware_live`. The names CI and the image bake already pass
  (`rocjitsu_firmware_ip_discovery`, `rocjitsu_generate_firmware`,
  `vm_rocjitsu_*`) still work.

- **Fleet inventory variables renamed.** `lmcache_guest_rocjitsu_image` is
  `fleet_guest_rocjitsu_image` and `lmcache_guest_ernic_mac` is
  `fleet_guest_ernic_mac`. The committed stacks are regenerated.

- **The ernic pins live in `vm-rocm-golden.yml`.** `ionic_kernel_pin` and
  `ernic_source_pin` are defined once on its first play and shared with the
  other two through YAML anchors. The SDXI pin is a variable on the SDXI play.

- **`udev/` is gone.** `99-rocm-ernic.rules` and `99-sdxi.rules` are in their
  roles' `files/`, replacing the symlinks that pointed at them. The host-side
  `install-vfio-rules` and `99-qemu-minimal-vfio.rules` are in `scripts/`.

- **`fleet-quickstart.yml` is `vm-quickstart.yml`, and does less.** Checked
  against a guest booted from the published image, three things it did are
  already there: the ROCm prefix lookup and the explicit library path (ROCm
  is on PATH and in the linker cache), and the ionic module load with its
  version-mismatch reload (the image loads the DKMS pair at boot). The udev
  rules now come from `rocm_ernic_setup`'s `naming` tasks rather than a second
  copy of the same steps.

- **Every subcommand takes its settings as `--xml`.** It replaces
  `--fleet-file` on `quick-start`, `gen-compose` and `gen-vm`, and
  `--env-file` on `run-vm`, `compose`, `inspect`, `ssh`, `qcow` and `check`.
  Neither old spelling is accepted. `inspect`, `ssh`, `qcow`, `check` and
  `run-vm` could not read fleet XML at all before; one loader,
  `settings.py`, now serves them all.

- **`--help` is reorganised.** Commands are listed by purpose, options are
  grouped, every argument has help text and the main commands have examples.
  Help wraps at 80 columns however wide the terminal is. The reorganisation
  itself changes no flag, default or parsing; the defaults that did change
  in this release are listed under Breaking. The man page is rewritten to
  match.

- **`scripts/release.sh` stamps the man page.** Its `.TH` line carried a
  version and month nothing updated; the release script now writes both, and
  the release workflow's `Verify Version` job refuses a tag the man page
  disagrees with.

- **gen-compose messages name XML elements**, e.g. `<vm-shm-size> has 2
  values but <vm-count> is 3`, and the `--check` failure hint now includes
  `--stack` when the render needs it.

- **CI boots baked guests behind a rendered default stack.** The publish and
  playbook-test lanes render `rocm-golden.xml` with an inline one-guest overlay
  instead of using the hand-written single-VM stack, so the guest sees a mesh
  manager ernic, root ports and an NVMe. `quickstart-boot` and the two-guest smoke test run `rocm-golden.xml` with
  inline overlays too; the daily report lane runs it with none, Loki and
  Alloy included.

- **The `rocm-ernic` smoke-test workflow is `smoke-test-vm-rocm-golden`**,
  file, name and job.

- **A golden bake fetches the ionic kernel sources from a GitHub mirror of
  the stable tree, and checks what it fetched.** rocm-ernic's
  `fetch-ionic-sources.sh` defaults to `git.kernel.org`, which a GitHub
  runner could not connect to twice in two days while GitHub answered in the
  same job; each time the playbook-test lane lost twelve minutes to connect
  timeouts and failed. `vm-rocm-golden.yml` now names a mirror,
  `ionic_kernel_mirror` (`https://github.com/gregkh/linux.git`), and the
  commit the pinned tag peels to, `ionic_kernel_pin_commit`, beside
  `ionic_kernel_pin`. Measured from the dev host for the script's own fetch
  of `v7.2.6`: about 58 s and 292 MB from `git.kernel.org`, which ignores
  the partial-clone filter, against 12 to 14 s and 15 MB from the mirror.
  Nothing here has run on a GitHub runner yet, so whether the lane's
  failure is gone is not known.
  - All four runs of the script are redirected: the controller-side fetch
    of `ernic_srq_dkms` and the in-guest fetch of `ernic_p4_dkms` are given
    the mirror as `--repo` (the second one used the script's default until
    now), and the in-guest fetch of `ernic_guest_setup`, which takes no
    repository, runs under a `url.<mirror>.insteadOf` rule in the guest's
    `/etc/gitconfig`, in the bake and in `--tags configure`. The rule is
    removed in an `always` section when the role has run, and
    `qemu/checks/rocm-golden.sh` fails a baked guest that still has any URL
    rewrite at system scope. Nothing is written to the controller's git
    configuration.
  - After each fetch the bake fails unless the tree is patched on top of
    `ionic_kernel_pin_commit` and its origin resolves to the mirror, with a
    message naming the commit found, the commit expected and the
    repository. A mirror whose tag points somewhere else fails the bake.
    The check runs after the role that fetched, so it does not stop that
    role building from a wrong tree; it stops the bake.
  - **Moving `ionic_kernel_pin` now means moving `ionic_kernel_pin_commit`
    and the tag named in the comment on its line.** The commit is what
    `git ls-remote <the stable tree> 'refs/tags/<tag>^{}'` prints; without
    the `^{}` it prints the tag object, which is not it.
    `tests/test_playbook_pins.py` fails on a comment naming another tag.
  - The configure play includes `ernic_guest_setup` from a block in its
    `tasks:` where it was a `roles:` entry, so that the rule can be removed
    when the role fails. The playbook-test lane runs the guest check's
    URL-rewrite lines again after that stage.
  - `Gen Compose Check` installs the rocm-ernic collection, from the entry
    in `ansible/requirements.yml`, before the unit suite. The tests that
    compare this change with the collection's fetch script and roles read
    the installed copy and skipped without it; under `CI=true` they now
    fail instead.
  - In a baked image `/var/tmp/ionic-src` and `/usr/src/ionic-ernic-p4`
    are partial clones of about 18 MB each where they were about 296 MB,
    going by the same fetches run on the dev host; no image has been baked
    with this change.

### Removed

- **The `amd-gpu` and `hsa-snoop` scrape jobs, their port forwards and
  their dashboard panels.** `gen-compose` rendered both jobs for every
  stack and `rocm-golden.xml` forwarded `:9488` and `:9490` for them, but
  nothing in a guest listens on either: after a successful `quick-start
  test` both targets were down in every guest and nothing said so. Neither
  exporter can run against the emulated GPU every generated stack has.
  amd-metrics-exporter's `gpuagent` assertion-fails on it and leaves
  `/dev/kfd` busy, and the guest image does not install it; hsa-snoop's
  collector deadlocks GPU dispatch on a vfio-user device in its default
  mode, by its own packaging's account, and holds `trace_pipe`, so the
  image disables it. `rocm-golden.xml` now forwards node-exporter (`:9100`)
  and rdma-exporter (`:9879`) only.
  - The home dashboard loses its amd-metrics-exporter row and its hsa-snoop
    panels. "GPU Up" now counts guests with a GPU bound to `amdgpu`, from
    the `amdgpu_devices_total` metric each guest already writes for
    node-exporter, and the log panel shows the stack's own containers; it
    used to read a file inside a guest, which the log collector never sees.
  - *If you render stacks of your own:* regenerate, and drop `tcp::9488-:9488`
    and `tcp::9490-:9490` from a `<vm-extra-hostfwd>` you copied. A stack
    rendered earlier keeps its two dead targets until then; nothing else
    about it changes.
  - `hsa-snoop` itself stays in the image and is still run per workload by
    `vm-rocm-golden.yml --tags test`.

- **LMCache.** The `lmcache_guest` role, `fleet-lmcache.yml`,
  `qemu/docker/lmcache/`, the `lmcache-stats` subcommand, the coordinator and
  exporter services and their scrape jobs, the `<lmcache-*>` fleet XML
  elements, the LMCache dashboards and the panels for it on the fleet
  dashboard. A fleet file that still carries the elements is refused as
  unknown elements (see strict parsing under Breaking); delete them. Guests no longer ship their journals to Loki, which was the guest
  Alloy that role installed.

- **Report pages and the "all reports green" badge.** `docs/reports.md`, the
  report-freshness table and `perf/badge-all-green.json` are gone, with the
  README badges for them.

- **Workflows:** `report-for-vm-ernic`, `report-for-helios`,
  `report-for-lmcache`, `report-for-mi355x`, and the `vm-ernic`, `vm-rocjitsu`
  and `vm-rocm` playbook-test lanes.

- **The KVM verification steps.** Seven copies of an ioctl check on
  `/dev/kvm`, one in the `setup-vm-job` action and six inline. GitHub-hosted
  runners have KVM, and `qemu-tool quick-start` checks it in its own
  preflight.

- **`report-for-quickstart`.** `report-for-vm-rocm-golden` already ran
  `qemu-tool quick-start up` and `test` daily, so the two lanes were one. Its
  checks on Prometheus and Grafana and on what `qemu-tool list` and `inspect`
  report about live guests moved across, and it checks Loki and Alloy too.

- **`scripts/mi355x-node.sh` and `qemu/xml/overlay-mi355x-ci.xml`.** No lane
  ran the script once `report-for-mi355x` was gone, and nothing booted the
  overlay. The MI355X stack itself, its fleet file and the checks on its
  switch topology stay.

- **`Site Script Tests`.** It ran the whole of `tests/` on a bare runner,
  which `Gen Compose Check` already does with `CI=true` and the tools that
  stop the udev and `lspci` tests from skipping. Its one unique step, a
  report-format check, went with the report pages. `Gen Compose Check` is now
  the only workflow that runs the unit tests.

- **Playbooks:** `vm-ernic.yml`, `vm-rocjitsu.yml`, `vm-rocm.yml`,
  `vm-slim.yml` and `vm-helios.yml`. There is no longer a playbook that bakes
  a ROCm-only, ernic-only or rocjitsu-only image, or a helios guest on in-tree
  amdgpu. The `helios` quick-start flavor is unaffected.

- **Roles:** `ionic_image_prep`, `ernic_fleet_guest`, `rocjitsu_gpu_test` and
  `sdxi_guest`, each folded into one of the three above. The task files of
  `ernic_fleet_guest` that no playbook reached — login, packages, patched
  modules, memlock, perftest, netplan — are deleted rather than moved.

- **Settings files:** `overlay-dense.xml` and `overlay-helios-ci.xml`, which
  nothing read, and `vars/github-api.yml`, `vars/sdxi-pins.yml` and
  `vars/ernic-pins.yml`.

### Fixed

- **A baked guest no longer boots with `apparmor.service` failed.** Every
  image baked here did: the base play's `user_setup` role removes snapd
  without purging it and deletes `/var/lib/snapd`, the profile snapd leaves
  in `/etc/apparmor.d` includes a path under that directory, and the parser
  stops on it, so `systemctl is-system-running` said `degraded`.
  `vm-basic.yml` now purges snapd after the role, then restarts
  `apparmor.service` so that a profile that does not load fails the bake
  rather than a guest's boot. The golden image is baked on that play and is
  fixed with it. `qemu/checks/rocm-golden.sh` asserts on the booted guest
  that the unit is not failed and that the leftover profile is gone, and
  prints the failed units; it does not assert that there are none, because
  it also runs on a boot with no NIC, where `rocm-ernic-netcfg.service`
  fails by design.
  - *The published image `20261117.g80c17f8` still has the fault.* Nothing
    in the tree changes an image already published, and a guest pulled from
    it boots degraded. `20261117.g481c892`, which the fleet files now pull,
    does not have it.
  - *Run:* in the bake of `20261117.g481c892`, where the purge changed the
    guest and the restart passed, and on that bake's boot with no device,
    where the check passed. And on two guests pulled from the registry with
    their devices attached, by hand: no failed unit, and `systemctl
    is-system-running` reading `running`.

- **`helios-tray` and `mi355x-server` forward the RDMA exporter's port.**
  `gen-compose` renders an `rdma-exporter` scrape job for every stack, on
  guest port 9879, and those two fleet files forwarded 9100 alone, so every
  `rdma-exporter` target of theirs was down and the home dashboard's RDMA
  exporter panels read 0. The guest image has had the listener all along.
  Both files now carry `tcp::9879-:9879` in `<vm-extra-hostfwd>`, as
  `rocm-golden.xml` does, and both stacks are regenerated.
  - *If you layer an overlay on either file* that sets `<vm-extra-hostfwd>`,
    it replaces the whole value: add the rule there too.
  - *Not run:* against a guest. `rdma_exporter` was seen up on the one-NIC
    default fleet, not on a guest with eight NICs.

- **A golden image is baked with this repository's NIC naming rules, and
  keeps them.** `vm-rocm-golden.yml` handed the naming tasks rocm-ernic's
  copy of `99-rocm-ernic.rules` instead of the role's own, so the published
  image names its Ethernet device `rocm-ernic%n`: one NIC per guest, however
  many it has, and an InfiniBand index two udev workers race for. That is
  invisible on the default fleet, one NIC a guest, and wrong on the
  eight-NIC `helios-tray` and `mi355x-server` guests, which no playbook
  touches after boot. The override is gone. The bake now ends by comparing
  the installed file with the role's and fails on a difference, and the
  `--tags configure` play, whose collection role copies rocm-ernic's rules
  over the image's every time it runs, puts this repository's back
  afterwards. `qemu/checks/rocm-golden.sh` reads the installed file on the
  booted guest, and the playbook-test lane reads it again after its
  configure stage.
  - *The published image `20261117.g80c17f8` still carries rocm-ernic's
    rules*, and with that image the acceptance check now fails on them and
    on `apparmor.service`, here and where batesste-ci-images runs it. On
    the default fleet `quick-start test` replaces the file, as before.
    `20261117.g481c892`, which the fleet files now pull, carries this
    repository's.
  - *A configure run that fails inside the collection's role* does not
    reach the step that puts the rules back. Run it again.
  - *Run:* in the publish run of `20261117.g481c892`: the bake's
    comparison, the configure stage putting the rules back after the
    collection's copy, and the check on the booted guest. On two pulled
    guests the installed file was this repository's byte for byte and
    `quick-start test` left it alone. Not on a guest with more than one
    NIC.

- **The golden guest's login hint no longer tells you to probe a GPU that
  has no firmware yet, and `amdgpu-probe` refuses to.** The image carries no
  `ip_discovery.bin`, since that belongs to the rocjitsu build serving the
  guest, but the hint saw a GPU with no driver and said `sudo amdgpu-probe`.
  The probe failed in the driver and left `amdgpu` loaded with nothing
  bound; a second run reported only "no render nodes found", and unloading
  that module is not safe. Now:
  - `amdgpu-probe` exits 1 and loads nothing while a GPU is on the bus and
    the blob is not staged, and prints the three ways to stage it: `qemu-tool
    quick-start test` on the host, `ansible-playbook vm-rocm-golden.yml
    --tags firmware`, or a blob written by `rj-ip-discovery gfx1250 FILE`
    in the rocjitsu container serving the guest.
  - On a guest already in the failed state it binds the GPU through sysfs
    once the blob is there, without a reload, and says whether it bound; with
    the blob still missing it says so and changes nothing.
  - `--status` has two new words, `nofirmware` and `unbound`. `unbound` is
    amdgpu loaded with the right parameters and a GPU with no driver, which
    used to read `loaded`. The hint has a message for each and names the host
    command first. While a load is still running the word is `loaded`, and a
    plain run says to try again instead of binding under it.
  - `qemu-tool quick-start test` binds a GPU an earlier probe left without a
    driver. It skipped the probe whenever `/dev/kfd` existed, which is the
    case after a probe that bound nothing, and then waited for that same
    node. It now waits for a GPU in the KFD topology and names
    `amdgpu-probe --status` when none appears.
  - The probe's message for amdgpu loaded with other parameters says to
    reboot. It used to offer `sudo rmmod amdgpu` first, which the hint for
    the same state says not to do, and the playbook-test lane's retry no
    longer unloads the module either.
  - A directory named `ip_discovery.bin` no longer counts as the blob.
  - The bake and `qemu/checks/rocm-golden.sh` run the installed scripts
    against a scratch tree and fail an image whose probe does not refuse. A
    with-device run of that check now passes
    `ROCM_GOLDEN_EXPECT_PROBE=nofirmware` where it passed `ready`.

  This is in `20261117.g481c892`, which the fleet files now pull, and in
  guests baked since. The image published as `20261117.g80c17f8` has the
  old hint; on a guest from it run `qemu-tool quick-start test` on the host
  before, or instead of, `sudo amdgpu-probe`. On pulled guests of the new
  image the refusal, the hint at a real login and both recoveries from a
  real failed probe were run by hand and behaved as described.

- **The by-hand way to stage `ip_discovery.bin` names a command that
  works.** The probe's refusal, the guest's `WELCOME.md` and
  `/lib/firmware/amdgpu/README` said to copy "the output of
  `rj-ip-discovery gfx1250`". That command takes an output path and prints
  nothing to copy; without one it exits 1 on `Required arguments:
  <generation> <output-path>`. They now say `rj-ip-discovery gfx1250 FILE`,
  run in the rocjitsu container serving the guest, then copy `FILE`.
  - *Run:* by hand against the rocjitsu image the fleet files pin; a blob
    made that way let `sudo amdgpu-probe` bind the GPU on a pulled guest.
  - *`20261117.g481c892` and every earlier image keep the old sentence*:
    all three are files the bake installs. The next published image has
    the new one.

- **`quick-start` no longer says Prometheus is published on a host port.**
  The generated stacks have given Prometheus no host port since 2026-11-03;
  only Grafana and guest SSH reach the host. `quick-start` still printed
  `Prometheus :9090` in its preflight, asked where to move 9090 when it was
  busy and said "Prometheus will be published on" the answer, wrote
  `<prom-port>` to its port overlay, and gave `http://localhost:9090` in
  its summary; the README listed the same URL. Nothing listened there. It
  now handles Grafana's port and the guest SSH ports only, and the summary
  and the README give what works: Grafana's Explore, or `docker exec
  <stack>-prometheus-1 wget -q -O- 'http://127.0.0.1:9090/...'`, which is
  how the daily lane asks. `<prom-port>` is still accepted in a fleet file
  and still does nothing.

- **No root-owned directory is left in the Grafana data directory.** The
  dashboards are mounted at `/var/lib/grafana/dashboards`, inside the
  `<grafana-data-dir>` mount, and the container runtime created that mount
  point itself: `<grafana-data-dir>/dashboards`, root-owned, in a directory
  `quick-start` and `qemu-tool compose up` otherwise create as the caller.
  Both now create it first.
  - *Not run:* the unit tests create the directory; no stack has been
    started since to show Docker leaving it alone.

- **`quick-start` no longer boots old guest disks with a new image's key when
  `<backing-ref>` moves.** It left an existing overlay alone whatever image
  it was made on, while re-fetching the keypair for the new ref, so on a
  host that had run it before every guest came up on the old image, refused
  the new key, and was reported as never answering SSH. It now compares the
  ref `gen-vm` recorded beside the backing file (`<vm>-backing.qcow2.image-ref`)
  with the one the settings name, before it touches the keypair, and on a
  difference asks to replace the guest disks. The question defaults to no,
  the only `quick-start` prompt that does, so `--yes` and a run with no
  terminal stop there with nothing removed; `--clean-overlays` is how to
  say yes unattended. A stop leaves the old guests still reachable. It
  refuses outright, removing nothing, while a guest of the stack is running
  or Docker cannot be asked: deleting an overlay under a running QEMU
  leaves the guest on a file with no name. `--clean-overlays` by itself is
  refused under running guests for the same reason, which it was not
  before. A backing file with no record is left alone.
  The copy of the keypair it publishes to `<images>/keys/quickstart_id_rsa`
  is now replaced on a re-fetch too; it used to keep the first image's key
  forever. Every earlier move of the tag left the old disks in place the
  same way; whether the guests then accepted the new key was down to the
  two images.

- **`vm-quickstart.yml` no longer downloads and reinstalls `rdma_exporter`
  on a guest that has it.** The role's install had no guard, so every
  `quick-start test` fetched the tarball from GitHub and replaced the binary
  on every guest, baked in or not. It now records the checksum of the
  tarball it installed in `/usr/local/share/rdma_exporter.sha256` and skips
  both steps when that names the pinned release. The image published as
  `20261117.g80c17f8` has the binary and no record, so a guest made from it
  is still installed to once. The bake of `20261117.g481c892` wrote the
  record, and `quick-start test` against two pulled guests of it skipped
  the download, the install and the record on both.

- **`quick-start test` keeps its per-guest summaries in the stack
  directory,** `<stack-dir>/artifacts`, instead of
  `/var/tmp/quickstart-artifacts-<flavor>`. No flag moved the old path and
  `test` empties it first, so two stacks of one flavor deleted each other's
  summaries.

- **The guest image's size in `quick-start`'s disk warning, `check` and the
  README** is the published image's: about 2 GB to pull and 8.5 GB
  unpacked. `check` said 16 GiB unpacked and the others 2.5 and 9, figures
  for images the fleet no longer pulls.

- **The "Ernic P4 FP8 BW" number now measures the P4 FP8 path.** The step
  had never produced a number: it opened `/dev/ernic-p4`, a root-only node,
  as the guest user, issued an ioctl the driver does not have, and would
  then have timed plain `ib_write_bw` against a program whose table was
  empty. It now runs two programs the golden bake installs.
  `p4_fp8_client` is rocm-ernic's own guest test, built from the pinned
  sources, and loads `fp8_policy.json` and installs the entry that turns a
  two-operand RDMA WRITE into an elementwise fp8 add. `p4_fp8_bench`
  repeats that work request 2000 times at 262144 elements, the most the
  device moves in one operation, and checks every result. The badge is fp8
  result bytes per second in MB/s, one byte an element; the device reads
  twice that in operands. It is measured on guest 1 alone: the reduction is
  compute inside one NIC and nothing crosses the mesh, so the old
  "guest 1 to guest 2" description was wrong as well.
  - `/dev/ernic-p4` stays mode 0600 and root-owned upstream. The golden
    image opens it to a new `ernic-p4` group, mode 0660, through
    `99-ernic-p4.rules`, and adds the baked account, so the benchmark runs
    with no sudo. A member can do what the fleet's `<p4-guest-scope>`
    allows, which for `load` is replace the program and write its tables.
  - The step fails, naming what is missing, on a guest without the module,
    the node, the client, the program or group access to the node. All of
    them come from the golden bake, and `<backing-ref>` now names an image
    baked from it.
  - `ansible/files/p4/fp8_policy.json` is removed. It was a hand copy of
    the program; the guest now carries the one from the pinned sources.

- **The SDXI benchmark no longer dies in `awk`.** Its parser used gawk's
  three-argument `match()` and the job container's awk is mawk, so the step
  ended in `awk: line 1: syntax error at or near ,`. It is POSIX awk now.
  With the benchmark requested, an absent `/dev/sdxi0` or output with no
  MB/s figure above zero fails the step; both used to write an `n/a` badge
  and exit 0. The P4 step follows the same rule. The copies are now timed
  for two seconds rather than twenty iterations, which was about 40 ms and
  swung 30% from run to run.
  - `qemu/stacks/rocm-golden.xml` changed in a comment only, which still
    moves its digest: a `rocm-golden` stack rendered before this warns as
    stale until it is rendered again.
  - `qemu/checks/rocm-golden.sh` asked for several tools with one
    `command -v`, which succeeds when any one of them is found. Each is now
    asserted by itself.

- **A tag moved upstream no longer kills a bake.** The rocm-ernic sources
  come from a clone the collection keeps on the controller and updates with
  `git fetch --tags`; once upstream moved its `nightly` tag, git refused it
  ("would clobber existing tag") and the bake died after 118 tasks over a
  tag it never reads. Before each use the clone is now fetched into, and
  a moved tag is taken with a forced fetch. Nothing is removed: the clone
  is shared by every bake and configure run on the controller, and the
  forced fetch leaves its work tree, branches and uncommitted changes as
  they were. A fetch that fails any other way is reported and the clone
  left alone.

- **`gen-compose` refuses a fleet that names no image for a service it
  renders.** An empty `<qemu-ref>`, `<ernic-ref>` or `<rocjitsu-ref>`, or a
  non-zero `<sdxi-per-vm>` with no `<sdxi-image>`, used to render
  `image: ""` and exit 0, failing only when compose read the stack.

- **The SDXI gate and benchmark run a command the guest has.** The guest
  carries the Python `sdxi-cli`, which has no `bench copy`; the publish gate
  now copies a file through the engine and compares it, and
  `generate-vm-report.sh` times the ioctl copy itself.

- **`qemu-tool down` no longer merges a compose project that merely shares a
  stack's project name.** A stack's project is its directory name, which an
  unrelated project can share. Containers are now grouped by project and
  compose file, so a same-named foreign project is not counted into the fleet, cannot make
  it read as yours or hide it, and is not removed as the fleet's orphans:
  a stack whose project name is shared is torn down without
  `--remove-orphans`.
- **`qemu-tool compose up` pre-creates the data directories the stack really
  mounts.** They are read from the rendered `docker-compose.yml`, so the
  defaults the render supplies for an unset `<prom-data-dir>` or
  `<grafana-data-dir>` — which is what `rocm-golden.xml` has — are created as the
  caller, and so are a rendered stack's with no `--xml`. Docker used to
  create them root-owned and Prometheus and Grafana crash-looped.
- **A per-VM `<vm-filesystem>` list bind-mounts each share.** It rendered one
  mount of the unsplit string, `"/a,/b:/a,/b:ro"`, so no guest's share existed
  in its container.
- **The stale-stack warning no longer suggests rendering another fleet over a
  shipped stack.** `compose --stack NAME` given layers that are not the
  stack's own file points at `gen-compose --output-dir` and `compose
  --stack-dir` instead, and says nothing about a `fleet.xml` the search path
  found.
- **`qemu-tool qcow --list` survives a malformed `fleet.xml` on the search
  path**, with a warning naming it; the guard there caught `Exception`, and
  the strict parser exits.
- `quick-start --flavor` help said mi355x is one guest; it is four.

- **The P4 bandwidth benchmark used one hostname for two networks.**
  `generate-vm-report.sh` SSHed to guest 2 to start the server and then told
  guest 1 to dial that same name over RDMA. It now takes the RDMA address
  separately (`ERNIC_P4_VM2_RDMA_ADDR`) and resolves the IB device name in the
  guest instead of assuming `rocm-rdma-ernic0`.

- **A GitHub token was offered to hosts that are not GitHub.** The playbooks
  set an `Authorization` header as a default on every `uri` call. The
  collection roles already authenticate their own GitHub requests, so the only
  calls the default reached were a localhost metrics check and the kernel
  index fetch, which carried an override to keep the token away from
  kernel.ubuntu.com. The default is removed.

- **`update-initramfs` could be deleted with nothing behind it.** Undoing the
  deferred amdgpu-dkms build removed the no-op stub unconditionally and then
  undiverted only if a diversion existed. The removal is now gated on the
  diversion.

- **`gen-vm` read a fleet XML file and then ignored it.** The fleet XML was
  converted to settings keys and merged as though they were field names, so
  none matched and every value was dropped without a word. A fleet file now
  sets the guest's vCPUs, memory, images directory and backing image.

- **`qemu-tool qcow --xml` raised `AttributeError`**, and `qcow --list` never
  scanned the settings file's images directory because it looked the value up
  under the wrong name. Both work.

- **`tests/test_image_tag_consistency.py` matched nothing.** Its pattern could
  not match the `g` in a stamp such as `20261112.gdca6903`, so every check in
  it passed vacuously.

- **`tests/test_quick_start.py` named two workflows that no longer exist.**

## [v1.7.0] - 2026-11-12

### Added

- **`vfio-user-ernic-2vm`: P4 enabled on both ernic services.** `ERNIC_P4=true`
  and `ERNIC_P4_GUEST_SCOPE=load` are now set on the hub and worker; the
  entrypoints pass `--p4-guest-scope` to `rocm-ernic` when `ERNIC_P4=true`,
  creating `/dev/ernic-p4` in both VMs as the runtime prerequisite for the P4
  benchmark. The DKMS half (`ernic_p4.ko`) comes from the batesste-ci-images
  qcow2 built with `vm-ernic-srq-p4.yml` as a post-playbook.

- **Image tags bumped to `20261110.g05827f9`; new `ubuntu-rocm-sdxi` image
  added.** All container and qcow2 references advance together. The SDXI image
  is now a first-class fleet image referenced in `scale-out.xml` and the
  generated stacks.

### Changed

- **`qemu/env/` renamed to `qemu/xml/`.** Fleet descriptor files now live in
  `qemu/xml/`; generated compose stacks inline all XML-sourced values at
  `gen-compose` time so `docker compose down` requires no `--env-file`. Only
  `CONTAINER_USER` and `CONTAINER_KVM_GID` remain as runtime references.

- **SDXI: source repo changed to `ROCm/rocm-systems`; pin advanced to `3feb585`
  (dma-buf).** `sdxi_guest_source_repo` defaults to the upstream repo;
  `sdxi_guest_source_branch` (default `develop`) lets callers point at
  non-default branches without hardcoding.

### Fixed

- **SDXI: bump pin to `af06f717` (`MODULE_IMPORT_NS` fix).** The prior pin
  failed to build on 7.2.x kernels due to a missing `MODULE_IMPORT_NS`
  declaration.

- **`qemu-tool quick-start` without `--fleet-file` failed with "quickstart.xml
  is missing".** `_packaged_fleet()` still referenced the old `qemu/env/`
  source-checkout path after the env→xml rename; it now correctly looks in
  `qemu/xml/`.

## [v1.6.0] - 2026-11-04

### Added

- **XML fleet config format.** Fleet settings files are now XML (`fleet-example.xml`,
  `scale-out.xml`, `mi355x-node.xml`, `quickstart.xml`, and all overlays). The
  old flat env-format files are removed. `--fleet-file <file.xml>` replaces
  `--env-file` on `gen-vm`, `run-vm`, `gen-compose`, `compose`, and `inspect`.
  A new `fleet_xml.py` module handles parsing; existing tests are updated.

- **`qemu-tool quick-start` WSL2 port-conflict retry.** On WSL2 `socket.bind()`
  succeeds for ports the Windows proxy holds (separate network namespaces), so
  `_port_free()` falsely reports a port as free. `quick-start` now retries
  `docker compose up` with `force_port_remap=True` after any failure, remapping
  to a fresh SSH-port base regardless of what `_port_free()` says. Port numbers
  are baked into the generated YAML at `gen-compose` time, so the stack is
  regenerated inside the remap block after `state.values` is updated.

### Fixed

- **`fix(quick-start)`: wrong XML tag name for `VM_SSH_PORT_BASE`.** `_ENV_TO_XML`
  mapped `VM_SSH_PORT_BASE` to `"vm-ssh-port-base"` but `fleet_xml.py` reads
  `"ssh-port-base"`. The unrecognised tag was silently ignored and the default
  port 2222 was baked in regardless of any remap.

- **MkDocs Material site.** The GitHub Pages site (`docs/`) is now built with
  MkDocs Material (teal primary, deep-orange accent, light/dark mode toggle,
  sidebar nav, search). The old Jekyll/minima setup under `site/` is removed.
  The publish-pages workflow fetches report artifacts into `docs/<dest>/`,
  runs `mkdocs build --strict`, and pushes the built `site/` HTML to
  `gh-pages`. `render-site-perf.py` now emits MkDocs frontmatter.

- **`qemu-tool inspect` reports net/block I/O counters and detects the Docker
  daemon.** Each running container row now shows cumulative Rx/Tx bytes and
  block read/write bytes (from `docker stats --no-stream`). A one-line "Docker
  daemon" row appears at the top of the output when the daemon is reachable.

### Changed

- **`refactor(ansible)`: `amdgpu_firmware` and `netplan_ernic` tasks moved out
  of `lmcache_guest`.** Both tasks now live in their own roles so they can be
  applied outside the LMCache playbook without pulling in the full LMCache
  stack.

### Fixed

- **`fix(lmcache)`: re-enabled `report-for-lmcache` workflow.** The lane was
  accidentally disabled; it now runs again and publishes the LMCache report
  artifact.

### Chores

- **`chore(deps)`: bump `sbates130272.batesste` to 3.2.1.**

- **`chore(grafana)`: remove LMCache panels from MI355X dashboards.** The MI355X
  stack does not run LMCache; the stale panels caused misleading empty charts.

## [v1.5.0] - 2026-11-03

### Added

- **Backing image tag tracking in `gen-vm` and `quick-start`.** A sidecar
  file (`<vm>-backing.qcow2.image-ref`) records the tag last used to pull the
  backing image. On the next run, if the tag in the settings file differs,
  the backing is re-pulled and stale overlays are deleted automatically. The
  same pattern applies to the guest keypair. Previously a tag bump in an env
  file had no effect until the backing file was deleted by hand.

- **`--clean-overlays` on `qemu-tool quick-start`.** Deletes the guest overlay
  and NVMe qcow2 files before `make_overlays` runs, so the guests boot from a
  fresh overlay of the backing image. The backing file is kept.

- **`--rdma-duration SECONDS` and `--nvme-duration SECONDS` on `quick-start`.**
  Run `ib_send_bw` for the given number of seconds (instead of the default 1000
  iterations) and each `fio` NVMe pass for the given duration. Useful for
  longer soak tests.

- **NVMe I/O test added to `fleet-quickstart.yml`.** Sequential fio write then
  read on `/dev/nvme0n1` (direct I/O, 128K blocks, `--nvme-duration` seconds,
  default 10 each). Bandwidth reported per guest and included in the artifact
  markdown table. `qemu-tool quick-start` prints a summary line per VM after
  the test.

- **Ethernet connectivity added to `vfio-user-ernic-2vm`.** The 2-VM stack was
  missing the `tapsetup` sidecars and shared `l2` bridge network that the
  scale-out stack has had since d2d9d62 (2 Oct 2026). Without them the ernic
  TCP mesh carries only RDMA payload, ARP goes unanswered, and `ib_send_bw`
  cannot complete its out-of-band exchange. Added: `tapsetup/` directory,
  `tapsetup-hub`/`tapsetup-worker` sidecar services, `l2` bridge network,
  `/dev/net/tun` on both ernic services, `-T tap0` entrypoints with a wait
  loop, `ERNIC_TCP_GUEST_GIDS` per ernic, and `/proc/net/tcp` healthchecks.

- **`vm-ernic-srq-p4.yml` installs `udev/99-rocm-ernic.rules` and
  `rocm-ernic-netcfg.sh`.** The udev rule gives the emulated NIC a stable
  `rocm-ernic<n>` name. The netcfg script (rendered from the
  `ernic_fleet_guest` role template with role defaults) assigns the NIC its IP
  at boot, deriving the index from the MAC so one image serves every guest. A
  guard was added to the template for last-octet overflow (`10 + n > 254`).

- **Image tag consistency CI check.** `qemu-minimal-image-tag-consistency.yml`
  runs on every PR and fails if any `batesste-ci-images` tag in
  `.github/workflows/` carries a different stamp than `qemu/xml/quickstart`,
  or if the env files themselves disagree.

- **Container logs wired into Alloy → Loki → Grafana.** A "Logs (Alloy →
  Loki)" section in the quickstart dashboard shows stdout/stderr from every
  compose-managed container, shipped by Alloy via the Docker socket.

- **`quick-start logs -f` / `--follow`.** Passes `-f` to `docker compose logs`
  and excludes the `alloy` service (which generates continuous access-log noise
  from its Docker socket polling).

- **`qemu-tool qcow` subcommand for overlay management.** Lists all qcow2
  images found across the system path, `$XDG_DATA_HOME`, and `$VM_IMAGES_DIR`,
  with columns for size, backing file, delta, age, and NVMe scratch images.
  `--clean` removes overlay-only images (backing files are exempt). The state
  check (`--state`) reports whether each overlay is consistent with its backing
  file. A man page section covering all options is included.

- **`vm-ernic-p4.yml` playbook for baking the P4 ionic stack into a guest.**
  Follows the order required by `docs/p4.rst` (added in rocm-ernic `c828f99`):
  `ernic_guest_setup` with `patches/p4` first (registers the aux device), then
  `ernic_p4_dkms` to build `ernic_p4.ko`. Verifies `ionic_adminq_post_wait` is
  exported. Writes `/etc/ionic-p4.json` stamp. Cleans build trees. No module
  reload (image-build time, no device attached).

- **`--cpu-phys-bits N` on run-vm, `VM_CPU_PHYS_BITS` in env files, and
  `cpu_phys_bits` VMConfig field.** When set, `run_vm.py` emits
  `-cpu EPYC,phys-bits=N` and gen-compose passes `--cpu-phys-bits` in the
  generated `run-vm` command. Required alongside `VM_PCI_HOLE64_SIZE` when
  the 64-bit PCI hole needs to exceed the EPYC default of 40 bits (1 TiB).
  `qemu/xml/mi355x-node` sets it to 41, raising the ceiling to 2 TiB.

- **`/etc/motd.d/qemu-minimal` installed on rocjitsu guest images.** Shown on
  every SSH login via PAM. Templated with hostname, kernel version and ROCm
  prefix; explains why `hsa-snoop` and `gpuagent` are disabled so a user who
  re-enables either understands the risk (emulated GPU lockup).

### Changed

- **Prometheus, Loki and LMCache coordinator ports removed from host network.**
  Generated stacks (`vfio-user-ernic-rocjitsu-scale-out`, `vfio-user-mi355x-node`)
  no longer publish `9090`, `3100` or the LMCache coordinator port to the host.
  Only VM SSH ports and Grafana (`3000` by default, overridable via `GRAFANA_PORT`)
  remain mapped. Internal-to-stack traffic goes over the compose network without
  any host port exposure. This eliminates VS Code port-forwarding conflicts on
  the Prometheus and Loki ports.

- **`dockerapi` socket proxy removed; Alloy mounts `/var/run/docker.sock`
  directly.** The haproxy proxy's access log produced ~10 lines per container
  every 5 s, flooding `quick-start logs` output. Alloy runs with `cap_drop:
  ALL` and `no-new-privileges`; the socket is the accepted tradeoff in a lab
  stack. The Alloy container discovery keep rule was also fixed: it previously
  used `sys.env("COMPOSE_PROJECT_NAME")`, which is not set inside the Alloy
  container, so the empty-string regex matched nothing and no logs were
  shipped. Changed to `.+` (keep all compose-managed containers, drop bare
  Docker containers like buildx whose old log entries Loki would reject).

- **GPU panels in the quickstart Grafana dashboard replaced with node_exporter
  textfile metrics.** `amdgpu-exporter` is disabled on emulated gfx1250.
  `fleet-quickstart.yml` now installs a small metrics script and systemd timer
  that write `amdgpu_kfd_present` and `amdgpu_devices_total` to the node
  exporter textfile directory. The `rocm-ernic0` panel was changed to match
  by MAC prefix (`72:6f:63:6d:.*`) rather than interface name, so it shows
  green even when the udev rename has not fired.

- **`fleet-quickstart.yml` quickstart play simplified for current images.**
  Removed: ionic-exclude initramfs hook + `update-initramfs` + guest reboot
  (the `20261030.gadc94af` image has a clean initramfs); `gpuagent` /
  `amd-metrics-exporter` stop/disable tasks (neither package is installed).
  Added: udev rules install (`udev/99-rocm-ernic.rules`); ernic Ethernet
  address assignment via MAC prefix; `prometheus-node-exporter` install;
  ZScaler CA cert install from `AMD_CERT` host env var (no-op on non-AMD
  hosts). The ionic modprobe task now loads `ionic` and `ionic_rdma`
  sequentially, checks srcversion to detect a stale initramfs-loaded ionic,
  and reloads the DKMS version if they differ.

- **rocm-ernic collection and source pins advanced to `61b934a`.** The
  collection `version:` in `ansible/requirements.yml` and `ernic_source_pin`
  in `ansible/playbooks/vars/ernic-pins.yml` were already mismatched
  (`31d3114` vs `3fb74d1`) before this bump; both are now equal and at the
  new HEAD. `ionic_kernel_pin` advanced from `v7.2.4` to `v7.2.6` to match
  `IONIC_KERNEL_REF` in the collection's `cmake/ErnicKernelModule.cmake`;
  `driver_ionic.yml`'s major.minor check had allowed the gap to go unnoticed.

- **hsa-snoop bumped from 1.1.1 to 1.3.0** in `vm-rocjitsu.yml`.

- **`gpuagent` disabled at image-bake time** on rocjitsu guests.
  `amdsmi` returns `AMDSMI_STATUS_NOT_SUPPORTED` for temperature/clock/
  utilisation on the emulated gfx1250, causing `gpuagent` to assertion-fail
  and wedge `/dev/kfd` for subsequent openers (symptom: `-EBUSY` with no
  mention of gpuagent). Previously only disabled in `fleet-quickstart.yml`
  before the GPU test; now baked off so a fresh boot is clean.

- **`quickstart-boot` CI lane renamed from `pr-quickstart-boot`.** The `pr-`
  prefix was misleading — the lane is identified by what it does, not when
  it triggers. Workflow file, badge, AGENTS.md and comments in three other
  workflows updated.

- **Every container in every stack now runs as the caller, with no
  capabilities.** Before this, all six stacks ran every service as uid 0 with
  Docker's full default capability set. `CONTAINER_USER` existed to fix that
  and was opt-in, which in practice meant root: the value cannot be committed
  (it differs per host, and `gen-compose --check` compares the rendered stack
  byte for byte), so "put it in an overlay" was the only on-ramp and two
  committed overlays took it, both pinning one operator's ids.

  What the render carries is a *reference*, not a value, and that is exactly
  what makes it safe to emit unconditionally — the stack stays
  machine-independent either way. `qemu-tool compose` and `qemu-tool
  quick-start` answer it from your own `uid:gid`, and `CONTAINER_KVM_GID` from
  the gid that owns `/dev/kvm`, following the same precedence compose itself
  uses: the environment first, then the `--env-file` layers, and only an unset
  key filled in. Set `CONTAINER_USER` now only to pin a *different* identity,
  including `0:0` to go back to root deliberately.

  A plain `docker compose up` has no caller to ask and refuses with `required
  variable CONTAINER_USER is missing a value`. That is deliberate: the cheap
  alternative `${CONTAINER_USER:-}` interpolates to empty, `user: ":"` is not
  an error to Docker, and the fleet runs as root with one warning line as the
  evidence.

  Three services are exempt and say so in the render. `tapsetup-N` cannot take
  a uid at all — Docker sets no ambient capabilities, so a non-root uid holds
  no effective `NET_ADMIN` — but it dropped from Docker's thirteen defaults
  plus `NET_ADMIN` to `NET_ADMIN` alone on a read-only rootfs. `dockerapi`
  holds the host socket. The two stats exporters keep `65534`.

- **`cap_drop: [ALL]` and `no-new-privileges` on everything**, independently of
  who it runs as. A uid is not a capability set: a container can be uid 1000
  and still hold `NET_RAW`.

- **Alloy no longer holds the Docker socket.** `:ro` on a socket mount
  restricts the inode, not the API behind it — anything that can connect to
  `/var/run/docker.sock` can create a privileged container and own the host —
  so the stack's log collector, which parses untrusted container log content,
  held a root credential. A new `dockerapi` service (haproxy, path allowlist,
  `POST=0`) sits in front of it and Alloy reaches the daemon through
  `DOCKER_HOST` over the fleet network. The proxy publishes no port. This
  shrinks the root-equivalent container from a log pipeline to a proxy whose
  whole job is saying no; it does not remove it, because anything speaking to
  the daemon needs the socket.

- **The in-guest MP server unit dropped `seccomp=unconfined`.** It was the one
  relaxation in the fleet with no comment justifying it. Docker's default
  profile allows every syscall the ROCm runtime and the ionic verbs path use;
  it blocks the long tail. Now `lmcache_guest_seccomp_unconfined`, default
  false, beside `--cap-drop ALL` and `--security-opt no-new-privileges`.
  `--network host` and `--ipc host` stay — the first is required for P2P.

- **`qemu-tool compose up` creates the metrics data directories as you** and
  warns about artifacts an earlier root-era run left behind. Docker creates a
  missing bind-mount source root-owned, and the service that then cannot write
  it is what reports the problem, several minutes and one stack trace later.
  The one case it cannot fix is a `<vm>-nvmeN.qcow2` from a root run: 0644
  root-owned, and QEMU opens a drive read-write, so the guest does not boot at
  all rather than merely owning the wrong file.

### Fixed

- **`ionic_rdma` symbol-mismatch logging added before the IB device check** in
  `fleet-quickstart.yml`. The modprobe task now logs kernel version, whether
  the DKMS `ionic_rdma` module file exists for the running kernel, and the
  `modprobe` output. Root cause (initramfs carrying stale in-tree `ionic`) is
  fixed in `batesste-ci-images`, not here.

- **"Find the IB device" retry window reverted to 30 × 2s.** A prior commit
  doubled it to 60 × 2s to cover `ionic_rdma` initialisation delays, but the
  real failure is an initramfs symbol mismatch that retries cannot resolve.

- **`compose down`/`stop` enable every profile and report survivors.** A fleet
  was found with three profile-gated containers still running 41 hours after a
  `down --remove-orphans` that completed successfully. The obvious explanation
  — that profiles are filtered out of `down` — was tested and is false on
  compose v5.3.1, so the cause is not established; `--profile "*"` is
  belt-and-braces and the survivor warning is the part that catches this
  whatever causes it. A teardown that exits 0 while its own project still has
  running containers now names them. It never changes the exit status.

- **An uncreatable metrics data directory says what to run.** The default
  `/var/lib/qemu-tool` is root-owned on every host that ever ran this as root,
  so `Warning: could not create LOKI_DATA_DIR ...: Permission denied` fires for
  an operator doing nothing wrong and left them to work out the remedy. It now
  prints the `sudo mkdir -p ... && sudo chown` that fixes it, and still
  degrades rather than failing — the service may not be in the profiles being
  started.

- **`run-vm` puts `net.ipv4.ip_forward` back.** The TAP path set it
  unconditionally with no matching restore, so running one VM once left the
  host forwarding packets forever. It is now set only if it was off, and
  restored on teardown only when no other `qemu-br*` bridge is left — a second
  `run-vm` that found it already on will not have recorded it, and switching it
  off under them would break a running guest's networking.

- **`tests/test_lmcache_unit_render.py` rendered a unit nobody runs.** It built
  its own Jinja environment without `trim_blocks`, which Ansible's `template`
  module defaults to on. Without it a `{% for %}` over an empty list leaves a
  blank line, and a blank line inside `ExecStart`'s backslash continuation
  terminates it — systemd reports `Missing '=', ignoring line` and the
  container starts with some of its arguments. The real render was fine; the
  test's was broken, which is the forgiving direction and so went unnoticed.
  There is now a test that the continuation is unbroken.

### Added

- **`qemu-tool down`**, which gracefully shuts down guests via the QEMU guest
  agent and, optionally, tears down the containing stack or all owned stacks.
  `sudo qemu-tool down --all` takes every stack on the system regardless of
  owner.

  Both of its questions are answered from what compose records on each
  container rather than guessed. A stack is identified by its compose file —
  the `gen-compose` provenance header, or one of the directories this tool
  ships — and never by service name, because `qemu-1` is a name anyone might
  use and this removes containers. It is *yours* if any of its containers runs
  as your uid, which is what `CONTAINER_USER` put there.

  A stack started before that change has every container as root and so reads
  as root's to a non-root caller; those are listed as skipped, with the reason,
  rather than passed over in silence. The teardown pins the project with an
  explicit `-p`, which the stack-directory discovery order does not guarantee.

- **`run-vm` refuses, by name, when a disk or its directory is not writable
  by the user it runs as.** This is where the root-era migration lands, and
  both ways it landed were unhelpful. QEMU opens a drive read-write even for
  a guest that only reads it, so a 0644 root-owned qcow2 did not degrade --
  the guest did not boot, and QEMU's own `Could not open '<path>': Permission
  denied` named neither the owner nor why it changed. An unwritable images
  directory failed later and elsewhere, as a `CalledProcessError` traceback
  from `qemu-img`.

  The message names the file, its owner (uid *and* name, since one of them
  is always the one you can search for), and a fix that works: `rm` for an
  NVMe drive, which is scratch and recreated; `chown` for a boot disk;
  `chmod` when the file is already yours and only the mode denies write.
  That last distinction matters -- the obvious wording produced "owned by
  uid 1000, not read-write for uid 1000", which reads like a contradiction
  and sends you to the wrong command.

- **`qemu-tool inspect` reports each GPU's PCIe BARs**, indented under its row:

  ```
  GPU:       gfx1250 (emulated, rocjitsu-1.sock)
               BAR0 256 MiB (64-bit prefetchable)
  GPU:       gfx908 (passthrough, 63:00.0)
               BAR0 32 GiB (64-bit prefetchable)
  ```

  BAR0 is the VRAM aperture, which is the figure that decides whether a device
  can be the target of a peer-to-peer DMA. Two sources, because there is no
  single one: a passthrough GPU's BARs are read from the host's own sysfs and
  need no agent, while an emulated one's come from the guest — reached through
  the KFD node's `location_id`, since the agent has no readdir and rocjitsu's
  config lives inside a container `inspect` cannot reach.

  The three silent ways to misparse a sysfs `resource` file are each pinned by
  a test against a verbatim MI100 fixture: inclusive bounds (size is
  `end - start + 1`), 64-bit BARs occupying two slots with the upper reading as
  zeros, and only the first six lines being BARs at all.

- **`qemu-tool check`**, one command that asks every host question the
  stacks depend on and prints a line per answer: tools on PATH, the Docker
  daemon and your access to it, KVM (the ioctl, not just the node),
  `/dev/net/tun`, the uid the containers will run as, which settings file is
  in force, the vCPU budget against `nproc`, and whether `VM_IMAGES_DIR` has
  room and is owned by you. Read-only, no `sudo`, writes nothing — safe on a
  host you have not decided to use yet.

  Every failure it reports has been seen in the wild, and most present
  somewhere other than where they are caused: a missing kvm group looks like
  slow guests, an absent `/dev/net/tun` looks like an RDMA failure, a
  `CONTAINER_USER` typo looks like a stack that will not start for reasons the
  error does not name. `FAIL` exits 1; `warn` does not, because a checker that
  failed on a merely tight host would get disabled in whatever runs it.

  It is the same code `quick-start` runs in its preflight, not a copy —
  `quick_start` imports the checks from it, and the test asserts identity
  rather than equality so a second copy that agrees today still fails.


- **`qemu-tool quick-start`**, one command that brings up two guests sized for
  whatever machine it was run on. Each gets an emulated gfx1250, an emulated
  NVMe and an emulated rocm-ernic RDMA NIC; Prometheus and Grafana come up
  beside them; then a GPU test runs on each guest and an RDMA test across
  them, and the NIC's own byte counter is checked to have moved.

  The sizing is the point. `VM_VCPUS`, `VM_VMEM` and `VM_SHM_SIZE` are derived
  from `nproc` and `MemTotal` and written to an overlay beside the stack, so a
  run on a small host does not look like a settings change in the diff. The
  floors are not preferences — below 4 vCPU `ionic_rdma` never probes, and the
  only symptom is a line in a guest log nobody is reading. There is a ceiling
  too, at 8: vCPU the guest cannot use is vCPU that makes the mesh manager
  slip its untunable 20 s heartbeat and evict live nodes.

  It asks rather than assuming, and tells you what it is about to do before it
  does it — the plan, the images directory and the disk it needs. An
  unwritable `/var/lib/qemu-tool/images` is a question up front instead of a
  failure three minutes into a 17 GB pull; a busy 9090 or 3000 is moved rather
  than discovered at `up`; a missing `docker`, `oras` or `ansible-playbook` is
  named with the command that installs it. Every prompt takes its default
  answer when stdin is not a terminal, so nothing hangs in a script, and the
  answer it took is printed either way.

  Prometheus and Grafana write to directories beside the generated stack
  rather than to their defaults under `/var/lib/qemu-tool`. The defaults need
  root to create and then a chown to uid 65534 and 472 respectively; this
  needs neither, and puts the TSDB where somebody would think to look for it.

  When it finishes it prints how to get in — `qemu-tool ssh quickstart-1`,
  which resolves the port, the account and the key, and the plain `ssh` line
  spelled out beside it — and where to watch it.

- **A PR-time boot check for the quickstart**, `quickstart-boot`. The
  daily report lane runs on push to main and on a cron, so a broken quickstart
  was found the morning after the merge; `Gen Compose Check` renders the
  settings file on every PR but starts nothing. This boots one guest from the
  `-slim` image — 0.75 GB against the fat image's 2.52 GB at the same stamp —
  and asserts the emulated NIC is present by its full `1dd8:1002` +
  `1dd8:5400` tuple and that `ibv_devinfo` reports `PORT_ACTIVE`. One guest,
  not two, because the 4 vCPU floor is real and two of them on a 4-core runner
  is 2x oversubscribed against a 20 s heartbeat that is not tunable; a daily
  report can absorb that flake and a merge gate cannot. The slim image is
  pinned through an overlay, leaving `qemu/xml/quickstart` alone: slim has no
  compiler, so the GPU test cannot build there and stays in the daily lane.

- **`qemu-tool ssh <vm>`**, which reaches a guest through exactly the
  resolution `inspect` prints: `records()` is factored out of `inspect.run()`
  so the two cannot disagree. The username comes from the image's own sidecar
  and an `-i` only when the guest names a key whose private half is on this
  host; when it does not, no identity is offered -- that only buys a refusal --
  and a note says why *before* the password prompt, because an unexplained
  prompt reads as a broken VM rather than a missing key. Host-key checking is
  off by default: guests built from one backing image share a host key and the
  fleet reuses localhost ports, so strict checking fails as a matter of course
  and `known_hosts` entries would poison the next fleet. `--strict-host-key`
  restores it. It `execvp`s, so ssh gets the real tty and the caller sees ssh's
  own exit status.

- **`qemu-tool inspect <vm>` takes the VM positionally**, alongside
  `--vm-name`. Naming it both ways with different values is an error rather
  than a precedence rule nobody can remember.

- **`qemu/xml/overlay-dense`**, a 32-VM fleet with two GPUs, two ernics and
  eight NVMe per guest on the sbates-fork QEMU, for exercising
  `ERNIC_PER_VM`/`ROCJITSU_PER_VM` at the 64-node mesh cap.

- **A report lane for the MI355X node shape**, published at
  `/mi355x/` on the site. `gen-compose --check` already proves the committed
  render is byte-identical, and that says nothing about the tree the guest
  enumerates — a flat PCIe tree boots exactly as happily as a switched one
  and nothing in the guest complains. So the lane boots a node and publishes
  its `lspci -tv`, alongside the bound GPU count, the RDMA devices, the NVMe
  and what `inspect` reports about the live guest.

  It runs `scripts/mi355x-node.sh`, the script the stack's README names, for
  the reason report-for-quickstart runs `qemu-tool quick-start`: a documented
  path that nothing executes rots.

  **One VM where the lab stack is four**, via the committed
  `qemu/xml/overlay-mi355x-ci` — a runner has 4 cores against the stack's 32.
  The overlay reduces the fleet and the guest's memory and *nothing* about
  the topology: `ERNIC_PER_VM`, `ROCJITSU_PER_VM` and `VM_PCIE_SWITCH_WIDTH`
  keep their golden values, because a lane that quietly halved them would
  publish a green report about a shape nobody runs. The corollary is stated
  in the report itself: with one guest there is no second node, so its RDMA
  figure is a **loopback** run that proves the verbs, never the mesh.

- **`VM_NVME=2` on the MI355X stack.** It had none, where scale-out and
  quickstart each take one, so `inspect` reported no storage on a node shape
  meant to resemble a real one. Two rather than one is the smallest count
  that is visibly a *set*: anything that enumerates drives, stripes across
  them or picks one by index behaves differently at two, and at one those
  paths are never taken.

- **An MI355X-shaped PCIe topology stack.** `vfio-user-mi355x-node` gives each
  VM one EPYC socket, 8 gfx1250 GPUs, 8 ernic NICs and 8 PCIe switches, with
  one NIC and one GPU below each switch and each switch on its own root port.
  Every other stack here hangs one NIC and one GPU flat off the root complex,
  so there was nothing to exercise software that reads the PCIe tree — ROCm
  topology detection, affinity heuristics, P2P path selection — against.

  `run-vm` grows `--vfio-user-switch-width N`, which groups `--vfio-userdev`
  into `x3130-upstream`/`xio3130-downstream` switches N at a time in the order
  given; `gen-compose` round-robins the NIC and GPU socket lists so each
  switch gets one of each. Two things that are easy to lose and silently
  break the result: `hotplug=off` on all 24 ports, without which their
  hotplug MMIO reservations exhaust the 32-bit hole and the guest fails BAR
  assignment for devices already present, and `--pci-hole64-size`, without
  which eight GPUs' BARs do not fit. The hole is bounded by the CPU's
  physical address width — `-cpu EPYC` gives 40 bits, and QEMU 10.2.1 accepts
  512G but refuses 1T outright.

  `gen-compose` grows `ERNIC_PER_VM`/`ROCJITSU_PER_VM`. Both default to 1, so
  the committed scale-out stack regenerates byte-identical. Above 1, per-NIC
  identity (MAC, guest IP, GID, fleet address) is keyed on a global NIC
  ordinal rather than the VM index, and the mesh registration chain
  serialises across VM boundaries. **Each ernic is its own mesh node**, so 8
  per VM caps the fleet near 4 VMs rather than 40 — the ceiling check now
  counts nodes and names the product, because `VM_COUNT` is not the number
  that is too large.

- **`run-vm --cpu-sockets N`.** Bare `-smp cpus=N` leaves QEMU to infer
  `sockets=N, cores=1`, so every guest this repo has booted reports N
  single-core EPYC sockets rather than one CPU. Off by default; the MI355X
  stack sets 1.

- **A playbook that bakes the ionic SRQ stack into a guest image**,
  `ansible/playbooks/vm-ernic-srq.yml`. Stock v7.2.4 has no SRQ in
  `drivers/infiniband/hw/ionic`, and no rdma-core release — nor master — has
  `create_srq` in `providers/ionic`, so a guest built from either reports
  `max_srq = 0`. UCX then declines `rc_verbs` and offers only `ud_verbs`: no
  one-sided RDMA. Measured, NIXL at **0.064 GB/s** against MORI_IO's
  **0.355** at 1 MiB on a device where `ib_write_bw` reaches **594 MB/s**,
  and nothing in that failure names SRQ.

  rocm-ernic already carries both halves — `patches/srq` for the kernel
  driver, `patches/rdma-core` for the provider — and this repo already pins
  that collection. What was missing was a way to apply them to an **image**
  rather than to a running fleet: `srq_driver.yml` does the kernel half only,
  inside `lmcache_guest`, because the provider that creates the SRQ there
  lives in a container.

  Three things differ from the fleet path, each only sensible at build time:
  no module reload (nothing is attached to reload for, and `rmmod ionic` on
  the emulated device can hang on a DSR timeout and take the build with it);
  the kernel pin is asserted rather than warned about; and the artefact is
  checked with `nm` rather than `strings`, because `strings ionic_rdma.ko |
  grep -i srq` returns a dozen BTF hits on a module with no SRQ support and
  zero on a build without BTF — a difference that is not there.

  Both halves or neither: with only the kernel one the device advertises an
  SRQ and `ibv_create_srq()` returns `EOPNOTSUPP`, which is a more confusing
  guest than one that never claimed to do SRQ. It is deliberately not run
  from `gen-vm --ansible-playbook`, which happens before a consumer installs
  its pinned kernel.

- **SRQ detection is checked on every PR**, in `tests/test_srq_detection.py`,
  44 ms. The capability itself needs a booted guest, so these cover what
  fails silently instead: the detection pipeline is lifted out of
  `srq_driver.yml` *by pattern* and run against real `ibv_devinfo` shapes, so
  editing the role without editing the test fails here; and
  `ernic_srq_dkms_reload` is asserted on, because upstream defaults it false,
  which installs the modules while the running kernel keeps the old ones —
  indistinguishable from never building, since `max_srq` stays 0. Before
  this, SRQ was exercised only by `report-for-lmcache`: weekly, behind an
  11 GB container build, and red at the time.

- **`qemu-tool man`, because only the `.deb` ever put the page on
  `MANPATH`.** The manual ships as package data in the wheel, and neither
  pipx nor uv has any mechanism for installing a man page — measured, not
  assumed: `uv tool install ./qemu` leaves it at
  `…/site-packages/qemu_tool/man/qemu-tool.1` with no `share/man` anywhere.
  So every non-Debian install carried a manual nothing could read.
  `qemu-tool man` hands that bundled file to `man(1)` directly, and
  `qemu-tool man --path` prints its location.

- **The manual page is now checked against argparse.** It had drifted exactly
  as unread prose does: `inspect` and `lmcache-stats` were missing from the
  SYNOPSIS and had no OPTIONS section at all, `list --summary` — the largest
  addition of this release — was not mentioned anywhere, and `--mgmt-tap`,
  `--vfio-user-root-port` and `--vm2-name` had never been written up. All are
  documented now, and `tests/test_man_page.py` asserts that every subcommand
  appears in the SYNOPSIS, has an OPTIONS section, and has every long option
  documented. It caught `qemu-tool man` itself while that command was being
  added.

- **`qemu-tool compose` remembers the stack.** From inside a directory
  rendered by `gen-compose --output-dir`, `qemu-tool compose ps` now works
  with no flags at all, the way `docker compose` works beside a
  `compose.yaml`. The memory was already on disk: every generated
  `docker-compose.yml` has always recorded its env layers in its provenance
  header, and until now nothing but a unit test read them back, so each
  invocation had to repeat the directory and both layers — which is the only
  reason a wrapper script existed.

  The stack directory is found by `--stack-dir`, then `$QEMU_TOOL_STACK`
  (the same shape as `$QEMU_TOOL_ENV`, so a fleet is selected once per
  shell), then the current directory if it is itself a rendered stack.
  Recognition is the provenance header, not the file name, so an unrelated
  docker project is never adopted, and there is deliberately **no walk-up**:
  `docker compose` can walk up because what it finds is what it runs, whereas
  here a walk-up from inside the checkout reaches `qemu/compose/<default>/`
  and would drive the committed 8-VM stack under the name of a 32-VM fleet —
  the exact silent substitution `--stack-dir` was added to prevent.

  Recorded layers are resolved as typed: absolute as themselves, relative
  against the stack directory and then the cwd. A layer that is at neither,
  or a generated stack whose header names no layers, is an error naming the
  path and where it was looked for. It never falls back to the ambient env
  search path, because that is how a 32-VM YAML gets driven by an 8-VM
  `qemu/.env`.

  The staleness check matters more, not less, now that the inputs need not be
  typed, so it still re-hashes the layers' current bytes — adopting the
  recorded names is not taken as satisfying the recorded digest. It also now
  distinguishes the two faults: content drift ("generated from a different
  version of …") from being handed layers that are not the ones the stack was
  rendered from ("was rendered from A, B; you passed A, C").

  Not absorbed, deliberately: `compose` does not regenerate and does not edit
  settings files (resizing a fleet stays an explicit `VM_COUNT` edit plus
  `gen-compose --output-dir`; a tool that rewrote `VM_COUNT` as a side effect
  of `up` could write it into the tracked `qemu/xml/scale-out` and break
  `Gen Compose Check` from a command that looks like a start), and it is not
  a command runner — a whole fleet is `ansible -i <stack>/fleet-inventory.yml
  fleet`, which `gen-compose` already renders, and one guest is the `ssh`
  command `inspect` already prints. See the README and the man page.

  `Gen Compose Check` renders a 3-VM stack to a scratch directory and runs
  `qemu-tool compose config` inside it with no flags. The assertion is on the
  project name — which `docker compose` derives from the working directory —
  and on the service list, not on the exit status: resolving to the wrong
  stack also exits 0, and that is the failure worth catching. A second run
  one directory up asserts the stack is *not* adopted from outside it.

- **`qemu-tool list --summary`** — a per-fleet aggregate of the same bytes
  `list` already prints, plus a measured load picture across CPU, memory,
  storage, the RDMA mesh, GPUs and logged-in users. VMs are grouped by Docker
  Compose project, so two stacks on one node stay two fleets.

  Four sections: a header roll-call (`qemu 32/32 ernic 32/32 rocjitsu 32/32
  infra 1/3`), `HEADROOM` (how many more VMs fit by each ceiling and which one
  binds), `LOAD`, and `OUTLIERS`. The headroom ceilings are the measured walls
  this repo records rather than nominal limits: the mesh stops registering at
  about 40 nodes (issue 17, *not* the 64-node payload cap) and vCPU is budgeted
  at `nproc` plus 25% (issue 14). On the 32-VM fleet the mesh binds at +8 VMs
  while vCPU still shows +28, which is the point of printing all four.

  Several numbers are deliberately not the obvious ones:

  - CPU is split by service class, because the ernic mesh sidecars burn as much
    host CPU as the VMs they serve — a summary reporting only QEMU understates
    the fleet's cost on the node by over 2x.
  - Guest RAM resident is cgroup `memory.stat` **shmem**, not `anon`. Guest RAM
    is a `memory-backend-memfd` with `share=on`, so anon across 32 qemu
    containers is 2.0 GiB against 45.5 GiB of shmem — anon is 20x low.
  - Ethernet is the **tx** sum only. The `l2` bridge floods every frame to every
    guest, so summing rx counts the same ~1 MB once per guest and reports 31 MB
    of traffic on a fleet that offered 1.
  - Disk is the **host** figure. Asking the guests gives 301 GiB used across 32
    guests against the 26.7 GiB this node holds, because every guest counts the
    whole shared backing file as its own. Both are right; only one decides
    whether another VM fits.
  - GPUs are reported as count and gfx target with *utilisation not measurable*
    spelled out. rocjitsu exposes no stats interface at all and these guests
    have no amdgpu, so a busy% would be a number nobody could falsify.

  Every collector has a defined unavailable state and renders it rather than a
  zero, including the unknown bucket for guests whose agent could not answer:
  an idle fleet and a fleet whose stats files could not be read must not look
  the same. An ernic instance whose stats file is caught mid-rewrite shrinks
  the denominator (`31/32 ernic stats read`) instead of contributing a zero.

  `--no-guests` drops the one collector that contacts a guest; the users line
  then reads `not collected`. Measured on the live 32-VM fleet: 7.0 s with
  guests, 6.9 s without, of which 5 s is the sample window, which cannot shrink
  below ~2 s because the ernic servers rewrite their stats at 1 Hz. `docker
  stats` is used nowhere — it costs 4.2 s for 100 containers against 45 ms for
  the same figures out of cgroup v2 sysfs. Plain `list` is unchanged and still
  never opens a guest socket.

  `--summary --json` emits one object whatever the VM count — deliberately not
  `inspect --json`'s shape, which is a dict for one VM and a list for many —
  carrying `sampled_seconds`, a `source` per metric group and units in the key
  names.

- `qemu-tool list --json` gains an `image` field on each `nvme` entry: the
  scratch qcow2 backing an emulated controller, or null for a passed-through
  one, which has no host-side image at all. Those images carry the bulk of a
  fleet's virtual size (1 TiB each against the root overlay's 512 GiB) and were
  parsed out of `argv` and discarded.

- **An `NVME` column on `qemu-tool list`.** Every NVMe attached to a VM,
  emulated or passed through, from the same per-PID `argv` parse the GPU, RDMA
  and VFIO-USER columns already come from. Repeats collapse (`emul*2`), and a
  VM with none prints `-`.

  The column says which address space it is quoting, because the two are not
  interchangeable and a BDF alone does not say which one it is. A passthrough
  entry is a **host** BDF — `-device vfio-pci,host=0000:03:00.0` names a
  device on this machine — so it is printed labelled, as `host:03:00.0`.
  Since a GPU and a NIC are passed through by exactly that same argument, the
  class is read from `/sys/bus/pci/devices/<bdf>/class` and only `0x0108xx`
  is claimed as NVMe; a BDF this host has no sysfs entry for keeps a trailing
  `?` rather than being dropped, so an unverified entry is visible but never
  mistaken for a confirmed one.

  An emulated NVMe prints its **guest** BDF, `00:05.0`, but only where the VM
  has a QMP monitor to ask: `run-vm` emits `-device nvme,...` with no `addr=`,
  so QEMU assigns the slot at realize time and the guest address is simply not
  on the command line. With `--qmp-socket` the entry is upgraded from
  `query-pci` (proxied with `docker exec` for a containerised VM, since the
  socket lives in the container's filesystem namespace); without one it reads
  `emul`. `--json` gains an `nvme` array carrying the canonical BDF, the kind,
  and whether the address came from `argv` or `qmp`.

- **CI assertions on what `list` and `inspect` report about a live guest.**
  `scripts/check-vm-devices.sh` takes a running VM's name and demands the
  positive value for every field the device reporting produces: the `NVME`
  column is not `-`, `inspect` names a block device on the `nvme` bus with a
  non-zero capacity and a resolved origin, the GPU names a gfx version and an
  origin, the SSH key is the one the guest's own `authorized_keys` carries
  (`ssh_key_source == "guest"`, accepted, found locally) rather than the
  configured default labelled unverified, and `Login` names the expected user.

  Positive values rather than exit status, because every one of these fields
  degrades to a plausible-looking placeholder — `-`, a missing line,
  `configured default, unverified`, `unknown` — with the command still
  exiting 0, so a lane that only ran it would stay green through a total
  regression. It reads `--json` rather than the rendered lines, which are
  prose and get reworded; the sole exception is the `NVME` column, which
  exists only in the table and is read by field index off the header, never
  by character offset. On failure it prints the full `list` and `inspect`
  output, since a CI failure nobody can diagnose from the log gets rerun
  rather than fixed.

  Two lanes run it, for a few seconds each. `report-for-quickstart` covers
  all four fields daily on a guest that has an emulated NVMe, an emulated
  gfx1250 and an ernic at once; it gained `--pid=host` on its job container,
  without which `list` and `inspect` enumerate a `/proc` holding none of the
  sibling containers' QEMU processes and print an empty table.
  `smoke-test-qemu-tool` covers the half no compose stack can reach, on
  every PR: it
  passes `--qmp-socket` to `run-vm` and requires a guest BDF rather than
  `emul`, which `gen-compose` can never emit. Both open their own SSH session
  first — nothing else in either lane holds one, and these guests have no
  `/var/run/utmp`, so the login comes from logind state and is only non-empty
  while somebody is logged in.

  `quickstart-2vm.sh` now also writes the pulled guest key's public half to
  `<images>/keys/`, one of the places `inspect` looks; without it the Key line
  reads "accepted by guest, not found locally" and the printed `ssh` command
  carries no `-i`.

- **A Quick Start that CI runs every day.** `scripts/quickstart-2vm.sh` takes a
  machine with KVM and Docker to two guests — each with an emulated gfx1250, an
  emulated NVMe and an emulated rocm-ernic RDMA NIC — and then proves both
  devices: `vector_add` on each GPU, `ib_send_bw` between the guests, and the
  NIC's own `total_bytes_sent` counter as the acceptance test, because a
  passing `ib_send_bw` proves the verbs worked while only the counter proves
  the bytes crossed the mesh.

  Nothing is built. The guest is the published `rocm-golden` qcow2, which
  already carries the mainline kernel, the ionic-ernic DKMS modules, the udev
  naming rules, rdma-core, perftest and ROCm 10.1, and the device servers are
  the tagged CI images. What the image does *not* carry is the per-rocjitsu
  `ip_discovery.bin`, an address on the ernic and a loaded `amdgpu` — so
  `ansible/playbooks/fleet-quickstart.yml` stages those three and nothing else,
  reusing `lmcache_guest`'s `amdgpu_firmware` and `netplan_ernic` task files
  and `rocjitsu_gpu_test`'s `vector_add.hip` rather than copying them.

  The stack comes from `qemu/xml/quickstart`, a two-VM cut of the scale-out
  settings generated to a scratch directory, with `VM_NVME=1` and
  `ERNIC_TAP=true` — the TAP is not optional, since the TCP mesh carries RDMA
  payload only and without Ethernet `ib_send_bw` cannot do its out-of-band
  exchange at all.

  `report-for-quickstart` runs that same script daily and publishes to
  `/quickstart/` on the site. One script for the README and the lane, on
  purpose: a documented path nothing executes rots, and a lane that executes
  something else proves nothing about the documentation.

- **`qemu/docker/`, and an LMCache image for gfx1250 in it.** One directory
  per image, so the next Dockerfile has somewhere to go.
  `qemu/docker/lmcache/` builds LMCache v0.5.5 from source with
  `BUILD_WITH_HIP=1` and `PYTORCH_ROCM_ARCH=gfx1250`. A source build rather
  than a wheel because upstream publishes neither: PyPI's `lmcache` is a CUDA
  wheel, and the official ROCm wheels cover `gfx942,gfx950` only.

  The base is `rocm/pytorch:rocm10.1.0_ubuntu24.04_py3.12_...`, and both
  halves of that are forced rather than preferred. A PyTorch base because
  torch is needed *before* the build runs (`--no-build-isolation`, hipcc
  against torch's own headers) and cannot be installed — the newest
  `download.pytorch.org/whl/rocm*` channel is `rocm7.2`, with `rocm10.0` and
  `rocm10.1` both 403. Ubuntu 24.04 rather than 26.04 because every ROCm 10.1
  / 26.04 tag is py3.14 and LMCache 0.5.5 pins `requires-python <3.14`.

- **An `lmcache` compose profile on the scale-out stack, in MP mode.** An MP
  coordinator (`lmcache coordinator`) beside the vfio-user device servers, and
  an MP cache server (`lmcache server`) inside each of the N guests, with L1 in
  host memory, L2 on an emulated NVMe, and P2P reads between guests over the
  ernic.

  Both are upstream entrypoints. Deliberately **not** `lmcache_controller`,
  which is the legacy in-process mode's controller: it waits on a ZMQ
  pull/reply pair for `LMCacheWorker` registrations an MP server never sends,
  so pairing the two leaves every guest registered with nothing and nothing
  erroring.

  The split across the VM boundary is forced: compose has no reach into a VM,
  so the per-VM servers cannot be services. They are started by a systemd unit
  that the new `lmcache_guest` role installs, whose `ExecStartPre` is where the
  interesting failures live. It runs `amdgpu-probe` rather than `modprobe
  amdgpu` — the image keeps amdgpu blacklisted and ships that helper with the
  emulation parameters, and unloading to retry spins at 100% CPU indefinitely.
  It finds the ernic by **MAC and PCI association** rather than by name,
  because the udev rules that produce `rocm-ernic0`/`rocm-rdma-ernic0` ship
  with `ernic_guest_setup` and without them the kernel names stand (measured:
  `enp1s0np0`, `rocep0s7`). It registers `1dd8:100a` with the in-tree ionic via
  `new_id`, which otherwise claims only `1002`/`1003` and binds nothing with no
  dmesg line at all. And it **reassigns the ernic address**, because only
  module loading survives a guest reboot (AGENTS.md issue 12) — with P2P, a
  guest that comes back without its address advertises an endpoint no peer can
  reach.

  KV stays out of device memory on purpose: rocjitsu serves single-threaded,
  the same reason the stack already declines to scrape the in-guest GPU
  exporters.

  Images reach the guests over a 9p host share (`VM_FILESYSTEM`) rather than
  being copied — one file read by all N guests instead of ~2.8 GB per VM, which
  is 22 GB of transfer at `VM_COUNT=8` and 112 GB at 40.

  `LMCACHE_ENABLE` gates *emission*, `--profile lmcache` gates *running*. Both
  exist because `prometheus.yml` has no notion of a profile, so scrape jobs
  emitted for an unselected profile would be permanently-down targets.

- **Grafana in the `metrics` profile, with a provisioned fleet dashboard.**
  Datasource and dashboard come from files under the stack directory rather
  than from clicks, so they survive `down`; the dashboard directory is mounted
  read-only and `allowUiUpdates` is off, since a UI that accepts an edit it
  cannot persist is worse than one that refuses it. Per-VM panels are bar
  gauges keyed by `vm_name` rather than one line per VM — a line per VM stops
  being readable well before this stack's ~40-node ceiling — and every
  timeseries panel is single-axis.

- **`fleet-inventory.yml` is generated alongside the compose file.** The
  fleet's ansible inventory is derived from the same `VM_COUNT`, SSH ports and
  guest IPs as everything else, because the failure mode of a hand-kept one is
  quiet: a playbook against an inventory listing six of eight guests
  configures six and reports success. VM name, `lmcache_instance_id` and the
  Prometheus `lmcache_instance_id` label are all the same string, so a panel
  can join a scraped series to a controller query with no lookup table.

- **`ERNIC_TAP` gives fleet guests working Ethernet.** rocm-ernic's TCP mesh
  carries RDMA payload only, so without a TAP the guest driver transmits, the
  device drops the frames, ARP goes unanswered and `ib_send_bw` can never
  complete the out-of-band exchange that precedes an inter-node transfer —
  inter-node RDMA was simply not possible on any generated fleet. Each ernic
  now gets a TAP that a short-lived sidecar bridges onto a shared `l2`
  network, putting every guest on one L2 segment. Measured after: 31/31 peers
  reachable from one guest on a 32-VM fleet, where it had been 100% loss.

  `CAP_NET_ADMIN` lives in that sidecar, which exits once the wiring is up.
  The long-running server needs only `/dev/net/tun` — attaching to a
  pre-created, owned TAP needs no capability, verified against a fleet running
  at Docker's default capability set. The sidecar image is built by compose
  from a committed context rather than pulled: 32 containers each running
  `apk add` at start is the same start-burst that already cost twelve guests
  when `pipx install` raced pypi.org.

- **Per-node `ERNIC_TCP_GUEST_GIDS`.** The mesh resolves a destination GID to
  a node by asking each node which GIDs it owns, so the set is inherently
  per-node and cannot live in the fleet-wide anchor. Derived here — EUI-64
  link-local from the fleet MAC plus the guest IPv4 — rather than restated in
  the settings file, and canonicalised through `ipaddress` so a MAC with small
  leading octets cannot produce a non-canonical address the mesh will not
  match.

- **`PROM_DATA_DIR` bind-mounts the Prometheus TSDB.** A named volume buries
  the record of a run under `/var/lib/docker/volumes` as root, invisible to
  whoever ran the fleet and silently reused by the next run of a different
  size. The container runs as `nobody`, so the directory needs
  `chown 65534:65534` before `up`.

- **A `Gen Compose Check` CI lane.** AGENTS.md and the stack README have both
  claimed "`gen-compose --check` fails in CI" since the generator landed. It
  did not — no workflow ran it, so a hand edit to the generated tree, or a
  settings change without a regenerate, would have shipped undetected. The
  lane now runs the unit tests, `--check`, and `docker compose config` against
  both the committed stack and a tap-enabled render, since `ERNIC_TAP` is off
  by default and the committed copy only exercises one of the two shapes.

- **`--env-file` is repeatable, and layers last-wins.** Pass it more than once
  to `run-vm`, `gen-vm`, `gen-compose`, `compose` or `inspect` and the files
  apply left to right, key by key: a key a later file sets wins, a key it
  omits keeps the earlier value.

  ```bash
  qemu-tool gen-compose \
      --env-file qemu/xml/scale-out --env-file qemu/xml/overlay-mi100
  ```

  `compose` passes each layer through to `docker compose` as its own
  `--env-file` in the same order rather than merging them itself, because
  `docker compose` already takes the flag repeatedly and applies the same
  rule — verified on compose v5.3.1 — so both sides resolve every key
  identically instead of nearly so.

  Only `--env-file` layers. The search path (`$QEMU_TOOL_ENV`, `./.env`,
  `qemu/.env`, …) still resolves to exactly one file: layering is asked for
  on the command line and never inherited from the ambient environment.

  A generated stack records one `# env-file:` line per layer and a single
  `# env-sha256:` over all of them concatenated, so an edit to the overlay
  makes the stack stale exactly as an edit to the golden file does. The digest
  of a single layer is unchanged, so stacks generated before this still parse.

### Fixed

- **`ernic_fleet_guest` installed no udev rules under its own defaults.** The
  rules copy and the `modules-load.d` entry lived in `driver.yml`, which
  `main.yml` includes only `when: ernic_fleet_ionic_modules_dir | length > 0`.
  That dir is empty by default and is *meant* to be -- in-tree `ionic` binds
  the emulated device natively since rocm-ernic@3fb74d1 -- so the documented
  configuration installed neither, while AGENTS.md stated this role installs
  them. Measured on a 32-guest fleet: 64 NICs, none renamed, none addressed.
  Naming moves to `naming.yml` and is included unconditionally; `driver.yml`
  keeps its gate, because the patched modules really are optional. Confirmed
  over `qemu-nbd` that the published `g742e8e2` qcow2 ships no rules of its
  own either, so such a guest had none from any source.

- **The udev netdev rule could only name one NIC per guest.**
  `NAME="rocm-ernic%n"` takes the index from the kernel number, and every
  emulated NIC comes up as `...np0`, so `%n` is 0 for all of them and the
  second rename failed with the name in use. Now a free-index search -- the
  fix the InfiniBand stanza already carried -- plus a `KERNEL!="rocm-ernic*"`
  guard for idempotency. Unreachable while fleets had one NIC per guest;
  certain at the MI355X node shape's eight.

- **`rocm-ernic-netcfg.sh` configured only the first NIC.** It now walks every
  matching device, each deriving its address from its own MAC, which matches
  `gen-compose` keying MACs and IPs on the global NIC ordinal. The hostname
  still comes from the first NIC only: it names the guest, not the device.

- **`memlock` half-applied the RDMA limit.** The drop-ins go to
  `/etc/systemd/{system,user}.conf.d` in a loop, `copy` does not create the
  parent, and a stock Ubuntu cloud image has `system.conf.d` but not
  `user.conf.d` -- so system units got `infinity` and the `systemd-run --user`
  perftest servers, the ones that needed it, kept the 8192 KB default. That
  surfaces as "Couldn't create CQ" at 4 MB, naming neither the limit nor the
  directory.

- **`gen-vm` waited out a QEMU that had already exited.** QEMU refuses to start
  on a hostfwd whose host port is taken, which a fleet settings file invites:
  the fleet runs QEMU in a per-VM netns where every guest can bind 9100, while
  `gen-vm` runs it on the host where that port may be a service. The error
  scrolled past and the run failed ten minutes later with "VM did not accept
  SSH in time", blaming the guest. `_wait_for_ssh` now polls the process and
  reports its exit status immediately.

- **`inspect` truncated the disk list at six**, in guest-agent order, then
  `+N more` -- hiding a third of the devices on an 8-NVMe guest and possibly
  the root disk. It now lists every disk, boot disk first and labelled
  `Boot Disk:`, found by mountpoint rather than position, with the rest in
  natural order so `nvme10n1` follows `nvme9n1`.

- **A mounted NVMe showed no mountpoint at all.** `_mountpoints` found a
  partition's parent by stripping trailing digits -- right for `vda1` -> `vda`,
  wrong for every NVMe, where `nvme1n1` became `nvme1n` and named no device.


### Changed

- **The quickstart's disk estimate was wrong by about 7x, and is now
  measured.** It claimed a "~17 GB pull" needing ~60 GB free — a figure that
  predates anyone checking. The registry reports 2.52 GB compressed for the
  pinned tag and the image's own annotation says 9.17 GB on disk, so the
  warning threshold is 30 GB and the prose says what the numbers are. The old
  figure made the check unsatisfiable on a laptop, which is the same as not
  having one.

- **`qemu-tool ssh` now works against a quickstart guest.** `inspect` derives
  the private key path from the public one by stripping `.pub` and offers an
  identity only if that file exists, and quick-start published the public half
  alone — so the command the README tells you to run found the key, matched it
  against the guest, and connected with no `-i`, landing on a password prompt.
  Both halves are published now. The key is not a secret: it ships in a public
  OCI referrer beside a public image.

- **The Quick Start is a subcommand, and `scripts/quickstart-2vm.sh` is
  gone.** It was 558 lines of `/bin/sh` doing what the tool could do with the
  generator and the config loader it already has, and the README, the daily
  lane and the badge now all name `qemu-tool quick-start`. The arrangement
  that script existed for is unchanged and is the reason it was replaced
  rather than kept beside the subcommand: the path a human is told to run and
  the path CI runs have to be one thing, and two implementations of it is the
  drift that arrangement prevents. `tests/test_quick_start.py` fails if
  anything current points at the old script.

  Everything the script had learned the hard way moved with it — the guest
  account coming from the image rather than the settings file, the keypair
  referrer selected by `artifactType` rather than by position, the public half
  published where `inspect` looks for it, `--in-network`, and the stack
  directory falling back off an unwritable `/var/lib/qemu-tool`. What changed
  is that sizing from the host is the default rather than a CI-only flag, the
  monitoring sidecars come up with it, and it asks.

- **`qemu/xml/quickstart` moved to the `20261022.gc533d98` build**, with
  `ernic.151379b` and `rocjitsu.98f6a72`, and switched Grafana on. It now runs
  deliberately ahead of `qemu/xml/scale-out`: the build-stamp coherence check
  is per settings file, not across them, and the quickstart is the shop window
  while the fleet file is what a long soak is pinned to. The README carries a
  separate badge for it for that reason — do not fold the two together.

- **Image pins moved to the `20261021.g742e8e2` build** in
  `qemu/xml/scale-out` and `qemu/xml/overlay-mi100`. Component SHAs are
  unchanged, so this is a CI base-layer refresh; both files move together or
  `_check_image_coherence` errors on the mixed build stamp.

- **Every pinned image moves to the 2026-10-21 build, `g0f1f43f`.** The pins
  were a coherent 2026-10-14 set and a week stale. Only two components
  actually changed — `qemu-libvfio-user` and `rocm-rocjitsu` are the same
  builds restamped — but the ernic move, `3fb74d1` to `31d3114`, is 132 files
  and lands on limits this repo documents as live:

  - *close and replace a worker's dead connections to its peers* (#287) —
    the manager fd leak of AGENTS issue 15, which wrote 3.3 GB of log in
    twelve hours and is what eventually kills a long fleet run;
  - *take a worker's node id only from its manager's first answer* (#286) —
    the id churn of issue 13, the mechanism behind the ~40-node ceiling;
  - *lock down the vfio-user socket* (#285) — owner-only by default, with
    `--socket-group`. Safe here because `CONTAINER_USER` is applied to both
    `x-ernic-common` and `x-qemu-common`, so the server and QEMU already
    share a uid; CI lanes set no user at all and run as root.

  `ansible/requirements.yml` moves with `ERNIC_IMAGE` to
  `31d311417ff74e914f1f4c3b08833c2fe98a2117`, as AGENTS issue 20 requires —
  the two halves of SRQ ship from one tree.

  **The mi100 fork pin needed checking rather than bumping.** Its branch,
  `dev/stephen/pci-mmio-bridge-submit`, was rebased between builds, so
  `qemu.aa4344e` *diverges* from the `31e3d06a` the overlay used to name —
  106 ahead, 12 behind, that id in neither history. The P2P DMA change
  survived the rebase as `5de56a35c`, verified by subject, so the capability
  is intact; the comment now says to check for the change and not the id.

- **vfio-user devices go behind a PCIe root port by default.** Off is not
  cosmetic. Without a root port the device is a conventional PCI endpoint
  with no Express capability and a 32-bit prefetchable BAR; measured on the
  emulated rocjitsu GPU, same guest and image, only this changed:

  ```
  off: Region 0: fd000000   (32-bit, prefetchable) [size=16M]
  on:  Region 0: c040000000 (64-bit, prefetchable) [size=256M]
       Capabilities: [40] Express (v2) Endpoint
  ```

  16M cannot be a VRAM aperture, so `amdgpu`'s memory controller never
  initialises and the probe unwinds with `-22`. The module itself still
  loads, so `lsmod` looks healthy and no KFD node is created — and the first
  complaint arrives from HIP as `no ROCm-capable device is detected`, three
  layers from the cause. That has already produced one wrong diagnosis.

  `--no-vfio-user-root-port` and `VM_VFIO_USER_ROOT_PORT=false` keep the old
  topology, and `gen-compose` now **warns** when a stack renders GPUs with it
  off, naming the BAR rather than leaving HIP to misreport it. The CLI gained
  the negative form because with the default flipped the positive flag could
  only restate the default, which would have made the settings file the only
  way to ask for the old behaviour.

  `qemu/xml/overlay-mi100` no longer forces it off. That override was
  deliberate and transitional — it kept the mi100 fleet's enumeration stable
  while NVMe was added — but env files layer, so anything built on
  `scale-out` **plus** that overlay silently inherited a GPU that could not
  bind. A two-VM cluster hit exactly that.

  Necessary, not sufficient: 256M is still short of a gfx1250 aperture, and
  the remaining limit is the rocjitsu device model's BAR size.

- **The emulated ernic is identified by its full PCI tuple — vendor `0x1dd8`,
  device `0x1002`, subsystem vendor `0x1dd8`, subsystem device `0x5400` — and
  by nothing shorter.** rocm-ernic@3fb74d1 moved the device from `1dd8:100a` to
  `1dd8:1002`, which is a real Pensando DSC Ethernet Controller id that
  physical cards ship with, so vendor+device no longer distinguishes the
  emulation.

  A fleet was found broken for exactly this reason: the guests'
  `99-rocm-ernic.rules` still matched `0x100a`, udev renamed nothing, and
  `rocm-ernic-netcfg.service` — which hardcoded `NIC=rocm-ernic0` — exited 1 at
  boot, leaving 32 guests with no address for 18 hours while sshd answered
  normally.

  - `udev/99-rocm-ernic.rules` is carried in the repo and installed by
    `ernic_fleet_guest`, matching all four fields in both the netdev and the
    InfiniBand stanza. `ernic_fleet_udev_rules_src` no longer defaults to `""`,
    which installed nothing and skipped silently.
  - `rocm-ernic-netcfg.sh` discovers the device by tuple and addresses it under
    whatever name it has, warning when the rename is missing instead of exiting.
  - `ionic_image_prep` writes the three-level pci.ids entry (the `1dd8 5400`
    subsystem line nested under upstream's `1002` device line) and its presence
    check asks for that subsystem line. The merge is parse-checked with `lspci
    -i` before it replaces the real file. It stays off by default because
    current hwdata already carries the entry.
  - The `ernic_fleet_guest` module check no longer greps the alias table for
    `d0000100A` — a hard failure on any current module, which aborted guest
    provisioning before the udev rules were installed.
  - `scripts/fleet.sh` is now a repo artifact, takes its paths from
    `FLEET_ENV`/`FLEET_STACK`/`FLEET_KEY`, and its `wait` requires the tuple and
    an address rather than sshd. `fleet.sh check <N>` reports each guest's
    device and address.
  - `tests/test_ernic_identity.py` pins the rules, the discovery script and the
    pci.ids awk programs, including the pciutils parse rules they depend on. It
    also evaluates the fleet role's install task — a `when:` that is false
    under the role's own defaults installs nothing while every id assertion
    stays green — and `Gen Compose Check` now installs the tools it needs and
    runs it with `CI=true`, under which a missing `udevadm`, `lspci`, `awk`,
    PyYAML or Jinja2 fails rather than skips. The check that asks udev to
    parse the file is the only one that can catch a rule rejected at parse
    time, and it was free to not run: a skip reads as coverage.

  Driver binding is deliberately left loose: `ionic`'s match table wildcards
  the subsystem because the same driver drives real Pensando cards, so udev is
  the only layer that can discriminate.

- **`gen-compose` now mirrors a stack's asset directories instead of adding to
  them.** `grafana/`, `logging/` and `tapsetup/` in the output directory are
  made to match the repo: a file the repo does not have is removed, and every
  removal is printed with the source directory it is missing from.

  The additive version cost the live 32-VM fleet two hours of metrics. A
  hand-made `grafana/provisioning/datasources/prom.yml` survived a
  regeneration alongside the repo's `prometheus.yml`, both `isDefault: true`,
  and Grafana refuses to provision two default datasources
  (`Only one datasource per organization can be marked as default`). It
  crash-looped unnoticed, because an extra file breaks nothing until something
  downstream reads the whole directory; it surfaced as `infra 1/3` in
  `qemu-tool list --summary`.

  The deletion is scoped per asset directory — the same shape as
  `publish-pages` rsyncing each lane's subtree with its own `--delete`.
  Everything else in a stack directory belongs to the operator and is neither
  read nor written: on the live fleet that is 2.4 GB of TSDB under
  `prom-data/`, plus `grafana-data/`, `loki-data/`, `results/`, scripts,
  tarballs and a `docker-compose.override.yml`. A name is owned only if the
  rendered compose file references it as `./name` **and** the repo's stack
  directory has something of that name, so a relative `PROM_DATA_DIR` can
  never make a data directory look like an asset.

  Ownership holds at any depth: a relative bind mount nested under an owned
  name, such as `LOKI_DATA_DIR=./logging/data`, is the operator's data and is
  skipped by the prune, not just a `./prom-data` at the top. And the mirror
  deletes nothing outside the output directory — a symlink on an owned path,
  at the top level or inside, is refused with the link and its target named
  rather than followed. Following one emptied the directory the link pointed
  at while printing paths through the link, so the log never said which
  directory had actually been emptied.

  Copies run before the prune, and a removal that fails is collected and
  reported at the end rather than raised on the spot, so a regeneration that
  fails part way leaves the stack no emptier than it started.

  `--check` compares the asset directories as well as the three generated
  files, and compares them symmetrically: `missing`, `modified` and `extra`
  are reported separately. Reporting only the extras answered "would a
  regeneration delete anything" — `rm <stack>/logging/loki-config.yml` left it
  printing `Up to date` for a stack that cannot boot, since Docker recreates
  that bind-mount source as a directory and loki dies on
  `read /etc/loki/config.yml: is a directory`.

  The first regeneration against a hand-managed directory will remove
  hand-added dashboards and provisioning files, including anything renamed
  aside during a repair. That is intended; the `Removed` lines are there so it
  is not the next mystery.

- **The settings files moved into `qemu/xml/`, dropping the `env.` prefix.**
  Five files that were `qemu/env.<name>` are now `qemu/xml/<name>`:

  | Was | Is |
  |-----|----|
  | `qemu/env.example` | `qemu/xml/example` |
  | `qemu/env.scale-out` | `qemu/xml/scale-out` |
  | `qemu/env.quickstart` | `qemu/xml/quickstart` |
  | `qemu/env.overlay-ci` | `qemu/xml/overlay-ci` |
  | `qemu/env.overlay-mi100` | `qemu/xml/overlay-mi100` |

  **Every documented command that names a settings file has to change.** The
  flag and the file contents are untouched; only the path moves:

  ```bash
  qemu-tool gen-compose \
      --env-file qemu/xml/scale-out --env-file qemu/xml/overlay-mi100
  ```

  A gitignored local file follows the same rule — `qemu/env.local-*` is now
  `qemu/xml/local-*`. `qemu/.env` and the rest of the search path
  (`$QEMU_TOOL_ENV`, `./.env`, `/etc/qemu-tool/env`) are unaffected, so a
  machine that never passes `--env-file` needs no change.

  The .deb follows the layout: the packaged template is
  `/usr/share/qemu-tool/env/example`, not `/usr/share/qemu-tool/env.example`.
  `postinst` still seeds `/etc/qemu-tool/env` from it on first install, so an
  upgrade keeps its existing settings.

  `qemu/xml/` is a third sibling of `qemu/compose/` and `qemu/packages.d/`,
  mapped into the wheel in place for the same reason they are: the files are
  referenced by path from CI and the docs, so there is one copy and no
  working-directory churn. They are data, not Python, so they do not belong
  under `qemu/qemu-tool/`.

- **One golden fleet settings file plus committed overlays**, replacing
  `qemu/env.scale-out{,-ci,-mi100,-strix}`. The four were full copies of each
  other that agreed on about twenty keys and differed on about ten, hand-synced
  — and only the first of them documented what any key meant, so the other
  three drifted silently and a reader of one of them had no way to tell a
  deliberate difference from a missed sync.

  `qemu/xml/scale-out` is now authoritative. The fleets that differ from it
  state only their differing keys in `qemu/xml/overlay-ci` and
  `qemu/xml/overlay-mi100`, layered over it with a repeated `--env-file`.
  `qemu/env.scale-out-strix` is deleted with no
  replacement overlay.

  The overlays are committed, not generated and not site-local, so a fleet
  that differs is a diff someone can review. They are deliberately **not**
  packaged: each names one CI lane or one host, so it is meaningless away from
  the checkout that explains it. `env/scale-out` ships as before.

- **The golden fleet settings file sets `VM_USERNAME=ubuntu` and
  `VM_PASSWORD=ubuntu`**, where it used to set `VM_USERNAME=batesste` and
  leave the password at the built-in `password`. `batesste` is the account on
  the published CI image and means nothing to anyone outside it; the four
  files disagreed on both keys (`batesste`, `ubuntu`, `changeme`) for no
  reason anyone recorded. This is visible beyond the guest login: `gen-compose`
  writes `ansible_user` into the generated `fleet-inventory.yml` from
  `VM_USERNAME`, so a fleet regenerated after upgrading addresses its guests
  as `ubuntu`.

  One path needs an explicit override. `gen-vm` returns before cloud-init on
  `--backing-image` and `--backing-file`, so `VM_USERNAME` is never applied
  to a published qcow2, whose only account is `batesste` — and
  `ansible/playbooks/vm-ernic-fleet.yml` is what creates `ubuntu` on it. Bake
  that image with `--username batesste` or the run dies at "VM did not accept
  SSH in time", which reads like a boot failure and is a login failure.

- **The mesh-manager healthcheck no longer opens a connection.** rocm-ernic
  never closes a connection that disconnects without registering, leaving it
  in `CLOSE_WAIT` forever, so probing the port every 2 s leaked a manager file
  descriptor every time it ran: measured at 28/min on a 32-VM fleet with zero
  evictions and zero restarts, which alone reaches Docker's 1024 default in
  about 37 minutes. It now reads `/proc/net/tcp` for a `LISTEN` instead —
  the same guarantee for the workers that gate on it, without the connection.
  Re-measured after: 50 descriptors, flat, zero `CLOSE_WAIT`.

- **Every service bounds its log** via `LOG_MAX_SIZE` and `LOG_MAX_FILE`
  (50m × 3). Docker's json-file driver is unlimited by default and a manager
  that reaches EMFILE spins in an `accept()` error loop with no backoff: one
  wrote **295 GB** in two days before anyone looked.

- **The stats exporter runs unprivileged** (`user: "65534:65534"`). It reads
  world-readable dumps off a sticky tmpfs and binds an unprivileged port, so
  it never needed root. The other services are root only because their base
  images declare no `USER`, which is a default rather than a decision; this
  one was cheap to fix and is verified end to end as `nobody`.

- **Image refs with no build stamp are excluded from the coherence check**
  with a warning, instead of being refused. That allows a locally built image
  carrying a fix under test to be run against a fleet, which is how the
  upstream GID-resolution fix was validated at 32 nodes. The check still
  catches what it exists for: two *different* real builds mixed together.

## [v1.4.1] - 2026-10-02

### Fixed

- **`report-for-lmcache` ran to the end for the first time**, after four
  distinct faults, none of which was the one the lane's comments assumed.
  It had been red for over a week and never reached the assertion it exists
  for.

  The last of them was the cause: the lane's QEMU containers were installing
  qemu-tool **from PyPI**. The generated entrypoint builds from
  `/qemu-tool-src` when a `pyproject.toml` is there and falls back to the
  release otherwise, and this lane set `QEMU_TOOL_SRC` nowhere — so every
  guest container died on

      qemu-tool: error: unrecognized arguments: --vfio-user-root-port

  because released 1.4.1 has never heard of that flag, which this stack has
  passed all along. `scripts/quickstart-2vm.sh` has copied the package beside
  the stack since #188, which is why the quickstart lane survived the same
  flag.

  Before that could be seen, three others had to go: the lane addressed
  guests by compose **service name**, which cannot resolve from a container
  joined to the network after it was created, so it now uses the generator's
  fixed addresses the way `--in-network` does; the Ansible inventory took its
  `ansible_user` from the settings layers rather than the image; and the
  report step used `${GITHUB_SHA:0:7}`, a bash substring expansion, under
  `dash`.

  The run that found the real cause did so because the step finally printed
  what it saw — the network it joined, this container's addresses, and the
  network's members, which listed every service **except** the two guests.
  `No route to host` was exactly true. One diagnostic attempt had to be
  thrown away first: it used `ip(8)`, which that image does not have, and so
  killed the step it was meant to explain.

  End to end afterwards: both guests up, Ansible configured, the SRQ driver
  built and reloaded, and `RDMA_DELTA: 16777216` — the exact figure the mesh
  assertion wants, so NIXL used RDMA rather than falling back to TCP.

- **The guest account comes from the image's own manifest, not from a
  settings file that guesses it.** Setting `VM_USERNAME=ubuntu` in the golden
  file (above) turned `report-for-quickstart` red the hour it merged
  (`report-for-lmcache` was already red for an unrelated reason, below): the
  published qcow2 is built with `batesste`, so every SSH
  went to an account that does not exist there. The guests were entirely
  healthy, and the symptom was `guest 1 did not answer SSH` after ten minutes
  of retries — which says nothing about the account.

  The answer was already published and unread. The qcow2 carries an ORAS
  referrer of type `application/vnd.batesste.vm-info.v1`, and both lanes
  already pulled it for the guest keypair while ignoring the `username`,
  `password` and `ssh_keys` sitting beside it in `vm-info.json`.
  `quickstart-2vm.sh` now adopts that username (`adopt_login`), and both lanes
  prefer it over the settings file, announcing the disagreement rather than
  correcting it silently — the settings file is then wrong for everyone else
  too. `VM_USERNAME` remains what the settings declare and is used whenever
  the image names nothing.

  This is the same rule the SSH key verification follows: ask the thing
  itself. An image is the authority on which accounts exist in it.

- **CI covered none of the LMCache work, and three gaps each hid a live
  bug.** Adding the lanes found them, which is the argument for the lanes:

  - **Gen Compose Check validated no observability service.** Profiles
    *filter* services out of `docker compose config`, and both existing
    validation steps ran with none enabled — so `prometheus`, `grafana`,
    `loki`, `alloy`, `lmcache-coordinator` and the two stats exporters were
    parsed by nothing. A new step enables `lmcache` and `metrics` and asserts
    the seven services are present before validating, because `config -q` on
    a render whose services were all filtered away also exits 0.
  - **Shell Check skipped `qemu/compose/*/tapsetup/*.sh`.** Adding it
    immediately failed on SC2045 in `setup.sh` — `for dev in $(ls
    /sys/class/net)` — on the very line that picks the interface to bridge,
    which is the line the 2-VM mesh bug was traced to. Now a glob.
  - **`fleet-lmcache.yml` was syntax-checked by nothing**, being imported by
    none of the five playbooks the lane names. Checking it found a duplicate
    `when` key in `lmcache_guest/tasks/main.yml`, where the second silently
    replaced the first and the image copy lost its "only when the 9p share is
    off" guard — a ~2.8 GB write per guest in the configuration the role
    exists to avoid. The job now sets `ANSIBLE_DUPLICATE_YAML_DICT_KEY=error`,
    because a duplicate key is a warning by default and `--syntax-check`
    exits 0 regardless: measured on this instance, 0 → 4.

- **`VM_NVME` could not carry a literal QEMU argument string, and said it
  could.** The key names a `str` field, so commas are the per-VM split. At
  `VM_COUNT=8` `4096,logical_block_size=4096` is a loud count mismatch; at
  `VM_COUNT=2` it is a silent one, giving guest 1 `4096` and guest 2
  `logical_block_size=4096`. Behaviour unchanged — a fix needs a quoting
  convention across every `str` field — but the source comment claiming all
  three forms "pass straight through" is corrected and both halves are pinned
  by tests.

- **`gen-vm` first-boot timeout for arm64 and riscv64** — without KVM,
  cloud-init's rootfs expansion (growpart + resize2fs) can stall for 30+
  minutes under software emulation, causing the CI job to be silently
  cancelled at its ceiling with no diagnostic output. `_first_boot` now
  caps the QEMU subprocess at 55 minutes and exits with a message pointing
  at the architecture and cloud-init step when the deadline is exceeded.

- **riscv64 trailing comma in QEMU machine string** — `f"virt,{kvm}"` with
  an empty `kvm` string produced `"virt,"`. Fixed to emit `"virt"` or
  `"virt,accel=kvm"` cleanly.

## [v1.4.0] - 2026-10-02

### Added

- **`qemu-tool gen-compose` generates an N-VM rocm-ernic mesh stack** from a
  settings file, with one emulated RDMA NIC and one rocjitsu GPU per VM. Same
  topology as `vfio-user-ernic-2vm`, sized by a variable rather than by hand.
  Per-VM values are comma-lists, not numbered variables — `VM1_NAME`/`VM2_NAME`
  does not survive eight VMs, let alone the mesh's 64-node ceiling. A bare value
  broadcasts, a list of length `VM_COUNT` applies positionally, and any other
  length is an error naming the key and both lengths. Keys naming a field that
  is already `list[str]` (`VM_EXTRA_HOSTFWD` and friends) keep their existing
  meaning and go whole to every VM; the two cases are told apart from
  `VMConfig`'s own type hints rather than a hand-kept list of names, so a scalar
  field added later becomes per-VM-overridable for free. Settings template in
  `qemu/env.scale-out`, generated stack in
  `qemu/compose/vfio-user-ernic-rocjitsu-scale-out/`.

  The generator refuses an image set that cannot have been built together: all
  four image tags must share one `<date>.<ci-sha>` stamp, and the qemu and ernic
  images must share one `vfu.*` revision. Both guard the same failure, which is
  worth an up-front check because it does not present as a version problem — a
  guest driver and a host server from different SHAs wedge at the vfio-user/DSR
  boundary and look like a broken device.

  Every service gets a static address on the stack's own `fleet` network and
  nothing in the stack resolves a service name at run time. That is a scaling
  fix, not tidiness: Docker runs one embedded resolver per network, and the
  mesh advertises each node by `gethostname()` so that peers resolve it to
  dial — which puts that one resolver in the path of all N×(N−1) peer links.
  At 48 VMs it saturated, workers died on `Temporary failure in name
  resolution`, and because the mesh takes a new node id on every reconnect and
  never reclaims the old one, the restarts walked the fleet toward its 64-node
  protocol ceiling. Naming each container after its own address makes those
  numeric lookups: 4497 resolution failures at 48 VMs became zero.

  Measured ceiling on a 128-core / 503G host at 4 vCPU and 8G per VM: 32 VMs
  boot clean every time, 40 is marginal (40/40 once, 37/40 on a repeat), 44
  lose 3 guests, 48 lose 7. Memory is never the constraint — 48 VMs used 107G
  of 503G. Two things bind instead. The manager's heartbeat timeout is 20 s of
  wall clock and is not tunable, so an oversubscribed host makes it mistake
  slow nodes for dead ones and evict them, taking their guests down with
  `vfio-user: timed out waiting for reply`. And the mesh stops registering new
  workers at about 40 nodes: asking for 64 VMs settles at 40 of 64, with the
  rest dying on `TCP: Registration timeout` on an idle host as much as a busy
  one, because the mesh is a full mesh and registering node N+1 costs N new
  connections against a fixed timeout. The 64-node protocol cap in
  `rdma_backend_tcp.c` is therefore not reachable — the 64-VM fleet peaked at
  node id 30. Full write-up in the stack's README; the fleet-wide consequences
  are AGENTS.md issues 13, 14 and 17.

  Every ernic service now sets `ulimits.nofile` from a new `ERNIC_NOFILE`
  setting (default 65536). Docker's default soft limit is 1024, and the manager
  does not close the socket of a node it evicts — so each eviction leaks a file
  descriptor and a 40-VM fleet reaches the limit inside a normal run. Past it
  the manager cannot even reopen its own stats file, spins in an
  `accept()`/EMFILE loop with no backoff (3.3 GB of log in 12 hours, measured),
  and the guest attached to it dies on a QEMU assertion. Raising the limit does
  not fix the leak, which is upstream's; it buys the run enough headroom to
  finish. AGENTS.md issue 15.

  The generated YAML records the hash of the settings file it came from, and
  `qemu-tool compose` warns on stderr when they disagree. It never blocks:
  `down` against a stale tree is how a bad edit is recovered from.
  `gen-compose --check` turns the same comparison into a CI gate.

- **`qemu-tool ernic-stats`** serves the stats dumps written by
  `rocm-ernic -S` as Prometheus metrics — per-QP bytes, doorbells, CQEs, WQEs
  by opcode, MMIO and interrupt counts. Metric and label names are taken
  verbatim from rocm-ernic's own `prometheus/ernic-exporter`, so that project's
  `grafana/ernic-dashboard.json` works against this endpoint unmodified. The
  implementation is separate because that exporter is systemd-shaped: it needs
  an `instances.json` manifest ernicctl writes, only reads files whose stem
  parses as an integer, and checks liveness with PIDs from its own namespace —
  none of which survive a compose stack where each server is PID 1 in its own
  container. The CI image also ships only the `rocm-ernic` binary.

- **`qemu-tool gen-vm --backing-image OCI_REF`** pulls a published backing
  qcow2 from a registry with `oras`, decompresses it and creates the overlay —
  the same job as the cloud-image download, from a different source. The
  artifact is not a runnable image (`artifactType`
  `application/vnd.batesste.vm-image.v1`, one zstd layer), so `docker pull`
  will not fetch it. `zstd` is now a `Recommends`.

### Changed

- **`qemu-tool list` reports the SSH port a containerised VM is actually
  reachable on.** It read the port out of the QEMU command line, but a
  containerised guest's `-hostfwd` port is the port inside that container's
  network namespace — and the scale-out stack gives every guest 2222 there, so
  a forty-VM fleet listed forty VMs on port 2222. True, and useless. The
  listing now also resolves the published mapping and shows `host->guest` when
  the two differ (`2231->2222`); JSON output gains `ssh_port_host` alongside
  the existing `ssh_port`. An uncontainerised listing is unchanged, still one
  port per row.

- **`sbates130272.batesste` is pinned to 3.0.0** (was `>=2.4.0`), and the
  workarounds that release makes unnecessary are gone. `vm-rocm.yml` loses the
  four hand-rolled pre_tasks that wrote `/etc/dkms/no-autoinstall` and diverted
  `update-initramfs` — `rocm_setup_amdgpu_dkms_defer_build` does that in the
  role, immediately before the `amdgpu-dkms` install rather than a play
  boundary away. `vm-rocjitsu.yml` loses its ROCm-prefix fixup
  (batesste-ansible#248) and reads `rocm_setup_therock_prefix` instead; the
  `setup-vm-job` action loses its `jmespath` install (2.4.0's `check_platform`
  was the only `json_query` caller) and its `~/.gnupg` step (`git_setup` no
  longer deploys a GnuPG config by default). The pin is exact, not a floor:
  3.0.0 is a breaking release, and the next one should arrive as a PR rather
  than as a lane that broke overnight when the collections cache was evicted.

- **A local ROCm bake still runs its distro-wide `apt upgrade`.** 3.0.0 flipped
  `rocm_setup_skip_system_upgrade` to true, which would have taken that pass
  away from every bake; `vm-rocm.yml` holds it at false, so the behaviour is
  unchanged and CI's explicit `true` is a real override again rather than a
  restatement of the default. Pass `vm_rocm_skip_system_upgrade=true` to opt a
  local bake out — CI does it for its own reasons, documented in the workflows:
  that pass is the largest source of flake in those lanes, since it is what
  meets the `security.ubuntu.com` mirror skew, and a reproducibility hole
  against the pinned guest kernel. In the same
  release `rocm_setup` stopped running `update-pciids` and stopped installing
  `rocm-cli` and `xrocmtop` by default; this repo already disabled the latter
  two, and the `ionic_image_prep` pci.ids entry is no longer clobbered by a
  bake.

- **Guests get a generic git identity.** 3.0.0's `git_setup` asserts on an
  unset `user.name`/`user.email` instead of leaving them blank, so
  `vm-basic.yml` sets `qemu-minimal VM <qemu-minimal@localhost>`. Deliberately
  impersonal: these images are published as qcow2s and nothing in a guest makes
  a commit anyone reads. CI additionally passes
  `user_setup_deploy_ssh_key=false`.

- **The VM playbooks are layered** the way the README has always described
  them, instead of four standalone files re-copying the shared parts.
  `vm-basic.yml` is the base for every guest; `vm-rocm.yml` imports it and is
  the base for every guest that needs ROCm; `vm-rocjitsu.yml` imports
  `vm-rocm.yml`; `vm-ernic.yml` imports `vm-basic.yml`. What had been
  duplicated: the GitHub-token `module_defaults` block (four verbatim copies,
  now one expression in `vars/github-api.yml`), the
  `user_setup`/`fave_packages`/`git_setup` trio (four copies), and the ROCm
  apt pin plus three stale-source cleanups (two copies, ~60 lines each).
  `vm-ernic.yml` sits on `vm-basic.yml` rather than `vm-rocm.yml` because it
  installs no ROCm at all — its `rocm_setup_*` vars, the ROCm apt pin and the
  ROCm keyring cleanup were configuring a role that never ran, and are gone
  with it. `ansible-playbook --list-tasks --tags install` is unchanged for the
  combined lane and changes only as intended for the other two.
  `vm-rocm-golden.yml` is untouched.

- **Every CI lane that bakes a guest now runs `resolute`.** The `vm-rocm`,
  `ansible-setup-test`, `report-for-vm-basic`, `report-for-vm-ernic` and
  `smoke-test-rocm-ernic` lanes were still on `noble`, so half the fleet was
  being proved on a release nothing else used. `smoke-test-qemu-tool` keeps its
  `noble` × `resolute` matrix deliberately — it is the one lane whose subject
  *is* release coverage, and collapsing it would leave `noble` advertised by
  the CLI and untested everywhere.

- **`gen-vm` defaults to `--release resolute`** (was `noble`), so a bare
  `qemu-tool gen-vm` builds what CI proves. README, the man page and
  `env.example` follow. Pass `--release noble` to get the old default back;
  `noble` remains supported and matrix-tested.

- **`vm-rocm.yml` stops installing `rocm-cli` and `xrocmtop`.** Both
  `rocm_setup_install_rocm_cli` and `rocm_setup_install_xrocmtop` default to
  true in the role and were set nowhere here, so every ROCm lane — plain
  rocjitsu and rocm-golden alike — baked them in by accident. Nothing in
  this repo runs either and no lane asserts on them. `rocm-cli` is the bigger
  reason: its installer is an unpinned `curl … rocm-cli/main/install.sh | sh`
  executed at bake time. `xrocmtop` is an interactive terminal UI in a
  headless CI guest. `rocm_setup_install_metrics_exporter` stays true —
  `vm-rocjitsu.yml` deleted its own exporter install in favour of it, and the
  guest that had no GPU and no use for it, `vm-ernic.yml`, no longer runs
  `rocm_setup` at all.

- `vm-rocm.yml`'s `rocm_setup_extra_kernel_packages` now defaults to `[]`. It
  named `linux-generic-hwe-24.04`, which was correct only while the plain ROCm
  lane ran noble; on resolute that is another release's metapackage, and there
  is no resolute equivalent worth naming because resolute's GA kernel already
  is the current one. Naming one there installs a kernel nothing boots, which
  is the trap `vm-rocjitsu.yml` already documents on its own `[]` override.

- `vm-rocjitsu.yml` installs the pinned mainline kernel (`ionic_kernel_pin`,
  currently `v7.2.4`) before it touches DKMS, so the standalone rocjitsu lane
  boots the same kernel as the combined lane and as the published
  `rocm-golden` qcow2. It had been booting resolute GA, 7.0.0-34, while
  carrying two amdgpu patches — the ptrace gate and the `panel_type` probe —
  that are version-gated to >= 7.2 and are therefore deliberate no-ops there.
  The combined lane never had the problem because `vm-ernic.yml` runs first and
  `ionic_image_prep` puts the guest on 7.2.4; the standalone lane is now the
  same guest. The kernel comes from `ionic_image_prep`'s `kernel.yml` via
  `tasks_from`, reusing one installer and one pin rather than a second copy,
  and `kernel.yml` short-circuits when the pinned kernel is already running so
  the combined lane does not install it twice. Its closing `ib_umem_get_va`
  assert is now gated on a new `ionic_image_kernel_assert_ionic`, which the GPU
  lane sets false — that check is `ionic_rdma`'s precondition, not a reason to
  fail a lane that never builds it. Position in `pre_tasks` is load-bearing:
  the kernel `.debs` run `update-initramfs` themselves, so the install has to
  precede the `dpkg-divert` that replaces it with a no-op, and it has to
  precede the DKMS build, which must target the kernel the guest boots.

  This is the one remaining difference between the guest the rocjitsu lane
  builds per run and the published qcow2, which runs `sgemm-bench` to
  completion — 8/8, including under a GitHub-runner CPU and memory envelope —
  where the lane's own guest hangs in `hipFuncGetAttributes`.

- `vm-rocjitsu.yml` builds the amdgpu DKMS module **once**, from patched
  source, instead of building it for every installed kernel and then throwing
  the result away. The four source patches report `changed` on every run, so
  the module the `amdgpu-dkms` postinst produced was always discarded by the
  rebuild that follows them — while costing 23m55s of a 47m48s standalone lane
  and 28m20s of a 55m46s combined lane, against ~12m for the rebuild that
  produces what the guest loads. The postinst built "for 7.0.0-31-generic,
  7.0.0-34-generic and 7.2.4-070204-generic"; the guest boots one of those.
  `/etc/dkms/no-autoinstall` now stops it before it starts, replacing the
  `no-autoinstall-errors` marker that let the doomed build run and then ignored
  its exit status. That marker's fallout goes with it: `dpkg --configure -a`
  has nothing left to settle, and genuine DKMS failures elsewhere in the image
  stay fatal rather than being swallowed for the rest of the run. Because
  `no-autoinstall` short-circuits above `dkms add` as well as the build loop,
  the rebuild task registers the module itself and takes the version from
  `/usr/src/amdgpu-<version>` — `dkms status` names nothing until something has
  been added, and the old `awk` over its first line was producing an empty
  version.

  That empty version turned out to have a second consumer. `amdgpu-dkms`'s own
  postinst runs after `common.postinst` returns and derives a kernel version
  from the DKMS state that the early exit never wrote, so it called
  `update-initramfs -u -k` with nothing after the `-k` and exited 2 — a
  maintainer script this playbook does not own, on an install that belongs to
  `rocm_setup`, so dpkg's failure became apt's rc 100 and failed the play.
  `/usr/sbin/update-initramfs` is now diverted to a no-op for exactly the
  window the marker covers (`dpkg-divert`, not a PATH shim, because the
  postinst calls the absolute path). Nothing is lost by skipping that call: the
  initramfs it would build describes a guest with no amdgpu module and no
  blacklist yet, and the existing "Regenerate initramfs" task rebuilds it once
  both exist — the undivert is placed before that task so it gets the real
  binary.

- RVS and the rocBLAS host library it links against are no longer baked into
  the rocjitsu image. The check that consumes them is off (no `amdrocm10` RVS
  tarball exists, and the `amdrocm7` one cannot run against this guest's ROCm
  10 tree), but the install tasks were ungated and every bake still downloaded
  and unpacked the tarball and pulled in `amdrocm-blas-host<ver>`. They are now
  gated on `vm_rocjitsu_install_rvs`, default false; turn it on in the same
  change that sets `rocjitsu_gpu_test_rvs` true. The role-side RVS tasks were
  already gated and are unchanged.

- `rocm_setup_extra_kernel_packages` is gone from `vm-rocjitsu.yml`. Its
  comment claimed `linux-generic-hwe-26.04` resolved to the running
  `7.0.0-31-generic` and so was a no-op; it reported `changed` on every run,
  and by the time it ran the guest was already on `7.0.0-34-generic`, so it
  installed a metapackage for a kernel nothing here boots — and fed that kernel
  to the postinst build above. In the combined lane the guest runs the pinned
  mainline `7.2.4` from `ionic_image_prep`, where a 7.0.x HWE kernel is pure
  weight. `vm-ernic.yml` had already dropped it for the same reason.

- Three no-op tasks removed from `vm-rocjitsu.yml`, each confirmed `ok` on
  every run of both lanes. The device-metrics-exporter apt source and
  `amdgpu-exporter` install duplicated what `rocm_setup_install_metrics_exporter`
  already does, adding a second apt source for the same repo; the suite pin
  they carried ("no resolute suite yet") was stale, since the role's own source
  resolves on resolute. The purge of five distro ROCm runtime packages named
  exactly what the `rocm-no-distro-packages` pin already pins to Priority -1
  before any role runs, so apt cannot install them to begin with.

- Workflow triggers now follow from the fact that `main` is protected and every
  commit arrives as a PR merge. No workflow runs on both `pull_request` and
  `push: main` any more — `shell-check`, `spell-check`,
  `rocm-gemm-benchmark-compile`, `build-packages` and `ansible-setup-test` each used to run twice per change with
  byte-identical path filters. Those five lost their `push` trigger *and* their
  `paths` filter, because they are intended to become required checks and a
  path-filtered required check never reports on a PR outside its filter,
  leaving that PR blocked on a status that never arrives. The trade is that a
  docs-only PR now also pays `build-packages` (~7m) and `ansible-setup-test`
  (~7m). The four report lanes converged on one shape — `push: main` plus a
  daily cron plus manual — which gives `vm-report-ernic` a push trigger it
  never had, and their crons moved from weekly to daily.
  `smoke-test-rocm-ernic` moved from Monday 04:00 to Monday 07:07.

- The four report lanes are all scheduled at **01:00 MST (`0 8 * * *`)**
  rather than staggered across 02:47–06:29 UTC. GitHub cron is UTC-only and
  MST is a fixed `-07:00` with no DST, so one expression holds year round;
  under Mountain *Daylight* Time it lands at 02:00 local. Each lane gets its
  own hosted runner, so the nightly window contracts from ~3h45m of wall clock
  to roughly the ~57m of the slowest lane. `publish-pages` consequently sees
  four `workflow_run` completions inside an hour rather than spread across the
  night; it sets `cancel-in-progress: false`, so they queue and none is
  dropped, but the Pages branch is rewritten four times in succession and the
  site only settles after the last drains. Scheduled runs at `:00` are also the
  most likely to start late, `:00` being the most contended minute on the
  platform.

- `ansible-playbook-test-rocjitsu` and `ansible-playbook-test-rocm-golden`
  gate pull requests again. The rocjitsu lane had become dispatch-only while
  still being documented as the PR gate for the emulated GPU, which is how the
  RVS regression in #154 reached `main` and was found an hour later by
  `vm-report-rocjitsu` instead of before merge. Neither is a required check.

- Every file in `.github/workflows/` is now named for the workflow it
  contains, slugified: `qemu-minimal - Shell Check` lives in
  `qemu-minimal-shell-check.yml`. Most were a missing `qemu-minimal-` prefix;
  eight more were renamed a second time on 2026-09-23 once the display names
  settled, so that the rule now has no exceptions: lowercase the workflow name,
  turn each ` - ` and each space into `-`, append `.yml`. The four playbook
  tests gained the `vm-` their names carry (`...-ansible-playbook-test-rocm.yml`
  → `...-ansible-playbook-test-vm-rocm.yml`), and the four report lanes moved
  from `vm-report*` to `report-for-*`. Five had drifted further still and were
  renamed harder — `shell-check.yml` →
  `qemu-minimal-shell-check.yml`, `bench-compile.yml` →
  `qemu-minimal-rocm-gemm-benchmark-compile.yml`, `qemu-tool-dry-run.yml` →
  `qemu-minimal-dry-run-qemu-tool.yml`, `qemu-tool-smoke-test.yml` →
  `qemu-minimal-smoke-test-qemu-tool.yml`, and `smoke-test-rocm-two-vms.yml` →
  `qemu-minimal-smoke-test-rocm-ernic.yml`. Nothing about what any workflow
  *does* changed. The self-referential entries in each `paths:` filter, the
  `workflow_run` list in `publish-pages`, and the README badges were all
  updated to match. Concurrency groups and uploaded
  artifact names were deliberately *not* renamed: `publish-pages` fetches each
  report by artifact name, so those are load-bearing across workflows.
  See **Upgrading**.

- Workflow `name:` fields are now title-cased prose rather than a second copy
  of the filename: `qemu-minimal - Shell Check`, `qemu-minimal - Spell Check`,
  `qemu-minimal - ROCm GEMM Benchmark Compile`, `qemu-minimal - Ansible
  Playbook Test - vm-rocjitsu`, `qemu-minimal - Smoke Test - rocm-ernic`. The four report lanes
  are named for the playbook they exercise — `qemu-minimal - Report for
  vm-basic`, `- Report for vm-rocjitsu`, `- Report for vm-ernic` — except
  `Report for hipfile-fio`, which runs `vm-rocjitsu.yml` but reports on the
  hipFile/fio storage benchmark. `publish-pages` selects its upstream lanes by
  workflow *name* in its `workflow_run` trigger, so all four were updated there
  in the same commit; a mismatch there fails silently and freezes the site.
  `qemu-minimal - Package` became `qemu-minimal - Build Packages` (and
  `qemu-minimal-build-packages.yml`), since "Package" named a noun where every
  other lane names an action.

- Job `name:` fields follow the workflow names. They were kebab-case slugs that
  had drifted from their lanes — `shell-check.yml` declared `shellcheck`,
  `rocm-gemm-benchmark-compile.yml` declared `bench-compile`. Two rules now
  cover all 28 jobs: a single-job workflow names its job after the workflow
  minus the `qemu-minimal - ` prefix (`Shell Check`, `Report for hipfile-fio`,
  `Ansible Playbook Test - vm-rocm`), and a multi-job workflow title-cases each
  job's own identity (`Build Packages` holds `Build Deb`, `Install Smoke Test
  (<kvm-group>)`, `Build Wheel`, `Wheel Smoke Test`). Job **ids** are
  unchanged, so every `needs:` edge still resolves. Branch protection matches
  job names unqualified by workflow, which is why the single-job rule keeps the
  profile suffix — four lanes all naming a job `Report` would collapse into one
  required context. See **Upgrading**.

- `vm-report-two-vms` is now `vm-report-ernic`, and its report moves from
  `/two-vm/` to `/ernic/` and `/two-vm/vm2/` to `/ernic/vm2/`. The old name
  described the *shape* of the lane — two guests — while every other report
  lane is named for the thing it exercises, and what this one actually proves
  is the ernic RDMA NIC across a pair of guests. The workflow file, workflow
  name, job id, concurrency group, guest names (`ernic-report-1` and
  `-2`), cloud-image cache key and uploaded artifact (`vm-report-ernic`) all
  follow. The compose stack keeps its `vfio-user-ernic-2vm` name, since
  `smoke-test-rocm-ernic` shares it. See **Upgrading**.

### Fixed

- `render-site-perf.py`'s "Current report freshness" table read its stamps from
  `history[-1]`, but `append_history` dedupes on `(sha, metrics)` — so a publish
  whose benchmarks produced identical numbers against an unchanged sha appended
  no row, and the table printed the *previous* publish's timestamps directly
  underneath an all-green badge computed live from the reports on disk. It now
  takes a reports dict read off disk, which is what `update_green` already does
  and says why in its docstring: report freshness moves independently of
  benchmark values. Covered by three new cases in `tests/test_render_site_perf.py`.
- The man page documented `--ansible-profile FILE` ("the specified profile
  directory"); the flag is and always was `--ansible-playbook FILE`, and it takes
  a playbook. Anyone following `man qemu-tool` got `unrecognized arguments`.

### Removed

- The `slash-command-dispatch` workflow, and with it the `/run-ci-full` comment
  command. It existed so a reviewer could ask for the four
  `ansible-playbook-test-*` lanes on a pull request back when those lanes had
  no `pull_request` trigger at all. All four are now PR-triggered within their
  path filters and all four carry `workflow_dispatch`, so the remaining case —
  forcing a run on a PR whose changes fell outside the filter — is served by
  the Actions "Run workflow" button. Two things do change for reviewers: that
  button is per-workflow, so it is four selections rather than one comment, and
  it needs write access to the repository, where the comment path accepted any
  commenter who passed the workflow's own permission check. See **Upgrading**.

### Upgrading

- `/run-ci-full` comments are no longer answered by anything. A comment
  containing it is now inert rather than an error, so the only signal that it
  stopped working is the absence of the acknowledgement reply. Use the Actions
  "Run workflow" button on each `ansible-playbook-test-vm-*` workflow instead.

- `main` has no required status checks configured: the `contexts` list under
  `required_status_checks` is empty, which is why the post-merge `push`
  triggers removed here were the only guaranteed validation. Nothing in this release changes branch
  protection. Once the renamed workflows have landed and each gate has reported
  once, add `Shell Check`, `Spell Check`, `ROCm GEMM Benchmark Compile`,
  `Ansible Syntax Check`, `Generate VM Ansible Setup`, `Build Deb`,
  `Build Wheel` and `Wheel Smoke Test` as required contexts. Adding them
  *before* the first run leaves PRs waiting on contexts GitHub has never seen —
  and because the job renames above mean GitHub has seen *none* of these eight
  strings, that sequencing is not optional here.

- Renaming a workflow file orphans its run history: GitHub keys runs on the
  file path, so each renamed workflow starts empty and its README badge reads
  "no status" until it next runs. The old runs are still reachable in the
  Actions tab under the retired filename. Any bookmark of the form
  `/actions/workflows/<old>.yml` needs updating. Branch protection is not
  disturbed by the *file* renames — required checks key on job name — but the
  job renames in this release do change every context string, so any protection
  rule, external status consumer or merge-queue config pinned to the old
  kebab-case names must be updated in step.

- The two-guest ernic report moved from `/two-vm/` to `/ernic/`. Links to
  `https://sbates130272.github.io/qemu-minimal/two-vm/` will keep serving the
  last report published under the old name until that directory is removed
  from `gh-pages` by hand — `publish-pages.yml` scopes its `--delete` to the
  lane directories it knows about, so a retired one is left untouched rather
  than silently erased. `/ernic/` itself stays empty until the renamed lane
  next runs; it is cron- and dispatch-only, so trigger it if you want the new
  path populated sooner.

- A guest built by an older `gen-vm` may come up unreachable after a bump.
  `run-vm` now always presents a MAC derived from `--ssh-port`, and a guest
  whose netplan pins the MAC it saw at *its* first boot will not match it. SSH
  reports `Connection timed out during banner exchange` rather than `refused`,
  because slirp's `hostfwd` still completes the TCP handshake with nothing
  behind it.

  Check what the guest actually pinned, rather than reasoning from versions:
  `grep -A4 ethernets /etc/netplan/50-cloud-init.yaml` in the guest, or on the
  mounted qcow2. If there is a `macaddress:` line, pass that value as `--mac`
  (or `VM_MAC`) and the guest runs as-is; otherwise the guest matches on
  interface name and needs nothing. Rebuilding the guest also fixes it
  permanently. Which MAC got baked in depends on both the commit and whether
  the guest was built with `--mgmt-tap`, so the file in the guest is the only
  reliable answer.

### Added

- **Every bake now ends by slimming the guest it just built.** A new
  `image_slim` role, invoked from a one-play `vm-slim.yml` that each leaf
  playbook imports as its final line, empties the apt cache and package lists
  (the largest single item on a ROCm guest, and nothing cleaned them before),
  removes leftover DKMS `build/` trees, vacuums archived journals to 16M,
  drops rotated and cloud-init logs, sweeps `/tmp` and `/var/tmp`, and then
  `fstrim -av`s — which, with the bake boot's `discard=unmap`, punches all of
  it back out of the qcow2 in place. It prints the reclaimed MiB. Two opt-in
  flags go further at the cost of a fallback: `image_slim_purge_old_kernels`
  removes the GA kernel the guest no longer boots, and
  `image_slim_purge_dkms_sources` removes `/usr/src/amdgpu-*`; both default
  false so a local bake keeps the ability to boot back and to rebuild.
  `/var/tmp/ionic-src` is kept by default and only removed under
  `image_slim_drop_ionic_src`, because the ernic lanes' post-boot
  `--tags configure` run re-invokes `setup-ionic-dkms.sh` against it and would
  otherwise re-clone a kernel from inside the VM. `cloud-init clean` is
  deliberately *not* run: these images have no datasource on a later boot, so
  wiping instance state would make that boot a first boot and regenerate the
  MAC-pinned netplan `gen-vm` goes out of its way to neutralise.

  Where it runs is the subtle part. `import_playbook` splices plays inline and
  does not dedupe, so an ungated import from all five leaves would slim six
  times on `vm-rocm-golden.yml` — five of them mid-chain, with real work
  still to come. That is a bug, not waste: `vm-rocjitsu.yml` installs rocBLAS
  with `update_cache: false` against lists an earlier pass would have deleted,
  and both DKMS builds read trees the opt-in purges remove. Each importing
  playbook therefore passes `image_slim_enable: false`, and because import
  vars propagate through nested imports, one `false` silences every pass
  beneath it. Exactly one slim pass runs per entry point and it is the last
  play in the run.

- **`gen-vm` compacts the backing image after the bake**, with
  `--no-compact` (or `VM_COMPACT=false`) to opt out. Once Ansible has
  finished, the backing image is rewritten with `qemu-img convert -O qcow2
  -c` and the before/after allocated size and ratio are printed into the bake
  log — that number is what the rest of the image-size work is measured
  against. zlib compression is safe here precisely because this is a
  *backing* file: in normal use every guest write lands in the overlay, so no
  compressed cluster is rewritten, and a ROCm tree is mostly ELF. The one
  exception is `--ansible-only`, which boots an existing backing as the
  writable root disk with no overlay in front; that mode compacts again at the
  end, and `--no-compact` is there for a rebuild loop that would rather stay
  uncompressed throughout. Nothing is
  flattened — the backing image is a byte copy of a standalone Ubuntu cloud
  image, so the convert is a pure recompress. It writes a sibling temp file
  and `os.replace`s only after `qemu-img info` confirms the result, so an
  interrupted convert cannot destroy an image that took an hour to bake, and
  a failed one warns and leaves the original in place rather than failing the
  bake. Skipped under `--no-backing`, where the image becomes the overlay and
  will be written to.

  **Measured, across all four bake lanes.** The two stages are complementary
  rather than redundant: the slim removes ~1.9 GiB of real files, and the
  compaction then finds a further 2.3–2.5x in what remains, because what
  remains is mostly ELF.

  | Lane | before | after slim | after compaction | total |
  |---|---|---|---|---|
  | `vm-ernic` | 6.41 GiB | 4.84 GiB | **2.89 GiB** | −55% |
  | `vm-rocm` | 10.5 GiB | 8.42 GiB | **3.44 GiB** | −67% |
  | `vm-rocjitsu` | 10.8 GiB | 8.80 GiB | **3.59 GiB** | −67% |
  | `vm-rocm-golden` | 11.2 GiB | 9.15 GiB | **3.90 GiB** | −65% |

  The ROCm guests compress at 2.45x against ernic's 1.67x, so the lanes that
  were worst off benefit most. Four images that totalled 38.9 GiB now total
  13.8 GiB.

- **The `vm-rocm` and `vm-rocm-golden` lanes now trigger on
  `ansible/playbooks/roles/**`.** They did not, and both run roles from there —
  `vm-rocm.yml` includes `ionic_image_prep`'s `kernel.yml` to install the pinned
  mainline kernel it boots, and the new `image_slim` runs last in every bake.
  Every bake and report lane also now lists `vm-slim.yml`. These filters
  enumerate playbooks by name rather than globbing `ansible/playbooks/*.yml`,
  so a newly added playbook is invisible to them until it is named: the lanes
  that actually execute a change were not the lanes being run on it, which is
  the same class of drift as a recipe kept in two places.

- **The performance badges now encode health rather than branding.** They used
  to carry the AMD/NVIDIA/Intel brand colours, so rocjitsu GEMM rendered red on
  its best day and none of the three ever changed — the colour half of each
  badge carried no information at all. Each badge now compares the latest
  reading against the mean of the previous five *distinct* readings and colours
  green at or above 95% of it, amber down to 80%, red below, with the delta
  appended to the message. Distinct matters: a history row is a *publish*, not a
  benchmark run, and any lane finishing re-records the other lanes' unchanged
  numbers, so a naive mean over the last five rows weights whichever plateau
  happened to be republished most. A reading with nothing to compare against is
  blue, not green — no verdict has been made — and a metric with no badge at all
  is grey `n/a`. The 95/80 dead band is wide on purpose: these benchmarks run
  against an emulated GPU over vfio-user and swing hard between runs.

- **An "all reports green" date badge**, served from `perf/badge-all-green.json`
  and shown on the README's report row and the site landing page. It is green
  with today's date while every one of the five report lanes has published a
  fresh passing report, amber carrying the last such date once any lane stops,
  and red `never` before the first one. Green needs both halves: a `pass` stamp
  *and* a report generated within 36 hours. A failing lane uploads nothing and
  its last good report stays on the branch, so the stamp alone would read green
  forever; freshness alone would call a fresh failure green. The date lives in
  its own `perf/green.json` rather than in `perf/history.jsonl`, because the
  history appends only when a benchmark number changes and the date has to be
  able to advance on a publish where nothing did.

- **`generate-vm-report.sh` stamps `Status: **pass**`** into each report's meta
  line, which is what the badge above reads. It is earned rather than
  decorative: the script runs under `set -e` and every benchmark path ends in
  `bench_failed`, so reaching the report heredoc at all means nothing failed.
  Reports already on `gh-pages` predate the stamp and parse as `unknown`, which
  is treated as not-green rather than as a pass. Override with `REPORT_STATUS`
  only if a caller has a verdict the script cannot see.

- **A `Site Script Tests` lane and `tests/test_render_site_perf.py`** — the
  repo's first Python tests, stdlib `unittest`, no dependency to install. Run
  them with `python3 -m unittest discover -s tests`. `render-site-perf.py` runs
  exactly once per publish, on a runner, against state that only exists on
  `gh-pages`, and `workflow_run`/`schedule` only ever run the default branch's
  copy of a workflow — so every bug in it used to be a post-merge bug, found by
  reading the published site afterwards. The lane covers the colour thresholds,
  the distinct-value collapsing, the green/stale/unstamped cases and the badge
  JSON shape in about a second, with no VM. It also drives
  `generate-vm-report.sh` against a dead SSH port and feeds the result to the
  renderer, so the two scripts cannot drift on the meta-line format without a
  PR going red.

- **Two opt-out knobs on `vm-rocjitsu.yml`'s firmware generation**, so the
  playbook can drive a build whose Ansible controller has no Docker daemon.
  `rocjitsu_generate_firmware` (default `true`) gates the seven controller-side
  tasks — the generation step is a `delegate_to: localhost` `docker run`, and a
  BuildKit `RUN --security=insecure` step has the CLI on `PATH` with no socket
  behind it. `rocjitsu_firmware_ip_discovery` (default `true`) appends
  `--no-ip-discovery` to the generator argv when false: `ip_discovery.bin` is
  per-config and has to match the rocjitsu build the *consumer* serves the
  device from, not the one that built the disk, so a published qcow2 must not
  bake one in. Defaults preserve current behaviour exactly. The two
  driver-packaged firmware assertions stay ungated — they only stat what
  `amdgpu-dkms-firmware` installed and need no controller Docker.

- **`.github/actions/report-image-size`**, wired into all four bake lanes.
  Prints the baked qcow2's allocated size and an in-guest `du`/`dpkg-query`
  breakdown. Purely diagnostic and non-fatal. The ROCm images are ~19–20 GiB
  of real allocation and nothing had ever measured why, so any attempt to
  shrink them would have been judged against a guess.

- `pciutils` in `packages.d/packages-default`, which backs the new PCI
  devices section below. See **Fixed** for why the report lanes now use
  that manifest at all.
- A **PCI devices** section in every VM report, from `lspci -nn`. This
  repository exists to run emulated PCI devices — ernic NICs, rocjitsu GPUs —
  and the reports described the guests without ever listing them.
- A repository-owned Pages site under `site/`, so the published `gh-pages`
  branch is no longer just a generated landing page plus raw report subtrees.
  The new layout is documentation-first, closer to the ROCm/rocm-ernic site:
  it adds a styled home page, report index, publishing-flow documentation, and
  a generated performance-trends page backed by retained badge history on
  `gh-pages`. `publish-pages.yml` now checks out the repository, stages the
  site content, seeds the trend renderer from the existing `perf/history.jsonl`
  record on `gh-pages`, regenerates the badges at `/perf/`, and then syncs the
  static site content and report artifacts together.
- `bench-compile.yml`, which compiles both `scripts/vm-report/*.hip` files on
  every pull request that touches them. Until now the only thing that ever
  compiled them was the rocjitsu report lane, which runs on push to `main` and
  needs a GPU, a VM and two and a half hours — so a benchmark that was not
  valid C++ could sit on `main` indefinitely, and did. This lane installs
  hipcc and the hipFile SDK from the same TheRock `stable` channel the guests
  use — pinned to the `ubuntu2404` path, because the runner is `ubuntu-24.04`
  while the rocjitsu guest is built `--release resolute` and takes
  `ubuntu2604` — and runs the compile only: no GPU, no VM, and it is
  path-filtered to `scripts/vm-report/**` and the workflow itself, so it costs
  nothing on the PRs that do not touch the benchmarks. It compiles with
  `-Wall -Wextra`, which is stricter than the report script's own line, and
  without `-Werror`, so only hard errors fail it.

- `--mac ADDR` (`VM_MAC`) on `run-vm` and `gen-vm`, which sets the management
  NIC MAC instead of deriving it from the SSH port. Images this repo's
  `gen-vm` builds today do not need it — their netplan matches on interface
  name — but images it built before `3969f07` pin `match: macaddress:` to
  whatever MAC they saw at their own first boot, which is not necessarily one
  qemu-tool will pick again; an image built elsewhere may do the same. The NIC
  then comes up unconfigured and only SLIRP's fallback eventually gets an
  address on it, slowly. `--mac` makes qemu-tool present the MAC such an image
  expects, so it can be run as-is rather than rebuilt. See **Upgrading** above
  for how to find out what a given guest pinned. The value is validated as a
  unicast MAC up front, because qemu rejects a malformed one at
  device-creation time, long after `gen-vm` has fetched an image and built a
  seed.

- `publish-pages.yml`, now the only workflow that writes the site. The report
  lanes upload a named artifact and stop; this assembles them onto a
  `gh-pages` branch behind a landing page at `/`, with the single-VM report
  at `/1vm/` and the two-VM pair at `/two-vm/` and `/two-vm/vm2/`. It fetches
  the latest artifact *by name* rather than from the run that triggered it,
  so a lane that has not run for a week still contributes its last report and
  the site is never partial. Each lane's subtree is synced with its own
  scoped `--delete` instead of one delete over the whole site, so a lane
  whose artifact has expired keeps the report it last published, and a
  `perf/` record written by a future perf lane survives without needing to be
  named. A push rejected by a concurrent writer is retried from the new tip.
- PyPI publishing, so `pipx install qemu-tool` needs no checkout and no
  downloaded `.deb`. `release.yml` uploads via Trusted Publishing against a
  `pypi` environment rather than a stored API token, and runs last: a PyPI
  version can never be reused even after a delete, so publishing it before
  the deb has built would burn the version for a release that then has to be
  cut again as the next one. `qemu/pyproject.toml` gains the metadata a
  project page needs — readme, classifiers, keywords and URLs. The readme is
  written inline because the sdist root is `qemu/`, so `../README.md` is
  outside the project and cannot be packaged, and because the repo README
  documents compose stacks, Ansible and libvirt that a `pip install` does not
  install. `package.yml` and `release.yml` both run `twine check --strict`,
  so metadata that PyPI would reject fails on a PR rather than at tag time.
- `scripts/release.sh <version>`, which cuts a release from a clean `main`:
  it stamps `qemu/pyproject.toml`, generates the `qemu/debian/changelog`
  stanza from the `[Unreleased]` section of this file — preserving the
  Added/Changed/Fixed/Removed grouping as dpkg `[ Section ]` markers, since
  flattened into one list a removal reads exactly like an addition —
  retitles that section as the new version, commits signed-off and makes a
  signed tag. `--dry-run` shows the generated stanza and touches nothing. It
  never pushes; it prints the command that does. A failed commit restores
  the tree, which is safe because it refuses to start on a dirty one.
- A `verify-version` job gating `release.yml`. Nothing is built or published
  unless the tag, `qemu/pyproject.toml` and `qemu/debian/changelog` agree on
  the version and `CHANGELOG.md` has a heading for the tag. v1.3.0 shipped
  with no tag at all and every check stayed green, because the tag was the
  only thing that would have disagreed and nothing compared it to anything.
- A self-contained wheel. The compose stacks, both package manifests,
  `env.example` and the man page now ship inside the Python distribution, so
  `pipx install qemu-tool` is a working tool rather than a degraded one —
  previously a non-editable install could not locate a compose stack or the
  default package manifest at all. Bringing a stack *up* still needs
  `QEMU_TOOL_SRC` pointing at a checkout, because every stack builds
  qemu-tool from source inside its container and neither a wheel nor the
  `.deb` is a source tree; the README says so now. `pyproject.toml` maps
  them in from where they already live via
  `[tool.setuptools.package-dir]`, so `qemu/compose/`
  and `qemu/packages.d/` stay put and there is no second copy to keep in
  sync. They are namespaced under `qemu_tool.share` rather than directly
  under `qemu_tool`, because a data package named `qemu_tool.compose` would
  collide with the `compose` module and `importlib.resources` would silently
  resolve to the wrong directory.
- Per-user fallbacks for the two paths a rootless install cannot have:
  `$XDG_CONFIG_HOME/qemu-tool/env` for settings (searched between `qemu/.env`
  and `/etc/qemu-tool/env`) and `$XDG_DATA_HOME/qemu-tool/images` for images.
  The images default falls back only when `/var/lib/qemu-tool/images` is not
  *writable*, so a user outside the `kvm` group gets a usable directory
  instead of a permission failure on the default.
- `package.yml`, replacing `deb-package.yml`, now covering the wheel as well
  as the deb: it builds both, rebuilds the wheel from the sdist to prove the
  sdist carries the same data, and installs the wheel into a bare
  `python:3.12-slim` with no `/usr/share/qemu-tool` and no checkout to prove
  a pipx install resolves every stack and manifest. See `ci.md`.

- `rocjitsu_gpu_test`, a repo-local role that runs HIP workloads against a live
  rocjitsu vfio-user server: a scratch-free `vector_add`, a four-kernel
  private-segment repro, and an `hsa-snoop` trace of a dispatch on the emulated
  device. It runs from `vm-rocjitsu-test.yml` against a booted guest rather
  than at image build, because the server has to be serving. The repro carries
  a per-kernel watchdog and is run with `async`/`poll`: a scratch-starved
  dispatch hangs rather than failing, and the wedged ROCr thread leaves an
  unreapable zombie whose stdout never closes, which blocks a plain `command:`
  forever regardless of `timeout(1)`.
- hsa-snoop 1.1.1 in the rocjitsu guest image, with `bpftrace`. Pinned to a
  release tag rather than the rolling `latest` pre-release, so two builds of
  the same commit install the same bits. The packaged system-wide collector is
  disabled: it polls queues for its `:9488` exporter, which is free on real
  hardware but competes with the workload on a device that serves
  single-threaded. The test role invokes hsa-snoop per-workload instead.
- `ionic_image_prep`, a repo-local Ansible role that prepares a guest image for
  rocm-ernic's ionic mode: a pinned mainline kernel from `kernel.ubuntu.com`,
  the DKMS and rdma-core toolchain, the `1dd8:100a` `pci.ids` entry, the
  `modules-load.d` drop-in and the rdma-core provider stamp. Collection 0.2.0
  removed `ernic_image_prep` and now assumes an already-prepared guest; this
  repo builds its own with `gen-vm`, so it owns that preparation.
- `smoke-test-rocm-two-vms` and `vm-report-two-vms` workflows, replacing
  `2vm-smoke-test` and `2vm-vm-report`. Guest vCPU and memory are derived from
  the runner rather than fixed, with a floor of 4 vCPUs per guest.
- `ansible/playbooks/vars/ernic-pins.yml`: the mainline kernel ref and the
  rocm-ernic source commit, each written once and read by both plays.
- `qemu/env.example`, one settings template for the whole tool, replacing the
  four per-stack `env.example` files. Copy it to `qemu/.env`; `gen-vm`,
  `run-vm` and `compose` all read that one file. Every `VM_*` key maps to the
  flag of the same name, so `VM_VCPUS` is `--vcpus` and `VM_IMAGES_DIR` is
  `--images`, and the file is searched for at `--env-file`, `$QEMU_TOOL_ENV`,
  `./.env`, `qemu/.env`, then `/etc/qemu-tool/env`. Values apply lowest to
  highest from the defaults, a `--domain` XML, the file, then explicit flags,
  so a flag always beats the file. One-shot actions (`--dry-run`, `--force`,
  `--restore-image`, `--ansible-only`, `--nvme-recreate`) are deliberately not
  readable from it.
- `--env-file` on `gen-vm`, `run-vm` and `compose`.

### Changed

- The rocjitsu benchmark numbers pick their own SI prefix instead of always
  being reported in G-units. The GPU is attached over vfio-user, so the same
  benchmark spans five orders of magnitude between bare metal and the guest —
  231 GFLOP/s against 1.88 MFLOP/s — and a fixed unit renders one of the two
  unreadably, as `0.00187734275 GFLOP/s` on a shields.io badge. The value now
  selects between T, G, M, k and none, rounded to three significant figures,
  for the report table and both badges. The benchmarks themselves still emit
  `gflops=` and `read_gbs=`, so the parse and the raw output block are
  unchanged. The table carries a note saying the low absolute numbers are
  expected of a vfio-user guest and that the trend is what to watch.

- `vm-report` and `vm-report-two-vms` no longer publish the site themselves.
  Both called `actions/deploy-pages` with their own full `_site/`, and a Pages
  deploy replaces the whole site, so whichever ran last won and the other
  lane's report vanished — with both workflows reporting success. They now
  upload an artifact and `publish-pages.yml` assembles the site. The second
  guest's report moves from `site/2vm` to `site/vm2`, since nested under
  `/two-vm/` the old name read as a duplicate of its parent.

- The `.deb` no longer ships the bundled copy of the data the wheel carries.
  It installs it at the FHS locations as before, and `debian/rules` strips the
  duplicate from `dist-packages` at `dh_installdeb` — not at
  `dh_auto_install`, where `dh_python3` re-stages the package afterwards and
  silently undoes the removal. The `/usr/share/qemu-tool` copies keep
  precedence at runtime, so editing the installed files still takes effect.
- **rocm-ernic is now ionic-based.** Upstream deleted the out-of-tree
  `rocm_ernic_eth`/`rocm_ernic_rdma` drivers and the patched verbs provider on
  2026-09-16. The guest now builds upstream `ionic` + `ionic_rdma` as the
  `ionic-ernic` DKMS package and uses stock rdma-core's `providers/ionic`; the
  emulated device moved from `1022:8000` to Pensando `1dd8:100a`.
- `ansible-playbook-test` split into per-profile workflows (`-rocm`,
  `-rocjitsu`, `-ernic`, `-rocm-golden`) sharing a `setup-vm-job` action,
  and every workflow renamed to a consistent `qemu-minimal - <name>` form.
- `requirements.yml` pins the rocm-ernic collection to an upstream git SHA.
  Galaxy publishes only 0.1.0, which is the pre-ionic collection, so the
  previous `>=0.1.0` could never have resolved to 0.2.0.
- Container images move off the previous pins: rocm-ernic to
  `20260919.g959f0cf` (`ernic.6ca9a46` → `ernic.0b48aa1`), qemu to
  `20260924.ge1cd640`, and rocjitsu to `20260924.gad7a357-rocjitsu.c85bb75`
  (`rocjitsu.20d4ce1` → `rocjitsu.2d8a73f` → `rocjitsu.8e01a5a` →
  `rocjitsu.c85bb75`).

  rocjitsu was built from rocm-systems `develop` at
  `8e01a5a3fbee92f2b570dde97f314000d5226327`, which is where the vfio-pci work
  landed — 14 commits ahead of the pin before it under `emulation/rocjitsu`,
  including the `vram_store.cpp` 16-bit `atomic_load` and `compare_exchange`
  fixes. It now tracks `c85bb752577b6608745f4ff7835e3da91a190795`, a further
  100 commits on (`ahead 100, behind 0` — a straight fast-forward), of which 22
  are `[rocjitsu]`. Those are host-side footprint and throughput work rather
  than device-model changes: lazily constructed wavefronts instead of 16,384
  built at VM init (#11952), pooled KFD page-table nodes (#11951), lazy SGPR
  chunks (#11948), cached MTYPE lookups and sharded reader counters
  (#11949, #11950).

  Nothing guest-visible moved with it, which is the point worth recording.
  `gfx1250_mi455x.json` is byte-identical across the two images, as is the
  output of `vfio_guest_firmware.py --set gap` and the installed package set;
  the only config edits anywhere in the image are to `gfx1100_w7900.json`
  (`sgprs_per_wf` 104 → 106) and a new `gfx1251_synthetic.json`, neither of
  which this repo serves. In particular **none of this touches the guest
  scratch path**, so `vramlimit=1024` in `amdgpu-probe` stays exactly as it is
  — see the note there.

  `vfio_guest_firmware.py` did gain a `--generation gfx1250` flag, mutually
  exclusive with `--config`, for a caller with no rocjitsu config on disk (it
  leaves `config` null in the manifest). This repo generates stubs inside the
  container on the controller, where the config does exist, so it is unused
  here; it is the flag to reach for if firmware generation ever moves into the
  guest.

  Note that rocjitsu and qemu no longer share a CI build sha. That is fine and
  deliberate: they only have to agree on libvfio-user, which is unchanged at
  `vfu.8039244`. Do not "fix" the mismatch by rebuilding qemu unless
  libvfio-user itself moves.
- `spell-check` runs `codespell` instead of `pyspelling`/aspell. codespell
  matches a fixed list of known misspellings rather than validating every word
  against a dictionary, so the 441-entry `.wordlist.txt` is gone: hostnames,
  flags, image tags and hex fragments are no longer words anyone has to
  allow-list. Configuration is `.codespellrc`, and the workflow runs a bare
  `codespell` so a local run is the same command. It also covers the whole
  tree, not just `**/*.md`.
- ernic guests now get 4 vCPUs. `ionic_lif_size()` derives its EQ count from
  `num_online_cpus()` and `ionic_create_rdma_admin()` rejects fewer than
  `IONIC_EQ_COUNT_MIN`, so at 2 vCPUs `ionic_rdma` could never probe.

### Fixed

- Both rocjitsu-family report lanes failed on every push to `main` since RVS
  was added, at `Install ROCm Validation Suite`: the task asked apt for
  `amd-smi-lib` and `rocm-validation-suite`, which are `repo.radeon.com`
  names, while the guest resolves against TheRock. TheRock carries amd-smi as
  `amdrocm-amdsmi` and does not package RVS at all, under any name. The
  amd-smi request is renamed, and RVS now comes from AMD's standalone tarball
  at `repo.amd.com/rocm/rvs/tarball/`, unpacked into its own `/opt/rvs`
  prefix — not over the versioned ROCm tree, which apt owns and whose `bin`,
  `lib`, `include` and `share` the tarball would collide with. The task also
  had no `become: true`, so it would have failed on permissions next; the
  availability error simply fired first. `rocjitsu_gpu_test` follows the new
  prefix. Only `amdrocm7` tarballs are published, but every soname RVS needs
  is one TheRock 10.0 ships, and TheRock's own libraries pull `rocm_sysdeps`
  and `llvm` in through their `$ORIGIN` rpaths — verified by running the
  1.5.125 tarball against a bare 10.0.0-4 tree with nothing else on the
  library path. See #153.
- The published `/1vm/` report carried a nested copy of the whole site —
  `1vm/index.md` alongside `1vm/reports.md`, `1vm/documentation.md`,
  `1vm/publishing.md`, `1vm/assets/` and `1vm/perf/`. `vm-report.yml` checks
  out the repository, which populates `site/` with the repository-owned pages,
  then generated its report into that same `site/` and uploaded the whole tree
  as the `vm-report-1vm` artifact. The duplicated pages declare absolute
  permalinks (`/reports/` and friends), so they silently contended with the
  real root pages for those URLs. Both `vm-report` and `vm-report-two-vms` now
  generate into a lane subdirectory and upload only that — `site/1vm/`, and
  `site/two-vm/` plus `site/two-vm/vm2/` — the shape the rocjitsu and
  hipfile-fio lanes already used. `publish-pages.yml` syncs with `--delete`,
  so the stale files clear on the next publish without touching `gh-pages`
  by hand.
- Every published report said `nvme-cli unavailable` under **NVMe**, three of
  them next to a real device. `gen-vm` defaults `--packages` to
  `packages-default`, which carries `nvme-cli`, but all eleven `gen-vm` call
  sites in CI override that to `none` — a choice that arrived unexplained with
  the first `vm-report` workflow and was copied ever since. `vm-report` passes
  `--nvme 1`; `vm-report-rocjitsu` and `vm-report-hipfile-fio` reach the same
  place through `VM_NVME: "1"` in their compose stacks. All four report lanes
  now pass `--packages qemu/packages.d/packages-default`, so a report describes
  the guest a plain `gen-vm` gives you rather than a stripped-down one. That
  manifest is longer than `none`, so the lanes' SSH waits are worth watching if
  cloud-init ever slows. `packages-minimal` is left alone.
- Every published VM report linked its commit to `/commit/unknown`. All four
  pages — `1vm`, `two-vm`, `two-vm/vm2` and `rocjitsu` — carried the literal
  text `Commit: unknown` wrapped in a dead link, because
  `generate-vm-report.sh` resolved the SHA with `git rev-parse --short HEAD`
  and every report lane runs the script inside a container, where that call
  fails. `2>/dev/null` hid the reason, so it silently fell through to the
  `unknown` fallback; whether git is absent from the container images or its
  dubious-ownership check rejects the checkout was not pinned down, and the
  fix short-circuits both. The
  script now prefers `GITHUB_SHA`, which Actions always sets, and keeps git
  only for local invocation; the link carries the full SHA while the text
  shows the short form. When there is genuinely no commit to point at it
  emits plain text instead of a link, so the dead-link case cannot come back.

- `gemm-hipfile-bench` double-counted its device offset and aborted the whole
  rocjitsu report at block 16 of 32, reporting
  `warm hipFileRead block 16 returned -5022 of 1048576`.
  `hipFileRead`'s second
  argument is `buffer_base` and its fifth is `buffer_offset`, applied to that
  base; both read loops passed an already-advanced `dev + blk * kBlock` *and*
  the same increment again as the offset, so the effective destination was
  `dev + 2 * blk * kBlock`. The buffer is registered for 32 MiB, which makes
  block 15 the last one fully in range and block 16 the first to start past
  the registration, which the library reports as `-5022`,
  `hipFileInvalidValue`. Both loops now pass `dev`, the pointer
  `hipFileBufRegister` was given. Note that the benchmark's own correctness
  gate could not have caught this: it fails only when `failures` — elements
  exceeding `kTolerance`, 1e-3 — is non-zero, and `kBOffset` is 64 KiB, so
  both GEMM operands sit inside block 0, the one block the old arithmetic
  addressed correctly. Verified instead with an ad-hoc harness on the
  development VM, reading a 32 MiB random file from its NVMe and comparing
  device memory against `pread`: all 32 blocks match byte-for-byte. The
  benchmark then ran to completion for the first time — it had only ever been
  compile-verified before. Ten runs on that VM gave a `read_gbs` between 0.115
  and 0.151, which the report renders as 115–151 MB/s; note that the ~30%
  run-to-run spread is wider than the trend the badge is meant to show, so the
  single published figure should not be read as precise.

- Neither rocjitsu benchmark had ever compiled. `sgemm-bench.hip` and
  `gemm-hipfile-bench.hip` both used `goto cleanup` to reach a single cleanup
  block, and every one of those jumps crossed the initialisation of a variable
  declared later in the same scope — `block`, `grid`, `max_abs_error`,
  `start`, `seconds` and the rest. That is ill-formed C++, not a warning, and
  clang rejected it: 11 errors for `sgemm-bench.hip` against gfx1250. The
  failure stayed invisible for as long as the lane reported a blank line,
  because hipcc writes its diagnostics to stderr and the report script only
  captured stdout. Both files now release their device buffers, file
  descriptor, hipFile handle and driver through scope guards and return
  directly, so no jump crosses an initialisation. Guard declaration order is
  load-bearing: reverse-destruction order reproduces exactly what the
  `cleanup:` block did. Exit codes and every diagnostic string are unchanged.

- The hipFile benchmark reported "hipFile headers or library unavailable" on a
  guest that had the SDK installed. `run_rocjitsu_hipfile` probed only for the
  nested `include/hipfile/hipfile.h`, but TheRock — the stream
  `vm-rocjitsu.yml` uses — ships the header flat at `include/hipfile.h`, so the
  probe never matched and the lane exited before producing a `read_gbs`
  metric. The probe now accepts either layout, as the compile line below it and
  the benchmark's own `__has_include` already did.

- The rocjitsu guest never had the hipFile SDK in the first place, so fixing
  the probe alone would only have made it report the truth. `vm-rocjitsu.yml`
  listed `amdrocm-runtime-dev`, which depends on `amdrocm-sysdeps`,
  `amdrocm-runtime` and `amdrocm-llvm-dev` and nothing else — the development
  VM that the benchmark was proven on had `amdrocm-hipfile-dev` installed by
  hand. It is now in `rocm_setup_minimal_packages`, so a freshly generated
  image can run `gemm-hipfile-bench` and produce a `read_gbs` metric instead of
  aborting the report.

- The management and multicast NICs of one guest were given the same MAC.
  `_mcast_args` derived its address from the SSH port with the same
  arithmetic as `_mgmt_mac` rather than calling it, so `--mcast-group` put
  two interfaces on one address and the guest answered ARP for whichever
  came up first. The NIC index is now a byte of its own —
  `52:54:00:<index>:<hi>:<lo>` — so the management, multicast and data NICs
  cannot collide. The management NIC keeps the address it already had, so
  existing images that pin it still match. The data NIC gained an explicit
  MAC at the same time: it had none, which meant QEMU's built-in default
  `52:54:00:12:34:56` — exactly the address older guest images pin their
  netplan to, so a guest with both NICs could match its management netplan
  against the data NIC.

- The rocjitsu report lane reported its failures as a blank line. The
  guest-side benchmark scripts run under `set -euo pipefail`, and their
  `hipcc=$(command -v hipcc || ls /opt/rocm*/bin/hipcc ... | head -1)` probe
  fails the whole assignment when no `hipcc` exists: the unmatched glob makes
  `ls` exit non-zero and `pipefail` carries that out, so `set -e` killed the
  script one line above the `hipcc unavailable` guard written for exactly
  that case — with nothing printed, `ls` stderr being discarded. The
  `rocm=$(for ...; done | head -1)` hipFile probe had the same shape. Both
  now tolerate the empty result and reach their guard, and a benchmark that
  fails with no output at all is reported by name rather than as an empty
  `printf`. This is why `vm-report-rocjitsu` failed on its first run, took
  the `publish-pages` artifact with it, and left `/rocjitsu/` a 404 with two
  broken shields.io endpoint badges on the README.
- `scripts/release.sh` dropped every paragraph after the first in a
  multi-paragraph `CHANGELOG.md` bullet. A blank line ended the bullet, so
  the indented paragraph that followed matched the continuation rule but
  found an empty buffer and was discarded — silently, because the shortened
  stanza still parses. Blank lines no longer terminate a bullet, and a
  nested markdown item now becomes an entry of its own instead of being
  appended to its parent with a literal `- ` left mid-sentence.
- The wheel and sdist ship the MIT licence text. `license-files` was unset
  and `LICENSE` lives above the sdist root, so the PyPI artifacts carried
  only the `License: MIT` metadata string — not the text MIT requires be
  included in all copies. `qemu/LICENSE` is a symlink to the repo's, so
  there is no second copy to drift.
- `build-essential` is installed before `dpkg-buildpackage` in both
  `package.yml` and `release.yml`. `dpkg-checkbuilddeps` treats it as an
  implicit build dependency of every source package, even an arch-all
  Python one that compiles nothing, and the runner image does not ship it.
  Neither deb build had ever run on a GitHub runner to find out.
- The container jobs in `package.yml` pin `shell: bash`. The runner chose
  `sh -e` for the `ubuntu:24.04` container despite bash being installed
  there, and dash has no `set -o pipefail`, which every assertion step
  opens with.

- `vm-rocjitsu.yml` no longer stubs over the real gfx1250 firmware.
  `vfio_guest_firmware.py` changed contract: its default output is now the
  "gap" set -- `gc_12_1_0_imu.bin`, `gc_12_1_0_mes.bin`, `gc_12_1_0_mes1.bin`
  and `ip_discovery.bin`, the files no driver release ships -- which lands
  beside the packaged blobs instead of over them. As of amdgpu 31.60,
  `amdgpu-dkms-firmware` ships real `gc_12_1_0_mec.bin`,
  `gc_12_1_0_mec_1.bin`, `gc_12_1_0_rlc.bin`, `gc_12_1_0_rlc_1.bin`,
  `gc_12_1_0_uni_mes.bin` and `sdma_7_1_0.bin`, and `amdgpu-dkms` depends on
  it. That, plus `imu` from the generator, covers what upstream's
  `docs/qemu-vfio.md` calls for.

  Those blobs install under `/lib/firmware/updates/amdgpu/`, not
  `/lib/firmware/amdgpu/`. The kernel searches `updates/` first, so they take
  precedence over anything of the same name written into the base tree — which
  is why the gap set is safe to copy in alongside them.

  The playbook asserted on `gc_12_1_0_rlc_1.bin`, now deliberately absent, so a
  working generator failed the build. It asserts on `imu` instead, which is in
  both sets and in neither package. The separate `rj-ip-discovery` call is gone
  — the generator emits `ip_discovery.bin` itself, so that call overwrote what
  had just been produced. The `uni_mes` → `mes`/`mes1` copy is gone too, and
  had become actively wrong: it overwrote the generator's real `mes`/`mes1`
  stubs with the packaged `uni_mes` blob. A new guest-side check names any
  missing packaged blob, because the driver otherwise reports only `MES
  firmware reports incorrect version in ucode binary` or a bare `-2`. Set
  `vm_rocjitsu_firmware_set=full` for a guest on a pre-31.60 driver release.

  That check initially looked in `/lib/firmware/amdgpu/`, where it found only
  the stubs an earlier `--set full` run had left behind. It therefore passed on
  a guest carrying stale debris and failed on a freshly built one that was
  entirely correct. It now checks `/lib/firmware/updates/amdgpu/`, against the
  package's own file list.
- HIP kernels with a private segment (scratch) now complete on the emulated
  gfx1250 instead of hanging forever. `amdgpu-probe` passed
  `amdgpu.vramlimit=256`; upstream's `qemu-vfio.md` says 1024, and it is not a
  performance knob. ROCr provisions queue scratch out of that budget at the
  occupancy the device advertises, so a kernel with no private segment is
  unaffected — `vector_add` always passed in under a second — while one with a
  private segment waits on an allocation that never arrives. The dispatch never
  fails, so `hipDeviceSynchronize()` simply does not return and no ordinary
  timeout catches it; the wedged ROCr thread then sits in an uninterruptible
  KFD ioctl holding a KFD mutex for the rest of the boot, so only the first
  such result in a boot means anything.

  This is independent of `vram_aperture_bytes` in the rocjitsu config, which is
  the BAR window — upstream leaves that at 256 MiB alongside a 1 GiB
  `vramlimit`. Conflating the two sent this investigation down a dead end for
  some time, so it is worth stating plainly. The A/B is clean: the same server
  build, with only `vramlimit` changed, hangs at 256 and passes all four repro
  kernels at 1024.
- `amdgpu` now probes on the rocjitsu emulated device instead of oopsing the
  guest. Two independent faults, both of which took the machine down hard
  enough that `sudo amdgpu-probe` returned only `Killed`:
  - The device is exposed with `rombar=0`, so there is no option ROM and
    `amdgpu_device_init` takes its "VBIOS image optional" path, leaving
    `adev->mode_info.atom_context` NULL. `amdgpu_ras_init` then queries the RAS
    capability from the VBIOS and the atomfirmware helpers dereference that
    field unguarded, oopsing in `amdgpu_atom_parse_data_header`.
    `vm-rocjitsu.yml` now patches the DKMS source to return early when
    `atom_context` is NULL, matching the guard `amdgpu_ras_get_quirks` already
    has on the same field one function above.
  - `amdgpu-probe` passed `ip_block_mask=0x3f`, taken from upstream's
    `qemu-vfio.md`. That is correct for upstream's driver, where the compute IP
    blocks enumerate as indices 0..5 ending in `mes`; this DKMS build
    enumerates an extra `ras_v1_0` at index 5, so `mes_v12_1` lands at 6 and
    `0x3f` masks it off. `gfx_v12_1` needs MES to resume the command processor,
    so the probe oopsed in `gfx_v12_1_xcc_cp_resume`. Now `0x7f`.

  With both applied the probe completes, `/dev/kfd` appears, and `rocminfo`
  reports `gfx1250` with 32 CUs.
- `gen-vm` guests no longer lose networking when the MAC qemu-tool presents
  changes. The guest MAC is derived from the SSH port, and guests were ignoring
  the seed's `network-config` and falling back to cloud-init's own, which pins
  the interface to the MAC seen at creation time. Booting such an image again
  then left the NIC `unmanaged` with no address — on a different port, but also
  on the same one, including the default: before `4532f91` the slirp path
  passed no `mac=` at all, so QEMU's built-in `52:54:00:12:34:56` applied and
  got baked into the guest, while every later boot presents the derived
  address. A guest built with `--mgmt-tap` already got the derived MAC and so
  only broke when the port changed. In every case slirp's `hostfwd` still
  completed the TCP handshake, so SSH reported `Connection timed out during
  banner exchange` rather than `refused`, and `gen-vm` `--ansible-only` sat in
  `_wait_for_ssh` for its full 600 s without ever reaching the playbook. First
  boot now overwrites the rendered
  `/etc/netplan/50-cloud-init.yaml` with a `name: "en*"` match, so the MAC
  stops being load-bearing. Existing images keep the old pin; regenerate, or
  repoint netplan in the guest.
- `vm-rocjitsu.yml` now resolves the ROCm install prefix and writes
  `/etc/ld.so.conf.d/rocm.conf` and `/etc/profile.d/rocm.sh` against it.
  TheRock installs to a versioned `/opt/rocm/core-10.0`, but `rocm_setup`
  hardcodes the pre-TheRock `/opt/rocm/lib` and never sets `PATH`, so the
  linker resolved no ROCm libraries (`ldconfig -p | grep -c hsa-runtime` was 0)
  and `rocminfo` was `command not found` despite being installed. Apt then
  helpfully offers the universe 5.2.3 package, which the play already pins to
  priority `-1`. This is a workaround for
  [batesste-ansible#248](https://github.com/sbates130272/batesste-ansible/issues/248)
  and should be dropped once the role derives the prefix itself.
- The ernic configure play supplies `ernic_guest_vm_ip`, which
  `ernic_guest_setup` asserts on and defaults to empty. Derived as
  `192.168.200.<10 * vm_index>`, matching upstream `vm-register.yml`.
- `ernic_source_repo_version` is pinned to the same commit as the collection.
  It defaults to `main`, so the sources built in the guest could come from a
  different tree than the roles building them.
- `ansible-playbook-test-ernic` now triggers on `ansible/playbooks/roles/**`
  and `vars/ernic-pins.yml`. Both are inputs to `vm-ernic.yml`, but neither was
  in the workflow's `paths`, so a change to `ionic_image_prep` or to the kernel
  and source pins reported all checks green without the ernic lane having run
  at all.
- `ionic_image_prep` no longer corrupts `pci.ids`. hwdata already lists
  `1dd8:100a` (as `DSC Serial Port Controller` — the emulated NIC reuses a real
  pair), and the presence check grepped for our own entry text, so it never
  matched and appended a duplicate device id. pciutils refuses to parse a file
  containing one, which left `lspci` resolving no names for any device on the
  bus. The check is now a block-scoped `awk` scan for the device under its
  vendor, and a post-merge `lspci` parse check fails the play if a merge ever
  does break the file.

### Removed

- `qemu/gen-vm` and `qemu/run-vm`. `qemu-tool gen-vm` and `qemu-tool run-vm`
  have been the maintained path for some time and the two bash scripts had
  drifted; keeping both meant every flag had to be added twice. `shell-check`
  now lints only the two `libvirt/` scripts.
- The four per-stack `qemu/compose/*/env.example` files, superseded by
  `qemu/env.example`.
- The `smoke-test` workflow, which drove the removed bash scripts.

## [v1.3.0] - 2026-09-15

### Added

- `qemu-tool list` subcommand: lists every `qemu-system-*` process on the node,
  including VMs inside containers (attributed back to the container name), with
  vCPU count, memory, forwarded SSH port, KVM state, uptime and attached
  vfio-user sockets. `--json` for machine-readable output, `--qemu-tool-only`
  to filter.
- VM identity markers: `run-vm` and `gen-vm` now stamp each VM with
  `-name guest=<vm-name>,debug-threads=on` and a deterministic
  `-uuid <uuid5(namespace, "<role>:<vm-name>")>`. `list` recomputes the UUID
  from the guest name to identify qemu-tool's VMs exactly, and to distinguish a
  transient `gen-vm` build VM from a running `run-vm` VM. Both options are
  generic, so they work on amd64, arm64 and riscv64 alike.

### Changed

- `--vm-name` now rejects a comma. A comma terminates a QEMU option value, so
  it silently corrupted `-name`, `-uuid`, `-drive file=` and `-chardev path=`.

### Fixed

- The Debian package declared no dependencies beyond the Python interpreter.
  It now `Depends` on a QEMU system emulator and `qemu-utils`, `Recommends`
  `cloud-image-utils`, `openssh-client` and `wget` for `gen-vm`, and `Suggests`
  `ansible`, `dnsmasq-base`, `docker.io` and `iproute2` for the optional paths.

## [v1.2.0] - 2026-08-31

### Added

- `python3-qemu-tool` Debian package for system-wide installation via `dpkg`/`apt`
- Man page `qemu-tool(1)` installed to `/usr/share/man/man1/`
- `qemu/packages.d/packages-default`: package manifest moved into `qemu/` so it
  is self-contained within the deb build tree; installed to
  `/usr/share/qemu-tool/packages-default`
- CI: parallel `build-deb` job in `release.yml` uploads the `.deb` to GitHub Releases

### Changed

- Default image directory changed from `../images` (repo-relative) to
  `/var/lib/qemu-tool/images`; the installer creates the directory owned
  `root:kvm` with mode `2775` (setgid for kvm group inheritance)
- Default package manifest path changed from the repo-relative path to
  `/usr/share/qemu-tool/packages-default`

## [v1.0.0] - 2026-08-05

### Added

- `qemu/gen-vm`: cloud-init based VM creation for x86_64, ARM64, and RISC-V
- `qemu/run-vm`: flexible QEMU runner with NVMe, VFIO, CXL, VirtFS, QMP, and
  multicast NIC support
- `libvirt/virt-install-ubuntu`: libvirt VM creation via `virt-install`
- `libvirt/create-nvme`: helper to generate NVMe XML fragments for libvirt
- `packages.d/packages-default`: broad development and debugging package manifest
- `packages.d/packages-minimal`: minimal package manifest (`emacs-nox`, `fio`,
  `sysstat`, `tree`)
- `ansible/playbooks/vm-setup.yml`: post cloud-init Ansible playbook using the
  `sbates130272.batesste` Galaxy collection
- `udev/99-qemu-minimal-vfio.rules`: udev rules for VFIO device permissions
- `udev/install-vfio-rules`: installer script for the udev rules
- Shared backing-file workflow allowing multiple VMs to share a single
  read-only qcow2
- `RESTORE_IMAGE` mode to recreate a VM overlay from an existing backing file
- CI workflows: shell-check, smoke-test (x86/arm64, Noble/Resolute),
  ansible-setup-test, spell-check, and release
