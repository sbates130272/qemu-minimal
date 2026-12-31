# Agent Context for qemu-minimal

Practical facts for AI agents (and humans) working in this repo. Keep this
file up to date as infrastructure changes.

---

## Repository layout

- `qemu/` — qemu-tool Python package (installed as a Debian package or via pipx); the sources are in `qemu/qemu-tool/`, imported as `qemu_tool`
- `qemu/stacks/` — the fleet XML settings files, and the only settings files in the repo: `rocm-golden.xml`, `helios-tray.xml`, `mi355x-server.xml`, `xio.xml`, `storage.xml`. It is a sibling of `qemu/compose/` and `qemu/packages.d/` and is mapped in place by `package-dir`, for the same reason they are: these are data the wheel ships, not Python source, so they do not belong under `qemu/qemu-tool/`
- `qemu/compose/` — exactly five stacks, each **generated** by `qemu-tool gen-compose` from the fleet file of the same name; do not hand-edit one. `--profile metrics` adds Prometheus+Grafana to any of them
  - `rocm-golden/` — the default stack: two guests from the published rocm-golden qcow2, each with a GPU, an NVMe, an ernic with P4 in guest scope and an SDXI device. The stack `qemu-tool compose` runs when given no `--stack`, and the one `quick-start` renders
  - `helios-tray/` — one VM with 4 GPUs, 8 ernics and an SDXI device; the stack behind `quick-start --flavor helios`
  - `mi355x-server/` — MI355X-shaped PCIe topology: one EPYC socket, 8 GPUs, 8 NICs and 8 PCIe switches per VM, one NIC + one GPU below each switch. 8 ernics per VM means 8 *mesh nodes* per VM, so the fleet caps at 4 VMs, not 40 — see its README. Nothing in CI boots it: `Gen Compose Check` renders it and checks the switch topology, and `quick-start --flavor mi355x` is the way to run it
  - `storage/` — two guests that are not alike: a GPU client with a GPU, SDXI, one NVMe and three ernics (the mesh, an S3-over-RDMA store, an NVMe-oF target with a block and a KV namespace), and a storage server with one ernic, SDXI, no GPU and 24 NVMe drives of 8 TiB. The stack behind `quick-start --flavor storage`, and the only shipped fleet whose `<devices>` entries carry a `vm` attribute. See "The storage stack"
  - `xio/` — the rocm-xio development guest: one VM with 2 GPUs, two ernics (one on the loopback backend, one serving NVMe-oF with a block and a KV namespace), an NVMe behind `pci-mmio-bridge` and an SPDK NVMe-KV controller. The stack behind `quick-start --flavor xio`, and the only shipped fleet with a `<devices>` block. See "The xio stack"
- `qemu/bake/` — settings for published images that are not fleets, one overlay each on `qemu/stacks/rocm-golden.xml`. Today `rocm-golden-dma-buf.xml`: the second published image's name, repository and kernel, the kernel named by digest. No stack is rendered from it and nothing under it ships in the wheel or the `.deb`. See "Two images: rocm-golden and rocm-golden-dma-buf"
- `qemu/qemu-tool/settings.py` — the one loader: fleet XML layers in, a `FleetConfig` (or `VMConfig` overrides) out. See "Settings" below
- `qemu/schema/fleet.rng`, `qemu/schema/fleet.xsd` and `docs/fleet-xml.md` — the RELAX NG schema for fleet XML, the XSD 1.0 one and their reference page. All three are **generated** by `qemu-tool fleet-schema` (`qemu/qemu-tool/fleet_schema.py`) from the parser's tables; do not hand-edit any. See "The schema and the reference page"
- `docs/api/` + `.mkdocs/`: the Python API pages of the site. `docs/api/*.md` name the modules; mkdocstrings builds the text from the docstrings under `qemu/qemu-tool/` when the site is built, and none of it is committed. `.mkdocs/qemu_tool` is a symlink to `../qemu/qemu-tool`, which is how the build finds a package whose directory has a hyphen, `.mkdocs/griffe_qemu_tool.py` is the griffe extension the build loads, and `.mkdocs/templates/` holds two mkdocstrings templates that keep source out of the site search. See "The published site"
- `qemu/qemu-tool/quick_start.py` + `ansible/playbooks/vm-quickstart.yml` — the README's Quick Start, which is `qemu-tool quick-start`: two guests from the published qcow2, Prometheus, Grafana and log collection beside them, plus a GPU test and an inter-guest RDMA test. It runs `qemu/stacks/rocm-golden.xml` unless given `--xml` or `--flavor`; `--flavor default` is that fleet. The daily `report-for-vm-rocm-golden` lane runs *that subcommand*, not a copy of its steps. It replaced the shell script that used to live under `scripts/`, which is deleted; do not reintroduce a shell wrapper beside it. The guests are sized from the host by default (4 vCPU floor, 8 ceiling), and every prompt it asks takes its default answer when stdin is not a terminal, so CI needs no flag to stay non-interactive
- `images/` — git-ignored; older local guest images. Stacks use `/var/lib/qemu-tool/images`, see "VM images"
- `ansible/playbooks/` — five playbooks and ten roles, and nothing else:
  - `vm-basic.yml` — a complete bake on its own, and the base of the golden
  - `vm-rocm-golden.yml` — the one image beyond it: imports `vm-basic.yml`, then the pinned kernel (v7.2.6 with the io_uring dma-buf series; see "The guest kernel") and ernic prerequisites, ROCm, the rocjitsu roles, SRQ + P4, SDXI, perftest and fio built from source, and one slim pass. Every bake play is tagged `install`; `tests/test_playbook_pins.py` fails a play with no tag, because an untagged play runs in every bake. Three plays need a device and are tagged `never`: `--tags configure` sets up the NIC and builds no driver (known issue 16 says why it must not), `--tags firmware` installs `ip_discovery.bin` from the rocjitsu serving the guest, and `--tags test` runs the GPU workloads. The pins (`ionic_kernel_pin` with `ionic_kernel_pin_commit` and `ionic_kernel_mirror`, `ernic_source_pin`, `rocm_line_pin`, `sdxi_source_pin`, `perftest_source_pin`, `fio_source_pin`) are each defined once and shared between plays through YAML anchors; see "Where the ionic kernel sources come from" for the first three. Its defaults are a published image's, and a bake needs no Docker daemon when given `-e rocjitsu_firmware_script=<path to vfio_guest_firmware.py>`. Given a cache directory (`gen-vm --bake --cache-dir DIR`, or `<bake-cache-dir>` in a fleet file, which reaches the playbook as the extra var `bake_cache_dir`) the module builds go through a compiler cache kept in that directory; there is none by default, and the two workflows that bake the guest, the playbook-test lane and the publish workflow, each pass one and share what it holds — see "The bake's compiler cache". The slim play also purges every kernel but the running one, after asserting that is the pinned one — see "One kernel in the baked image". The acceptance test is `qemu/checks/rocm-golden.sh`, which the playbook-test lane runs against the baked guest and batesste-ci-images runs against the published one
  - `vm-quickstart.yml` — configures and tests a running fleet; what `qemu-tool quick-start test` runs. Four of its plays are optional and off by default: the SDXI test (`--sdxi-test`), the P4 fp8 test (`--p4-test`), the hipFile test (`--hipfile-test`) and the GPU-memory RDMA test (`--rocm-rdma-test`)
  - roles `rocm_ernic_setup` (image prep, device naming, boot-time addressing, the P4 client and who may open `/dev/ernic-p4`, the mirror and commit check for the ionic kernel sources, and `driver_check`, which asks a guest whether its ionic driver is still the baked SRQ + P4 build), `rocjitsu_setup` (firmware, amdgpu, tools, live tests), `sdxi_setup`, `image_slim` and `bake_ccache` (the compiler cache: `restore`, `save` and `remove`, no `main`). Each has task files callers reach with `tasks_from`; all five are linted at the `production` profile in CI
  - `vm-xio.yml` — configures a running guest of the xio stack; what `qemu-tool quick-start --flavor xio test` runs. Firmware and the amdgpu probe, and, only with `--xio-test`, the `rocm_xio_setup` role: rocm-xio is not in the golden image
  - role `rocm_xio_setup` — rocm-xio built in the guest from a pinned branch and commit: `xio-tester`, the `rocm-xio` kernel module and the `/dev/xio-kv` and `/dev/xio-blk` naming rule and group access to `/dev/rocm-xio`; `tasks_from: load` loads the module and checks the devices, `tasks_from: nvmeof` connects the guest to the NVMe-oF NIC. Linted with the others. See "The xio stack"
  - `vm-storage.yml` — configures the two guests of the storage stack and tests every storage path between them; what `qemu-tool quick-start --flavor storage test` runs. It tells the guests apart by what the inventory says each has, makes the one with the drives an NVMe-oF target and an NFS-over-RDMA server, builds hipObject on the one with the GPU, and runs the tests there. See "The storage stack"
  - role `hipobject_setup` — hipObject built in the guest from a pinned branch and commit and installed under `/opt/hipobject`, with `minio-getput-rdma`, the program that puts an object to an S3 store over RDMA, gets it back and compares it. Its fetch script is `perftest-fetch.sh` under another name. Linted with the others
  - role `storage_setup` — the storage stack's two halves and its tests, reached with `tasks_from`: `server` (the kernel NVMe-oF target over RDMA and the NFS-over-RDMA export), `client` (connects to that server and to the stores inside the client's own NICs) and `tests` (one script a path, each printing one `storage <name>:` line). No `main`. Linted with the others
  - role `perftest_setup` — perftest built from a pinned commit with ROCm memory support, installed in `/usr/local/bin` ahead of the archive's package; linted with the other five. See "perftest with ROCm memory support"
  - role `fio_hipfile_setup` — fio built from a pinned release (`fio-3.43`) with the `libhipfile` ioengine, installed under `/opt/fio-hipfile` and on no PATH, so the archive's fio stays what a bare `fio` runs; linted with the other six. See "fio with the libhipfile engine"
- `scripts/install-vfio-rules` + `scripts/99-qemu-minimal-vfio.rules` — host-side udev rules for PCI passthrough. There is no top-level `udev/` any more: guest rules live in their role's `files/`
- `rocm-ernic-enablement.md` — running log of rocm-ernic integration status and bugs. Git-ignored: it exists only on a host that keeps one

## VM images

Guest images on this development host are in the default place,
`/var/lib/qemu-tool/images`. `<repo-root>/images/` is git-ignored and holds
a few older guests that no stack uses. Where images live is a per-host
fact, so it is never in a committed file: pass `--images`, or set
`<vm-images-dir>` in a local fleet XML (`qemu/stacks/fleet.xml` is on the
search path and git-ignored).

SSH access when a stack is running: `qemu-tool ssh <vm>` resolves the port,
the user and the key. By hand, `<ssh-port-base>` is 2222 and guest *n* gets
the next port up, with the image's own account and key.

**`gen-vm` does not authorise
`~/.ssh/id_rsa.pub` by default.** `VMConfig.ssh_key_file` is `None`, and what
happens then depends on what the run creates:

| Guest | Key | Sidecar `ssh_key_generated` |
|---|---|---|
| baked from the cloud image, no key named | generated by `gen_vm.image_key()` into `<images>/keys/<vm-name>_id_rsa` | `true` |
| baked with `--ssh-key-file` or `<vm-ssh-key-file>` | the named public key | `false` |
| overlay on `--backing-file` | the key recorded in the backing image's sidecar | `false` |
| overlay on a pulled `--backing-image` | the pulled keypair, `<images>/keys/id_rsa` | `false` |

`<images>/keys/` is the one place image keys live; `inspect` globs it. A
re-bake under the same name deletes the old generated pair and makes a new
one, because the image it opened has just been overwritten. `--ansible-only`
generates nothing and logs in with the key its own sidecar records.
`qemu-tool ssh <vm>` resolves all four, and its fallback when the guest
agent cannot be asked is the sidecar, then a `.pub` beside the image, then a
key a settings layer names — never a default under `~/.ssh`. `inspect` still
globs `~/.ssh/*.pub` when matching the keys a guest *reports* accepting: that
reads public halves to find the private key of something the guest already
authorises, and decides nothing about what gets authorised or published.

`ssh_key_generated` is `true` only on the image that run baked, never on an
overlay, because it is what licenses `publish-qcow` to publish a key without
being told which. Do not "fix" an overlay to inherit it. The sidecar also
carries `ssh_key_fingerprint`, and a cloud-image bake deletes the sidecar
before it touches the backing file: the record is written only on success,
so one left over from an earlier bake would describe an image that no
longer exists. A re-bake with a named key deletes the earlier generated
pair for the same reason.

**`gen-vm` tells the playbook which key the image has.**
`sbates130272.batesste.user_setup` authorises
`{{ user_setup_ssh_key_src_dir }}/{{ user_setup_ssh_key_name }}.pub` read from
the controller, unconditionally, and both default to `~/.ssh/id_rsa`. Left
alone that put the caller's own key into every `vm-basic.yml` and
`vm-rocm-golden.yml` bake beside the generated one, and failed the bake on
a host with no `~/.ssh/id_rsa.pub`. `gen_vm._key_extra_vars()` passes both
as `-e`, ahead of `ANSIBLE_EXTRA_ARGS` so a caller can still override them.
`vm-basic.yml` on its own also leaves `user_setup_deploy_ssh_key` on, which
copies the private half into the guest; that is now the image's key rather
than yours. A bare `ansible-playbook` run of those playbooks, with no
`gen-vm` in front of it, still gets the role's `~/.ssh` default.

Most CI lanes that bake and then use plain `ssh` pass
`--ssh-key-file "$HOME/.ssh/id_rsa.pub"`, the key the job generated. The
publish workflow does not: it bakes with no key and logs in with
`-i $VM_IMAGES_DIR/keys/rocm-golden_id_rsa`, so it is the lane that runs the
default end to end. The arm64 and riscv64 smoke lanes take the default too
but never log in.

Password: see cloud-init user-data (plain_text_passwd field). GPG key in VM
is not unlocked (no private key injected), so git-crypt and signed commits
are not available inside the VM.

## Settings

**Fleet XML is the only settings format.** A file is one `<fleet>` element in
the namespace `http://qemu-tool/fleet/1.0` with flat children, one per
setting, and one child with structure, `<devices>` (see "The `<devices>`
block" below); `qemu/qemu-tool/fleet_xml.py` parses it into a `FleetConfig`.
`--xml` is repeatable on every subcommand that reads settings and later files
win element by element.

**The parser is strict.** An element it does not know, an element repeated in
one file, an attribute, a nested element and text directly under `<fleet>`
are errors naming the file and the element (and the closest known name, for
an unknown one); comments are fine. `<devices>` is the one element that
takes attributes and children, and it is held to its own grammar the same
way. It used to ignore all of these, so a typo
was an override that silently never applied. The format lives in one table,
`_SETTINGS` in `fleet_xml.py`, written as `_SECTIONS`: parse, `emit()`,
`KNOWN_ELEMENTS`, the generated schema and the reference page all read it. A
new setting is one row there, with its `help` and `form`, plus its
`FleetConfig` field, and then a regeneration of the schema and the page (see
"The schema and the reference page"). `tests/test_fleet_xml.py` fails if the
table and the dataclass disagree. `tests/test_fleet_files.py`
parses every `qemu/stacks/*.xml` and every `<fleet>` document a workflow
under `.github/` writes inline (heredoc or `printf`), with shell expansions
replaced by `1`, so a typo in either fails `Gen Compose Check` without
booting anything.

Name a setting by its element (`<vm-images-dir>`), not
by an upper-case key: the upper-case keys were the env-format files', and
those are gone.

**Seven elements were removed on 2026-11-20, because no command read
any of them**: `<qemu-digest>`, `<ernic-digest>`, `<rocjitsu-digest>`,
`<backing-digest>`, `<domain-pattern>`, `<prom-port>` and `<loki-port>`,
with the `FleetConfig` fields of the same names. The owner's decision, and
a deliberate break of the format: a file that sets one no longer parses.

- **The error says "removed", and suggests no setting in its place.**
  `fleet_xml.REMOVED_ELEMENTS` maps each to why it went, and
  `_structure_problems` looks there before it looks for the closest known
  name:

  ```
  my-fleet.xml: <prom-port> was removed from the fleet format: no command ever read it; Prometheus has no host port and is asked inside its container. Delete the element.
  ```

  Without the table the strict parser's own hint was wrong for five of the
  seven: `<prom-port>` got "did you mean `<prom-retention>`?",
  `<ernic-digest>` `<ernic-tap>`, and `<qemu-digest>`, `<rocjitsu-digest>`
  and `<backing-digest>` the `-ref` element each never pinned.
  `<domain-pattern>` and `<loki-port>` got no hint. Those are
  `difflib.get_close_matches` over the elements that are left, asked for
  each of the seven; main's own parser says nothing about any of them,
  since they are settings there (run from a `git archive` of main). To the
  schemas a removed element is an unknown one; the page has a "Removed
  elements" table from the same dict.
- **A misspelling of a removed element is told which one it looks like.**
  The removed names are among the candidates for the closest name, and when
  one of them wins the error is `removed_lookalike_problem`'s, with that
  element's reason and no other suggestion:

  ```
  my-fleet.xml: unknown element <prom-prot>; it looks like <prom-port>, which was removed from the fleet format: no command ever read it; Prometheus has no host port and is asked inside its container. Delete the element.
  ```

  Before, `<qemu-digests>` was offered `<qemu-ref>`, `<backing_digest>`
  `<backing-ref>` and `<prom-prot>` `<prom-retention>`. A typo of a setting
  is still offered the setting: a test tries one dropped letter, two
  swapped, an underscore for the hyphen and a plural for every element and
  fails if a removed name wins one.
- **A removed element set more than once is one line**, not one per copy.
  An unknown element that is not a removed one, a misspelling of a removed
  one included, is still reported once per occurrence, as before.
- **The closest name is looked for a second time in lower case** when
  nothing is close as written: `difflib` compares case and every name is
  lower case, so `<PROM-PORT>` and `<VM-COUNT>` got a bare "unknown
  element". They now get the removed element's reason and "did you mean
  `<vm-count>`?". A name that already had a hint keeps it.
- **A file `FleetXml.emit()` wrote before this no longer parses.** `emit()`
  writes every element that is not sparse, and on main, v2.1.0 and v2.0.0
  `<domain-pattern>`, `<prom-port>` and `<loki-port>` were not: they were
  written for every `FleetConfig`, at their defaults. The four digests were
  sparse. Run here: main's `emit(FleetConfig())` put through this parser
  gives the three "was removed" lines. Who it can reach is a caller of the
  Python API that wrote a fleet file with `emit()` and kept it. Nothing in
  this repository does: on main and at v2.1.0 `emit()` is called by tests
  alone (`git grep`), which write to temporary directories, and no command,
  script or workflow calls it.
- **Deleting the element from a file changes nothing**, which is the whole
  reason it could go. No shipped fleet file and no workflow's inline
  overlay set one, so no stack's digest moved and the four stacks were not
  regenerated: `gen-compose --check` passes for each.
- **The digests never pinned anything.** A digest pin goes in the ref
  itself. `<backing-ref>` takes `name@sha256:...`:
  `gen_compose._backing_ref_kind` calls it `digest` and accepts it, and
  `gen-vm` hands the ref to `oras pull` as written (rendered here with a
  made-up digest; nothing was pulled by one). `<qemu-ref>`, `<ernic-ref>`
  and `<rocjitsu-ref>` are written to `image:` as they stand, so a
  `name@sha256:...` there renders, rendered here for `<rocjitsu-ref>`, but
  `_check_image_coherence` finds no build stamp in it, warns, and leaves
  that image out of the stamp and `vfu` comparison. So a server pinned by
  digest is a server nothing holds to the others. No committed file does
  it.
- **`<domain-pattern>` described per-guest libvirt domain files that no
  fleet code writes or reads.** The docstring of `fleet_xml.py` said per-VM
  settings live in such files; it says now that the fleet file's `<vm-*>`
  elements are them. `libvirt_xml.py` is `run-vm --domain` and
  `--convert-to-libvirt`, one guest at a time, and nothing of a fleet.
- **Two tests would have caught these, and now exist**, in
  `SettingsTable` of `tests/test_fleet_xml.py`. One parses every module of
  the package but `fleet_xml.py` and `fleet_schema.py` and fails a
  `FleetConfig` field that none of them names, as an attribute that is
  read or as a string that is not a dict key (`_setting(cfg,
  "loki_image")`). That is by name, so it cannot tell `cfg.count` from
  another object's `count`; what it cannot miss is a field no file
  mentions, which five of the seven were. The other two were read, into
  the dict `plan()` returns, under keys no render subscripted: the second
  test fails a key of that dict that nothing subscripts. It found two more
  dead keys, `vm_images_dir` and `subnet`, whose fields are read elsewhere;
  both keys are gone, and the renders did not change. Each test has an
  allow-list that is empty. Both were tried from a scratch copy with a
  field and a key put back, and each failed.

**Three more were removed the same day, and these were read**:
`<vm-backing-shared>`, `<ernic-subnet>` and `<ernic-mac-prefix>`, with
their `FleetConfig` fields. The owner's decision again. They follow the
same pattern (`REMOVED_ELEMENTS`, the "was removed" error, the lookalike
error, the page's table, both schemas), so the format has lost ten elements
in all. What differs is that deleting one is not always the whole
migration, so each reason says what to do:

```
my-fleet.xml: <vm-backing-shared> was removed from the fleet format: a generated stack always starts its guests with image locking off, whatever this said; for a run-vm outside a stack, pass --backing-shared. Delete the element.
my-fleet.xml: <ernic-subnet> was removed from the fleet format: the guests' RDMA NICs are always on 192.168.100.0/24, the one network the guest image addresses them on at boot, so any other value put the fleet's addresses where no guest was. Delete the element.
my-fleet.xml: <ernic-mac-prefix> was removed from the fleet format: every emulated NIC's MAC address always starts 72:6f:63:6d, the one prefix the quick-start playbook finds a guest's NIC by, so any other value failed that playbook. Delete the element.
```

- **`<vm-backing-shared>` did nothing in a stack.** `gen_compose` writes
  `--backing-shared` on every `qemu-N` service's `run-vm` and never read
  the element. Its one reader was `settings.vm_overrides`, for a `run-vm`
  given `--xml` (or finding a `fleet.xml` on the search path) outside a
  stack. The flag `run-vm --backing-shared` and `VMConfig.backing_shared`
  stay.
- **The behaviour change is that one reader's.** All four shipped fleet
  files set the element true, so `run-vm --xml qemu/stacks/rocm-golden.xml`
  used to add `file.locking=off,backing.file.locking=off` to the root
  drive and no longer does. Such a guest that shares a backing file with
  another running one needs `--backing-shared` typed. `run-vm --xml ...
  --convert-to-libvirt` likewise no longer records the `backing_shared`
  hint unless the flag is given. Seen with `run-vm --dry-run`, both ways;
  the libvirt half is read from `libvirt_xml.py`.
- **Nothing in the repository relied on it.** No workflow, script or doc
  runs `run-vm --xml`; the workflows' `run-vm` lines take no settings file
  and the dry-run lane tests the flag itself. `gen-vm` never read
  `backing_shared` (it boots only a bake's own image), and `quick-start`'s
  guests boot through the generated stack. `quick_start.make_overlays`
  passes `vm_overrides` to `gen-vm`, which ignored the key.
- **The four fleet files lost the line, so every stack's digest moved**
  and the four were regenerated. The digest header is the one line that
  differs in the twelve generated files, apart from one comment in three
  of them; see "The comment on the `l2` network" below.
- **`<ernic-subnet>` and `<ernic-mac-prefix>` are constants**,
  `gen_compose.ERNIC_SUBNET` (`192.168.100`) and `ERNIC_MAC_PREFIX`
  (`72:6f:63:6d`), each spelled once. They were never settings a fleet
  could move: the golden image's boot unit addresses NIC *n* at
  `192.168.100.<10+n>`, from `rocm_ernic_setup_nic_subnet` baked into
  `rocm-ernic-netcfg.sh`, whatever the fleet file said, and
  `vm-quickstart.yml` finds a guest's NIC with `awk '/72:6f:63:6d/'`. A
  fleet with another subnet rendered an inventory, GIDs and guest addresses
  on a network its guests were not on; one with another prefix failed the
  playbook's "Assign ernic Ethernet address" task. Neither was ever run to
  see it: that is read from the role and the playbook.
- **`tests/test_ernic_constants.py` ties the two sides.** The subnet equals
  the role default, nothing else sets that variable, the template's own
  arithmetic (`SUBNET.$(( 10 + n ))`, *n* from the MAC's last two bytes)
  gives every NIC of every shipped stack the address the generator gave it,
  the playbook's one MAC literal is the prefix, and
  `ERNIC_TCP_GUEST_GIDS` follows from the MAC and the address. The playbook
  was not changed to take the prefix from somewhere: it has no source for
  it but the inventory, and a new inventory variable is a change to all
  four generated stacks.
- **The comment on the `l2` network names the network, not an element.**
  With `<ernic-tap>` on, the generated `docker-compose.yml` said "guests
  address each other over `<ernic-subnet>`"; it now ends
  `over 192.168.100.0/24.`, written from `ERNIC_SUBNET`. That is the one
  line besides the digest that changed in a generated file, in the three
  stacks with a TAP (`xio` has none). The first version of this change
  left the old comment in so that only digests moved; review found a name
  the parser refuses in a file users read, and `tests/test_ernic_constants.py`
  (`test_nothing_under_qemu_compose_names_a_removed_element`) now fails
  any file under `qemu/compose`, stack READMEs included, that writes a
  removed element as `<tag>`.
- **`FleetXml.emit()` of every earlier version wrote all three**, at their
  defaults, since none was sparse. Such a file no longer parses; deleting
  the three lines is the fix, and for `<vm-backing-shared>true` the flag
  where it mattered.
- **The schema corpus gained three documents, one for each of the three
  elements**, which made it 260 that day. It has grown since; the count
  as it is now is under "The schema and the reference page", where a test
  holds it. The two tests that fail an unread field and an unread `plan()`
  key did not catch these three and could not: all three were read.
- *Run:* the full suite, `gen-compose --check` for the four stacks and
  bare, the three generated files compared with a fresh render,
  `codespell`, `mkdocs build --strict`, and `run-vm --dry-run` with and
  without the flag and with `--xml`. *Not run:* a guest, a stack, any
  workflow, and jing or trang on the regenerated schemas.

### The `<devices>` block

**`<devices>` is the one element with structure: a `<server type id>` entry
for each vfio-user server a guest gets.** It exists so that two servers of
one type can differ, and so that a NIC can be given an RDMA backend. It is
not a row of `_SETTINGS`: `fleet_xml._read_devices` reads it into
`FleetConfig.devices`, a tuple of `Server`, and is as strict inside the block
as the table is outside it. No shipped fleet has one, and a fleet with none
renders byte for byte as before. The README's "Settings file" section has
the user's view; this is what a change to it has to keep true.

- **`type` is `ernic`, `rocjitsu`, `sdxi`, `spdk`, `vfu-ringee` or `vfu-ringer`** (`SERVER_TYPES`). A
  new kind of server is a new type there plus its render in
  `gen_compose.py`.
- **`spdk` is the one type with no count and no command line.** An SPDK
  vfio-user NVMe controller exists only as a `<devices>` entry, run from
  `<spdk-image>` (`spdk_ref`), and a guest takes one: the image serves its
  controller at `<VFIO_USER_SOCKET_DIR>/cntrl`, and `run-vm` names a
  vfio-user device after its socket's stem, so two would both be `cntrl`.
  Each guest's socket is therefore in a directory of its own,
  `/run/vfu/spdk-<n>/cntrl`. The image is configured through its
  environment, so `SERVER_ENV` maps its two option elements to variables
  (`<namespaces>` to `NVME_NAMESPACES`, `<serial>` to `SPDK_SERIAL`) and the
  generator writes `environment:`, not `command:`. Its socket goes last on
  `--vfio-userdev`, after the SDXI devices. Its fixture is the image's
  entrypoint script, headed by the ref `xio.xml` pins, and `TestDevices`
  requires each variable to be one the script reads. The image tag has no
  build stamp, so it is outside `_check_image_coherence`'s stamp comparison,
  as `<sdxi-image>` is. What it is held to is QEMU's libvfio-user: its
  `vfu.<sha>` is compared with `<qemu-ref>`'s whether or not the tag is
  stamped, and a difference is refused at render time. The tag-consistency
  test and workflow leave `-spdk.<sha>` refs out of the stamp count the same
  way, and `SpdkImage` in `tests/test_image_tag_consistency.py` makes the
  `vfu` comparison on the committed file. A third option, `<cpumask>`, sets
  `SPDK_CPUMASK`: each server runs a poll-mode reactor that spins on one
  core, host CPU 0 by default, so several guests share that core unless the
  entry says otherwise, and one entry cannot give each guest a core of its
  own. With no hugepages in the container it takes 1 GiB (`--no-huge -s
  1024`). On a fleet with `<vm-pcie-switch-width>` the SDXI and then SPDK
  sockets follow the NIC and GPU sockets: on root ports when that count is a
  multiple of the width, else filling the last switch group.
- **`<vm-qemu-args>` passes arbitrary words to every guest's QEMU.** A flat
  sparse element of kind `args`: its text is split as a shell would split it
  (`fleet_xml.split_args`: quotes group, nothing expands), at parse time so
  `qemu-tool check` reports an unclosed quote, and again by its readers.
  Asked for by Brian Kocoloski on 2026-11-20.
  - The generator renders one `--qemu-arg=<word>` per word on each `qemu-N`
    service's `run-vm`, single-quoted for the shell that line runs in
    (`_sh_word`, which also doubles `$` for compose). The `=` form is what
    lets a word that starts with a dash be the option's value.
  - `run-vm --qemu-arg` (`VMConfig.qemu_args`) appends the words after
    everything `build_command` derives and **before** `identity_args` and
    `guest_name_args`, which stay last: QEMU and the listing parser take the
    last `-name`, `-uuid` and serial, so nothing in the words renames the
    guest.
  - `settings.vm_overrides` maps it, so `run-vm --xml` outside a stack gets
    it; `bake_overrides` drops it, since a bake's boots are `gen-vm`'s own.
  - **Nothing validates the words**, on purpose: they are QEMU's. A word
    QEMU refuses stops the guest at its start, in that service's log. An
    argument that duplicates one `run-vm` writes is QEMU's to resolve.
  - **A `-cpu` among the words replaces `run-vm`'s whole `-cpu`**, the
    `vendor=AuthenticAMD` and any `phys-bits` included: QEMU takes the last
    one and nothing of an earlier one (run on 10.2.1 and on the pinned
    fork). It is how a CPU property with no element of its own is set, and
    it must be an AMD model of family 23 or later with the vendor restated,
    and not `host` or `max`: see "The guest is an AMD machine".
  - The value is for the whole fleet, and a later layer replaces it whole.
    It is not a per-VM list.
  - `inspect` and `list` read devices off the QEMU command line, so a
    device added this way shows only as far as those parsers recognise it.
  - `TestQemuArgs` in `tests/test_gen_compose.py` holds the render, the
    quoting through YAML, compose and the shell, and the position in the
    command. Checked by hand through `docker compose config` and
    `run-vm --dry-run`; **no guest has been started with one**.
- **`<vm-pci-mmio-bridge>` is a flat sparse boolean** that renders
  `run-vm --pci-mmio-bridge` for every guest. `_check_pci_mmio_bridge`
  refuses it with `<vm-nvme>` of 0 or less, since the bridge is for the
  emulated NVMe (run-vm turns that device's ioeventfd and shadow doorbells
  off for it), and warns on a `<qemu-ref>` that is not the fork, where
  run-vm exits for want of the device. A `run-vm --xml` outside a stack does
  not get it from a fleet file, as it does not get `<vm-nvme-vram>`:
  `settings.vm_overrides` does not map it. Pass `--pci-mmio-bridge` there.
- **The block replaces the three counts.** `_settle_devices` sets
  `ernic_per_vm`, `rocjitsu_per_vm` and `sdxi_per_vm` from it after the
  layers are merged, so every reader of a count sees the block's. A count
  set to another number in the block's own file, or in a layer after a
  block, is an error (`_count_conflicts`): it would be an override that
  never applies. Counts in layers before the first block are what the block
  replaces, and that is how an overlay on `rocm-golden.xml` works. A count
  that agrees is allowed, because `emit()` writes both.
- **`id` names the entry and nothing else.** Services, sockets and stats
  files keep the generator's names (`ernic-<n>` or `ernic-<n>-<d>`), which
  the stats exporter, the dashboards, `inspect` and `--nvme-vram-dev` all
  recognise devices by. The id is in the comment above each service, in
  errors, and is the key layers merge on.
- **Every option is an element, from a fixed table.** `SERVER_OPTIONS` maps
  each type to its options and their shape (`value`, `values` for a
  repeatable one, `flags` for a switch); `<eth-queues>4</eth-queues>` renders
  as `--eth-queues 4`, after the words the generator derives. There is no
  free-text arguments element, on purpose, and the options the generator
  derives (socket, MAC, stats file, TAP, P4) are not in the table. Two more
  are left out because they break a stack: `--socket-group` narrows who may
  connect to the socket QEMU dials, and `--log-file` takes the server's
  output away from `docker compose logs`.
- **The table is tied to the pinned images.**
  `tests/fixtures/server-help/{ernic,rocjitsu,sdxi}.txt` hold each server's
  `--help`, headed by the image ref it was read from. `TestDevices` fails
  when a fixture's ref is not the one `rocm-golden.xml` pins, when an option
  in the table is not in the help, and when its shape is wrong. So moving
  `<ernic-ref>`, `<rocjitsu-ref>` or `<sdxi-image>` now includes reading the
  help again: `docker run --rm --entrypoint rocm-ernic <ref> --help`
  (`rocjitsu`, `rocm-sdxi` for the others), with `# <ref>` as the first line.
- **`<backend type='...'>` is per NIC**, with the backend's own options as
  its text, kept as the one word the server takes
  (`nvmeof:kv=1,size=256M`): they are order-dependent (`ns=` starts a new
  namespace), so they are not split into elements. The types are
  `BACKEND_TYPES`. A NIC with no backend, or `tcp`, is a mesh node; `tcp`
  takes no options, since the manager, workers and addresses are derived.
- **The mesh is the NICs that name no backend**, in ordinal order: the first
  is the manager and each other waits for the one before it
  (`mesh_nics`, `mesh_before` in `render_compose`). A NIC off the mesh has no
  `depends_on`, no `ERNIC_TCP_GUEST_GIDS`, and a health check that is the
  server listening on its vfio-user socket, read from `/proc/net/unix` with
  awk. The mesh ceilings count mesh NICs only; `_NIC_MAX` (244) bounds every
  fleet, since guest addresses are `.11` to `.254` of one /24.
- **A guest's one address is its first mesh NIC's**, else its first NIC's
  (`primary` in `plan`): the inventory's `fleet_guest_ip` and
  `fleet_guest_ernic_mac`, and the stats file `quick-start` reads
  (`quick_start._ernic_suffix`).
- **Layers merge by id** (`merge_devices`): an entry for an id an earlier
  layer has keeps its position, replaces `backend` and `config` when it
  names them, and replaces every value of each option it names. A new id is
  appended. A layer cannot remove a device, and an id cannot change type.
  `FleetXml.layer_problems` reports what only shows across layers, and
  `qemu-tool check` prints it as a `layers merge` line.
- **Every guest gets the same devices unless an entry has a `vm`
  attribute**, in the generator's order (NICs, then GPUs, or the switch
  grouping), not the block's.
- **`vm` on a `<server>` names the guests that get the device**, by number
  from 1 (`vm='1'`, `vm='1,3'`, `vm='all'`), and is how the guests of one
  fleet differ. Added on 2026-11-26 for the storage stack, the one shipped
  fleet that uses it; "The storage stack" has what was run.
  - `Server.vms` is `None` for an entry that did not say, `()` for
    `vm='all'`, else the sorted numbers. `None` and `()` both mean every
    guest; the difference is for layers: an entry with the same id in a
    later layer replaces `vms` only when it names it, and `vm='all'` is how
    a layer widens what an earlier one narrowed.
  - **An item may be a role** of `<vm-roles>` (`vm='client'`), every
    guest of which gets the device; `Server.vms` then holds the name.
    `<vm-roles>` is a flat sparse element, one role for each guest;
    `fleet_xml.guest_roles(cfg)` reads it and `guest_names(cfg)` is the one
    place a guest's name is made: `<prefix>-N` without roles,
    `<prefix>-<role>-K` with them, K counting within the role.
    `gen_compose.plan()` and `quick_start._State.vm()` both call it. A role
    `<vm-roles>` lacks is refused before devices are counted
    (`_check_vm_attributes`), since otherwise the complaint is the missing
    device. `all` cannot be a role, and `vm='1,all'` is refused by the
    parser though both schemas take it: `all` has a role's form.
  - `fleet_xml.servers_for(devices, n, roles)` is the one place that decides what
    guest `n` gets, and `scoped(devices)` whether any entry names guests.
    `plan()` builds each guest's NIC, GPU and SDXI lists from it and numbers
    devices with running ordinals. With no `vm` anywhere those are the
    `index * per-VM + d` they always were, which is what keeps the four
    older stacks byte for byte; `gen-compose --check` on each is the proof.
  - **The three counts are the most any one guest has** (`device_counts`
    with `<vm-count>`), so `ernic_per_vm` is 3 for the storage fleet though
    its second guest has one NIC. They still decide the service suffix
    (`ernic-2-1`, not `ernic-2`), so nothing that names a service may
    assume every guest has that many: `quick_start._ernic_suffix` asks
    `_mesh_nic(state, index)` per guest.
  - A guest may have no GPU. `vm["rocjitsu_config"]` is then empty,
    `--nvme-vram-dev` is rendered only for a guest with both a drive and a
    GPU, and the service comment reads `NIC d/<that guest's count>`.
  - **Refused at render time** (`_check_guest_devices`): a number above
    `<vm-count>`; a guest left with no ernic, since its address is its
    NIC's; a `vm` attribute together with `<vm-pcie-switch-width>`, whose
    grouping pairs NICs with GPUs by a count every guest shares; and a
    guest with two SPDK or doorbell servers. A fleet still needs at least
    one ernic and one GPU somewhere.
  - **The inventory says what each guest has, only when guests differ**
    (`spec["guests_differ"]`: a `vm` attribute, or a `<vm-nvme>` list with
    different values): `fleet_guest_gpus`, `fleet_guest_sdxi`,
    `fleet_guest_nvme`, and `id` and `backend` on each entry of
    `fleet_guest_nics` (`mesh` for a NIC with no backend). A fleet of like
    guests renders the inventory it always did. `vm-storage.yml` groups its
    hosts by `fleet_guest_gpus`.
  - The form is `fleet_xml.SERVER_VM_FORM`, exact (ASCII digits, no white
    space, no sign), so both schemas state the pattern the parser checks;
    the XSD declares the attribute optional and the RELAX NG schema wraps
    `server.vm` in `<optional>`.
- **`quick-start` knows two things about a block.** On more than one guest
  it refuses, before anything starts, a fleet whose guests' first NIC is off
  the mesh (`_check_mesh_tests`): the RDMA tests between guests run on a
  guest's first RDMA device. And the `--sdxi-test` refusal blames the block,
  not `<sdxi-per-vm>`, when a block is in force.
- **The stats exporter and `list --summary` read the role from the dump.**
  Each server's stats file records its backend, and
  `ernic_stats.backend_role` turns that into `manager`, `worker` or the
  backend's name. The exporter's `ernic_id` is the whole numeric suffix of
  the file (`1-2`); it used to be the first number, which gave every NIC of
  a guest one id and wrote each sample once per NIC, on `helios-tray` and
  `mi355x-server` as shipped.
- **`tests/test_fleet_files.py` reads a workflow's inline overlay with
  attributes filled from the shell**: an expansion that is a whole attribute
  value becomes a name (`x1`, `x2` for an id, `loopback` for a backend
  type), where every other expansion still becomes `1`.

**Seen**, 2026-11-19 on the dev host, by hand: a one-guest overlay on
`rocm-golden.xml` with three NICs (`nvmeof:kv=1,size=256M`, the mesh,
`loopback`), two GPUs with different `--cpu-thread-budget` and one SDXI
server with `--verbose`. `docker compose config` accepted it, all six
servers reached healthy with those command lines, and the inventory's
`fleet_guest_ip` was the mesh NIC's. **Not run**: a guest booted against a
`<devices>` fleet; the `s3` and `none` backends; the exporter's new labels
in a stack (the exporter of that scratch render installed qemu-tool from
PyPI, since `QEMU_TOOL_SRC` pointed nowhere, so it ran the released code);
and `quick-start` against such a fleet. The `nvmeof` and `s3` backends
answer on an address of their own (`ip=`, default `192.168.200.1`), which
nothing here configures in the guest.

### The schema and the reference page

**`qemu/schema/fleet.rng`, `qemu/schema/fleet.xsd` and `docs/fleet-xml.md`
are generated, from the parser's tables, and committed.**
`qemu/qemu-tool/fleet_schema.py` has `render_rng()`, `render_xsd()` and
`render_markdown()`; `qemu-tool fleet-schema --format rng|xsd|md [--output
FILE]` prints any of them. After any change to a table in `fleet_xml.py`,
from the checkout root:

```bash
python3 -m qemu_tool fleet-schema --format rng --output qemu/schema/fleet.rng
python3 -m qemu_tool fleet-schema --format xsd --output qemu/schema/fleet.xsd
python3 -m qemu_tool fleet-schema --format md --output docs/fleet-xml.md
```

`tests/test_fleet_schema.py` fails when a committed file is not what the
generator writes, so a table edit without the regeneration fails `Gen
Compose Check`. "The schema" below is the RELAX NG one unless it says XSD;
the XSD has a bullet of its own.

- **What they are generated from.** `_SECTIONS` (and so `_SETTINGS`): each
  row's tag, kind, `sparse`, `help` and `form`, under the section
  headings that used to be comments. `REMOVED_ELEMENTS`, for the page's
  "Removed elements" table. `FleetConfig`'s field defaults.
  `SERVER_TYPES`, `SERVER_OPTIONS`, `SERVER_ENV`, `_SERVER_SETTINGS`,
  `BACKEND_TYPES`, `_SERVER_ID`, and three help tables beside them:
  `DEVICES_HELP`, `SERVER_OPTION_HELP`, `BACKEND_HELP`. And `_VALUE_FORMS`,
  the regular expressions `_read_devices` holds `<config>`, `<serial>`,
  `<cpumask>` and `<namespaces>` to. Those four were literals inside
  `_read_devices`; they are one table now so the schema states the forms the
  parser checks. The expressions are the same.
- **`help` is one line, `form` says what the value looks like.** A test
  fails a row with either empty. There was a third, `unread=True`, for an
  element that was parsed and read by no command, and seven rows had it.
  The owner removed those seven on 2026-11-20 and the flag went with them;
  see "Seven elements were removed" above.
- **What is read off the parser's code, not off a table.** The lexical form
  of each kind (`KIND_PATTERNS` in `fleet_schema.py`, from `_convert`,
  `ports.parse_ssh_port` and `ports.publish_address`), the white space the
  parser strips, that a value may hold no control character, and that
  `<backend type='tcp'>` takes no text. A change to `_convert` or
  `_read_devices` therefore has a second place to change. The differential
  test is what notices: change one and not the other and it fails.
- **The rule: the schema never rejects a document the parser accepts.**
  Where a grammar can say what the parser enforces it does; where it cannot,
  it takes more. Six consequences that look odd in the file:
  - Patterns are on XSD `string`, not `token` or `integer`, and spell out
    white space. `_convert` does not strip a boolean (`" true"` is an
    error), `int()` takes `+2`, `1_000` and non-ASCII digits, and
    `str.strip()` removes a no-break space, which XML does not call white
    space. `SPACE_RANGES` is that set; a test derives it from Python.
  - **No pattern uses `\d`.** `\d` is the validator's Unicode table, and
    libxml2 2.14.6 classes 259 decimal digits where Python 3.14's `int()`
    takes 760, so `<vm-count>` in NKo or Adlam digits parsed and did not
    validate. A digit in the integer pattern (`_DIGIT`) is `[0-9]` or any
    non-ASCII character that is not white space, which no table can make
    stricter than `int()`. It is written as one negated character class,
    not an alternation: jing (java.util.regex) recurses per repetition of
    a group and overflowed its stack on a 2000-digit `<vm-count>`. The cost is that a non-ASCII letter where a
    digit goes passes the schema; ASCII mistakes (`two`, `1.5`, `0x10`)
    are still refused. The generator's output must not depend on the
    Python that runs it: it was compared under 3.12 and 3.14.
  - **The address pattern has no counted repetition.** It is the whole
    grammar `ipaddress` takes (octets of 0 to 255 with no leading zero,
    one to four hex digits a group, one `::`, an IPv4 tail, brackets in
    pairs), written out by `_repeat()`. With `[0-9A-Fa-f]{1,4}` for a group
    libxml2 took a group of five digits; a test fails a `{n` in it. It is
    12.8 kB on one line of the `.rng`. `Address` in the test file asks the
    pattern, as a Python regular expression, and the parser about 60,000
    generated strings and requires the same answer for each.
  - `<vm-qemu-args>` is held to the four control characters `split_args`
    refuses that XML can carry (U+007F, U+0085, U+2028, U+2029). Quoting
    stays the parser's.
  - `<fleet>`, `<devices>` and `<server>` are `<mixed>`. The parser allows
    any text between elements that `strip()` empties, and RELAX NG's rule for
    element-only content allows XML's four characters. So the schema does
    not catch stray text there; the parser does.
  - `<value type="string">`, since the default `token` would take
    `type=' tcp '`.
- **Both files are ASCII**, with character references for the white space
  class.
- **The XSD is generated in Python from the same tables, not converted.**
  `render_xsd()` writes XSD 1.0, which is what libxml2 and most editors
  read. The owner asked for it on 2026-11-20, for editors that take only
  XSD. Its rule, in this order: it never rejects a document the RELAX NG
  schema accepts, and subject to that it is as strict as XSD 1.0 allows.
  - **No second set of patterns.** Every `xs:pattern` is one the RELAX NG
    schema has, on `xs:string`; a test compares the two sets.
  - **`<fleet>` is `xs:all`, `mixed`**, each setting and `<devices>` with
    `minOccurs="0"`: any order, each at most once, which is exact.
    `mixed` for the reason the RELAX NG schema is `<mixed>`.
  - **One global element, `<fleet>`.** Everything else is a local
    declaration, so nothing else validates as a root. The kind types
    (`kind.int` and the rest) have names because the settings share
    them; `<devices>`, `<server>` and every server child have their types
    inline, so no `xsi:type` can name one, and `blockDefault="#all"` keeps
    a derived type from standing in. No type derives from another today,
    so the attribute changes no answer; a test holds that it is there.
  - **A `<server>`'s children are a choice between one content model per
    type**, since XSD 1.0 cannot make content depend on an attribute's
    value. Each model says "these children in any order, the once-only
    ones at most once, the repeatable ones any number of times", which
    XSD 1.0 can only say by naming every state: a group for each set of
    once-only children already seen (`children.ernic.after.backend`), 16
    for ernic, 15 for rocjitsu, 1 for sdxi and 7 for spdk. Each child is
    declared once, in a group of its own (`child.log-level`), so its help
    is in the file once.
  - **Two fallbacks the shipped tables do not reach**, each with a test
    that patches the tables (`OtherTables`). Types that share a child name
    are merged into one branch, because one content model may declare a
    name once: the branch takes the children of both, and a value passes
    in either type's form. And a type with more than `_XSD_ONCE_MAX` (5)
    once-only children gets "any child, any number of times", since the
    groups double with each one. Both add an item to the looser list.
  - **`xsd_looser()` is the whole list of where the XSD takes more than
    the RELAX NG schema**, as `(key, sentence)`, built from the tables. The
    XSD's header comment and the page print it. Today it is three items:
    `xsi` (the attributes XML Schema defines for itself:
    `xsi:schemaLocation` and `xsi:noNamespaceSchemaLocation` anywhere, and
    `xsi:type` on a flat setting naming the type it already has),
    `server-children` (a server may hold the children of one type that is
    not its own, never of two) and `backend-tcp` (`<backend type='tcp'>`
    may hold text). The parser refuses all three. The first is on `<fleet>`
    and the flat settings, so nothing may say the XSD is looser "inside
    `<devices>`"; a test reads the page, the XSD, the man page and the
    command's help for that phrase. The three sentences are held whole,
    for the shipped tables, so dropping a qualifier ("on a flat setting",
    "of one type") fails; the first version of that test asked for three
    attribute names and nothing else. The command's help names the three
    ways itself; it said "in the attributes XML Schema reserves for
    itself", which is every `xsi:` attribute, and a test now reads the
    help with its punctuation and line breaks taken out. Do not add a uniqueness
    constraint on `id`: XSD can state one, and it would reject a document
    the RELAX NG schema accepts, which is rule one.
  - **`trang` is a cross-check and not the generator**, so that the drift
    test needs no Java. It does convert `fleet.rng`, with two warnings
    ("choice between attributes and children cannot be represented;
    approximating"). Its XSD takes more than this one nearly everywhere
    and less in one place: it types a string or path setting `xs:string`
    and declares no `kind.str` or `kind.expand`, so an `xsi:type` naming
    either, which this XSD accepts, is refused by trang's. The page said
    "looser" with no exception; it says both now. See "Run" below.
- **A fleet file cannot name its schema in an attribute**: `<fleet>` takes
  none, and `xsi:schemaLocation` is an attribute. The XSD accepts it (the
  first item of the list) and the parser refuses it; a test holds the
  message the page prints. So the page tells a reader to make the
  association in the editor's settings (`xml.fileAssociations` for VS
  Code's XML extension) or with an `xml-model` processing instruction
  before the root, which the parser ignores; a test holds that for both
  schemas' instructions. No editor has been tried.
- **Where the schemas ship.** `qemu/schema/` is the package
  `qemu_tool.share.schema` (`pyproject.toml`), and the `.deb` installs both
  under `/usr/share/qemu-tool/schema/`. No code reads either file: the
  `fleet-schema` command renders from the tables, so it is right in a
  checkout whose committed copy is stale. Only the `.deb` puts them at a
  path worth naming, so the man page and the reference page tell a reader
  to write a copy with `fleet-schema --output`; the wheel smoke job checks
  the wheel's copies are there and are what the command writes.
- **`fleet-schema` with standard output closed (`>&-`) is one line and
  exit 1.** Python then has no `sys.stdout` at all, and the command used to
  end in a traceback. A full disk behind a redirect was already one line.
  Tests run both in a real process. `--output -` is standard output too:
  it used to write a file named `-` and print nothing. `--output ''`, an
  unset shell variable usually, is refused as an empty file name, and a
  directory as a directory; the first said `cannot write .: Is a
  directory`, because `Path("")` is `.`. The option is a string for that
  reason, not a `Path`.
- **`tests/test_fleet_schema.py`.** `AGREE` is 310 small documents the
  parser and the RELAX NG schema must answer alike, each with the answer;
  `LOOSER` is twelve the parser refuses and neither schema can.
  `XSD_TAKES` names the six documents of `AGREE` the XSD accepts, and
  `XSD_LOOSER` is ten more the RELAX NG schema refuses and the XSD
  accepts, each under a key of `xsd_looser()`: 332 documents, and one test
  asks the parser and both schemas about each and requires the three
  answers it is listed with, which for the XSD is "agrees with the RELAX NG
  schema everywhere but on its listed looseness". Others assert each rule
  over all of them, that every key of `xsd_looser()` has a document and no
  document has another key, every order of each type's once-only children
  with one repeated (267 documents, all three answers), every decimal
  digit Python knows in a single integer, an integer one digit past
  `int()`'s limit, and 400 generated addresses. **Every flat setting is
  held to its kind, whether or not a document sets it**: 28 of the 85 are
  in no listed document and no shipped file, and typing one of those as
  another kind, in either renderer, used to pass the suite. One test reads
  each setting's declaration in both rendered schemas (`kind.<kind>` and
  `f:kind.<kind>`) and each kind's pattern; another builds an accepted and
  a refused value for every setting from `KIND_SAMPLES` and asks all three.
  Six such mutations of the rendered schemas were run against the two
  tests from a scratch script and each failed both. The README, the man
  page and the changelog restate the first item of the looser list by
  hand, and a test holds those three to the attributes that pass: they
  said "the attributes XML Schema defines for itself", and `xsi:nil`, any
  other `xsi:` attribute and `xsi:type` naming another type are refused.
  It validates with `lxml`
  when that imports, else `xmllint --relaxng` and `xmllint --schema`; with
  neither it skips and prints that no document was validated, and under
  `CI=true` it fails. `Gen Compose Check` installs `lxml`.
  `python tests/test_fleet_schema.py --dump DIR` writes the 332 documents
  and an `index.json` of the expected answers, for running another
  validator over them by hand. **One document is long on purpose**,
  `BIG_BLOCK`: 254 `<server>` entries, which is every NIC one guest can
  have (`_MESH_MAX` on the mesh, the rest on loopback up to `_NIC_MAX`),
  eight GPUs, an SDXI and an SPDK server. No other document has more than
  five, so an XSD that said `maxOccurs="8"` on `<server>` passed the
  suite; with it that mutant fails two tests (run from a scratch copy). A
  test also hands it to `gen_compose.plan()` on `rocm-golden.xml`, which
  takes it, and one NIC more, which is refused. Ten documents set a
  removed element each, refused by all three. `Counts` in the test file
  holds every number in this bullet that counts documents or settings to
  the lists themselves, so a list that grows fails until this text is
  moved with it.

**What the schema cannot check** is the last section of the page, and is
the same list as `LOOSER` plus what needs more than one file or more than
one element: layers and the merge by id; two entries with one id; a count
beside a block; the per-VM comma lists (`<vm-shm-size>`, `<rocjitsu-config>`,
`<vm-filesystem>`) and the `<vm-extra-hostfwd>` exception; quoting in
`<vm-qemu-args>`; a non-ASCII character that is not a digit, in an integer;
an integer or a port of more digits than `int()` converts (4300 by
default), which the parser reports as not an integer;
and every check in `gen_compose.py`. The numbers the page gives for the mesh
ceilings are held to `gen_compose`'s constants by a test, in the section's
own sentence and in the two help strings that type them again
(`<vm-count>` and `<ernic-per-vm>`, in `fleet_xml.py`, which
cannot import `gen_compose`); the test also fails when a third setting
starts to quote a NIC or node count.

**One thing goes the other way, and depends on the validator.** A
`<!DOCTYPE>` whose internal subset gives an attribute a default
(`<!ATTLIST server type CDATA "ernic">`) is applied by the parser, which is
expat: a `<server>` with no `type` then loads, and a default on `<fleet>` is
refused as an attribute. libxml2 applies such defaults only when asked
(`attribute_defaults=True` in lxml), so by default the schemas answer the
opposite way on both, and with it they agree with the parser. That is a
document a schema refuses and the parser accepts, by way of what the
validator's XML parser did and not of the grammar. A test holds all four
answers for each schema. No shipped file has a `<!DOCTYPE>`.

**Three more of that family, each a validator's doing and each on the
page** (the list that closes "What the schema cannot check"):

- **An internal entity that holds an element**
  (`<!ENTITY e "<vm-count>2</vm-count>">`, `&e;` under `<fleet>`). The
  parser accepts; libxml2 2.14.6 builds that child with no namespace, so
  both schemas refuse it under lxml. Run here. A reviewer reported jing and
  both Xerces accepting it; jing was run here and does. An entity holding
  text only agrees everywhere. `test_an_entity_from_a_doctype` holds the
  parser's answer, the tree libxml2 builds and both refusals, and fails
  with "take the sentence off the page" on a libxml2 that keeps the
  namespace.
- **jing ends in `StackOverflowError` on an integer with thousands of
  underscores**: `1_` 2000 times then `1` in `<vm-count>`, which the parser
  and libxml2 with both schemas accept. Run here in the container: 2000
  and 4299 underscores overflow, a 4300-digit integer with none passes.
  `java.util.regex` recurses once for each repetition of a group, and the
  int pattern's `(_D+)*` is one. **No exact pattern avoids it**: four
  other spellings of "single underscores between digits" were rendered into
  a scratch `fleet.rng` and given to jing (`D(_?D)*`, `D(D|_D)*`,
  `(D+_)*D+`, `D+(_DD*)*`), and all four overflow; the first two overflow
  on 4300 plain digits as well, which today's pattern takes. The only
  pattern with no repeated group, `D[D_]*`, would pass `1__2` and `1_`,
  which is a typo a person makes, to save a document nobody writes. So the
  pattern is unchanged and the page says it;
  `test_an_integer_of_many_underscores` holds the three answers under
  libxml2, that `1__2`, `1_` and `_1` are still refused by all three, that
  the pattern still has the group, and the page's sentence.
- **Xerces takes quadratic time on a long patterned value.** A reviewer
  measured 3.3 to 6.6 s for 200,000 characters in one patterned element in
  the JDK's and Apache's Xerces, and no answer in 100 s at 2,000,000, where
  libxml2 took under half a second. The JDK's half was run again here, in
  the container, which has no `javac` and compiles all the same: `java
  T.java` builds a single source file in memory. With the generated XSD
  and the JDK's own Xerces (OpenJDK 25), one `<vm-qemu-args>` of 50,000,
  100,000, 200,000 and 400,000 characters took 0.14, 0.74, 3.04 and
  12.07 s, each answered "valid": four times the time for twice the
  length. A `<vm-count>` of 200,000 digits took 3.05 s. Not rerun: Apache's
  Xerces, and 2,000,000 characters. No wrong verdict. One bullet on the
  page.

**Run**, 2026-11-20, on the dev host: both lists and the four shipped fleet
files through the parser and the schema, with lxml 6.1.3 (libxml2 2.14.6) in
a venv outside the repo and with `xmllint` 2.15.2 unpacked from the archive's
`libxml2-utils` without installing it; seven deliberate breakages of the
schema, each of which failed the differential test; and `mkdocs build
--strict`. After the digit, address and `<vm-qemu-args>` patterns changed
the same day, the lists were run again with lxml 6.1.3 only, under Python
3.12; the address pattern was compared with `ipaddress` over 800,000
generated strings under Python 3.12 and 3.14, with no difference either
way, and 39,952 of them went through libxml2 with the same answers; and
putting `\d` or `{1,4}` back each failed the tests. `xmllint` and jing
were run after those changes, with the XSD; the table below has them. And
`mkdocs build --strict` (mkdocs 1.6.1) was run again on the tree as it is
now, into a scratch directory, and exits 0. **Not run**: Python 3.10 or
3.11, the oldest `requires-python` allows; any editor against the schema; a
`.deb` build; the `Gen Compose Check` step that installs `lxml`; and the
wheel smoke job's new schema step. A wheel built from a scratch copy of
`qemu/` before those changes carried `qemu_tool/share/schema/fleet.rng`.

**Run for the XSD**, 2026-11-20, on the dev host, after it was added:

| What | With | Result |
|---|---|---|
| the 247 documents and the four shipped fleet files, parser and both schemas | lxml 6.1.3 (libxml2 2.14.6), Python 3.14, in the test suite | the listed answers |
| the same documents and files, both schemas | `xmllint` 2.15.2 (unpacked, not installed), by hand | the same answers as lxml, all 247 and the four files |
| the same, RELAX NG schema | jing 20241231, by hand, in a container | the same answers as libxml2 on all 247 and the four files: no disagreement between the two RELAX NG implementations |
| the same, XSD | the JDK's `javax.xml.validation` (its built-in Xerces, OpenJDK 25), by hand, in the same container | the XSD compiles, and the same answers as libxml2 on all 247 and the four files |
| `trang -I rng -O xsd fleet.rng`, by hand, in the container | trang 20241231 | converts, with two warnings; its XSD loads in libxml2 and in Xerces and rejects none of the 247 that the RELAX NG schema accepts |
| trang's XSD against the generated one, over the 247 | libxml2 | trang's accepts nine the generated one refuses and refuses none it accepts: a setting, a `<devices>` block and a server option each as the root of a document (it declares every element globally), a flat setting twice, two `<devices>` blocks, and four with a once-only child of a `<server>` twice |

**Run again after the seven elements were removed**, the same day, on the
257 documents and the four fleet files, with the regenerated schemas: the
test suite with lxml 6.1.3; jing, which gave the listed RELAX NG answer for
all 257 and took the four files; the JDK's Xerces with the generated XSD,
the listed XSD answer for all 257 and the four files; and trang, which
converts with the same two warnings. Its XSD, under Xerces and under
libxml2 alike, refuses none of the 257 the RELAX NG schema accepts, takes
the same nine the generated XSD refuses, and refuses two the generated one
takes, the two `xsi:type` documents for `kind.str` and `kind.expand`.
`xmllint` was not run on the new set: the unpacked copy is gone.

jing was also given a 5000-digit `<vm-count>` and the integer holding every
decimal digit, and took both; that was plain digits, and underscores are
another matter (above). **trang, jing and the Java check ran by hand
in a local container image and are in no workflow and no test**: the test
suite needs `lxml` or `xmllint` and nothing else. **Not run**: any editor
against either schema, so the VS Code and IntelliJ instructions on the page
are from those tools' documentation; Python 3.10 to 3.13 for the XSD; a
`.deb` or wheel build with the XSD in it; and the two workflows' changed
steps. The suite's `xmllint` path was run once, with lxml hidden and that
`xmllint` on `PATH`: it passes, and the four tests that need lxml itself
(the three of `OtherTables`, which compile a schema that is not a file, and
the `<!DOCTYPE>` one) skip there and fail under `CI=true`.

What no longer exists, so do not reach for it or reintroduce it:

- **No env-format settings file is read, anywhere.** No `KEY=value` parser,
  no `envfile.py`, no `$QEMU_TOOL_ENV`, no `./.env`, `qemu/.env`,
  `~/.config/qemu-tool/env` or `/etc/qemu-tool/env`. A `.env` handed to
  `--xml` is an XML parse error.
- **No XML-to-env detour.** The generator and `gen-vm`/`run-vm` read the
  `FleetConfig` directly; `gen_compose._fleet_to_env` and the `_DEFAULTS`
  table are deleted, and `FleetConfig`'s field defaults are the defaults.
- **No `fleet-to-env` subcommand**, and qemu-tool writes no temporary env file
  and passes `docker compose` no `--env-file`.

`qemu/qemu-tool/settings.py` is the one loader. `settings.find()` resolves the
layers, `load_fleet()` merges them into a `FleetConfig`, `vm_overrides()` maps
that onto `VMConfig` fields for `gen-vm`/`run-vm`/`inspect`/`ssh`/`qcow`, and
`bake_overrides()` does the same for `gen-vm --bake`.

With no `--xml`, discovery is `FleetXml.find()` and nothing else — the first
that exists, used alone: `$QEMU_TOOL_FLEET`, `./fleet.xml`,
`qemu/stacks/fleet.xml` in a checkout (git-ignored), `$XDG_CONFIG_HOME/qemu-tool/fleet.xml`,
`/etc/qemu-tool/fleet.xml`. With none,
dataclass defaults apply. Layering is only ever something typed on the command
line; the search path resolves to one file. Four commands differ:
`gen-compose` and `compose --stack NAME` fall back to the stack's own file in
`qemu/stacks/`, `quick-start` does not search and uses its flavor's file, and
`publish-qcow` reads a settings file only when `--xml` names one.

**The `.deb` does not seed `/etc/qemu-tool/fleet.xml`, and must not.** A file
there is the settings of every command given no `--xml`, and the only
candidate to copy is `rocm-golden.xml`, which is a whole fleet: a bare `gen-vm`
would take its `<backing-ref>` and pull instead of baking, with its password,
and a bare `run-vm` its NVMe and its fixed hostfwd rules,
so a second guest on the host cannot bind them. An empty `<fleet/>` is no
better: `gen-compose` would find it and render from it rather than from the
stack's own file. The postinst creates the directory and nothing in it;
`tests/test_settings.py` pins that.

**`<vm-cpu-sockets>` and `<vm-cpu-phys-bits>` are integers and `~` is expanded
at parse time**, so `qemu-tool check` is the one validator and every reader —
`settings.vm_overrides`, `compose.interpolation_vars`, `check` — sees the same
path. Do not add a per-reader `expanduser()` or a late `int()`.

Environment variables that name a *path* rather than a setting stay:
`$QEMU_TOOL_FLEET`, `$QEMU_TOOL_STACK`, and the `XDG_*` directories.

**How `docker compose` gets its variables.** The irreducible remainder is that
compose itself interpolates `${VAR}` in a compose file. The four generated
stacks interpolate exactly four names, each because it differs per host and so
cannot be committed: `CONTAINER_USER`, `CONTAINER_KVM_GID`, `VM_IMAGES_DIR`
and `QEMU_TOOL_PKG` (it was `QEMU_TOOL_SRC` until 2026-12-08; see "The
qemu-tool a stack's containers run"). qemu-tool supplies them through the **child process
environment** of the `docker compose` it starts (`subprocess` `env=`):

- `compose.interpolation_vars(fleet)` is the one mapping from `FleetConfig` to
  those names — `VM_IMAGES_DIR` from `<vm-images-dir>`, `QEMU_TOOL_PKG` from
  `compose.tool_package()`. It is docker compose's interface, not a settings format.
  `tests/test_compose_interpolation.py` holds it to the names the shipped
  stacks really interpolate, so adding a name no stack reads fails a test.
- `compose.interpolation_env(fleet, env)` fills in only a name the caller's
  environment does not already carry. That is compose's own precedence — the
  process environment wins — and present-but-empty counts as set, as it does
  to compose (checked on v5.2.0). `--images` is written into that environment
  first, so it outranks `<vm-images-dir>`.
- With settings in force it also sets `COMPOSE_DISABLE_ENV_FILE=1` in the
  child, so a stray `<stack dir>/.env` is not consulted as well.
- `compose._apply_identity(env)` answers `CONTAINER_USER`/`CONTAINER_KVM_GID`
  the same way; see "Container privilege". Fleet XML has no element for
  either, on purpose.

`compose.run`, `quick_start._compose` and `down_all._teardown_env` all go
through these, so the three cannot disagree. Those four are the only
upper-case names a reader types, and only for plain `docker compose`.

## The guest is an AMD machine

**A guest is always an AMD guest unless very clearly told otherwise.** That
is the owner's rule, of 2026-11-20, and it is a rule for whoever edits
`run_vm.py`, `gen_compose.py`, `settings.py` or a fleet file, not a
description of what the code happens to do.

- **Every amd64 guest `run-vm` starts has `-cpu EPYC,vendor=AuthenticAMD`**
  (then `,phys-bits=N` when one is set), on every host, with and without
  KVM, with and without vfio-user devices. `run_vm.amd64_cpu_arg` writes
  it; the model is `run_vm.AMD64_CPU_MODEL` and the vendor
  `identity.AMD_CPU_VENDOR`, the default of `VMConfig.cpu_vendor` and of
  `FleetConfig.vm_cpu_vendor`.
- **Two things change the vendor, and both are somebody saying so:**
  `<vm-cpu-vendor>` in a fleet layer, and `--cpu-vendor` on `run-vm`'s
  command line. A third changes the whole CPU: a `-cpu` in `<vm-qemu-args>`
  or `--qemu-arg`, below.
- **Nothing may change it implicitly.** No host detection (nothing that
  decides what a guest is may read `/proc/cpuinfo` or ask CPUID), no
  fallback to the host's vendor when something fails, no "auto" value. No
  shipped fleet file and no workflow's inline overlay may contain
  `<vm-cpu-vendor>`, and nothing under `.github/`, `scripts/` or `ansible/`
  may pass `--cpu-vendor`. `NothingImplicit` in `tests/test_guest_cpu.py`
  holds all of that. One path still takes the host's CPU with nobody
  saying so, the libvirt converter, and it announces it: see the end of
  this section.
- **A guest that is not AMD is announced.** A render (`gen-compose`,
  `quick-start`) and a `run-vm`, `--dry-run` included, with any vendor but
  `AuthenticAMD` print one line on stderr, `identity.cpu_vendor_note`: the
  guest is not presented as AMD, and the guest kernel refuses P2PDMA
  between devices that share no upstream bridge. A note, not a refusal:
  the setting is the clear telling the rule asks for. One case prints
  nothing: `run-vm --cpu-vendor '' --no-kvm`. Only KVM puts the host's
  vendor in place of the model's own, so with no KVM a bare `-cpu EPYC` is
  `AuthenticAMD` (read from QEMU's source: `host_cpu_instance_init` is
  called from `kvm_cpu_instance_init`; not run). A render cannot know
  whether its guests get KVM and always prints the note.
- **A bake is not a guest in this sense.** `gen-vm`'s two boots pass no
  `-cpu` at all (`gen_vm._arch_args_for_gen`), on purpose: "The CPU the
  tools are built for" under perftest has why. `settings.bake_overrides`
  drops `cpu_vendor`, and `Bake` in the same test file fails a `-cpu` there.

**Why the vendor has to be stated.** Two facts, each read from source:

- **Under KVM, QEMU gives every CPU model the host's CPUID vendor.**
  `host_cpu_instance_init()` in QEMU's `target/i386/host-cpu.c` sets the
  `vendor` property from the host for every model ("setting vendor applies
  to both max/host and builtin_x86_defs CPU", with a FIXME that it should
  warn when the vendors differ); family, model and stepping are replaced
  only for `max` and `host`. Read at `qemu.4cb9698`, the fork commit the
  fleets pin. So on an Intel host a bare `-cpu EPYC` guest is
  `GenuineIntel`, family 23. A `vendor=` on `-cpu` is applied after that
  and wins.
- **The guest kernel allows P2PDMA through the host bridge only on an AMD
  CPU.** In `drivers/pci/p2pdma.c` at v7.2.6, the pinned guest kernel,
  `calc_map_type_and_dist()` lets two devices that share no upstream
  bridge reach each other only if `cpu_supports_p2pdma()` (`x86_vendor ==
  X86_VENDOR_AMD && x86 >= 0x17`) or the host bridge is on
  `pci_p2pdma_whitelist[]`. QEMU's q35 host bridge is `8086:29c0`, which
  is not on it. Otherwise the kernel logs `cannot be used for
  peer-to-peer DMA as the client and provider (...) do not share an
  upstream bridge or whitelisted host bridge`, and only for a caller that
  asked verbosely (`if (verbose)`); a quiet caller just gets "not
  supported".
- **Which devices that is depends on the stack.** `rocm-golden` and `xio`
  put each vfio-user device on a root port of its own and the emulated
  NVMe on the root bus, so no two of a guest's devices share an upstream
  bridge and every pair goes through the host bridge. `helios-tray`
  (`<vm-pcie-switch-width>3`) and `mi355x-server` (`2`) put NICs and GPUs
  below PCIe switches, where a pair below one switch does share a bridge
  and is not subject to this check; pairs across switches, and the NVMe,
  still are. Only `rocm-golden` has been run on a guest that is not AMD;
  the other three are read from the fleet files.

**Where the report came from.** The owner reports that refusal on certain
Intel hosts, and that is the only source: no log of an Intel host was read
for this section and no guest's vendor string from one was captured. That
GitHub-hosted runners include Intel hosts at all is likewise not
established from here; the check script's notice records the host's vendor
of every run, which is how it will be.

**What a guest that is not AMD loses: seen on 2026-11-20, on the AMD dev
host, by giving guests the `GenuineIntel` vendor.** The default two-guest
stack (`rocm-golden.xml`, guest image `20261119.g2aea67d`, this tree's
`run-vm` in the qemu container) with a scratch overlay: another name
prefix and subnet, guests at 8 vCPU and 6144 MiB. Four configurations,
some booted more than once: the first three were each booted again, `up`
and `test` only, for the read in the last row and for the check script.
The first three differ only in `<vm-cpu-vendor>`; the fourth is this tree
with the parent commit's `run_vm.py` in the qemu container, whose `-cpu`
comes out the same as the third's. Every `quick-start` command exited 0.
`-cpu EPYC,vendor=GenuineIntel` on an AMD host is what the source says a
bare `-cpu EPYC` is on an Intel one; it is not an Intel host.

| | this tree | `<vm-cpu-vendor>GenuineIntel` | `<vm-cpu-vendor/>` | the parent commit's `run_vm.py` |
|---|---|---|---|---|
| QEMU's `-cpu`, in the container | `EPYC,vendor=AuthenticAMD` | `EPYC,vendor=GenuineIntel` | `EPYC` | `EPYC` |
| guest `vendor_id`, family, model, both guests | `AuthenticAMD`, 23, 1 | `GenuineIntel`, 23, 1 | `AuthenticAMD`, 23, 1 | `AuthenticAMD`, 23, 1 |
| `test` recap, guest 1 / 2 | ok=76 / ok=72, failed=0 | ok=75 / ok=71, failed=0 | ok=75 / ok=71, failed=0 | ok=75 / ok=71, failed=0 |
| `ib_send_bw`; `vector_add` | 538.96 MiB/s; passes on both | 436.61; passes | 413.16; passes | 412.45; passes |
| `--rocm-rdma-test --rocm-rdma-mode dmabuf` | pass, 487.85 MiB/s, 58720256 bytes in 7 chunks validated | **pass**, 414.93 MiB/s, the same validation | not run | pass, 482.82 MiB/s |
| `--hipfile-test` bench read, guest 1 / 2 | 727.0 / 816.8 MB/s, verified | **62.4 / 62.0 MB/s**, verified | not run | 692.7 / 679.1 MB/s, verified |
| `--hipfile-test` fio, guest 1 / 2 | 849.5 / 818.4 MB/s | **43.3 / 44.2 MB/s** | not run | 849.5 / 818.4 MB/s |
| guest dmesg lines matching `p2p` after the tests | amdgpu's `added peer-to-peer DMA memory` only | that, and `amdgpu 0000:02:00.0: AIS: P2P DMA not accessible`, 224 times on guest 1 | the `added` line only | the `added` line only |
| an `O_DIRECT` read of `/dev/nvme0n1` into an mmap of the GPU's `p2pmem/allocate` | 65536 bytes read, dmesg silent | `preadv` fails with EINVAL, and the kernel's refusal | 65536 bytes read, dmesg silent | 65536 bytes read, dmesg silent |

The refusal in the second column, on two separate boots of that
configuration:

```
nvme 0000:00:05.0: cannot be used for peer-to-peer DMA as the client and provider (0000:02:00.0) do not share an upstream bridge or whitelisted host bridge
invalid error, dev nvme0n1, sector 0 op 0x0:(READ) flags 0x4800 phys_seg 16 prio class 2
```

- **Nothing shipped fails on such a guest. hipFile degrades.** Its direct
  path falls back and reads at about a twelfth of the rate (62 MB/s
  against 727 to 817; fio 43 against 818 to 850), and both reads still
  report "verified". `--hipfile-test` asserts a rate above zero, not a
  floor, so it passes.
- **The kernel prints nothing for hipFile.** amdgpu-dkms's AIS path calls
  `pci_p2pdma_distance(pdev, adev->dev, false)` (`kfd_ais.c:1624` in the
  guest's `/usr/src/amdgpu-7.2.3-2428518.26.04`), and the `false` is the
  kernel's `verbose`. amdgpu logs its own `AIS: P2P DMA not accessible`
  and `Failed to read AIS file: -19`; that `-19` is the ENODEV, and it is
  amdgpu's, not the kernel message.
- **The kernel's message needs a verbose caller.** The block layer mapping
  a P2PDMA page is one (`pci_p2pdma_map_type()`), which the read in the
  last row forces. Whether that is the path the owner saw the message on
  was not established.
- **The dma-buf RDMA test passes either way.** `amdgpu_dma_buf.c:278`
  makes the same quiet call and only clears `attach->peer2peer`. Whether
  the `GenuineIntel` run moved VRAM or a copy in system memory was not
  established; the test cannot tell the two apart. So it is not known
  that one vfio-user device reaching another is lost on such a guest.
- **Old and new behave the same on an AMD host**: the first and last
  columns agree on vendor, family, results and dmesg. The `ib_send_bw`
  figures differ by less than this stack's run-to-run spread.
- **`<vm-cpu-vendor/>` on an AMD host is an `AuthenticAMD` guest**, as the
  source says: the host's vendor.
- **A `GenuineIntel` family 23 guest boots**: `is-system-running` read
  `running` with no failed unit. Its dmesg has two lines the AMD boots
  lack, `x86/CPU: Model not found in latest microcode list` and `MDS:
  Vulnerable: Clear CPU buffers attempted, no microcode`.
- Not run there: the tests under `<vm-cpu-vendor/>` beyond the default
  `test`, guests at 4 vCPU, `helios-tray`, `mi355x-server`, `xio`, any CI
  lane.

**`<vm-cpu-vendor>` and `--cpu-vendor`.**

- **The value is empty or exactly 12 printable ASCII characters with no
  comma**, checked by `identity.cpu_vendor_problem` at parse time (kind
  `vendor` in `fleet_xml.py`) and again in `run_vm.amd64_cpu_arg`; the
  error names `AuthenticAMD` and `GenuineIntel`. Twelve is QEMU's:
  `x86_cpuid_set_vendor()` in `target/i386/cpu.c` refuses any other
  length, and a comma would end the value on `-cpu`. The text is kept as
  written, not stripped: Zhaoxin's vendor is `  Shanghai  `.
- **An empty element is not the default.** `<vm-cpu-vendor/>` states no
  vendor, so `-cpu EPYC` and, under KVM, the host's. Absent is
  `AuthenticAMD`. That is why the row is **not sparse**: `emit()` leaves a
  sparse element out when it is empty, and the empty value would come back
  as the default. `--cpu-vendor ''` is the same on the command line.
- **`gen-compose` renders `--cpu-vendor='<value>'` on each `qemu-N`
  service only when the merged value is not `AuthenticAMD`**, with `=` so
  that an empty value is the option's value, and quoted by `_sh_word`. A
  fleet that names no vendor renders nothing, so the four committed
  stacks did not change by a byte when the element arrived: the `-cpu` is
  `run-vm`'s to write, in the container, and no stack carries one.
- **`settings.vm_overrides` always maps it**, so `run-vm --xml` outside a
  stack gets the fleet's vendor; a flag outranks it.
- **A stack's `run-vm` is the one in its qemu container**, as for the
  guest's hostname: a stack whose container installed qemu-tool from PyPI
  states no vendor, whatever this checkout does. PyPI serves 2.1.0 (asked
  2026-11-20), and neither it nor any earlier release has this:
  `git show v2.1.0:qemu/qemu-tool/cli.py` has no `cpu-vendor`. See "The
  guest's hostname" for when a container installs from PyPI; that section
  says PyPI serves 2.0.0, which was the answer on 2026-11-18. And a stack
  rendered with any other vendor carries `--cpu-vendor=...` on each
  `qemu-N` command, an option no released `run-vm` has: argparse would
  refuse it and the guest would not start, with the usage error in that
  service's log. Read, not run.

**A whole `-cpu` in `<vm-qemu-args>` replaces `run-vm`'s, vendor and
all.** QEMU takes the last `-cpu` on its command line and nothing of an
earlier one: neither the model, nor its `vendor=`, nor its `phys-bits=`.
The words of `<vm-qemu-args>` go after everything `run-vm` derives, so a
`-cpu` there is the guest's CPU. It is the way to set any CPU property
there is no element for, and the reason there is no `<vm-cpu-extra>`: one
was offered and not added. Nothing checks the words and no note is
printed, because nothing reads them. So such a `-cpu` has three things to
get right by itself:

- **`vendor=AuthenticAMD` and any `phys-bits`, restated**, or the guest is
  the host's vendor at 40 bits.
- **An AMD model of family 23 or later**: `EPYC`, `EPYC-Rome`,
  `EPYC-Milan`, `EPYC-Genoa`. The vendor alone does not satisfy the guest
  kernel, whose test is `x86_vendor == X86_VENDOR_AMD && x86 >= 0x17`
  (`p2pdma.c:528`). `host_cpu_instance_init()` replaces family, model and
  stepping for `host` and `max`, so `-cpu host,vendor=AuthenticAMD` on an
  Intel host is `AuthenticAMD` family 6 and is refused P2PDMA exactly as a
  `GenuineIntel` guest is; an `Opteron_*` model, below family 23, is
  refused on any host. Read from the two sources, not run.
  `scripts/check-guest-cpu.sh` asserts family 23, so a lane would fail on
  either.
- **Not `host` or `max` with an AMD vendor on an Intel host**, for a
  second reason: those models turn on the KVM paravirtual features that
  make the guest issue hypercalls, and by the reading in the hypercall row
  of the table below an SMP guest then faults during boot. On an AMD host
  `-cpu host` is an AMD CPU already and neither reason applies.

**Run, 2026-11-20, on the dev host (an AMD Ryzen, KVM), with the host's
QEMU 10.2.1 and with the pinned fork image's 11.1.3 through `docker run`.**
Each was started with `-S` and asked over QMP for the CPU object's
properties, and then booted on a 512-byte boot sector that executes CPUID
and writes the answer to the debug console, so the second column is what
guest code reads under KVM. Both QEMUs gave the same answers:

| `-cpu` | QOM `vendor`, `family`, `phys-bits` | CPUID in the guest |
|---|---|---|
| `EPYC` | `AuthenticAMD`, 23, 40 | `AuthenticAMD`, family 23, model 1 |
| `EPYC,vendor=AuthenticAMD` | `AuthenticAMD`, 23, 40 | the same |
| `EPYC,vendor=AuthenticAMD,phys-bits=42` | `AuthenticAMD`, 23, 42 | the same |
| `EPYC,vendor=GenuineIntel` | `GenuineIntel`, 23, 40 | `GenuineIntel`, family 23, model 1 |
| `EPYC,vendor=short`, `EPYC,vendor=` | refused: `value of property 'vendor' must consist of exactly 12 characters` | |

The fourth row is the mirror image of the case this is for: on an AMD
host, a stated vendor that is not the host's reaches the guest's CPUID. On
10.2.1, two `-cpu` options: `-cpu EPYC,vendor=AuthenticAMD,phys-bits=42
-cpu EPYC,vendor=GenuineIntel` gave `GenuineIntel` at 40 bits (QOM and
CPUID), `... -cpu EPYC-Milan` gave family 25 at 40 bits, `... -cpu host`
the host's model, and a model that does not exist is an error only when it
is the last. The fork was given the first of those and answered the same.

**Not run: anything on an Intel host. None was available.** What the
vendor does there is read from QEMU's source at `qemu.4cb9698`:

- No refusal and no warning for an AMD vendor on an Intel host. The one
  check of the two vendors against each other, `is_host_compat_vendor()`
  in `target/i386/kvm/kvm.c`, is reached only with `pmu=on`, which the
  EPYC model does not set, and reports without exiting.
- The EPYC model's AMD-only features (`sse4a`, `misalignsse`,
  `cr8legacy`, `osvw`, and `mmxext` and `fxsr-opt` in the other word) are
  filtered against what KVM says the host supports, with a `host doesn't
  support requested feature` warning for each one dropped, as they are
  today with no vendor stated. KVM reports such a bit only when the host
  CPU has it (`F()` in `arch/x86/kvm/cpuid.c` at v7.2.6), so on an Intel
  host each of those is expected to go; which ones really do was not
  run. Two features of the model are not in that list, though an earlier
  version of this section put them there. `svm` is never asked for:
  `kvm_default_props` in `target/i386/kvm/kvm-cpu.c` turns it off for
  every named model under KVM, before anything is filtered, so it draws
  no warning on any host. And `topoext` is never dropped:
  `kvm_arch_get_supported_cpuid()` adds it to KVM's answer
  unconditionally (`target/i386/kvm/kvm.c:562`).
- **What follows the vendor in `target/i386/cpu.c`**, from every
  `IS_AMD_CPU` and `IS_INTEL_CPU` there, opened for this:
  - **CPUID leaves 2 and 4 are all zeros for an AMD-vendor guest**
    (`cpu_x86_cpuid()`, `cpu->vendor_cpuid_only && IS_AMD_CPU(env)`, lines
    8696 and 8732; the property is on by default). Those are Intel's two
    cache leaves, the descriptor bytes and the deterministic cache
    parameters, so on an Intel host a guest that had both no longer has
    either. Its cache topology is in the AMD leaves instead: `0x8000001D`,
    which QEMU fills from the EPYC model's own cache table and not from
    the host, and `0x80000005` and `0x80000006`, which QEMU zeroes in
    whole or part for an Intel vendor and serves for an AMD one. The guest
    kernel's AMD path reads `0x8000001D` when the CPU has `topoext`
    (`arch/x86/kernel/cpu/cacheinfo.c`, `amd_fill_cpuid4_info()` and
    `find_num_cache_leaves()`), which QEMU keeps (above), so Linux still
    builds its cache tree. A program in the guest that asks leaf 4 itself
    finds no cache. On an AMD host that was always so.
  - `arch-capabilities` is hidden from an AMD-vendor guest (the
    `FEAT_7_0_EDX` case of `x86_cpu_get_supported_feature_word()`), and
    the AMD machine-check bits of `FEAT_8000_0007_EBX` stop being masked
    off. Neither reaches the default guest: no version of the EPYC model
    asks for `arch-capabilities`, and `overflow-recov` and `succor` come
    only with `EPYC-v5`. They matter for a `-cpu host` or `max` in
    `<vm-qemu-args>`.
  - Smaller ones: the logical processor count in CPUID 1 EBX is the
    thread count and not Intel's addressable-id count; `cmp_legacy` is
    set on a guest with more than one thread a package; the vendor string
    is repeated in leaf `0x80000000`; the aliased bits of
    `0x80000001` EDX are copied from leaf 1; and the microcode revision
    the guest reads is `0x01000065`.
- **One more follows it in `hw/i386/pc.c`, and it changes the guest's
  memory map on an Intel host.** `pc_memory_init()` (line 764: `if
  (IS_AMD_CPU(&cpu->env) && pcmc->enforce_amd_1tb_hole)`) gives an
  AMD-vendor vCPU the HyperTransport hole below 1 TiB. With `phys-bits`
  of 40 or more, which is every EPYC guest, it adds a reserved E820 entry
  for `0xfd00000000` to `0xffffffffff`. And when the highest guest
  address in use, the 64-bit PCI hole included, reaches `0xfd00000000`,
  it starts RAM above 4 GiB at 1 TiB instead, and then exits with
  `Address space limit ... phys-bits too low` when `phys-bits` does not
  cover the result. On an AMD host that was always so, and nothing
  changes there. On an Intel host the guest used to be `GenuineIntel` and
  had none of it; it now has the AMD layout. By the fleet files, `xio`
  (`1024G` hole, 42 bits) and `helios-tray` (`2048G`, 42 bits) are past
  that line and are relocated, within their 42 bits; `rocm-golden` (the
  machine's default hole) and `mi355x-server` (`512G`, 41 bits) are not.
  The risk is a fleet of your own that started on an Intel host with a
  `<vm-pci-hole64-size>` near or above 1 TiB and a `<vm-cpu-phys-bits>`
  that only fitted the Intel layout: QEMU now refuses it at start, and
  the cure is more `phys-bits`. The mi355x-server README's note on
  `phys-bits` has that message. Read from source and the fleet files,
  not run.
- **The guest kernel then runs its AMD code on an Intel CPU.** What that
  does was read at v7.2.6 for the guest, with `arch/x86/kvm` of the same
  tag standing in for the host's KVM, whatever kernel an Intel host really
  runs. Nothing found that stops a boot. The rows were read when this was
  written, and again when the change was put on top of the two before it
  in the series, which is when the cache row was added and the
  vulnerability, hypercall and microcode rows corrected. Five cells then
  cited only a reviewer's reading, with no file. Those were opened on
  2026-11-21 (the kernel at v7.2.6, QEMU at `qemu.4cb9698`, and the
  `.config` in the `linux-headers-7.2.6-070206-generic` package) and now
  name the file and function, or say what was not followed. Reading them
  changed one answer: the last row said TSC handling was unchanged, and it
  is vendor-dependent.

  | What | On an Intel host | Read where |
  |---|---|---|
  | CPU vulnerability mitigations in the guest | **Degrades.** `cpu_vuln_whitelist` has `VULNWL_AMD(X86_FAMILY_ANY, NO_MELTDOWN \| NO_L1TF \| NO_MDS \| NO_SWAPGS \| NO_ITLB_MULTIHIT \| NO_MMIO \| NO_EIBRS_PBRSB \| NO_BHI)`, and the Intel entries are keyed on Intel models. `arch-capabilities` plays no part: no version of the EPYC model asks for it under either vendor (QEMU would also hide it from an AMD-vendor guest). So the guest kernel reports itself not affected and runs without PTI, MDS and MMIO buffer clearing, L1TF and BHI handling, on hardware that may be affected. Before this change the guest was `GenuineIntel` family 23, which matches no entry of either table, and the kernel treated it as affected: the `GenuineIntel`-vendor boot on the AMD host logged `MDS: Vulnerable: Clear CPU buffers attempted, no microcode`. It now marks itself with the family 0x17 set instead (`VULNBL_AMD(0x17, RETBLEED \| SMT_RSB \| SRSO \| VMSCAPE)`); which mitigation each of those selects on Intel hardware was not worked through. This is isolation inside the guest only, in an image that already has passwordless sudo and a published key; and **benchmark figures from an Intel host shift against earlier runs there** | `arch/x86/kernel/cpu/common.c:1239` and `:1340`; QEMU `target/i386/cpu.c`, the EPYC entry of `builtin_x86_defs` and the `FEAT_7_0_EDX` case of `x86_cpu_get_supported_feature_word` |
  | 32-bit syscalls | **Degrades, in speed.** `early_init_amd` sets `X86_FEATURE_SYSCALL32`, so the compat vDSO uses `SYSCALL`, which Intel hardware faults on outside 64-bit mode; KVM's emulator then performs it when the guest's CPUID is not Intel-compatible. Every 32-bit syscall made through the vDSO is a trap and an emulation; `int $0x80` and 64-bit syscalls are native. Whether anything in the golden guest is a 32-bit program was not checked | `amd.c:644`, `vdso32/system_call.S:67`, `arch/x86/kvm/emulate.c:2355`. VMX takes the fault: `vmx_update_exception_bitmap` always sets `UD_VECTOR` (`vmx.c:902`), `handle_exception_nmi` hands an invalid opcode to `handle_ud` (`vmx.c:5440`), and that calls `kvm_emulate_instruction` with `EMULTYPE_TRAP_UD` (`x86.c:7563`) |
  | KVM hypercalls | **None on the default EPYC model. Breaks, by this reading, for a guest that makes one.** `init_amd` sets `X86_FEATURE_VMMCALL` for every AMD-vendor CPU and the hypercall is `ALTERNATIVE("vmcall", "vmmcall", X86_FEATURE_VMMCALL)`, so every `kvm_hypercall*()` in the guest executes `VMMCALL`, which is #UD on Intel hardware. KVM's emulator takes the #UD (`em_hypercall`) and `emulator_fix_hypercall()` writes the host's own instruction over the guest's with `emulator_write_emulated()`, unless userspace turned `KVM_X86_QUIRK_FIX_HYPERCALL_INSN` off; QEMU at `qemu.4cb9698` does not (its one `KVM_CAP_DISABLE_QUIRKS2` is for `IGNORE_GUEST_PAT`). That write goes through the guest's page tables as a write, and kernel and module text is read-only, so the guest gets a page fault at the call site instead of a hypercall. **Why the default guest does not reach it:** under KVM a named model gets the KVM features of `kvm_default_props` and no others (`kvmclock`, `kvm-nopiodelay`, `kvm-asyncpf`, `kvm-steal-time`, `kvm-pv-eoi`, `kvmclock-stable-bit`), so the guest has no `PV_UNHALT`, `PV_SEND_IPI` or `PV_SCHED_YIELD`, and `arch/x86/kernel/kvm.c` issues a hypercall only behind those. **What does reach it:** `modprobe ptp_kvm` in a guest (`KVM_HC_CLOCK_PAIRING` at init; the module has no device table, so nothing autoloads it, and whether the golden image loads it was not checked on a guest); and a `-cpu host` or `-cpu max` with an AMD vendor in `<vm-qemu-args>`, since `FEAT_KVM` has no `no_autoenable_flags` and those models therefore turn on `kvm-pv-unhalt`, `kvm-pv-ipi` and `kvm-pv-sched-yield`: an SMP guest then sends PV IPIs by `VMMCALL` during boot, which by this reading is a boot failure and not a degradation. The same goes for a named model with `+kvm-pv-ipi` or the like | `amd.c:678`, `asm/kvm_para.h:22`, `kvm.c:498`, `:504`, `:549`, `:1073`, `:1131`, `drivers/ptp/ptp_kvm_x86.c:53`; `arch/x86/kvm/emulate.c:3972`, `x86.c:10059`; QEMU `target/i386/kvm/kvm.c:3597`, `kvm-cpu.c:175`, `cpu.c` `FEAT_KVM`. The write is refused in `emulator_read_write_onepage`, which returns `X86EMUL_PROPAGATE_FAULT` when `vcpu_mmio_gva_to_gpa` fails a walk it asked for with `PFERR_WRITE_MASK` (`x86.c:7685`, `:7605`); the walk itself (`mmu->gva_to_gpa`, `permission_fault`) was not read. `CONFIG_STRICT_KERNEL_RWX=y`, `CONFIG_STRICT_MODULE_RWX=y` and `CONFIG_PTP_1588_CLOCK_KVM=m` are lines 1033, 1035 and 5181 of the 7.2.6-070206 `.config`; the first is not optional on x86 (`arch/Kconfig:1581`, `arch/x86/Kconfig:107`) |
  | AMD MSRs at boot | Harmless. `MSR_AMD64_LS_CFG` is read with `rdmsrq_safe`, so a fault leaves the LS_CFG form of SSBD off; the unsafe `rdmsrq(MSR_VM_CR)` is behind SVM, which an Intel host's KVM does not offer | `amd.c:470`, `:1112`. The other accesses: `PATCH_LEVEL` is `rdmsr_safe` in `early_init_amd` (`:624`); `DE_CFG` is `msr_set_bit` in `init_amd` (`:1126`), and `FP_CFG` and the IRPERF bit of `HWCR` are `msr_set_bit` and `msr_clear_bit` in `init_amd_zen1` (`:952`, `:947`), which `init_amd`'s comment at `:1123` says use the safe accessors (`arch/x86/lib/msr.c` was not opened); the unsafe `rdmsrq(MSR_K7_HWCR)` of `bsp_init_amd` (`:431`) is behind `CONSTANT_TSC`, and KVM answers `HWCR` from vendor-common code (`kvm_get_msr_common`, `x86.c:4194`); the unsafe `rdmsrq(MSR_AMD64_SYSCFG)` of `early_detect_mem_encrypt` (`:585`) is behind `X86_FEATURE_SME` or `X86_FEATURE_SEV`, and the same function answers it 0 (`x86.c:3933`); `mce_amd_feature_init` reads each threshold block with `rdmsr_safe` (`mce/amd.c:753`) and `disable_err_thresholding` returns at once for family 0x17 model 1 (`mce/amd.c:638`). Not followed: the SMCA path (`smca_configure`) |
  | x2APIC MSR write fencing | Unknown. `init_amd` clears `X86_FEATURE_APIC_MSRS_FENCE`, which exists because a WRMSR to an x2APIC MSR is not serializing on Intel. Those writes normally exit to KVM; on an Intel host with IPI virtualization the ICR write may not | `amd.c:1167`; with `enable_ipiv`, `vmx_update_msr_bitmap_x2apic` stops intercepting the x2APIC ICR, read and write (`vmx.c:4188`), so that WRMSR does not exit. Whether the missing fence then matters was not established |
  | microcode loader | Harmless: disabled under a hypervisor (`x86_hypervisor_present`), which short-circuits before the patch level is read. A kernel built with `CONFIG_MICROCODE_DBG` goes on to `native_rdmsr(MSR_AMD64_PATCH_LEVEL)`, which is MSR `0x8b`, the same number as `MSR_IA32_UCODE_REV`; KVM serves that one to every guest from its vendor-common code, and QEMU sets it to `0x01000065` for an AMD vendor. So that read is expected to be answered as well. The pinned kernel is not such a build: line 503 of the 7.2.6-070206 `.config` is `# CONFIG_MICROCODE_DBG is not set` | `microcode/core.c`, `microcode_loader_disabled()` and `amd_check_current_patch_level()`; `asm/msr-index.h:654` and `:980`; `arch/x86/kvm/x86.c`, `MSR_IA32_UCODE_REV`; QEMU `cpu.c:10193` |
  | cache topology | **Changes, and Linux is unaffected by this reading.** CPUID leaves 2 and 4 read all zeros; the guest kernel takes its caches from `0x8000001D`, which is QEMU's EPYC table (32 KiB L1d, 64 KiB L1i, 512 KiB L2, 8 MiB L3) and says nothing of the host's real caches. A program that reads leaf 4 itself finds none. See the list above the table | QEMU `cpu.c:8696`, `:8732`, `:9249`, `kvm.c:562`; `cacheinfo.c:247`, `:283`, `:355` |
  | perf, `amd_nb`, `k10temp`, idle, TSC | **perf** falls back to software events: `init_hw_perf_events` takes `amd_pmu_init` for the vendor, and `check_hw_exists` then reads the counter MSRs with the safe accessors, writes one and reads it back; a fault, or a value that did not stick, ends in `PMU not available due to virtualization, using software events only`. QEMU's `pmu` property is off by default, and version 1 of the EPYC model, which a bare `EPYC` names on a q35 machine (`pc_q35_machine_options` sets `default_cpu_version` to 1 and `x86_cpus_init` hands it to `cpu.c`), has no `perfctr-core`; versions 3 and later turn it on. So the guest uses the K7 MSRs, which KVM's vendor-common code reads as 0 and whose writes it drops unless its PMU owns them; what VMX's PMU makes of them was not read. **`amd_nb`**: `init_amd_nbs` runs for an AMD vendor and `amd_smn_init` for a CPU with `X86_FEATURE_ZEN`, and the second walks the PCI root devices (`get_next_root`); what either does on a q35 guest, which has no AMD host bridge on either host, was not followed. **`k10temp`** is a PCI driver and binds only to a device in its table. **idle**: with no `idle=` on the command line, `select_idle_routine` takes MWAIT when `prefer_mwait_c1_over_halt` says so, which tests `X86_FEATURE_MWAIT`, `X86_BUG_MONITOR` and `X86_BUG_AMD_APIC_C1E`, then the TDX routine for a TDX guest, else `default_idle`; it does not ask the vendor. `X86_BUG_AMD_APIC_C1E` is set only on a CPU with `X86_BUG_AMD_E400`, which `amd.c` forces only in `init_amd_k8` and `init_amd_gh`, so family 23 does not have it. **TSC is not vendor-neutral**: `native_calibrate_tsc` and `cpu_khz_from_cpuid` return 0 for any vendor but Intel, and `unsynchronized_tsc` calls a non-Intel guest with more than one package and no `CONSTANT_TSC` unsynchronized, which `early_init_amd` sets only from CPUID `8000_0007` EDX bit 8, a bit the EPYC entry does not have. The same guest takes the same branches on an AMD host, and what clocksource a guest ends on was not looked at on a guest | `arch/x86/events/core.c:2133`, `:268`, `:348`; `arch/x86/kvm/x86.c:3958`, `:3776`; QEMU `cpu.c:10726`, the EPYC entry of `builtin_x86_defs` (`:6605`, its version 3 at `:6663`), `cpu.c:7347`, `hw/i386/pc_q35.c:360`, `hw/i386/x86-common.c:76`; `amd_nb.c:316`, `amd_node.c:247`; `drivers/hwmon/k10temp.c:542`, `:585`; `process.c:938`, `:877`, `:987`; `amd.c:742`, `:786`; `tsc.c:657`, `:730`, `:1273`; `amd.c:630` |

  None of it was run on an Intel host. The check script's unhandled-MSR
  and kernel-oops warnings are there so that the first run on one shows
  what the guest kernel logged.

**The verification is `scripts/check-guest-cpu.sh`, in two lanes.** It
prints the HOST's vendor and model as a notice annotation (a job container
sees the host's `/proc/cpuinfo`), fails unless the guest's `vendor_id` is
`AuthenticAMD` and its `cpu family` 23, and prints the guest's dmesg lines
about P2PDMA. Of those lines it fails on the kernel's host-bridge refusal,
matched by its tail (`do not share an upstream bridge or whitelisted host
bridge`), and warns without failing on amdgpu's `AIS: P2P DMA not
accessible`. It prints unhandled-MSR lines as a warning without failing,
and kernel oops lines (`BUG: unable to handle page fault`, `Oops: `) the
same way, and writes the vendors, the four counts and what the run shows
to the step summary.
An MSR line is one that names an MSR access (`unchecked MSR`, `rdmsr`,
`wrmsr`, in any case): the filter used to include the bare word
`unhandled`, and a stand-in guest whose dmesg held `ACPI: unhandled thing`
was reported as one unhandled MSR. Whether a real golden guest's dmesg
has a line either filter matches was not checked: no output of the script
on a guest was kept.

- **A pass on an AMD runner asserts nothing about this change, and the
  script says so.** On an AMD host a guest reads `AuthenticAMD` family 23
  with or without the stated vendor: the experiment's fourth column. So
  the script works out "what this run shows" from the two vendors and
  prints it as a notice, as its last line and as a row of the step
  summary. On an AMD host: `nothing about the stated vendor ... NOT a pass
  of the Intel-host case`. On any other host with a guest that passed:
  `the stated vendor reached the guest ... This is the case the check is
  for`. With a host vendor it could not read: the guest's vendor only,
  not counted as a host that is not AMD. It is never a failure and never
  a warning: a lane cannot pick its runner's CPU, and a red or yellow
  run on every AMD runner would be noise.
- **The assertion that counts, in both lanes, is the vendor and the
  family.** The kernel prints its refusal only for a verbose caller and
  nothing either lane runs is one (above), so that failure cannot fire
  from what the lanes do today. It is kept for a lane that one day does a
  direct NVMe read into GPU pages, or configures nvmet's p2pmem.
- **The refusal is matched by its tail** because `cannot be used for
  peer-to-peer DMA` also begins `... as it is not a PCI device`
  (`pci_p2pdma_distance_many`, a client with no PCI ancestor), which says
  nothing about the CPU. Matching the prefix failed a stand-in
  `AuthenticAMD` guest with that line and blamed its CPU.
- **The AIS line is a warning and not a failure** because what else makes
  amdgpu log it was not established, and on a guest that is not AMD the
  vendor assertion has already failed. It is what a degraded hipFile path
  leaves, so a daily run that carries the warning has hipFile figures at
  the slow rate.
- `quickstart-boot` runs it on its one guest on every pull request that
  touches `qemu/qemu-tool/**`. That lane boots and stops. On an AMD
  runner the step is green and its summary row says it showed nothing
  of this change.
- `report-for-vm-rocm-golden` runs it on both guests after the
  benchmarks, so the dmesg it prints covers hipFile's reads.
- **Until a run of either has been seen on an Intel runner, the Intel
  behaviour is read from source.** The notice says which kind of host a
  run had; look for `host CPU for ...: GenuineIntel`.
- `CheckScript` in `tests/test_guest_cpu.py` runs the script against a
  stand-in guest.
- **Run on real guests once, on 2026-11-20, in its first form, and in no
  later one.** That form matched the kernel's refusal by its prefix
  (`cannot be used for peer-to-peer DMA`), had no AIS count, counted as
  an MSR line anything with the bare word `unhandled`, and had no oops
  check and no "what this run shows". Its results: exit 0 on both guests
  of a fresh boot of this tree; exit 1 on a `GenuineIntel`-vendor guest
  for the vendor, and after the forced `O_DIRECT` read also for the
  kernel's refusal. No output of it was kept, and no copy of exactly
  what ran: the earliest copy of the script left on the dev host is
  dated nine minutes after the experiment's last guest went down, and
  has that form. Five things were changed after that, in this order,
  and each has run against the stand-in guest of `CheckScript` only: the
  refusal matched by its tail, the AIS warning, the MSR filter without
  the bare `unhandled`, the oops warning, and "what this run shows".

**The libvirt converter does not follow the rule, and says so.**
`run-vm --convert-to-libvirt` writes `<cpu mode="host-passthrough"/>`
(`libvirt_xml._emit_cpu`): the host's CPU, vendor included, and never an
EPYC, with `--cpu-vendor` and `<vm-cpu-vendor>` not reaching it. A domain
from it is not an AMD guest on an Intel host. Making it one is not a small
change: libvirt's `<vendor>` in a custom CPU mode requires the host to
match, so forcing CPUID would take a `qemu:commandline` passthrough (from
memory of libvirt's domain format, not checked). So the converter prints
`identity.LIBVIRT_CPU_NOTE` on stderr for every amd64 conversion, on every
host, since nothing there may look at the host to decide; the XML on
stdout is unchanged. This is the one implicit host-vendor path left, and
`NothingImplicit` does not cover it: the test for it is
`test_the_libvirt_converter_says_the_domain_has_the_hosts_cpu`.

## The stacks, and `qemu/stacks/rocm-golden.xml`

There are five fleet files and five stacks, and the names match:
`qemu/stacks/<name>.xml` renders to `qemu/compose/<name>/` for `rocm-golden`,
`helios-tray`, `mi355x-server`, `xio` and `storage`. The fourth, `xio`, was
added on 2026-11-19 and has a section of its own, "The xio stack"; where
this file says "all three fleet files" of something done or measured before
that date, it means the first three. The fifth, `storage`, was added on
2026-11-26 and has "The storage stack"; "all four" of something before that
date is the first four. `rocm-golden` is the default stack: the name
is the fleet's, and "default" is only what it is when nothing else is named. `gen_compose.stack_for()` reads the stack
off the first `--xml` file's basename, so regenerating a committed stack
takes neither `--stack` nor `--output-dir`:

```bash
qemu-tool gen-compose --xml qemu/stacks/rocm-golden.xml
qemu-tool gen-compose --xml qemu/stacks/helios-tray.xml
qemu-tool gen-compose --xml qemu/stacks/mi355x-server.xml
qemu-tool gen-compose --xml qemu/stacks/xio.xml
qemu-tool gen-compose --xml qemu/stacks/storage.xml
qemu-tool gen-compose --check          # no --xml: the default stack against its own file
```

The hand-written stacks (`vfio-user-ernic-vm`, `-rocjitsu-vm`,
`-ernic-rocjitsu-vm`, `-ernic-2vm`) are deleted, and with them every
variable they alone interpolated and `compose --vm-name`/`--vm2-name`. The
old generated names map `vfio-user-ernic-rocjitsu-scale-out` → `rocm-golden`,
`vfio-user-mi355x-node` → `mi355x-server`, `vfio-user-helios-tray` →
`helios-tray`. One guest with one device of each kind is no longer a stack of
its own: it is `rocm-golden.xml` plus an overlay setting `<vm-count>1`, which
is what the CI lanes that boot a single guest write inline. `gen-compose`
requires `<ernic-per-vm>` and `<rocjitsu-per-vm>` of at least 1, so a NIC-only
or GPU-only guest is not expressible with the counts (a `<devices>` block
whose entries carry a `vm` attribute can give one guest no GPU; every guest
still has a NIC); `<sdxi-per-vm>0`, `<p4-enable>false`,
`<ernic-tap>false` and `<logs-enable>false` all are.

**`rocm-golden.xml` has four jobs, and an edit to it lands on all four:**

1. **The default stack.** `qemu/compose/rocm-golden/` is generated from it, and
   it is what `qemu-tool compose` runs with no `--stack`.
2. **What `quick-start` runs** with no `--xml` and the default flavor, and so
   what the daily benchmark lane and `quickstart-boot` run. Its promises to a
   new user are part of the file: guests at the 4 vCPU floor (`quick-start`
   resizes them for the host), Grafana and logs on, the two guest-exporter
   `<vm-extra-hostfwd>` rules the home dashboard needs (node-exporter on
   9100, rdma-exporter on 9879; see "Guest exporters" below), TAP on, and
   `<prom-data-dir>`/`<grafana-data-dir>` deliberately unset so `quick-start`
   puts them beside the stack with no root and no chown. And
   `<vm-nvme-vram>true`, which is what the two hipFile metrics of the daily
   lane measure from the first run after it is on main.
3. **The template** for a fleet of your own: copy it, or layer an overlay on
   it. It replaced `fleet-example.xml`.
4. **The bake and publish settings of the rocm-golden image**, in its
   `<bake-*>` and `<publish-*>` elements. Only `gen-vm --bake` and
   `publish-qcow --xml` read them; see "The published guest image".

Its guests are named `rocm-golden-N`. It absorbed `quickstart.xml`, whose
guests were `quickstart-N`; the quick-start flavor is still called `default`
and its state directories (`/var/lib/qemu-tool/stacks/quickstart`,
`quickstart-key`) kept their names.

**Guest exporters: a forward, a scrape job, a panel and a listener, or none
of them.** Prometheus reaches an exporter inside a guest at the address of
the guest's qemu container, through a `<vm-extra-hostfwd>` rule, and four
places have to agree for that to show anything: the fleet file's forward,
the scrape job `gen_compose.render_prometheus` renders, the panels of
`grafana/dashboards/fleet/quickstart.json` (four identical copies, one per
stack), and what the guest image has listening. They did not.
`rocm-golden.xml` forwarded four ports, the generator rendered four jobs for
every stack and the home dashboard had panels for all four, while the image
runs two. Measured on `20261117.g80c17f8` after a successful
`quick-start test`: `up` was 0 for `amd-gpu` (`:9488`) and `hsa-snoop`
(`:9490`) and 1 for `fleet-node` and `rdma-exporter`.

Neither of the two can run in a generated stack, where every GPU is
rocjitsu's, so they were removed rather than started:

| Exporter | Why it cannot run against an emulated gfx1250 | Where that is recorded |
|---|---|---|
| amd-metrics-exporter (`gpuagent`) | assertion-fails where amdsmi answers `AMDSMI_STATUS_NOT_SUPPORTED`, and leaves `/dev/kfd` busy for the next process | `rocjitsu_setup/tasks/tools.yml`; commit `791e5e3`. The bake does not even install it: `rocm_setup_install_metrics_exporter: false` |
| hsa-snoop's collector (`hsa-snoop-prometheus.service`) | its default mode reads each queue's ring with `process_vm_readv`, which "deadlocks GPU dispatch" on "emulated GPU devices (rocjitsu/vfio-user)"; its `kfd-uprobe` mode was tried here and "captures nothing useful"; and it holds `trace_pipe`, which admits one reader, so the role's own `hsa-snoop -- <app>` test dies while it runs | hsa-snoop v1.3.0 `systemd/hsa-snoop.conf`; commit `7897d96`; `rocjitsu_setup/defaults/main.yml` |

The packaged unit also listens on 9488, not 9490: 9490 came from an
`/etc/default/hsa-snoop` the quickstart playbook wrote until `7897d96` and
nothing has written since. So the generator renders `fleet-node`,
`rdma-exporter` and `ernic-stats` and no other job, `rocm-golden.xml`
forwards 9100 and 9879, and the dashboard's amd-metrics-exporter row and
hsa-snoop panels are gone. Its "GPU Up" stat now counts guests with
`amdgpu_devices_total >= 1`, which each guest writes for node-exporter's
textfile collector (`amdgpu-textfile-metrics.sh`) and which therefore
arrives through `fleet-node`; its log panel reads `{job="docker"}`, the
stack's containers, where it used to read a file inside a guest that Alloy
on the host never sees. Bringing either exporter back is four edits and
`tests/test_guest_exporters.py` fails on three of them done alone: a job no
port is forwarded for, a forward with no job, a forward for a port the
image does not listen on, and a panel on a job the stack does not scrape.

**All three shipped fleets forward both ports.** The generator renders the
same guest jobs for every fleet whatever it forwards, and `helios-tray.xml`
and `mi355x-server.xml` forwarded 9100 alone, so their `rdma-exporter`
targets were down by construction, on a port the image does listen on.
Both now carry `tcp::9879-:9879`, and the test holds every shipped stack to
forwards equal to scraped ports, not only the default one. It also names
the unit behind each port (`prometheus-node-exporter`, `rdma_exporter`) and
requires that unit's own task to enable it. Not run: that `rdma_exporter`
answers in a guest with eight NICs. It was seen up only on the one-NIC
default fleet.

**The daily lane now asks for the targets by name.**
`scripts/check-guest-exporters.py` reads the answer to the `up` query and
the fleet file, and for every guest and every TCP port the fleet forwards
requires a target at `<qemu container address>:<port>` with `up == 1`; a
forwarded port no job scrapes fails as well. It prints each target and
names the ones that are not up, and `report-for-vm-rocm-golden` runs it
after `quick-start test`, retrying for two minutes because a target is not
up until it has been scraped once. The step it sits beside only asked
whether Prometheus answered a query, which it did throughout. Not run
against a live stack: the script was run against recorded answers, including
the four-forward state the published fleet file had.

**Every image a fleet names is pulled.** `<sdxi-image>` is a published
`batesste-ci-images-ubuntu-rocm-sdxi` tag.

**The three device-side images share one build stamp. The guest and the
SDXI server are each tied to their pair by commit instead.** `<qemu-ref>`,
`<ernic-ref>` and `<rocjitsu-ref>` must carry one `<date>.<ci-sha>`, the
stamp of one batesste-ci-images build; `_check_image_coherence` refuses a mix
at render time, and a `vfu.<sha>` that differs between QEMU and the ernic.
`<sdxi-image>` is exempt from that comparison
and tied to the guest by commit instead: the `sdxi.<sha7>` in its tag must
equal the first seven characters of `sdxi_source_pin` in `vm-rocm-golden.yml`,
because a guest driver newer than its server waits for a completion MSI-X
that never comes. `tests/test_playbook_pins.py` holds that check —
`gen-compose` cannot, since an installed package does not see the playbook —
and the `Image Tag Consistency` workflow leaves `-sdxi.<sha>` refs out of its
stamp count while requiring them all to name one tag. Moving the SDXI pair is
therefore two edits, the pin and the `<sdxi-image>` in `rocm-golden.xml` and
`helios-tray.xml`, and needs a published server image built from that commit;
it does not need the rest of the fleet to move stamps. `gen-compose` still
refuses a non-zero `<sdxi-per-vm>` with an empty `<sdxi-image>`.

**QEMU and the ernic server are the fork pair, in every stack and every
workflow, since 2026-11-18.** All three fleet files pin
`...-qemu-libvfio-user-sbates-fork:20261112.gdca6903-qemu.4cb9698-vfu.3719c3a`
and `...-rocm-ernic-sbates-fork:20261112.gdca6903-ernic.90434a2-vfu.3719c3a`;
until then only `mi355x-server.xml` did, and `rocm-golden.xml` and
`helios-tray.xml` pinned the stock pair (`qemu11.1.3`, `vfu.05bb5e5`). The
fork QEMU hands each vfio-user server the other devices' memory, which is
what lets the emulated NIC read and write GPU memory; known issue 15 has the
mechanism and "perftest with ROCm memory support" what was measured on each.
The owner's decision, and what follows from it:

- **The two move together.** They are built against one libvfio-user, the
  `vfu.<sha>` both tags end in, and `_check_image_coherence` refuses a QEMU
  and an ernic whose `vfu` differ. The ernic server is the same rocm-ernic
  commit as the stock one, so `ernic_source_pin` did not move.
- **The workflows moved too**: `QEMU_IMAGE` and `ERNIC_IMAGE` in the three
  that set them, and the job container of the nine whose jobs run inside the
  QEMU image, where `gen-vm` bakes and `run-vm` boots on the container's
  `qemu-system-x86_64`. So the published guest is baked and qualified on the
  fork QEMU, and the daily benchmarks, which run `rocm-golden.xml`
  unmodified, are measured on it.
- **The two QEMU images were compared before the containers moved**, by
  `docker run --rm` of each: the same 263 packages at the same versions, the
  same files under `/opt/qemu`, `/usr/local`, `/build` and the pipx venvs,
  the same tools (`qemu-img`, `python3` 3.12.3, `pipx`, ansible-core 2.21.4,
  `oras` 1.3.4, `zstd`, docker CLI 29.9.3, `ssh`, `git`, `cloud-localds`),
  the same entrypoint and environment, and both report QEMU 11.1.3. Two
  differences: the fork's `--version` has no `(v11.1.3)` suffix, and it has
  the `pci-mmio-bridge` device. Neither image has `uv`, `sudo`, `ip` or
  `lspci`, as before.
- **Nothing committed may name the stock pair.**
  `tests/test_image_tag_consistency.py` (`ForkImages`) and the `Image Tag
  Consistency` workflow fail on a stock QEMU or ernic ref in a fleet file, a
  generated stack, a workflow (job containers included) or an action, and
  on fleet files that disagree on the pair. The workflow used to count the
  fork's stamps apart from the others'; it is one count now, since
  `gen-compose` already holds a fleet's QEMU, ernic and rocjitsu to one.
- **A fleet of your own may still pin stock**, and nothing refuses it.
  What it loses is one vfio-user device reaching another's memory:
  `quick-start --rocm-rdma-mode dmabuf` says so before it starts
  (`quick_start._pins_fork_qemu`, by the repository name ending
  `-sbates-fork`).
- **The move itself added no element to `rocm-golden.xml`.** Its one
  256 GiB GPU BAR a guest fits the machine's default 64-bit PCI hole: the
  default stack booted, bound amdgpu and passed `quick-start test` on both
  QEMUs with no `<vm-pci-hole64-size>` and no `<vm-cpu-phys-bits>`.
  `helios-tray.xml` and `mi355x-server.xml` set both for four and eight
  GPUs, as they did. The one element the file has gained since is
  `<vm-nvme-vram>`, which needs the fork; next paragraph.
- **Not run:** no CI lane has run on the fork images, as a job container or
  as a stack. The two-guest default stack on the fork was booted by hand on
  the dev host (below); `helios-tray` and `mi355x-server` were not booted.

**`<vm-nvme-vram>` points a guest's emulated NVMe at its first GPU's BAR,
and only `rocm-golden.xml` sets it.** A sparse boolean, default false
(`vm_nvme_vram`, one row of `_SETTINGS`). It is what makes hipFile's direct
NVMe-to-VRAM path fast; known issue 15 has the figures.

- **What it renders.** Each `qemu-N` service's `run-vm` gains
  `--nvme-vram-dev "<stem>"`, the file name of that guest's first rocjitsu
  socket without `.sock`: `rocjitsu-1` for guest 1 of the default stack,
  `rocjitsu-2` for guest 2. That is the qdev id `run-vm` gives the
  vfio-user device, and `run_vm._nvme_args` turns it into
  `vram-dev=<id>,vram-bar=0` on every `-device nvme`. Nothing renders
  `--nvme-vram-bar`; BAR 0 is `run-vm`'s default and is the VRAM aperture.
  The render's spec carries it as `nvme_vram`.
- **The refusal.** `gen_compose._check_nvme_vram` exits when the element is
  true and `<vm-nvme>` is 0 or negative: there is no NVMe to point, and the
  null_blk devices a negative count means cannot take it. Since
  `rocm-golden.xml` sets the element, an overlay on it that removes the
  NVMe (`<vm-nvme>0`) is refused where it rendered before; the message
  says to set `<vm-nvme-vram>false` in that layer. No committed overlay
  and no workflow's inline one does that.
- **The warning, and why it is not a refusal.** A `<qemu-ref>` whose
  repository does not end `-sbates-fork` (`gen_compose.pins_fork_qemu`,
  the one spelling of that rule; `quick_start._pins_fork_qemu` calls it)
  gets a warning on stderr and the
  render goes ahead. Only the fork's NVMe has the property, but a locally
  built QEMU may have it under any image name, and `run-vm` asks the binary
  (`caps.has_vram_dev`) and leaves the option off, silently, when it has
  not. So on a stock QEMU the element costs nothing and gains nothing:
  hipFile's direct path runs at its slow rate with no error.
- **`quick-start test --hipfile-test` says so before it starts.** A note
  on stderr, not a refusal, when the merged settings have the element
  false, or have it true under a `<qemu-ref>` that is not the fork: the
  test's read then runs at the slow rate and still passes.
- **Why the other two fleets do not set it.** `helios-tray.xml` and
  `mi355x-server.xml` put the GPU below a PCIe switch, and the element has
  not been run there, nor with more than one NVMe a guest. Setting it in
  either is one line and a regeneration, after a boot that shows it works.
- **A `run-vm` outside a stack does not get it from a fleet file.**
  `settings.vm_overrides` does not map the element: the value `run-vm`
  needs is a device id, which only the generator knows, since it names the
  sockets. Pass `--nvme-vram-dev ID` by hand there.
- **Adding it changed the digest of `qemu/compose/rocm-golden`**, like any
  edit to the file, and the two `qemu-N` commands; the stack was
  regenerated. `TestNVMeVram` in `tests/test_gen_compose.py` holds the
  render, the refusal, the warning and the committed stack's two
  occurrences, and with two GPUs a guest, on root ports and below a
  switch, that the id is the first GPU's and the one `run-vm` gives it.
- **The CI lanes that boot a single guest inherit it**, since their inline
  overlays set `<vm-count>1` on `rocm-golden.xml` and leave `<vm-nvme>`
  alone. None has run with it.
- **Measured on one boot of the default stack**, 2026-11-18, by hand: the
  option on both QEMU command lines, `quick-start test` passing, and the
  two hipFile benches at 831 and 959 MB/s (issue 15). Not run: guests at
  4 vCPU, the daily lane, and either other fleet with or without it.

**`<vm-nvme-block-size>` sets the block size of QEMU's emulated NVMe, 512
or 4096, and no shipped fleet sets it.** An integer of a kind of its own
(`blocksize`, `vm_nvme_block_size`, one row of `_SETTINGS`), default 512,
which is QEMU's. It was asked for as an "NVMe LBA format": QEMU derives the
LBA format in use from the namespace's `logical_block_size`
(`hw/nvme/ns.c`), so the block size is the setting and the name says what
it sets.

- **What it renders.** Each `qemu-N` service's `run-vm` gains
  `--nvme-block-size 4096`, and only for a value that is not the default,
  so the four committed stacks did not change by a byte.
  `run_vm.nvme_block_props` turns it into
  `,logical_block_size=4096,physical_block_size=4096` on the device that
  holds the drive: the `nvme-ns` of each scratch qcow2 (`--nvme N`), and
  the `nvme` controller of each null_blk device (`--nvme -N`), which has no
  `nvme-ns`. Both sizes, because QEMU refuses a logical size above the
  physical one. `libvirt_xml` writes the same and keeps the size in a hint.
- **Never on a controller that has its own `nvme-ns`.** Both QEMUs accept
  the two properties there and the namespace stays at 512: asked of the
  host's 10.2.1 and of the pinned fork's 11.1.3 over QMP (`qom-get` of the
  namespace device), with a qcow2 behind `nvme-ns`, a raw file behind
  `nvme,drive=`, `vram-dev`, `lbaf-mask=0x01`, and `ioeventfd=off,dbcs=off`
  beside a `pci-mmio-bridge`. Each reported 4096 and 4096 with the
  properties on the right device. `tests/test_nvme_block_size.py` holds
  where they go.
- **Only the two values.** `config.nvme_block_size` is the one check:
  the fleet parser calls it, the schemas' `kind.blocksize` pattern is
  generated from `NVME_BLOCK_SIZES`, and the flag has them as its choices.
  QEMU itself takes any power of two from 512 to 2 MiB; nothing here has
  run another.
- **The refusal.** `gen_compose._check_nvme_block_size` exits when the
  value is not the default and `<vm-nvme>` is 0. A negative `<vm-nvme>` is
  allowed, unlike `<vm-nvme-vram>`. A literal `--nvme` string is left
  alone by `run-vm`, with a note on stderr.
- **`run-vm --xml` gets it** (`settings.vm_overrides`, only when it is not
  512). **A bake carries it and does nothing with it.**
  `settings.bake_overrides` keeps the key, as it keeps `<vm-nvme>`, but
  `gen-vm` attaches no NVMe device to either of a bake's boots
  (`gen_vm.py`: `_first_boot` has the image, the cloud-init seed and a
  network device, `_start_qemu` the image and a network device, and
  neither a `-device nvme`), so the value reaches a `VMConfig` nobody
  reads. A baked image's NVMe block size is set when a guest of it
  is started, not when it is baked.
- **It is not the SPDK controller's or the NVMe-oF target's block size.**
  Read from the fixtures under `tests/fixtures/server-help/`, not run: the
  SPDK image's LBA namespaces are 4096 bytes unless the namespace names
  another (`lba:malloc:SIZE:BLOCK`), and the ernic `nvmeof` backend's are
  512 unless its options say `bs=`. So matching all three at 4096 is this
  element plus `bs=4096` in the `<backend>` text.
- **`list` and `inspect` are unaffected**: they split device options on
  commas and read `serial`, `id`, `drive` and `bus`. Tested with 4096
  command lines, and seen on a guest: `list` showed `emul` and `inspect`
  `NVMe: /dev/nvme0n1 1.0 TiB emulated`.
- **Nothing reformats a scratch disk.** The qcow2 keeps its bytes across a
  change of block size. Seen on a guest, with filesystems put on
  device-mapper regions of the namespace so each sat on the new block size:

  | Made at | Read at | What happened |
  |---|---|---|
  | 512 | 4096 | GPT: not found, no partitions (`sgdisk` offers a new table) |
  | 512 | 4096 | ext4, 4096-byte blocks (what `mkfs.ext4` made): mounts |
  | 512 | 4096 | ext4, `-b 1024`: `EXT4-fs: bad block size 1024` |
  | 512 | 4096 | XFS (`sectsz=512`): `device supports 4096 byte sectors (not 512)` |
  | 4096 | 512 | whole-disk ext4 left by the hipFile test: mounts |
  | 4096 | 512 | XFS (`sectsz=4096`): mounts |
  | 4096 | 512 | GPT: not found; the ext4 inside it mounts by offset |

  The default NVMe test writes the namespace raw and the hipFile test runs
  `mkfs.ext4 -F` on it every run, so neither is affected.

**Run on 2026-11-20, by hand on the dev host**: one guest of
`rocm-golden.xml` (`20261119.g2aea67d`, fork QEMU, `<vm-nvme-vram>true`)
plus an overlay (`<vm-count>1`, 8 vCPU, 6144 MiB, a name prefix and
`<fleet-prefix>172.29`), the tool and the staged `qemu/` both this tree's.
Five boots of one overlay, alternating; each row is one run.

| | 4096 | 512 (element absent) |
|---|---|---|
| QEMU, in the container | `-device nvme,...,vram-dev=rocjitsu-1,vram-bar=0 -device nvme-ns,...,nsid=1,logical_block_size=4096,physical_block_size=4096` | the same without the two properties |
| `logical_block_size`, `physical_block_size` in sysfs | 4096, 4096 | 512, 512 |
| `nvme id-ns -H` | `LBA Format 4 : ... Data Size: 4096 bytes ... (in use)` | `LBA Format 0 : ... Data Size: 512 bytes ... (in use)` |
| `quick-start test` | exit 0, ok=79 failed=0; NVMe write/read 165.0/216.0 MiB/s | exit 0, ok=78 failed=0; 138.0/171.0 MiB/s |
| `test --hipfile-test`, first | exit 0, ok=101; hipFile 651.0 MB/s verified, fio 894.8 MB/s; NVMe 169.0/163.0 | exit 0, ok=101; 829.3 MB/s verified, fio 798.9 MB/s; NVMe 135.0/164.0 |
| `test --hipfile-test`, a later boot | exit 0; 827.9 MB/s verified, fio 729.4 MB/s; NVMe 129.0/154.0 | exit 0; 712.6 MB/s verified, fio 986.9 MB/s; NVMe 120.0/191.0 |

The two columns overlap in every row, so this shows no rate difference
either way, and two runs a side cannot show a small one. With one guest
the RDMA test sends to the guest's own address (2061 to 2729 MiB/s in five
of the six runs, 1070 in the last), which is not the inter-guest figure
recorded elsewhere in this file. The 4096 hipFile runs are the block size
together with `vram-dev`.

**Not run**: a guest on null_blk devices (the host has no `/dev/nullb0`;
the `nvme,drive=` shape was realised on a raw file only), a guest with the
bridge and 4096 (realised under QMP only), more than one NVMe a guest, two
guests, `helios-tray`, `mi355x-server` and `xio`, guests at 4 vCPU,
`run-vm` outside a stack, a libvirt domain, and any CI lane.

**`<backing-ref>` is the guest this repo publishes, and it is not on the
servers' stamp.** All five fleet files name
`docker.io/sbates130272/qemu-tool-rocm-golden:20261202.gfa32148`, a dated tag
of `<publish-ref>`, since 2026-12-02. It was `20261202.g87502e6` for a day
before that, `20261119.g2aea67d` from 2026-11-19 and `20261117.g481c892`
from 2026-11-17, and most of what this file records as "the image the
fleet files pull" was measured on one of the last two and names it. See
"`20261202.gfa32148`, the image the fleet files pull" below. That stamp is the day of the publish and the qemu-minimal
commit the guest was baked from; it is not a batesste-ci-images build and
never equals one, so the old rule — four refs, one stamp — would refuse
every fleet that pulls the guest this repo makes. Until 2026-11-17 the three
files named a batesste-ci-images qcow2
(`...-qcow2-gen-ernic-rocjitsu:20261112.gdca6903-...-qm.096ddfe-qcow2`),
which did share the stamp and had no SDXI driver, no hipFile SDK and no P4
client; the daily report lane failed all four benchmark steps against it.
The first image of this repo's own that they named was `20261117.g80c17f8`,
for part of that day; `20261117.g481c892` is the second, and the first with
the bake fixes listed under "What has and has not been seen" below.

What `_check_image_coherence` holds a backing ref to is decided by its tag
(`gen_compose._backing_ref_kind`) first, because `<publish-ref>` can be
anyone's, and by its repository only where a layer says which repository
that is:

| Tag | What it is | Rule |
|---|---|---|
| exactly `<YYYYMMDD>.g<sha7>` | `publish-qcow`'s dated tag | accepted, not compared with the servers' stamp |
| none, `latest`, `qm.<sha7>` | a name `publish-qcow` moves | refused, and `<image-allow-guest-lag>` does not excuse it |
| `name@sha256:...` | a digest | accepted |
| a near miss of the dated tag, `latest` in another case, `qm.` plus anything but seven hex digits | a mistake for one of the above | refused ("does not name a published guest"), not excused either |
| any other tag, in the repository `<publish-ref>` names | not something `publish-qcow` pushes | refused the same way |
| `<stamp>-...` | a batesste-ci-images qcow2 | the old rule: the servers' stamp, unless `<image-allow-guest-lag>` |
| anything else | a local build | warned about and left out, like an unstamped server image |

**The two "malformed" rows exist because a typo used to render.** Before
them only the exact strings `latest` and `qm.<7 hex>` and a missing tag were
refused; `:2026117.g80c17f8` (a digit short), `:LATEST`, `:stable` and
`:qm.80c17f8a` in the publish repository each fell through to the last row
and rendered rc 0 with "image(s) with no build stamp, excluded from the
coherence check" — a mistyped pin became an image nothing checked. The
committed files were never exposed, since `tests/test_image_tag_consistency.py`
holds them; a local overlay and an `--output-dir` render were. The
repository row needs `<publish-ref>`, which only `rocm-golden.xml` sets: an
overlay on `helios-tray.xml` or `mi355x-server.xml` naming `:stable` in the
publish repository is still the last row, because nothing there says whose
repository it is. And `<stamp>-dirty` outside the publish repository is
still a stamped tag held to the servers' stamp; the refusal now adds that a
published guest is named by its dated tag alone.

A moving tag is refused for two reasons, neither of them tidiness. `gen-vm`
and `quick-start` cache the disk and the keypair by the *text* of the ref, so
a tag that moves leaves each host on whichever image it pulled first. And a
moving tag names no commit, which the next check needs. The shape is spelled
once, `VM_DATED_TAG` in `vm_artifact.py`; `publish-qcow-prune` deletes only
that shape and `gen-compose` pins only that shape.

**What ties the pulled guest to the servers is the pins at its bake commit,
and `tests/test_playbook_pins.py` (`PulledGuest`) reads them out of git.**
The `g<sha7>` in the tag is a commit of this repository. The guest's drivers
were built at the `ernic_source_pin` and `sdxi_source_pin`
`vm-rocm-golden.yml` had *at that commit*, so the test runs
`git show <sha>:ansible/playbooks/vm-rocm-golden.yml` and compares those two
pins with the `ernic.<sha>` in `<ernic-ref>` and the `sdxi.<sha>` in
`<sdxi-image>` of each fleet file. For `20261117.g481c892` they are
`90434a2` and `dfd76f2`, which is what the three files serve; neither pin
moved between `80c17f8` and `481c892`. This is the
replacement for the stamp comparison, and it is stricter than the stamp ever
was: the stamp said "built in one run", this says "built from the commit the
server was". It needs the commit, so:

- a shallow checkout skips it, with the commit named in the skip. The
  publish workflow's first step runs the file on a depth-1 checkout and
  skips this one test;
- a full checkout that does not hold the commit fails;
- `Gen Compose Check` checks out with `fetch-depth: 0` for this test alone,
  and is the only lane that runs it on a pull request.

**A pin bump opens a window this test will not let pass silently.** The
change that moves `ernic_source_pin` and `<ernic-ref>` (or the SDXI pair)
leaves the fleet pulling a guest baked before it, and no guest at the new
pins can exist until that change is on main and published, because the
publish workflow never runs from a pull request. So that change also sets
`<image-allow-guest-lag>true` in each fleet file, with a comment saying what
it waits for. `PulledGuest` accepts a lagging guest only with that element,
and fails a fleet file that still sets it once the guest matches, so the
follow-up that moves `<backing-ref>` has to remove it. While it is set every
render warns that the guest may be older than its servers, and during that
window the fleet really is a guest and a server from different commits:
expect `quick-start`, `quickstart-boot` and the daily lane to misbehave
until the follow-up lands.

**Moving `<backing-ref>` is a change of its own**, made after a publish:
the same dated tag in `rocm-golden.xml`, `helios-tray.xml` and
`mi355x-server.xml`, then `qemu-tool gen-compose --xml` for each, since the
ref is in every stack's digest. `tests/test_image_tag_consistency.py`
(`GuestImage`) and the `Image Tag Consistency` workflow fail if the three
disagree, if one names a repository other than `<publish-ref>`, or if one
names `latest`.

**A host that already ran `quick-start` has guest disks on the old image,
and `quick-start` stops rather than boot them.** `make_overlays` leaves an
existing overlay alone, and `fetch_key` re-fetches the keypair when the ref
changes, so a moved `<backing-ref>` used to boot the old disks and offer
them the new image's key: healthy guests, refused logins, reported as "did
not answer SSH". `quick_start.retire_stale_overlays` runs first. It compares
the ref `gen-vm` recorded in `<vm-1>-backing.qcow2.image-ref` with the
fleet's, and on a difference:

| Run | What happens |
|---|---|
| a qemu service of this stack is running | stops, names the services, removes nothing; `quick-start down` first |
| Docker cannot be asked | stops, removes nothing |
| at a terminal | asks, default **no**; a yes replaces the guest disks and their NVMe scratch disks |
| `--yes`, or no terminal | takes the default, so it stops and removes nothing |
| `--clean-overlays` | the answer is already yes: no question, and the disks go where that flag always removed them, after the keypair is fetched |

Every stop is before the keypair is touched, so the old guests are still
reachable. No record means nothing was pulled under that name and nothing
is removed.

**This is the one `quick-start` prompt whose default is no.** It still
takes its default when stdin is not a terminal, like every other; the
default is a stop. The first version defaulted to yes and did not look
for a running stack: an unattended `up` on a host with a live stack from
the old image would have unlinked the overlays and NVMe disks under the
running QEMUs, then fetched the new key — guests still running on deleted
inodes, refusing the new key, and losing everything written to them when
they stopped. No CI lane reaches the prompt: a fresh runner has no
`.image-ref`. A lane on a runner that keeps its images directory would stop
here after a ref move, and wants `--clean-overlays`.

`--clean-overlays` on its own is turned away from running guests the same
way, since it unlinks the same files (`_refuse_under_running_guests`); with
no disks to remove it is not. "Running" is a `qemu-N` service of the compose
project `quick-start` itself uses, the stack directory's name: servers left
up after their guests exited do not count, and a stack started from the same
images directory under another project name is not seen. This host has the
state the check is for: `images/stebates-helios-1-backing.qcow2.image-ref`
names a `20261030` image.

A re-fetch also replaces the copy of the keypair published to
`<images>/keys/quickstart_id_rsa`, which used to be written once and kept.
Plain `gen-vm` with a changed ref re-pulls and removes that one guest's
overlay, but not the overlays of other guests made on the same backing file
with `--backing-file`; delete those by hand.

**`20261202.gfa32148`, the image the fleet files pull**, since 2026-12-02.
The publish workflow pushed it from main at `fa32148` (run 46960013605):
manifest `sha256:3634d92a2d53...`, also `qm.fa32148` and `latest`. It is
`20261202.g87502e6` at the same pins with two differences: **its sshd
takes the published key and no password, and it carries no module-signing
private key**. It is the first published image of which that is true; see
"Published ports, and who can reach a stack". In that run the bake's recap
was `ok=630 failed=0` and the guest check printed `image security: sshd
takes a key and no password; no module-signing private key` before the
push.

**Pulled and booted once, by hand, on the dev host, the same day**: one
guest of the default fleet (an overlay setting `<vm-count>1`, a name
prefix, `<fleet-prefix>`, 8 vCPU and 6144 MiB), a fresh images directory.
`quick-start up` and `test --sdxi-test --hipfile-test` both exit 0, recap
ok=107 failed=0: kernel `7.2.6-dmabuf`, `amdgpu-probe --status` `loaded`,
ernic 1 moved 65,536,000 bytes, NVMe write/read 148.0/178.0 MiB/s, the
SDXI copy verified, hipFile read 749.2 MB/s verified and its fio 578.5
MB/s, `is-system-running` `running`. On that guest `sshd -T` says
`passwordauthentication no` and `kbdinteractiveauthentication no`, an SSH
login offering only a password ends `Permission denied (publickey)`, and
`/var/lib/shim-signed/mok` holds `MOK.der` alone. Each figure is one run,
with another session's eight-NIC stack running on the host. Not run: two
guests, the other four fleets, and any lane. The first pull attempt
failed on the host's network (`network is unreachable`); the second
worked.

**`20261202.g87502e6`, the image the fleet files pulled for a day before
it**, from 2026-12-01 (the tag's date is UTC). The publish workflow pushed it from main at
`87502e6` (run 46782515978, about 25 minutes): manifest
`sha256:5f0bbaf065c0...`, also `qm.87502e6` and `latest`. It is the first
published image with the 7.2.6-dmabuf kernel (the io_uring dma-buf
series), the 4.1.0 collection's guest (`gh` from GitHub's repository, the
uv tools, the `rocm-version` collector, the versionless `/opt/rocm` paths
as alternatives) and the `qemu-tool-hostfs` unit. In that run: the bake's
recap was `ok=629 failed=0`, the kernel downloaded by URL and checksum,
with the compiler cache at 674 of 2286 hits; the guest check passed on the
boot with no device, printing `kernel: 7.2.6-dmabuf has the io_uring
dma-buf series (IO_REGBUF_TYPE_DMABUF)` and `7.2.6-dmabuf is the only
kernel installed and the one grub boots`; and the gate stack's guest
printed `hostname: rocm-golden-1`.

**Pulled and booted once, by hand, on the dev host, the same day**: one
guest of the default fleet (an overlay setting `<vm-count>1`, a name prefix
and `<fleet-prefix>`), a fresh images directory, the fork pair,
`<vm-nvme-vram>true`. `quick-start up` and `test --sdxi-test
--hipfile-test` both exit 0, recap ok=107 failed=0:

| What | Seen |
|---|---|
| kernel | `7.2.6-dmabuf` |
| `amdgpu-probe --status`, after the test | `loaded` |
| RDMA | `PORT_ACTIVE`, `max_srq` 256; ernic 1 moved 65,536,000 bytes |
| NVMe write/read | 164.0/246.0 MiB/s |
| SDXI copy | 4194304 bytes verified |
| hipFile read | 1065.2 MB/s, 33554432 bytes, verified |
| hipFile fio | 1082.4 MB/s, the baked fio |
| units | `rocm-version.timer` and `qemu-tool-hostfs.service` active; `is-system-running` `running` |
| also | `gh` 2.106.0, `/opt/rocm/include` there, `rocm-version.prom` written |

Each figure is one run on one guest. Not run: two guests, the other four
fleets, guests at 4 vCPU, a share mounted through the unit, the dma-buf
I/O path itself, and any lane. A host that ran `quick-start` before the
move has guest disks on the old image and wants `--clean-overlays`.

**`20261119.g2aea67d`, the image the fleet files pulled until then.** The publish
workflow pushed it from main at `2aea67d` on 2026-11-19 (run 44610066558,
31 minutes): manifest `sha256:14b3785bee88...`, a 1,546,691,156-byte layer,
7,993,294,848 bytes unpacked, also `qm.2aea67d` and `latest`. It is the
first published image with ROCm 10.2 and amdgpu-dkms 7.2.3, the ROCm
perftest, the baked fio, one rdma-core to build against, the SDXI exporter
and the hostname unit. In that run: the bake's recap was `ok=585
failed=0` with the compiler cache at 554 of 2286 hits, the same as PR
#241's bake, so the amdgpu compile was cold again (a run on main cannot
read a pull request's cache entry); the guest check passed on the boot
with no device, printing `hostname: rocm-golden is what the host calls
this guest`; and the gate stack's guest printed `hostname: rocm-golden-1`,
which is the rename, by a baked image, under a name that is not the
bake's. **Nothing has pulled the published artifact**: no lane and no hand
run. `quickstart-boot` on the pull request that moved `<backing-ref>` is
the first. The guests booted by hand under "ROCm 10.2 and amdgpu-dkms
7.2.3" were of an image baked on the dev host at the same pins, not this
one. A host that ran `quick-start` before the move has guest disks on the
old image and wants `--clean-overlays`.

**What has and has not been seen of `20261117.g481c892`, the image the
fleet files pulled until 2026-11-19.** The publish run on main at `481c892` baked it (476 tasks
ok, none failed), ran `qemu/checks/rocm-golden.sh` against it with no
devices, then booted an overlay of it as the single guest of a rendered
default stack and required an active RDMA port, the GPU test stage and a
copy through `/dev/sdxi0`, and pushed it: manifest `sha256:72a0aa0c1ad4...`,
a 2,075,684,547-byte layer, 8,379,301,888 bytes unpacked by its own
annotation, also tagged `qm.481c892` and `latest`. That gate runs with
`<p4-enable>false`, so the P4 client and `/dev/ernic-p4` were not exercised
by it. It is the first image baked with the fixes for what was found wrong
with `20261117.g80c17f8`, and this is what that one run showed of each:

| Fix | In the bake | In the guest check, on the boot with no device |
|---|---|---|
| snapd purged, so `apparmor.service` starts | `Purge snapd` changed, and the restart of `apparmor.service` after it passed | printed `apparmor: apparmor.service is not failed` |
| this repo's `99-rocm-ernic.rules` | `naming_check` found the installed file equal to the role's | printed `udev: 99-rocm-ernic.rules indexes both devices by PCI position` |
| `amdgpu-probe` refuses with no blob, and the `nofirmware` and `unbound` status words | both probe assertions of `rocjitsu_setup`'s `amdgpu.yml` passed | the scratch-tree assertions passed; they print nothing when they do |
| the `rdma_exporter` record | `Record which rdma_exporter tarball is installed` changed | not asserted; nothing has read the record back |

**The published `20261117.g481c892` artifact has been pulled and booted
by hand, on the dev host, in one session; no CI lane has pulled it yet.** Everything
above is the publish run's, on the bake and on overlays of it before the
push. `quickstart-boot` and the daily report lane have not run against it:
their next runs after the `<backing-ref>` move lands will be the first.
The by-hand boot is recorded below, after the one of `20261117.g80c17f8`
that it is compared with: "`20261117.g481c892`, pulled and booted". It
showed a guest whose `systemctl is-system-running` reads `running`, the
login hint naming the host command, and a `quick-start test` that leaves
the naming rules and `rdma_exporter` alone. Still expected and not seen: an
eight-NIC guest with eight renamed NICs, since only the default stack was
booted.

**What was seen of `20261117.g80c17f8`, the image before it.** The publish
run on main at `80c17f8` baked it and put it through the same gate. CI has
since booted the published artifact twice. `quickstart-boot`, one guest,
passed on the pull request whose fleet files named it (#238; read from the
run list, its log was not). And the daily report lane passed on main at
`481c892`, which still pinned it: the lane's first pass on an image this
repo publishes. Two guests at 4 vCPU and 5993 MiB each on a 4-core GitHub
runner, so oversubscribed two to one: GEMM 484 kFLOP/s, hipFile 45.5 MB/s,
hipFile fio 36.2 MB/s, P4 FP8 80.3 MB/s, SDXI copy 737.7 MB/s, and the
exporter check passed. In that run `vm-quickstart.yml` reported the naming
rules, the `rdma_exporter` download, its install and its record changed on
both guests, which is that image without this repo's rules or a record. None
of those five figures is comparable with the dev host's below: other
hardware, half the vCPUs, and a host with no cores to spare.

**`20261117.g80c17f8` was booted as a two-guest fleet once, by hand, on the
dev host, on 2026-11-17, and every step the daily report lane runs passed.**
That is
one run on one machine, not a lane. How: `qemu-tool quick-start preflight`,
`up`, `test` and `down` from this working tree (`80c17f8` plus the
uncommitted `<backing-ref>` move), with `--xml qemu/stacks/rocm-golden.xml`
and `--stack-dir`, `--key-dir` and `--images` all under one scratch
directory, so the images directory was fresh and the artifact was pulled.
The four benchmark steps were then run as the lane runs them:
`scripts/generate-vm-report.sh` as root in the lane's job image, on the
stack's `fleet` network, with the image's published key.

What differed from the lane, each of which limits what this shows:

- 32 cores and 46 GB, so `quick-start` sized the guests at 8 vCPU and
  8192 MiB each; the lane gets the 4 vCPU floor.
- No `--in-network`; the host is not a job container.
- Windows held the default ports, so guest SSH was 2226/2227 and Grafana
  3003. `quick-start` also said Prometheus would be published on 9093. It
  was not: the stack gives Prometheus no host port, and `quick-start` no
  longer asks about one. See "Prometheus has no host port" below.
- The four server images were already in Docker's cache, so the `up` time
  below understates a cold runner.
- This host exports `AMD_CERT`, so `vm-quickstart.yml` installed the
  corporate CA into the two scratch overlays. The fio step's in-guest
  `git fetch` from GitHub ran after that and depended on it here. CI has no
  TLS interception. The overlays are deleted.

Pulled: image manifest `sha256:14f0b5d30e19...`,
keypair referrer `sha256:8cc3ddd6fba4...`. `rocm-golden.qcow2.zst` unpacked
to 8,422,096,896 bytes, 64 GiB virtual. `vm-info.json`: username `ubuntu`,
`kernel_release` `7.2.6-070206-generic`, `qemu_minimal_commit`
`80c17f805eeb...`. The account matches the fleet file, so `quick-start`
wrote no `overlay-image-login.xml`. `up` took 2 m 5.3 s, and both guests
answered SSH with the pulled key on the first probe, about 23 s after it
returned.

On each guest **before any playbook ran**, identical but for MAC, address
and hostname:

| What | Measured |
|---|---|
| kernel | `7.2.6-070206-generic`, and one kernel image installed |
| `/dev/ernic-p4` | `crw-rw---- root ernic-p4` |
| `/dev/sdxi0` | `crw-rw---- root sdxi` |
| the baked account's groups | `ubuntu`, `video`, `users`, `admin`, `sdxi`, `ernic-p4`, `render` |
| on `PATH` | `p4_fp8_client`, `p4_fp8_bench`, `sdxi-cli`, all in `/usr/local/bin` |
| `ibv_devinfo -l` | `rocm-rdma-ernic0`; `PORT_ACTIVE`, Ethernet, `max_srq` 256 |
| netdev | `rocm-ernic0`, up, MAC `72:6f:63:6d:00:01` / `:02` |
| address from `rocm-ernic-netcfg` | `192.168.100.11/24` / `.12`, equal to `fleet_guest_ip` in the generated inventory |
| `/etc/udev/rules.d` | `99-ernic-p4.rules`, `99-sdxi.rules`, and `99-rocm-ernic.rules` at 2928 bytes: rocm-ernic's copy |
| hipFile SDK | `include/hipfile.h` and `lib/libhipfile.so` under `/opt/rocm/core-10.1` |
| modules | `ernic_p4`, `ionic`, `ionic_rdma` from `updates/dkms`, `sdxi_char` from `updates/`, all loaded |
| `/etc/sdxi-guest-ref` | `dfd76f23f6f1...` |
| `lspci` | `[1dd8:1002]`, `[1002:75c1]`, SDXI `[1022:149f]`, NVMe `[1b36:0010]` |
| `/dev/kfd` | absent until the playbook's amdgpu probe, as designed |
| `/opt/fio-hipfile` | absent, so the fio step builds fio in the guest |
| `systemctl --failed` | `apparmor.service`; `is-system-running` says `degraded` |

So both renames fire on this image at boot, which the paragraph on resolving
the IB name below had as unrecorded, and the boot unit's address is the one
`quick-start` assigns.

The lane's steps, all exit 0:

| Step | Time | Result |
|---|---|---|
| `quick-start test` | 1 m 37.5 s | `rocm-golden-1` ok=66 changed=21 failed=0; `rocm-golden-2` ok=62 changed=18 failed=0 |
| sidecars | | prometheus, grafana, loki and alloy running; the `up` query answered; Loki healthy |
| `check-vm-devices.sh --gpu gfx1250 --strict-key`, both guests | | "device reporting checks passed" |
| GEMM + hipFile, guest 1 | 135 s | 643 kFLOP/s; 13.3 MB/s |
| hipFile fio, guest 2 | 59 s | 12.3 MB/s, fio-3.42 built in the guest |
| P4 FP8, guest 1 | 9 s | 206.7 MB/s: 262144 elements x 2000, avg 1.268 ms |
| SDXI copy, guest 1 | 8 s | 2523.0 MB/s: 4194304 bytes x 1204, avg 1.66 ms |
| `quick-start down` | 18.5 s | both guests powered off by name |

Inside `quick-start test`: `vector_add` passed on gfx1250; `ib_send_bw`
65536 B x 1000 averaged 559.27 MiB/s on `rocm-rdma-ernic0` and ernic 1
moved 65,536,000 bytes; NVMe write/read was 117.0/287.0 MiB/s on guest 1
and 119.0/289.0 on guest 2. The P4 step ran with `<p4-enable>true` and
`<p4-guest-scope>load`, as the guest user, with no sudo, which the publish
gate had not exercised. No service restarted and ernic, rocjitsu and sdxi
logged no error line.

**What that run found wrong, none of which failed a step:**

- **`apparmor.service` is failed on a pristine boot of the published
  image.** The journal: `AppArmor parser error for /etc/apparmor.d in
  profile /etc/apparmor.d/usr.lib.snapd.snap-confine.real at line 13: Could
  not open '/var/lib/snapd/apparmor/snap-confine'`.
  `sbates130272.batesste.user_setup` removes the `snapd` package with
  `state: absent` and no purge (`tasks/main.yml:186`), then deletes
  `/var/lib/snapd` (line 208). dpkg keeps a removed package's conffiles,
  that profile is one of snapd's, and its line 13 includes a path under the
  deleted directory. Nothing in the daily lane or
  `qemu/checks/rocm-golden.sh` looked at failed units, so it went out.
  **Fixed in the bake, and so in `20261117.g481c892`, not in that image**:
  see "AppArmor and the snapd leftover" below.
- **Prometheus's `amd-gpu` and `hsa-snoop` targets are down for every
  golden guest.** Only `:9100` and `:9879` have a listener. That is the
  bake's doing, on purpose: `rocjitsu_setup`'s `tools` tasks disable
  `gpuagent` and `hsa-snoop-prometheus.service`. Neither can run against
  an emulated GPU, so the two scrape jobs, their forwards and their panels
  are removed; see "Guest exporters" above. That is a change to the
  generator and the fleet file, so it takes effect at the next render and
  needs no new image. Whether the old backing image behaved the same was
  not compared.
- **The image's `99-rocm-ernic.rules` is rocm-ernic's copy, which renames
  one NIC per guest.** Harmless on this fleet, one ernic a guest; see "udev
  rules (in-VM)". Fixed in the bake, and so in `20261117.g481c892`, not in
  that image.
- **The exporter play was not a no-op**: see "the published image carries
  an `rdma_exporter` with no record" below.
- **`quick-start down` leaves the two named volumes**, `<stack>_ernic-stats`
  and `<stack>_vfu-sockets`. Left as it is; nothing is known to go wrong
  with a stale one.

Not exercised by that run: `helios-tray` and `mi355x-server` were not
booted; the lane's `--in-network` path and 4 vCPU sizing were not
reproduced; and `retire_stale_overlays` was not reached, the images
directory being fresh.

**`20261117.g481c892`, pulled and booted as the two-guest fleet, by hand,
on the dev host, on 2026-11-17: three boots, and every step run passed.**
One machine, not a lane. How: `python3 -m qemu_tool quick-start preflight`,
`up`, `test` and `down` from this working tree (`481c892` plus the
uncommitted `<backing-ref>` move), with `--xml qemu/stacks/rocm-golden.xml`,
`--yes`, and `--stack-dir`, `--key-dir` and `--images` under one scratch
directory, so the images directory was fresh and the artifact came from the
registry. Logins used the image's published key and nothing else.

What differed from the lane is what differed for the `g80c17f8` boot above:
8 vCPU and 8192 MiB a guest on 32 cores, no `--in-network`, guest SSH on
2226/2227 and Grafana on 3003, the server images already in Docker's cache,
and `AMD_CERT` exported, so `vm-quickstart.yml` installed the corporate CA
into the scratch overlays, which are deleted. And less of the lane was run:
not `scripts/check-vm-devices.sh`, and not the GEMM, hipFile or fio steps.

Pulled: image manifest `sha256:72a0aa0c1ad44bf1...`, the digest the publish
run pushed; keypair referrer `sha256:76d3e2c2a9e4...`. `rocm-golden.qcow2.zst`
unpacked to 8,379,301,888 bytes, the manifest's annotation. The run read
`vm-info.json` as username `ubuntu`, `kernel_release`
`7.2.6-070206-generic`, `qemu_minimal_commit` `481c892854b2...`. The first
`up` took 8 m 20.0 s, nearly all of it the 2.08 GB pull; an `up` with a
fresh pull later the same hour took 2 m 15.7 s, and `up --clean-overlays`
on the backing file already there 29.1 s.

On each guest **before any playbook ran**, identical but for MAC, address
and hostname. The rows of the `g80c17f8` table above that are not here read
the same on this image: kernel and the one kernel image, `/dev/ernic-p4`,
`/dev/sdxi0`, the account's groups, the IB and netdev names, the addresses,
`/etc/sdxi-guest-ref`, `lspci`, and no `/dev/kfd`.

| What | `20261117.g80c17f8` | `20261117.g481c892` |
|---|---|---|
| `99-rocm-ernic.rules` | 2928 bytes: rocm-ernic's copy | 9647 bytes, sha256 `2968abe70300...`, the role's file byte for byte |
| `systemctl --failed` | `apparmor.service` | empty |
| `systemctl is-system-running` | `degraded` | `running` |
| snapd | removed, its AppArmor profile left behind | `un` to dpkg; no `usr.lib.snapd.snap-confine.real`, no `/var/lib/snapd`; `apparmor.service` active |
| `amdgpu-probe --status` | not asked: the probe there predates the flag | `nofirmware` |
| the login hint | not looked at; the script there says `sudo amdgpu-probe` | names `qemu-tool quick-start test` on the host; printed at a real pty login on guest 1, above the WELCOME banner |
| `sudo amdgpu-probe`, no blob | not run; the script there loads amdgpu, and the probe fails | refused, exit 1, "Nothing was changed"; `lsmod` counted 0 amdgpu before and after |
| `/usr/local/share/rdma_exporter.sha256` | absent | present, written by the bake |
| listeners | `:9100`, `:9879` | the same two; nothing on 9488 or 9490 |
| `git config --system` | not looked at | no `url.*` entry and no `/etc/gitconfig` |

The installed `amdgpu-probe` was the role's file as of `481c892`, by
sha256. The role's copy has since changed by one sentence, the
`rj-ip-discovery` step below, and by one comment (the BAR window is
256 GiB, not 256 MiB), so the two no longer compare equal.

`quick-start test`, exit 0, 1 m 38.1 s: `rocm-golden-1` ok=65 changed=17
failed=0, `rocm-golden-2` ok=61 changed=14 failed=0, against 66/21 and
62/18 on `g80c17f8`. The difference is the tasks the bake now does first:
`Install the rocm-ernic udev naming rules` reported ok on both guests, and
`Download rdma_exporter`, `Install the rdma_exporter binary` and `Record
which rdma_exporter tarball is installed` were skipped on both, the binary
keeping the bake's mtime. `vector_add` passed on gfx1250 on both guests;
`ib_send_bw` 65536 B x 1000 averaged 515.38 MiB/s on `rocm-rdma-ernic0` and
ernic 1 moved 65,536,000 bytes; NVMe write/read was 140.0/234.0 MiB/s on
guest 1 and 143.0/215.0 on guest 2. Afterwards both guests said `loaded`,
the hint was silent, `/dev/kfd` and `renderD128` to `135` were there, no
unit had failed and `is-system-running` still read `running`. `down` took
18.1 s.

Prometheus, asked from inside its container: `up` was 1 for `fleet-node`
and `rdma-exporter` on both guests and for `ernic-stats`, five targets and
three jobs, with no `amd-gpu` or `hsa-snoop` job; `amdgpu_devices_total`
and `amdgpu_kfd_present` were 1 for each guest.
`scripts/check-guest-exporters.py`, fed that `up` query the way the daily
lane pipes it, printed four `up` lines and exited 0. Grafana answered 200
on 3003.

P4 and SDXI on guest 1, as `ubuntu`, no sudo: `p4_fp8_client` loaded
`fp8_policy.json` (7047 bytes) and reduced 4096 elements;
`p4_fp8_bench` gave 208.0 MB/s, 262144 elements x 2000, avg 1.260 ms.
`sdxi-cli` copied 4 MiB and `cmp` found it equal; the report script's timed
loop, run by hand, gave 2702.0 MB/s, 4194304 bytes x 1289, avg 1.55 ms.
The `g80c17f8` boot's 206.7 and 2523.0 MB/s were the script itself.

**The recovery from a failed probe, run for real on this image, twice.**
Each on a fresh overlay, which has no blob. A bare `sudo modprobe amdgpu`
with the emulation parameters on guest 1 returned 0; dmesg said `discovery
failed: -2` and `probe with driver amdgpu failed with error -2`; the module
stayed loaded with no driver on `0000:02:00.0`; `--status` said `unbound`
and the hint printed its warning. `sudo amdgpu-probe` then said the blob
was what was missing and that nothing was changed, exit 1.

| Path | What happened |
|---|---|
| from the host | `quick-start test` staged the blob and `firmware.yml`'s re-bind bound the GPU; `vector_add` passed on guest 1; recap ok=65 changed=15 and ok=61 changed=15 |
| by hand | `rj-ip-discovery gfx1250 FILE` in the rocjitsu container serving the guest wrote 848 bytes; copied to `/lib/firmware/amdgpu/ip_discovery.bin`; `sudo amdgpu-probe` printed "The discovery blob is staged now; binding without a reload.", `bound 0000:02:00.0 to amdgpu` and "render node present; the GPU is ready.", exit 0; a `quick-start test` after it passed `vector_add` (ok=64 changed=14) |

No `rmmod`, no reboot and no oops in either, and guest 2 was not touched.

**What that boot found wrong, none of which failed a step:**

- **`quick-start` said Prometheus was published on a host port, and it was
  not.** Fixed; see "Prometheus has no host port" below.
- **The by-hand staging step named a command that fails as written.** The
  probe's refusal, `WELCOME.md` and `/lib/firmware/amdgpu/README` said to
  copy "the output of `rj-ip-discovery gfx1250`". In the rocjitsu image the
  fleet pins that prints `Required arguments: <generation> <output-path>`
  and exits 1; with a path it writes the file. All three now say
  `rj-ip-discovery gfx1250 FILE`. They are files the bake installs, so
  `20261117.g481c892` keeps the old sentence and the next published image
  has the new one. `tests/test_amdgpu_probe.py` holds the spelling.
- **A root-owned directory in the caller's Grafana data directory**,
  `<stack>/grafana-data/dashboards`, root:root 0755 and empty, after every
  `up`. Fixed; see "Container privilege".
- **The image carries the bake's `lastlog` entry**: a first login prints
  `Last login: Tue Nov 17 14:27:59 2026 from 10.0.2.2`. Left as it is.

Not exercised by that boot: `helios-tray` and `mi355x-server`, so eight
renamed NICs are still unseen; `--in-network` and 4 vCPU sizing;
`check-vm-devices.sh` and the lane's GEMM, hipFile and fio steps on this
image; and `retire_stale_overlays`. Whether the published image carried a
CA file before `quick-start test` installed one was not looked at.

**Prometheus has no host port, and `quick-start` no longer says it has.**
The generator stopped publishing one on 2026-11-03 (`6e03fe8`, to stop VS
Code forwarding it); only Grafana and guest SSH reach the host, and
`tests/test_gen_compose.py` pins that. `quick-start` went on as before: its
preflight line read `Prometheus :9090`, `_resolve_ports` asked where to move
9090 when it was busy and printed "Prometheus will be published on 9093",
the summary gave `http://localhost:9090`, and the README's table did too.
On the boot above `curl localhost:9093` got connection refused. Now
`_resolve_ports` handles Grafana and guest SSH only, the overlay it writes
has no `<prom-port>`, and the summary and the README give the way that
works, which is the way the daily lane asks:

```bash
docker exec <stack>-prometheus-1 wget -q -O- \
    'http://127.0.0.1:9090/api/v1/query?query=up'
```

`<prom-port>` is gone from the format since 2026-11-20, by the owner's
decision. It parsed and nothing read it: `gen_compose` copied it into the
render's spec and no template used the key. A fleet file that still sets it
is an error that says it was removed; see "Seven elements were removed"
under "Settings".

**The published image carries an `rdma_exporter` with no record of which
one.** `rocm_ernic_setup`'s `metrics` tasks downloaded the tarball and
reinstalled the binary on every run: `quick-start test` against the golden
guests reported `Download rdma_exporter` and `Install the rdma_exporter
binary` changed on both, and the binary's mtime became the time of the
test. They now record the tarball's checksum in
`/usr/local/share/rdma_exporter.sha256` and skip the download and the
install when the record names the pinned one. `20261117.g80c17f8` has the
binary and no record, so each guest made from it is installed to once more
by `vm-quickstart.yml`: the daily lane's run on that image reported the
download, the install and the record changed on both guests. The bake of
`20261117.g481c892` wrote the record, and on two pulled guests of it the
play changed nothing: the download, the install and the record were skipped
on both and the binary kept the bake's mtime. The guest check still does not
look for the record.

**`quick-start test` writes its per-guest summaries into the stack,**
`<stack-dir>/artifacts`. It was `/var/tmp/quickstart-artifacts-<flavor>`,
which no flag moved and which `test` empties first: the run above, pointed
entirely at a scratch directory, still wrote into the default stack's.

**`quick-start` has two optional tests, `--sdxi-test` and `--p4-test`, both
off by default.** Each is a play of `vm-quickstart.yml` gated the way the
GPU-memory RDMA play is: a play var that is `false`
(`quickstart_sdxi_test`, `quickstart_p4_test`) and a first task that ends
the play, so a run without the switch executes nothing of it in a guest and
`quick_start._playbook_command` passes the command line it always did. They
sit after the NVMe test and before the facts play, so the per-guest summary
and the report carry their results; the GPU-memory RDMA play stays last.

| Switch | Hosts | What runs, as the login user with no `become` |
|---|---|---|
| `--sdxi-test` | every guest | 4 MiB of `/dev/urandom` through `sdxi-cli -d /dev/sdxi0 copy`, then `cmp` |
| `--p4-test` | `fleet[0]` only | `p4_fp8_client` with the installed `fp8_policy.json`, then `p4_fp8_bench <ib> 262144 2000` |

- **A fleet that cannot run one is refused before anything is started**
  (`quick_start._check_optional_tests`, on the `test` and `all` verbs, from
  the merged settings): `<sdxi-per-vm>` of 0, `<p4-enable>` not true, or a
  `<p4-guest-scope>` other than `load`. The client loads a program
  (LOAD_*, which needs `load`) and installs an entry (ENTRY_UPDATE, which
  needs `write`), and `load` is the widest scope. A flavor with no playbook
  is refused too, and so is `--p4-iters` without `--p4-test`. The message
  pins the value on the one layer that set it — the last that names the
  element, `quick_start._where_set` reading `FleetXml.fields_set` — or
  calls it the default when none does; it used to list every layer, which
  blamed `rocm-golden.xml` for an overlay's `<sdxi-per-vm>0`.
- **The check reads the settings this invocation names, not the stack that
  is running**, as `test` does for the guest count and the name prefix:
  `up --xml overlay.xml` followed by `test --p4-test` with no `--xml`
  checks the packaged file and passes whatever the overlay turned off. That
  stack, and one rendered before an edit to the fleet file, is caught in
  the guest by the play's own check, which names the same elements — after
  the default tests have run, not before. Reading the P4 flags and SDXI
  services back from the rendered `docker-compose.yml` would close that,
  and would be the only setting `quick-start` reads from there.
- **Any other verb ignores these switches and says so on stderr**
  (``note: --sdxi-test ignored: `up` runs no test``), exit status
  unchanged. `--rdma-duration` and `--nvme-duration` are still ignored in
  silence there.
- **P4 is one guest because the reduction is inside one NIC**; see "The P4
  number is the rate of the fp8 reduction" below. The play asks that guest
  for its IB device with `ibv_devinfo -l` and does not read the fact the
  first play recorded. `--p4-iters N` is the one sizing switch; the element
  count stays a play var, since the rate is not comparable across counts.
- **The test can only program a guest's first NIC, and that is the
  client's limit, not the play's.** Found on 2026-11-20, on one guest with
  two NICs under `<devices>` (the first on `nvmeof`, the second on
  `loopback`; image `20261119.g2aea67d`, 8 vCPU, fork pair). rocm-ernic's
  `tests/p4_fp8_client.c` at `ernic_source_pin` has `#define P4_NODE
  "/dev/ernic-p4"` and opens that path whatever `RDMA_DEVICE` names
  (lines 55 and 265, read from the checkout at `90434a2`). The driver
  makes a node a NIC, `/dev/ernic-p4` and `/dev/ernic-p4.1` on that guest.
  So with `RDMA_DEVICE=rocm-rdma-ernic1` the client loaded the program
  into the first NIC and ran its write on the second, which failed:
  `write completed with status 10 (remote access error)`, exit 1, and
  `p4_fp8_bench` on that device the same. The driver and the server are
  sound: the same binary, its `open` sent to `/dev/ernic-p4.1` by an
  `LD_PRELOAD` shim written for the run, exited 0 on the second NIC, and
  the bench then ran at 163.0 and 156.9 MB/s. Here, the play's
  `quickstart_p4_node` is what the pre-check looks at and is never handed
  to the client, which has no way to take it; the play runs the client on
  the first device `ibv_devinfo -l` lists, which was `rocm-rdma-ernic0`,
  the NIC of `/dev/ernic-p4`, in every run recorded here. Setting the
  variable to another node therefore checks that node and still programs
  the first NIC. **The fix belongs in rocm-ernic** (the node from the IB
  device, or an argument); once the client takes one, the play should pass
  it. Nothing was changed here, and no patch was written for either. Not
  run: a guest whose first listed IB device is not its first NIC. This
  note was written the day after from that run's logs and the client's
  source; no guest was started for it.
- **The P4 program and its entry stay in that NIC until its ernic server
  restarts.** Nothing unloads them. A two-equal-operand RDMA WRITE on that
  NIC is a reduction from then on; a write with one gather entry, which is
  everything else the playbook sends, is untouched.
- **The SDXI play is a functional check and reports no rate.** The daily
  lane's SDXI figure times the copy ioctl for two seconds from a program
  inside `scripts/generate-vm-report.sh`; sharing it means moving it out of
  that script, and a second timer here would publish a number that cannot
  be compared with the lane's.
- **A test that was asked for and left no result fails the run**
  (`quick_start._report_optional_tests`): the playbook exiting 0 says no
  play failed, and a skipped play did not fail.
- **A guest that fails an optional test writes no summary for that run**,
  the same as one that fails the GPU, RDMA or NVMe test: Ansible drops a
  failed host from the plays after it, and the facts play is after both.
  `quick-start` stops at "the configure-and-test playbook failed" before
  the report, so nothing is published from it.
- **A third switch, `--rocm-rdma-test`, opens the GPU-memory RDMA play**,
  which had none: until it, the play ran only for a hand-typed
  `ansible-playbook -e quickstart_rocm_rdma=true`, because in the form it
  then had it failed on every stack this repository ships. It is perftest
  with ROCm buffers and `--data_validation` from the first guest to the
  last, `--rocm-rdma-mode {host-alloc,dmabuf,vram}` says where the buffers
  are, and the default, `host-alloc`, passes on any QEMU; `dmabuf` passes
  on the fork QEMU the shipped stacks now pin, and has passed there
  through the switch. Three ways it differs from the two above. Its play
  is still the
  last, after the facts play, so it writes a file of its own,
  `<artifacts>/rocm-rdma.md`, before it asserts anything, and `quick-start`
  reads that (`_rocm_rdma_recorded`) on a pass and on a failed playbook
  alike (`_rocm_rdma_failure`). Its server runs as root in a transient
  unit. And what it needs of the guest is not a fleet setting: the refusal
  before anything starts is for a fleet with one guest and a flavor with no
  playbook, and the guest image is checked in the guest. **It is off in
  every lane**: `tests/test_perftest_setup.py` pins that nothing under
  `.github/` or `scripts/` names the switch or its gate, and that
  `quick_start.py` passes the gate only under `state.rocm_rdma_test`. See
  "perftest with ROCm memory support".
- **A fourth switch, `--hipfile-test`, reads a file on each guest's NVMe
  namespace into GPU memory through hipFile**, on every guest, and checks
  what arrived. Its play sits after the P4 play and before the facts play,
  gated by `quickstart_hipfile_test` like the first two, so the per-guest
  summary (`### hipFile test`) and the report carry it. Two reads:

  | Read | What runs | Result line |
  |---|---|---|
  | the bench | `roles/rocjitsu_setup/files/gemm-hipfile-bench.hip`, compiled in the guest with the image's `hipcc -O2 --offload-arch=<gpu>`, then `<bench> <mount> 4` as the login user: 32 MiB read through hipFile, a GEMM on the GPU over what was read, and the product compared with the host's | `hipfile: read <rate> MB/s, <bytes> bytes, verified` |
  | fio | `/opt/fio-hipfile/bin/fio --ioengine=libhipfile --rocm_io=hipfile`, a 64 MiB file, under `become`; only when that binary exists and `--enghelp` lists the engine | `hipfile fio: <rate> MB/s`, or `hipfile fio: not in this image` |

  The differences from the two above, each on purpose:

  - **It takes root, task by task.** A filesystem and a mount need it, and
    so does fio. The play is `become: false` and five tasks carry
    `become: true`: the mkfs, the mount, the page cache drop, fio and the
    unmount. The bench is not one of them.
    `tests/test_quickstart_optional_tests.py` holds that set
    (`HIPFILE_ROOT_TASKS`), and that the SDXI and P4 plays still take none.
  - **The namespace is scratch and is treated so.** `mkfs.ext4 -q -F
    /dev/nvme0n1` every run, with no look at what is there: the default
    NVMe test, which runs first, writes the namespace raw, so an earlier
    run's filesystem is gone. It is mounted on the test's own mount point,
    `/mnt/quickstart-hipfile`, not the `/mnt/nvme` the report benches use,
    and **unmounted in an `always` section**, so the NVMe test of the next
    run finds a namespace nothing holds. A namespace that is already
    mounted is refused with the mount point named, not formatted. Neither
    read can fail its own task: both are `failed_when: false` inside the
    block and are judged by asserts after the unmount.
  - **The NVMe-target check is the report benches' own**, run from
    `roles/rocjitsu_setup/files/hipfile-target-check.sh` between the mount
    and the first read. A hipFile direct read of a file that is not on an
    NVMe namespace hung a guest for good. Three copies of the lines
    between `# begin: hipfile target is on nvme` and its `# end`, in that
    file and in the two report benches, held byte for byte equal by
    `tests/test_vm_report_bench.py`.
  - **fio is run when the image has it and is never built here.** The
    golden bake installs it (see "fio with the libhipfile engine"); the
    image the fleet files pulled until 2026-11-19, `20261117.g481c892`,
    has none, so on a guest of it the result is `hipfile fio: not in this
    image` and the test passes on the bench alone. The golden image owns guest setup, and
    a two-minute build inside a test would be the in-guest fetch from
    GitHub that timed out on 2026-11-18.
  - **The refusal before anything starts is `<vm-nvme>` below 1**, pinned
    on the layer that set it, and a flavor with no playbook. A negative
    `<vm-nvme>` is refused in words of its own: it asks for NVMe devices
    on the host's null_blk devices, which the test would make a filesystem
    on. **Two notes,
    not refusals**, on stderr: `<vm-nvme-vram>` not true, and a
    `<qemu-ref>` that is not the fork. Either way hipFile's direct path
    works and runs at 11 to 13 MB/s, not hundreds (known issue 15), and
    the test asserts a verified read at a rate above zero, not a floor.
    The check in the guest (`amdgpu-probe --status` is `loaded`, the
    hipFile SDK, `hipcc`, the namespace present and not mounted) says
    which one is missing.
  - **The closing summary offers it** whenever the fleet has an NVMe
    namespace: unlike the ROCm perftest, what it needs is in the image the
    fleets pull. A flavor with no playbook is offered none of the optional
    tests; the summary used to offer `--sdxi-test` on helios, a command
    that is refused there.
  - **A verb that runs no test ignores it and says so on stderr**, like
    the other switches.
  - **The scratch directory goes before the unmount** in the `always`
    section. The unmount is the one task there that can fail, on a target
    that is busy, and a failed task ends the section for that guest: with
    the two the other way round a failed unmount left the compiled bench
    in the guest's `/tmp`.
  - **The figures are recorded for the dashboard** like the other two; see
    "Test results on the home dashboard".

  `HipfileRun` in that test file runs the play and the facts play through
  `ansible-playbook` on the test host, once, with nineteen stand-in guests,
  one for each way it can go: with the baked fio and without, a slow read,
  each missing prerequisite, a target that is not NVMe, a bench that fails
  its check, reports no rate, prints no verdict, prints a whole pass and
  is then killed by the timeout, or prints a verdict its own failure count
  contradicts, a fio that fails or reports nothing, and an unmount that
  fails. mkfs, mount, umount, hipcc, the bench and fio are all
  stand-ins there. **The play has run on guests once**, by hand on
  2026-11-19: two guests of a hand-baked ROCm 10.2 image, four runs in one
  boot, each passing both reads on both guests, the baked fio included.
  "ROCm 10.2 and amdgpu-dkms 7.2.3" has the figures. Not run: on a guest
  of an image without the baked fio, which is every published image until
  the fleet's `<backing-ref>` moves; none of the refusals; and no lane.
- **There is no `--all-tests`.** It would change meaning with each test
  added, and would have to decide whether a test that needs a newer guest
  image than the fleet files pull is in it. The closing summary of
  `quick-start` does not offer `--rocm-rdma-test` for the same reason:
  whether the guests have the ROCm perftest is not something a fleet file
  says.

`tests/test_quickstart_optional_tests.py` holds all of it, and runs both
plays on the test host against stand-ins for the guest's tools. The SDXI
play makes its scratch directory under `${TMPDIR:-/tmp}`, which is `/tmp`
in a guest and the test's own directory in the suite, so two copies of the
suite do not see each other's files.

**Both plays have run against real guests: 2026-11-18, the development
host, two pulled guests of `20261117.g481c892`.** One boot throughout, on a
scratch stack beside nothing else (`--stack-dir`, `--key-dir`, `--images`
and an overlay setting only `<vm-name-prefix>qslive`). `quick-start` sized
the guests from the 32-core host to 8 vCPU and 8192 MiB each, not the fleet
file's 4 vCPU and 4096 MiB, so every figure below is at that size; nothing
was measured at 4 vCPU. Five `test` runs, in this order, all exit 0:

| Run | Wall | Recap, guest 1 / guest 2 | SDXI | P4, guest 1 | `ib_send_bw` average |
|---|---|---|---|---|---|
| `test` | 112 s, the first after boot | ok=65 / ok=61, failed=0 | skip task only | skip task only | 595.15 MiB/s |
| `test --sdxi-test --p4-test` | 74 s | ok=78 / ok=64, failed=0 | verified on both | 194.1 MB/s, avg 1.351 ms | 615.02 MiB/s |
| the same again | 69 s | ok=78 / ok=64, failed=0 | verified on both | 195.0 MB/s, avg 1.344 ms | 512.97 MiB/s |
| `test --p4-test --p4-iters 200` | 68 s | ok=74 / ok=60, failed=0 | skip task only | 194.5 MB/s, avg 1.348 ms, "x 200 iterations" | 623.53 MiB/s |
| `test` | 66 s | ok=64 / ok=60, failed=0 | skip task only | skip task only | 572.93 MiB/s |

What that settles, row by row of what was open:

- **A default run is unaffected.** In the first and the last run each new
  play printed its `PLAY` line and its one skip task and nothing else, and
  neither guest's summary has an SDXI or a P4 section. The switches add
  four `ok` tasks a guest for SDXI and ten on guest 1 for P4 over the last
  row, and nothing to a run without them.
- **`--sdxi-test` passes on both guests**, in two runs: `sdxi copy: 4194304
  bytes through /dev/sdxi0, source and destination identical`, and the
  summary line `<guest>: SDXI copy of 4194304 bytes verified`. No scratch
  directory was left in either guest's `/tmp`.
- **`--p4-test` passes on guest 1 and the rate is 194 to 195 MB/s** at
  262144 elements, three runs within 0.5%. The client reported `abi=1
  scope=3 max_program=4194304`, loaded `fp8_policy.json` (7047 bytes) and
  checked its one 4096-element reduction each time. That is below the "about
  210 MB/s" of "The P4 number is the rate of the fp8 reduction" below,
  which was the 2026-11-16 local bake and another guest size; the two were
  not measured side by side, so the difference is not attributed.
- **A second load in one boot works.** Three loads of the program over the
  one already there, the rate unchanged, and the `ernic-1` server log
  carries no error or failure line afterwards.
- **`ib_send_bw` between the guests still passes with the program left in
  `ernic-1`**: the last row, 572.93 MiB/s against 595.15 before any load,
  and `ernic 1 moved 65536000 bytes` in all five. The five averages run
  from 513 to 624 MiB/s with the low one in the middle, which is the
  run-to-run spread issue 14 describes and no trend.
- **The summary and the report carry the results.** Guest 1's summary
  gained `### SDXI test` and `### P4 FP8 test`, guest 2's `### SDXI test`
  alone, and `quick-start report` wrote both into `index.md`. Run as its
  own verb, `report` heads that file `RDMA bytes across the mesh: unknown`
  and `Status: **unknown**`; that is `report`'s and predates the switches.
- **The programs resolve from a non-login session**, by `ansible -m shell`
  through the stack's inventory, on both guests: `sdxi-cli`,
  `p4_fp8_client` and `p4_fp8_bench` are found in `/usr/local/bin`. The
  plays' own checks printed `/dev/sdxi0 is root:sdxi mode 660, usable by
  ubuntu` on both guests and `/dev/ernic-p4 is root:ernic-p4 mode 660,
  usable by ubuntu` on guest 1.
- `report --sdxi-test --p4-test --p4-iters 5` exits 0 with the note on
  stderr, and `test --p4-iters 5` exits 1 in under a second.

Still not run:

| | |
|---|---|
| the `all` verb with a switch | not run, so the closing summary line that names the switches, which only `all` prints, has not been seen live |
| `--hipfile-test` | run by hand on 2026-11-19, on two guests of a hand-baked ROCm 10.2 image; see "ROCm 10.2 and amdgpu-dkms 7.2.3". Its refusals and a guest without the baked fio: not run |
| the in-guest refusal for a missing device or a driver that is not loaded | read, not triggered |
| the in-guest refusal for a user outside the group | not triggered through the play. The run reported, and its kept logs do not hold, that `test -r -a -w` on `/dev/sdxi0` and on `/dev/ernic-p4` as `nobody` returns 1 and that the play's condition evaluated as `nobody` selects the group message. No membership was changed to make the play itself fail |
| either test at the fleet file's 4 vCPU guests | not run |

The refusals before anything starts were measured the same day through the
CLI against a scratch stack directory: `<sdxi-per-vm>0`,
`<p4-enable>false` and `<p4-guest-scope>read` each exit 1 in under 0.2 s,
before the preflight; `--p4-iters 0` exits 2 and a switch on `--flavor
helios` exits 1. `ansible-playbook --list-tasks` showed ten plays that
day, SDXI seventh and P4 eighth. The file has twelve now: SDXI seventh, P4
eighth, hipFile ninth, then the facts and record plays, the GPU-memory RDMA
play still last.

That host has `AMD_CERT` set, so each `quick-start test` there installs the
corporate CA in the guests it configures. It went into the two scratch
overlays and into nothing tracked or published.

The SDXI image has no `ENTRYPOINT` and a shell `CMD`
serving a fixed socket name, so the generated `sdxi-N` services carry
`entrypoint: ["rocm-sdxi"]`; without it compose execs `-s` as the program.
There is no `qemu/docker/` and no locally built image any more.

**The generated files are generated.** `docker-compose.yml`, `prometheus.yml`
and `fleet-inventory.yml` in each stack directory come from the fleet file;
edit that and re-run `qemu-tool gen-compose`. A hand edit is lost on the next
regeneration and `gen-compose --check` fails in CI. All three files are
committed so the stack stays reviewable in a diff and usable with plain
`docker compose`. Each carries a `# xml-sha256:` line, the digest over every
layer it was rendered from; that header is also what identifies a directory
as a qemu-tool stack.

**Editing `rocm-golden.xml` changes that digest even when the edit is to a
`<bake-*>` element the generator never reads**, so every edit to it is
followed by a regeneration of `qemu/compose/rocm-golden`.

**`Gen Compose Check` is the only workflow that runs `tests/`**, on every
pull request and by manual dispatch — not on push to main, and not on a
schedule. A second workflow, `Site Script Tests`, ran the same command on a
bare runner; it is deleted, because this run is a superset of it. The tests
load the package straight from the checkout, so qemu-tool needs no install
for them.

The same lane is where the cheap guards live that no guest-booting lane can
replace:

- It runs the unit suite with `CI=true` after installing udevadm, pciutils,
  PyYAML and Jinja2, because `tests/test_ernic_identity.py` is the only thing
  that asks udev to *parse* `99-rocm-ernic.rules` and the only thing that
  reads `rocm_ernic_setup`'s wiring, and under `CI=true` those checks fail
  instead of skipping.
- It installs the rocm-ernic collection first, for the same reason. Tests
  in `tests/test_ionic_source_mirror.py` read the installed collection
  (the fetch script's default repository, which roles run it, the variables
  they read, and the script itself against a local mirror) and skipped
  without it, which in this lane was always; so do tests in
  `test_configure_keeps_baked_driver.py`, `test_ernic_identity.py` and
  `test_source_clone.py`. They look under
  `~/.ansible/collections/ansible_collections/rocm/ernic`, where a default
  `ansible-galaxy` install puts it; to run them against another install,
  set `HOME` to a directory holding one. The step takes the one
  rocm-ernic entry out of `ansible/requirements.yml`, so the pin has no
  second copy, and installs it with `ansible-galaxy --no-deps`: a git clone
  from GitHub, nothing from Galaxy. Under `CI=true` those tests, and the
  ones in that file that run the role's tasks through `ansible-playbook`,
  fail where they would skip; on a host with neither they still skip, and
  print that they did.
- `gen-compose --check` for all four committed stacks, plus the bare form.
- `docker compose config` against the committed stacks with only
  `CONTAINER_USER` and `CONTAINER_KVM_GID` in the environment, which is the
  proof that nothing else is left to interpolate.
- A `--profile metrics` render. That one is not optional polish: profiles
  *filter* services out of `config` output, so until it existed every
  observability service was validated by nothing, and `config -q` on a render
  with all services filtered away still exits 0 — hence the step asserts the
  services are present first.
- Overlay renders (one guest, eight guests), a tap-less render, and the
  privilege-posture check over every stack.
- A 3-VM stack rendered to a scratch directory, with `qemu-tool compose
  config` run inside it with no flags, asserting the compose project name
  (taken from the working directory) and the service list, because resolving
  to the *wrong* stack also exits 0.
- The site, built the way `publish-pages` builds it (`mkdocs build
  --strict`, mkdocstrings included) and thrown away. The publish workflow
  runs on main only, and a docstring is page text: see "The published
  site".

### A fleet larger than the committed ones is a local XML

**One file per shipped stack, plus overlays you do not commit.** An overlay is
a short fleet XML naming only the elements it changes; it goes last on the
command line:

```bash
qemu-tool gen-compose --xml qemu/stacks/rocm-golden.xml --xml ~/fleets/mi100.xml \
    --output-dir /var/lib/qemu-tool/stacks/mi100-fleet
qemu-tool compose --stack-dir /var/lib/qemu-tool/stacks/mi100-fleet \
    --profile metrics up -d
```

The mechanism is unchanged; what changed is that **no overlay is committed any
more**. `scale-out.xml` (the 8-VM golden file), `overlay-ci.xml` and
`overlay-mi100.xml` are deleted. A CI lane writes its overlay inline in the
workflow; a host's fleet is a local file. The rule that outlived them: **do
not add a per-host or per-lane settings file to the repo.** The files this
replaced — `env.scale-out-ci`, `env.scale-out-mi100`, `env.scale-out-strix`,
then the committed overlays — were near-copies sharing ~20 identical values,
hand-synced and reliably out of step. If every fleet wants a value, it goes in
the stack's own file.

**A named stack reads its own fleet file.** `qemu-tool compose --stack NAME`
with no `--xml` takes the first `fleet.xml` on the search path, else
`qemu/stacks/NAME.xml` — the fallback `gen-compose` already had — so the
images directory and the stale check have a source. The stale warning is
three cases, because a shipped stack is rendered from that one file and
nothing else. Layers that *are* that file and no longer match the recorded
digest: "generated from a different version", with the regenerate command.
Any other layers given with `--xml` — another file, or the stack's file plus
an overlay — are a different fleet, and the warning says so and points at
`gen-compose --output-dir DIR` and `compose --stack-dir DIR`; it never
suggests `gen-compose --stack NAME`, which would render that fleet over the
shipped stack. Layers the search path found are not reported at all: nobody
chose them against this stack.

**A host still holding a stack rendered from a deleted layer must re-render
it from a local XML.** `mi100-fleet` was rendered from `scale-out.xml` +
`overlay-mi100.xml`; neither exists, so its recorded regenerate command names
files that are gone, and its header is the old `# env-sha256:` spelling, which
this version does not recognise as a rendered stack at all — `qemu-tool down`
will not identify it and `cd <dir> && qemu-tool compose` falls through to the
committed default stack. Write the overlay's values into a local file (it set
`<vm-count>32`, `<vm-name-prefix>`, `<vm-images-dir>`, the fork
`<qemu-ref>`/`<ernic-ref>` that every shipped fleet file now pins, one
node-exporter `<vm-extra-hostfwd>`, `<prom-data-dir>`, `<qemu-tool-src>` and
`<logs-enable>false`; `git show <old commit>:qemu/xml/overlay-mi100.xml` has
the text), layer it on `rocm-golden.xml` with `<sdxi-per-vm>0` and
`<p4-enable>false` if the old shape is wanted exactly, re-render with
`--output-dir`, and tear the old containers down with
`docker compose -p <project> down` if they are still up.

An overlay render needs both directory flags. `gen-compose` defaults its output
to the committed stack named by the first `--xml` file, so without
`--output-dir` the overlay's fleet lands on top of `qemu/compose/rocm-golden`
and `Gen Compose Check` fails. `<vm-count>` and the VM names are baked into the
generated YAML rather than read from the settings at run time, so without
`--stack-dir` `compose` runs that committed stack whatever layers it is handed
— the two-guest stack standing in for the 32-VM one just rendered, with no
error.

**Inspecting or stopping a rendered stack takes no flags**, because everything
but the four interpolated names is baked in:

```bash
cd /var/lib/qemu-tool/stacks/mi100-fleet && qemu-tool compose ps
export QEMU_TOOL_STACK=/var/lib/qemu-tool/stacks/mi100-fleet   # or, from anywhere
```

The directory comes from `--stack-dir`, then `$QEMU_TOOL_STACK`, then the cwd
if it carries the provenance header — no walk-up, because a walk-up from
inside this checkout lands on the committed default stack. A stack found by
its directory with no `--xml` is driven with **no layers**: the header records
a digest, not the layer paths, and `compose` reads nothing back from it. Two
consequences. The staleness warning needs `--xml`: it re-hashes the layers
you pass and compares, so only then can it say the stack was rendered from an
edited layer. And **the images directory is not baked in** — it is
`${VM_IMAGES_DIR:-/var/lib/qemu-tool/images}` — so a fleet with any other
`<vm-images-dir>` needs `--xml`, `--images` or the variable exported on the
commands that start it, or the guests look for their disks in the default
place. **Nor is the package mount**, but it needs no flag: `QEMU_TOOL_PKG`
is supplied by `qemu-tool compose` from its own package with or without
settings. Only plain `docker compose` outside `qemu/compose/<stack>/` has
to export it, and the containers say so when it is missing. And a
`<stack>/.env` is read by compose only in this no-`--xml` mode; with settings
in force `COMPOSE_DISABLE_ENV_FILE` is set. `compose` does not regenerate and does not edit `<vm-count>`: a
re-render stays a typed `gen-compose --output-dir`.

**Three more elements take one integer for each guest, since 2026-11-26:
`<vm-nvme>`, `<vm-vcpus>` and `<vm-vmem>`** (kind `ints`). The
`FleetConfig` fields are tuples: `(4,)` for `<vm-vcpus>4`, `(1, 24)` for
`<vm-nvme>1,24`. `fleet_xml.per_vm(values, count, element)` gives each guest
its value and raises on any other length; `gen_compose._each_vm` turns that
into the usual error. What follows from the type:

- A `FleetConfig` built in code may still pass one integer
  (`__post_init__` wraps it), but an attribute assigned afterwards is not
  wrapped: `cfg.vm_nvme = 0` is a bug, `cfg.vm_nvme = (0,)` is right.
- Readers that want one number say which guest decides. `min()` where
  every guest needs it (`<vm-pci-mmio-bridge>`, `--hipfile-test`); `max()`
  or `any()` where one guest is enough (`<vm-nvme-vram>`,
  `<vm-nvme-block-size>`, `<vm-nvme-size>`).
- `settings.vm_overrides` applies a single value and ignores a list, as it
  does for `<vm-filesystem>`: a `run-vm --xml` outside a stack cannot know
  which guest it is.
- `quick-start` sizes every guest alike (`overlay-sized.xml` writes one
  value for `<vm-vcpus>` and `<vm-vmem>`), which replaces a list in the
  fleet file. `--no-size-from-host` keeps the file's.
- The schema pattern is the integer form once or more with commas between.
  That a list has `<vm-count>` items is the generator's to check.

**`<vm-nvme-size>` sizes every scratch drive** (`run-vm --nvme-size`,
`VMConfig.nvme_size`, `config.nvme_size()` the one check: a whole number and
`K`, `M`, `G` or `T`). Sparse; empty is run-vm's 1024G and renders nothing,
and the flag is rendered only on a guest that has a drive on a qcow2.
`NVME_SIZE` in `run_vm.py` is still the default, for `libvirt_xml`. A
scratch file that exists keeps its size: run-vm creates one only when it is
absent.

Three elements are per-VM comma-lists — `<vm-shm-size>`, `<rocjitsu-config>`
and `<vm-filesystem>`: one value broadcasts, `<vm-count>` values apply
positionally, any other length is an error naming the element and both
lengths. Each distinct `<vm-filesystem>` share gets its own bind mount on the
qemu anchor; a `run-vm --xml` outside a stack ignores a list, since it cannot
know which guest it is. The trap worth knowing before
editing: `<vm-extra-hostfwd>` names a field that is *already* a list, so it
keeps its existing meaning — the commas are several values for **one** VM, and
the whole value goes to **every** VM. `<vm-extra-hostfwd>a,b` is two hostfwd
rules per guest, not one rule each for two guests. Do not "fix" it by padding
it to `<vm-count>`. (`--pci-hostdev` and `--vfio-userdev` are the same kind of
field on `run-vm`; they have no fleet element.) There is no element for
per-VM names, SSH ports, MACs or guest IPs: all four are derived from the
prefix, the port base and the NIC ordinal. The MAC's first four bytes and
the guests' network are not settings either, since 2026-11-20:
`gen_compose.ERNIC_MAC_PREFIX` and `ERNIC_SUBNET`.

**`<ernic-tap>true` is what makes inter-node anything possible.** The TCP mesh
carries RDMA payload only; without a TAP the guests have no Ethernet, ARP goes
unanswered, and `ib_send_bw` cannot do its out-of-band exchange — so no
inter-node RDMA test runs at all. It costs one short-lived sidecar per VM
(holding the `CAP_NET_ADMIN` the long-running server does not need) and a
shared `l2` network. Each ernic also gets its own `ERNIC_TCP_GUEST_GIDS` (a
container environment variable the server reads, not a setting), derived from
its MAC; that one is per-node and must never be hoisted into the shared anchor
(issue 18).

Guest addressing: `ernic-1` is the mesh manager and serves VM 1, `ernic-N` are
workers dialling it. Guests take `192.168.100.11` upward on the ernic
segment (`gen_compose.ERNIC_SUBNET`, a constant the guest image shares),
never `.1`, which is the manager's DHCP `server_ip`, and ARP for it is
intercepted.

Two other things worth knowing: `<prom-data-dir>` bind-mounts the Prometheus
TSDB to a path you can actually find — create it and `chown 65534:65534`
first, as the container runs as `nobody` — and `<log-max-size>`/`<log-max-files>`
bound every service's log, because Docker's default is unlimited and a wedged
manager with no backoff on its error path wrote 295 GB in two days.

**Every service in a generated stack is `restart: "no"`.** Two reasons, and
`tests/test_gen_compose.py` holds both the render and the four committed
stacks to it:

- `ernic-1` (issue 7 below): a manager restart wedges every guest on a DSR
  timeout that only `down && up` clears, and `on-failure` would turn a
  visible crash into a quiet wedge.
- Everything else, since 2026-11-19. The device servers and the
  observability services were `on-failure`. Docker applies that policy at
  daemon start to any container that exited non-zero, and a host shutdown
  kills most of them, so a stack left up over a reboot came back as workers,
  GPU and SDXI servers, Loki and Alloy with no manager and no guests; a
  worker had restarted seven times looking for the manager. Seen on the dev
  host. Compose has no "on failure, but not at boot". What `on-failure` gave
  up is a mesh worker retrying after it died, which served nobody: its guest
  is `restart: "no"` and is dead by then, and each retry takes a node id and
  a manager fd (issues 9 and 13). A server that crashes now stays down and
  shows as exited.

A stack started before this keeps the policy its containers were created
with until it is recreated; `docker update --restart no <container>` changes
a running one.

Ceilings, nearest first: **the mesh stops registering new workers at about 40
nodes** (issue 17 — the 64-node topology payload cap in `rdma_backend_tcp.c` is
not reachable), and `<vm-vcpus>` × `<vm-count>` should not exceed `nproc` plus
about 25% (issue 14). Memory never binds in practice: 48 VMs used 107G of 503G.
`<vm-vcpus>` must stay ≥ 4 or `ionic_rdma` never probes.

**`<vm-shm-size>` × `<vm-count>` against `/dev/shm` is not the memory ceiling,
and reading it as one looks reassuring while measuring nothing.** Guest RAM is a
`memory-backend-memfd` (`-object memory-backend-memfd,share=on`), and a memfd
is anonymous — it is charged to the container's cgroup as `shmem`, never to
`/dev/shm`. Measured on the 32-VM fleet, 8 GiB per guest: host `/dev/shm`
489G with **64K used**, each container's own `/dev/shm` an 8G tmpfs with
**0 used**, while `memory.stat shmem` across the qemu containers was **40.6
GiB** — the guest RAM, exactly where the accounting says it is. `shm_size`
still has to be ≥ `<vm-vmem>` or QEMU refuses to allocate the backend, so the
setting matters; what does not hold is the idea that watching `/dev/shm` tells
you how much of it is in use.

Two corollaries for anyone reading memory numbers off this stack. The
container's `anon` is **not** fleet memory — it was 2.0 GiB across all 32,
20× below the real figure, because the guest RAM is shmem. And
`memory.current` folds in qcow2 page cache, so it overstates: it answers
"what can the host not reclaim cheaply", not "how much RAM do the guests
hold". `qemu-tool list --summary` reports the shmem figure and labels it.

## The peer-mmio image set

**Every fleet and workflow is on the batesste-ci-images build
`20261209.gf1eefd7` since 2026-12-09, and there is no fork pair any more.**
The owner's decision ("pin the peer-mmio for all"). Where this file says
"the fork QEMU", "the fork pair", `-sbates-fork`, `<vm-nvme-vram>` on the
default fleet or `<vm-pci-mmio-bridge>` on xio, it describes the stacks
before this, and what was measured on them.

| Image | Ref |
|---|---|
| QEMU | `...-ubuntu-qemu-libvfio-user-peer-mmio:20261209.gf1eefd7-qemu.9ff9d82-vfu.9d0916c` |
| NIC server | `...-ubuntu-rocm-ernic:20261209.gf1eefd7-ernic.2bf1d19-vfu.9d0916c` |
| rocjitsu | `...-ubuntu-rocm-rocjitsu:20261209.gf1eefd7-rocjitsu.c1beef0` |
| SDXI | `...-ubuntu-rocm-sdxi:20261209.gf1eefd7-sdxi.fc99487` |
| SPDK | `...-ubuntu-spdk:20261209.gf1eefd7-spdk.5e718ba` (upstream SPDK; the tag names no `vfu`) |
| vfu-doorbell | `...-ubuntu-vfu-doorbell:20261209.gf1eefd7-xio.edb4ab6-vfu.9d0916c` |

- **`<vm-peer-mmio>` is what the fork's region-fd patch was.** A flat
  sparse boolean (`vm_peer_mmio`); the generator renders `--peer-mmio` on
  each `qemu-N`'s `run-vm`, which adds `"x-peer-mmio":true` to every
  vfio-user device (`run_vm._vfio_user_dev_json`). `caps.has_peer_mmio`
  asks the binary (`-device vfio-user-pci,help`) and the property is left
  off when it has none. Every shipped fleet sets it.
  `gen_compose.devices_reach_each_other(cfg)` is the one answer to "can
  the NIC read GPU memory here": the fork by its name, or the peer-mmio
  image (`pins_peer_mmio_qemu`, repository ending `-peer-mmio`) with the
  element. `quick-start`'s dmabuf note and `_rocm_rdma_failure` read it.
  `_check_peer_mmio` warns on the element with any other QEMU.
- **That QEMU has no NVMe `vram-dev` and no `pci-mmio-bridge`.** So
  `rocm-golden.xml` lost `<vm-nvme-vram>` and `xio.xml`
  `<vm-pci-mmio-bridge>`. Both elements, their flags and their checks
  stay, for a QEMU that has them. hipFile's direct path is fast without
  the option there.
- **Nothing committed may name the fork pair or the stock QEMU of this
  build** (`qemu-libvfio-user` with no `-peer-mmio`):
  `tests/test_image_tag_consistency.py` and the `Image Tag Consistency`
  workflow were rewritten for that. A fleet of your own that names the
  `-sbates-fork` images still renders.
- **SPDK's tag has no `vfu.<sha>`**, so `_check_image_coherence` holds it
  to the fleet's stamp instead; a tag that has one is still compared with
  QEMU's. The doorbell image's `vfu` is compared when the tag names one.
- **The doorbell servers are a batesste-ci-images image now**, not one
  rocm-xio's CI builds; `qemu/overlays/vfu-doorbell.xml` names it. "The
  vfu-doorbell overlay" describes the old source.
- **The guest pins moved with the servers**: `ernic_source_pin` is
  `2bf1d19...` and `sdxi_source_pin` `fc99487...`. Both commits are on
  personal branches of their repositories
  (`users/stebates/dma-register-store-by-message`,
  `users/stebates/emulation-sdxi`), which a rebase would orphan.
- **`<backing-ref>` is `qemu-tool-qcow-images:rocm-golden-20261215.g22926c9`**
  in all five fleets since 2026-12-15, the first pinned guest baked at the
  new pins, and `<image-allow-guest-lag>` is gone. It was
  `rocm-golden-20261209.g44200ca` with the lag element from #276 until
  then: the first image in the new repository, baked at the pins main had
  at `44200ca` (`90434a2`, `dfd76f2`). `storage_setup`'s two
  `rocm-ernic-netcfg` restarts went with the move: the image has the
  networkd udev rule (`networkctl` lists the NIC `unmanaged`, seen on a
  guest).
- **The workflows install with `uv`**: the job image has uv 0.13.13 and
  sets `UV_TOOL_DIR=/opt/uv-tools` and `UV_TOOL_BIN_DIR=/usr/local/bin`.
  `uv tool install --force ./qemu` there replaces the image's own
  `/opt/qemu-tool` copy on PATH and runs as uid 1000 (tried in the image
  with `docker run`). The spell-check workflow, on a bare runner, still
  uses `pipx`.

**Run, 2026-12-09, the dev host, by hand, this tree's tool**, each one
run:

| Stack and guest | Result |
|---|---|
| default fleet, guests of `20261202.gfa32148` | every test passes; dma-buf RDMA 659.67 MiB/s validated; hipFile 731 to 1049 MB/s |
| default fleet, guests of `rocm-golden-20261209.g44200ca`, `test --sdxi-test --p4-test --hipfile-test --rocm-rdma-test --rocm-rdma-mode dmabuf` | exit 0, ok=134 and ok=100, failed=0: ernic 1 moved 65,536,000 bytes; NVMe 162.0/160.0 and 164.0/161.0 MiB/s; SDXI verified; P4 fp8 206.6 MB/s; hipFile 828.4 and 851.4 MB/s verified, fio 1048.6 and 1100.1 MB/s; `rocm rdma: pass, mode dmabuf`, 473.10 MiB/s, 58720256 bytes validated |
| the same fleet without `<vm-peer-mmio>` | dma-buf RDMA fails with the remote access error; hipFile still fast |
| storage flavor, guests of `20261202.gfa32148` | 13 of 13 |
| xio flavor `--xio-test`, rocm-xio `3f5a992` and `edb4ab6` | passes; rocm-xio `main` (`3869a9f`) does not link there (`ld.lld` aborts, ROCm 10.2) |

**rocm-xio's own tests in the xio guest**, rocm-xio `edb4ab6`, built with
the role's options (`GDA_ERNIC` and `GDA_IONIC` off):

- `xio-tester test-ep`, plain, `--verify`, `--doorbell`, both, four
  threads, and on the second GPU: all pass.
- `ctest -LE hardware` in the role's build tree after `cmake --build` of
  every target: 75 of 76 pass, among them the SDMA and NVMe examples
  (`example-sdma-ep-p2p`, `example-sdma-ep-bench`, `example-nvme-ep-info`).
  The one failure is `test-rocm-xio-check`, a script test, with no output.
- `rdma-ep --provider rocm-ernic --loopback` fails at queue creation:
  `No DV library available`, then `ibv_create_qp_ex failed (errno=22)`.
  That is the build: the role turns no RDMA provider on.
- `sdma-ep p2p` by hand: `No valid SDMA engine found for GPU pair 0 -> 1`.
- **The hardware-labelled NVMe smoke tests against the emulated NVMe hang
  the guest's GPU**: the first one logs `[gfxhub0] no-retry page fault`,
  `xio-tester` is left a zombie with threads in the kernel, and ctest
  never returns. The owner's diagnosis: an atomic instruction of the
  gfx1250 ISA in the emulator, a rocjitsu matter and not this stack's. A
  lane must not run those until it is fixed.

**Run, 2026-12-15, the dev host (WSL2, Docker Desktop), by hand, this
tree**: the default fleet, two guests of `rocm-golden-20261215.g22926c9`
at 8 vCPU. `test --sdxi-test --p4-test --hipfile-test --rocm-rdma-test
--rocm-rdma-mode dmabuf` exit 0, ok=133 and ok=99, failed=0: ernic 1
moved 65,536,000 bytes; NVMe 155.0/252.0 and 156.0/263.0 MiB/s; SDXI
verified; P4 fp8 210.5 MB/s; hipFile 1018.5 and 1249.3 MB/s verified, fio
1100.1 and 1198.4 MB/s; `rocm rdma: pass, mode dmabuf`, 555.10 MiB/s,
58720256 bytes validated. One run each. That run needed the bridge fix
below applied by hand; the first attempt failed at `ib_send_bw` with
`Couldn't connect to 192.168.100.12:18515`.

**Docker Desktop and the NIC container's bridge.** Docker Desktop sets
`hairpin on` on every port of its bridge networks (read with `bridge -d
link` in the engine's host namespace), so a guest's broadcast leaves its
NIC container on the `l2` uplink and comes straight back in. `br0` there
then learned the guest's MAC on the uplink (`bridge fdb show`: `72:6f:63:
6d:00:01 dev eth0`) and dropped unicast frames for the guest as arriving
on the port they would leave by. Seen: guest 2 received the ARP request
and replied, the reply reached `eth0` of guest 1's NIC container and
never `tap0`. A static fdb entry on `tap0` did not hold (it moved back
to the uplink). `tapsetup/setup.sh` now runs `bridge link set dev "$L2"
learning off` after the uplink joins the bridge: with two ports, a frame
from the uplink can only be for the tap. The guest still receives its own
broadcasts back on such a host; nothing was seen to go wrong with that
(no `dadfailed` address). The image tag moved to `:2` so a host with a
built `:1` builds again. A Docker engine with no hairpin, which is every
CI runner and the earlier dev host, never had the fault.

**Not run**: a bake at the new pins; `helios-tray` and `mi355x-server`;
the vfu-doorbell rig with the new image; the storage and xio flavors on
the new guest image; guests at 4 vCPU; and any lane, the uv installs
among them.

## The xio stack

`qemu/stacks/xio.xml` renders to `qemu/compose/xio/`, and
`qemu-tool quick-start --flavor xio` runs it: one guest for rocm-xio
development. It came from PR #224 (Brian Kocoloski's hand-written
`vfio-user-xio-vm` stack), rebuilt as a generated stack.

| Device | How the fleet file says it | In the guest |
|---|---|---|
| two rocjitsu GPUs | `<server type='rocjitsu'>` twice | `02:00.0`, `04:00.0`, `[1002:75c1]` |
| a rocm-ernic NIC, loopback backend | `<server type='ernic' id='nic0'>` with `<backend type='loopback'/>` | `01:00.0`, `rocm-ernic0`, `rocm-rdma-ernic0` |
| a rocm-ernic NIC serving NVMe-oF | `<server type='ernic' id='nvmeof'>` with `<backend type='nvmeof'>size=1G,ns=2,kv=1,size=256M` | `03:00.0`, `rocm-ernic1`, `rocm-rdma-ernic1`; after `nvme connect`, a controller on the `rdma` transport with a 1 GiB block namespace (NSID 1) and a KV namespace (NSID 2) |
| QEMU's NVMe behind the bridge | `<vm-nvme>1`, `<vm-pci-mmio-bridge>true` | `00:07.0`, model `QEMU NVMe Ctrl`; the bridge is `00:08.0` `[1b36:0015]` |
| SPDK NVMe-KV controller | `<server type='spdk' id='nvme-kv'>`, `<namespaces>kv:mem`, `<serial>XIO-KV` | `05:00.0` `[4e58:0001]`, serial `XIO-KV` |

The GPUs are `02:00.0` and `04:00.0`: the generator interleaves NICs and
GPUs.

- **It is on the same images as the other three fleets**: the fork QEMU and
  ernic pair, stock rocjitsu `50be05a` and the published golden guest. The
  hand-written stack pinned an older QEMU (`qemu.f91f120`), the stock ernic
  and a rocjitsu fork; none was needed for the guest to boot with every
  device or for rocm-xio to build and load. Whether rocm-xio's own tests
  need the rocjitsu fork has not been tried.
- **`<spdk-image>` is stamped, with a stamp of its own**
  (`20261119.gc3dd883-spdk.18d1d8d-vfu.3719c3a`). It is exempt from the
  one-stamp rule and held to `<qemu-ref>`'s `vfu` instead, at render time
  and in the tests, so the fleet's other images did not have to move with
  it. That build is the same image as the unstamped
  `spdk.18d1d8d-vfu.3719c3a` the live runs used: one digest,
  `sha256:b61d8c4f1269...`. Moving it is the element, a regeneration and
  the first line of `tests/fixtures/server-help/spdk.txt`.
- **A newer stamp of every server image exists and the fleets have not
  moved to it.** `20261119.gc3dd883` carries the same component commits
  the four fleet files pin under `20261112.gdca6903` (QEMU `4cb9698`, ernic
  `90434a2`, rocjitsu `50be05a`, SDXI `dfd76f2`), so the move is the stamp
  alone, in every fleet file and workflow at once. The owner left it for a
  change of its own.
- **The first NIC's backend is the entry's to change.** `loopback` because
  one guest has no peer. An overlay holding only a `<devices>` block with
  `<server type='ernic' id='nic0'>` and another `<backend>` changes it.
- **The second NIC is an NVMe-oF target, not a network card.** Its server
  runs the `nvmeof` backend: an NVMe-oF controller inside the server,
  subsystem `nvmet-test`, at `192.168.200.1:4420`, reached over RDMA
  through that NIC. `size=1G,ns=2,kv=1,size=256M` is a 1 GiB block
  namespace as NSID 1 and a 256 MiB NVMe-KV namespace as NSID 2; `ns=N`
  starts the next namespace, which is why the options are order-dependent
  and stay one word. **The target answers no ARP**: a guest has to be given
  its link address by hand (`ip neigh replace 192.168.200.1 lladdr
  02:00:00:00:c0:01 dev <nic> nud permanent`) or `nvme connect` fails with
  `rdma connection establishment failed (-104)`. Seen on a guest, both
  ways. The address, link address and NQN are the server's defaults, read
  from rocm-ernic's own `nvmeof-tests.yml`. The boot unit gives the NIC
  `192.168.100.12/24` like any other, and nothing answers there.
- **Two 256 GiB GPU BARs** want the hole: `<vm-cpu-phys-bits>42` and
  `<vm-pci-hole64-size>1024G`. The guest logged no BAR assignment failure
  with them. Without them was not tried.
- **`<vm-nvme-vram>` is off.** The bridge and `vram-dev` on one NVMe have
  not been run together.
- **No SDXI, no P4, no TAP.** A single guest has nobody to reach over
  Ethernet.

**The flavor's playbook is `vm-xio.yml`, not `vm-quickstart.yml`.**
`quick_start.VARIANTS["xio"]` names it, and `quick-start --flavor xio test`
runs it with the stack's generated inventory.

- **Three plays.** The first always runs: it stages the GPU firmware from
  the live rocjitsu (`rocjitsu_setup`'s `firmware` tasks), probes amdgpu
  and waits for both GPUs in the KFD topology. The second installs rocm-xio
  and checks it, and is **off unless `--xio-test` is given**: its gate is
  `quickstart_xio_test`, false in the play, and its first task ends the
  play. rocm-xio is not in the golden image, by the owner's decision of
  2026-11-20, so a plain `test` builds nothing. The third is the
  vfu-doorbell rig's guest half, off unless `--vfu-doorbell` is given; see
  "The vfu-doorbell overlay".
- **`--xio-test`** (`state.xio_test`) passes `quickstart_xio_test=true`. It
  is refused, before anything starts, on a flavor whose playbook is not
  `vm-xio.yml` (`_check_xio_test`), and ignored with a note on a verb that
  runs no test. The play: `rocm_xio_setup` (build), its `load` tasks, its
  `nvmeof` tasks, then one task that opens `/dev/rocm-xio` and runs
  `xio-tester --list-endpoints` **as the login user with no `become`**,
  then a result written to `<artifacts>/xio.md` on the controller. A run
  asked for the test that finds no `xio: ` line there fails
  (`_xio_recorded`): a skipped play did not fail either.
- **It is not `vm-quickstart.yml` because that playbook's NVMe test writes
  `/dev/nvme0n1` raw**, and here one of the two controllers is the SPDK KV
  one. `tests/test_rocm_xio_setup.py` fails a `vm-xio.yml` that names
  `/dev/nvme0`.
- **`quick-start` holds only `vm-quickstart.yml` to the ernic byte counter**
  (`_RDMA_TEST_PLAYBOOKS`): `vm-xio.yml` sends nothing between guests. The
  same set decides four more things. The optional tests (`--sdxi-test` and
  the rest) are plays of `vm-quickstart.yml` and are refused on this flavor,
  with the playbook named. `--rdma-duration` and `--nvme-duration` are not
  passed. The refusal of a multi-guest fleet whose first NIC is off the mesh
  (`_check_mesh_tests`) does not apply. And the report: its status is a
  pass when the playbook ran to the end in that process
  (`state.playbook_passed`), under a heading that names the flavor, with no
  "RDMA bytes across the mesh" line.
- **The closing summary names the flavor** in the commands it prints
  (`quick-start --flavor xio test`, `... down`): `state.variant`. Without
  it the commands were the default flavor's, which is another stack.

**`rocm_xio_setup` builds rocm-xio at a pinned branch and commit.**
`rocm_xio_setup_ref` is `feat/nvme-kv-ernic-rocjitsu` and
`rocm_xio_setup_commit` is `3f5a9920d3bfe47e56cd5391ffa125f96ae8f3ec`, the
branch's head on 2026-11-19 and the branch the hand-written stack built.

- **A branch that has moved fails the run**, naming both commits, before
  anything is built: `files/rocm-xio-fetch.sh` is `perftest-fetch.sh` under
  another name, held equal to it but for the line that says its name. To
  move the pin, `git ls-remote https://github.com/ROCm/rocm-xio.git <ref>`
  prints the new head; the comment that ends the pin's line names the
  branch and the test fails when the two disagree.
- **The build**, as root under `/usr/local/src/rocm-xio`, which is kept: it
  is a development tree. `cmake` with `CMAKE_HIP_COMPILER` the ROCm tree's
  `amdclang++` and `CMAKE_HIP_ARCHITECTURES=gfx1250`, the `xio-tester`
  target, then `make` in `kernel/rocm-xio` and `modules_install` into
  `updates/`. `xio-tester` is linked into `/usr/local/bin`.
- **It installs `dwarves`.** The kernel's module build generates BTF with
  `pahole` and stops without it, and the golden image has none. The first
  live run failed there.
- **`/etc/rocm-xio.json`** records repo, ref, the commit built and the
  commit required, the ROCm tree, the GPU arch and the kernel. A rerun that
  finds it describing the build asked for, with `xio-tester` and the module
  in place, builds nothing. It is removed before a build starts, so a build
  that does not finish leaves none and the next run builds; one that is not
  JSON is taken as none.
- **A rebuild replaces the source tree, and refuses to when somebody has
  worked in it.** Before the fetch, the role looks in the tree for changes
  to tracked files and for a `HEAD` that is not the commit it last built
  there, and fails naming them. `rocm_xio_setup_discard_local: true`
  discards them. Untracked files, the build directory among them, are not
  looked at and are deleted with the tree.
- **`load` replaces a stale module.** A `rocm_xio` already in the kernel is
  compared with the installed file by `srcversion`; when they differ it is
  unloaded and the new one loaded, and a module that is in use fails the
  task saying so.
- **`90-xio-nvme.rules`** names the SPDK controller `/dev/xio-kv` by its
  serial (`rocm_xio_setup_kv_serial`, held equal to the fleet's `<serial>`
  by the test) and QEMU's block namespace `/dev/xio-blk` by its model.
- **`/dev/rocm-xio` goes to the `rocm-xio` group, mode 0660.** The module
  creates the node 0600 for root (its subsystem is `rocm_axiio`). The role
  writes `90-rocm-xio.rules` (`KERNEL=="rocm-xio", GROUP=..., MODE="0660"`),
  creates the group, and adds `rocm_xio_setup_users`, which `vm-xio.yml`
  sets to the login user. `load` re-triggers the rule when the node
  predates it and asserts `rocm-xio 660`. Never world access: a member can
  drive the device, and this is a test guest. A session opened before the
  user was added does not have the group; the play's own check goes through
  `sg`.
- **`tasks_from: nvmeof` connects the guest to the NVMe-oF NIC.** It loads
  `nvme-fabrics` and `nvme-rdma`, gives the NIC
  (`rocm_xio_setup_nvmeof_nic`, `rocm-ernic1`, held to the fleet file's
  entry order by the test) `192.168.200.10/24` and the neighbour entry,
  runs `nvme connect -t rdma` unless a controller for the subsystem is
  already there, and requires a block device `<ctrl>n1` and the KV
  namespace's generic device `ng<N>n2`. The controller stays connected.
- **`load` counts PCI NVMe controllers only.** Once the NVMe-oF NIC is
  connected the guest has a third controller, on the `rdma` transport, and
  a count of everything under `/sys/class/nvme` failed the first live run
  that had one.
- **rocm-xio is installed after boot and not baked**, by the owner's
  decision: it is a feature branch under development and a bake would need
  a republish for each move of the pin. The role needs no device to build,
  so a play in `vm-rocm-golden.yml` is what baking it would take.

**Run on the dev host, 2026-11-19 and 20**, by hand, from this worktree:
scratch `--stack-dir`, `--key-dir` and `--images`, the guest sized to 8 vCPU
and 8192 MiB, guest SSH on 2422, Grafana moved to 3003. `AMD_CERT` was set,
so the playbook installed the corporate CA into the scratch overlay. The
table is the last run, on 2026-11-20, of the fleet and playbook as they are
committed, except that `<spdk-image>` was then the unstamped tag of the
same digest.

| Step | Result |
|---|---|
| `quick-start --flavor xio --clean-overlays --xio-test all` | exit 0, ok=62 changed=29 failed=0: every device server healthy, SPDK as the caller's uid; rocm-xio fetched at the pin and built; `xio: ready on xio-1: gpus=2, nvme=2, have=/dev/rocm-xio, have=/dev/xio-kv, have=/dev/xio-blk, access=rocm-xio 660, nvmeof=nvme2 block=nvme2n1 kv=ng2n2, /dev/rocm-xio usable by ubuntu` |
| `test`, no switch | exit 0, ok=20: firmware and probe only; no task of `rocm_xio_setup` ran |
| `test --xio-test` again | exit 0, ok=52, `rocm-xio already built`, the same `xio: ready` line |
| in the guest afterwards | `ubuntu` is in `rocm-xio`; `/dev/rocm-xio` is `crw-rw---- root rocm-xio`; `xio-tester --list-endpoints`, with no sudo, lists `nvme-ep`, `rdma-ep`, `sdma-ep` and `test-ep`; `systemctl is-system-running` says `running` |
| the report | headed "the xio flavor", `Status: **pass**` |

Before that run, on 2026-11-19 with one NIC and no switch: the first `test`
failed at the module build with `pahole: not found`, which is why the role
installs `dwarves`; and by hand on 2026-11-20, `nvme connect` to the second
NIC failed without the neighbour entry and succeeded with it.

**Not run**: `xio-tester` doing any I/O, against any endpoint, so nothing
shows rocm-xio working against these devices, only that it builds, loads,
opens its device and finds the others; any I/O to the NVMe-oF namespaces
beyond the kernel enumerating them; any backend but `loopback` and `nvmeof`
with a guest attached; the stack on any other host or in CI
(`Gen Compose Check` renders it and nothing boots it); `ansible-lint` in CI
on the new role (locally it reports only the `schema[meta]` finding for
`noble` that this host reports for every role).

### The xio tests and the test-xio lane

**`--xio-test` also runs rocm-xio's tests, and `qemu-minimal-test-xio.yml`
runs it**, since 2026-12-10. Where the section above says the pin is
`feat/nvme-kv-ernic-rocjitsu` at `3f5a992`, RelWithDebInfo, or that
`<vm-pci-mmio-bridge>` is set, that is the stack before this.

- **The pin is `fb388d551d2a271bba773c576a2d091bbfee611a`**, the head of
  `feat/nvme-kv-ernic-rocjitsu` on 2026-12-11, fetched by commit. That
  branch has rocm-xio's changes for an emulated GPU, NVMe Key Value
  support, and its own scripts for a qemu-tool guest
  (`scripts/test/vm-guest-test-*.sh`), whose commands, environment and
  exclusions `xio-tests.sh` copies. rocm-xio's own lanes run it on the same
  image set this repository pins (`scripts/test/qemu-tool-images.xml`
  there). It is a feature branch: a rebase orphans the commit. It is not
  a descendant of `feat/vfu-doorbell` (`edb4ab6`, where this pin was for a
  day): the vfu-doorbell overlay names that branch itself with `<xio-ref>`.
- **The build is `Release`** (`rocm_xio_setup_build_type`), with
  `-DOFFLOAD_ARCH` and `-DBUILD_TESTING=ON`, as rocm-xio's scripts build
  it. `OFFLOAD_ARCH` is what chooses the SDMA packet format; without it
  that depended on `rocminfo` at configure time. The build type is in
  `/etc/rocm-xio.json`, so a guest built the old way rebuilds.
- **`xio.xml` sets three QEMU globals through `<vm-qemu-args>`**:
  `nvme.dbcs=off`, `nvme.ioeventfd=off` and
  `vfio-user-pci.x-no-posted-writes=on`, which is what rocm-xio's own
  overlay for this QEMU sets. QEMU's NVMe has shadow doorbells on by
  default and then ignores a store to BAR0, so a GPU kernel's doorbell
  does nothing. `run-vm` turns them off only under `--pci-mmio-bridge`
  (`run_vm.py`), which the fleet dropped with the image move; that is the
  best explanation of the GPU fault and hang seen on 2026-12-09, and it is
  read from source, not shown. Only the xio fleet sets them: the other
  fleets' NVMe figures were measured with shadow doorbells on.
- **`rocm_xio_setup`'s `tests` tasks** run `files/xio-tests.sh` in the
  guest as root and collect one line a test, `xio test <name>: ok` or
  `xio test <name>: FAIL: ...`. Every test runs; the script exits 0 and
  the lines decide. `vm-xio.yml` includes the tasks after the access
  check, writes the lines into `<artifacts>/xio.md` under the `xio: ready`
  line (which ends `; tests: pass, N of M passed`), fetches each test's
  whole output as `xio-test-logs.tar.gz`, and only then asserts. No line
  at all is a failure.
- **Six stages**, `rocm_xio_setup_tests_stages`, run in this order:

  | Stage | What runs |
  |---|---|
  | `test-ep` | `xio-tester test-ep -n 128` plain, `--verify`, `--doorbell 64`, both, `-t 4`, and with `HIP_VISIBLE_DEVICES=1`; a case passes when it exits 0 and prints `Test completed successfully` |
  | `ctest` | `ctest -LE hardware`, less `rocm_xio_setup_tests_ctest_exclude` (`test-rocm-xio-check`, which failed in the guest with no output) |
  | `sdma` | `ctest -L sdma` |
  | `nvme` | `poll_queues=1` and the QEMU drive unbound and bound again, then `ctest -L nvme -LE kv` less `rocm_xio_setup_tests_nvme_exclude`, with `ROCXIO_NVME_DEVICE` the drive |
  | `kv` | `ctest -L kv` with `ROCXIO_NVME_KV_CTRL` the controller whose serial is `XIO-KV` and `ROCXIO_NVME_KV_NSID=1` |
  | `sdma-gpu` | `xio-tester sdma-ep p2p --to-host --iterations 10 --verify --verbose` |

  `sdma-gpu` is last on purpose: rocm-xio's own lane for this guest runs
  its SDMA job with no GPU ("sdma-ep's GPU path is not exercised under
  rocjitsu yet", its `test-vm.yml`), so nothing says it passes, and a
  fault there must not cost `nvme` and `kv`.

  Every command has `ROCXIO_ROCJITSU=1` and `HSA_FORCE_FINE_GRAIN_PCIE=1`.
  A ctest stage fails on no tests and on a skipped test: a skip there is a
  test that did not run.
- **GPU-to-GPU SDMA has no engine to pick, confirmed on a guest.**
  rocm-xio picks an engine from `xgmi_physical_id` and an MI300X table,
  or from the `rec_sdma_eng_id_mask` of a KFD io_link; two PCIe GPUs with
  no xGMI have neither. Seen on a guest, 2026-12-11, with
  `ROCM_XIO_SDMA_DEBUG=1`: `recommended_engine_link srcNodeId=1
  dstNodeId=2 ioLinkType=2 weight=40 recSdmaEngIdMask=0x0
  fallbackEngineId=none`, then `No valid SDMA engine found for GPU pair`,
  before any queue is made. Both nodes report `num_sdma_engines 2`, so a
  fallback to engine 0 for such a pair would be legitimate; that is a
  change for rocm-xio. The script runs `sdma-ep p2p` once with
  `ROCM_XIO_SDMA_DEBUG=1` into `sdma-p2p-debug.log` and does not judge
  it. The ctest tests `example-sdma-ep-p2p` and `-bench` are
  compile-only.
- **Same-GPU (`--to-host`) hangs because the GPU kernel's doorbell store
  faults inside the emulator, and nobody is told.** Root-caused on the dev
  host, 2026-12-11, with a debugger on the rocjitsu server (`c1beef0`, the
  binary has symbols) and on the hung `xio-tester`. The chain, each step
  seen:
  1. The kernel places its first `COPY_LINEAR` packet in the ring and
     writes the queue's write pointer: read from the hung process, the
     ring holds `op=1 count=0xfff src dst` and `wptr` is `0x1c`, 28 bytes,
     one packet. The read pointer is 0 and no second packet is placed.
  2. Its next instruction is the doorbell store
     (`sdma_device.hpp`, `submitPacket`): a 64-bit store through the GPU
     page table to the queue's doorbell. amdgpu maps a doorbell page
     `VALID | SYSTEM` at the doorbell BAR's bus address
     (`amdgpu_ttm_tt_pde_flags`, `AMDGPU_PL_DOORBELL`), so the store is to
     guest-physical `0x38000004808`: this GPU's own BAR 2
     (`0x38000000000`, 2 MiB) plus the queue's doorbell offset `0x4808`.
     Caught at `VfioDeviceHost::copy_guest_memory(guest_phys=0x38000004808,
     length=8, to_guest=1)` with the value `0x1c`, called from
     `GlobalMemPipeline::initiate_global_access`.
  3. rocjitsu sends every system-domain access to guest memory through its
     vfio-user DMA table (`PciPhysicalMemoryAccess::write`), and has no
     case for an address inside its own BARs. QEMU's x-peer-mmio announces
     the BARs of the OTHER devices and never the container's own ("the
     server would otherwise deadlock on its own socket", `peer-mmio.c`).
     So the address is in no window: not a register store by message, not
     mappable, and the access is `Faulted`.
  4. `ComputeUnitCore::handle_memory_access_failure(outcome=2)` then
     `handle_terminal_vm_fault` then `abort_dispatch`: the wave is killed.
     `GpuPciDevice::enqueue_vm_fault_interrupt` is never called, since the
     page-table walk succeeded and only a failed walk is reported, and
     nothing is logged at the default level. The guest gets no page-fault
     interrupt (dmesg is silent) and the dispatch's completion signal is
     never set, so `hipDeviceSynchronize` waits for ever.
  - **The emulator's SDMA engine itself works.** With the test hung, the
    same value written to the same doorbell from the CPU (through QEMU,
    so as a BAR write) moved the read pointer from 0 to `0x1c` at once.
    A queue KFD adds through MES has its doorbell in `Explicit` mode
    (`mes_block_model.cpp`): the engine runs only when a write arrives at
    the doorbell BAR, which a CPU write does and a GPU store cannot.
  - **`nvme-ep` is not affected** because its doorbell is another
    device's BAR, which QEMU does announce.
  - **The fix is rocjitsu's**: treat a system-domain address inside the
    function's own BARs as an access to that BAR (for the doorbell BAR,
    the notification a BAR write makes), which is what the hardware does.
    Separately, a physical access that fails after a good walk should
    reach the guest as a fault, not as a hang. There is no work-around in
    rocm-xio or here: `sdma-ep` has the GPU ring its own doorbell by
    design, and QEMU cannot announce a device's BAR to itself.
  - **It is a known failure since 2026-12-15, by the owner's decision**:
    `rocm_xio_setup_tests_known_failures` is `[sdma-to-host]`. The test
    still runs, last, every time. `xio-tests.sh` prints its failure as
    `xio test sdma-to-host: KNOWN FAILURE: ...`; the tasks count such a
    line as neither a pass nor a failure, the `xio: ready` line ends
    `, 1 known failure(s)`, and the lane prints a warning annotation for
    it. When it passes, its line says to take it off the list, with a
    warning of its own. Only a test named in the list is excused: any
    other failure fails the run as before. Take it off the list when
    `<rocjitsu-ref>` moves to an image with the fix. A known failure
    is given `rocm_xio_setup_tests_known_timeout`, 30 s, in place of the
    240 s the others get: it is known to hang, and a working run takes
    seconds. The 30 s limit has run against stand-ins only.
  - Two things learned on the way. `cat /sys/kernel/debug/kfd/hqds` in
    the guest is a NULL dereference in `hqd_sdma_dump_v12_1`
    (amdgpu-dkms 7.2.3) while an SDMA queue exists; `mqds` is safe. And a
    debugger killed while attached to rocjitsu takes the server, and the
    guest with it: let it detach.
- **GPU-driven RDMA (`rdma-ep`) is not run.** `--provider rocm-ernic` and
  `-DGDA_ERNIC=ON` are for a driver that no longer exists; the provider
  for this NIC is `GDA_IONIC`, which wants direct-verbs symbols the
  guest's `/usr/local` libionic lacks. rocm-xio's patch series for them
  does not apply cleanly on top of the SRQ series (tried on a scratch
  tree: three hunks reject). Never run rocm-xio's `install-rdma-core` or
  its ionic DKMS scripts in a golden guest: the first adds a second
  rdma-core, the second replaces the SRQ + P4 driver.
- **A test that cannot be killed does not hang the run.** A GPU fault has
  left `xio-tester` a zombie with a thread stuck in the kernel, which no
  signal ends and which whoever waits for it waits on for ever.
  `bounded()` runs each command in a session of its own, watches
  `/proc/<pid>` and never calls `wait` on a process it has not seen
  finish; it sends SIGINT, then SIGKILL, to the command's whole session (a
  ctest test under `timeout` is in a group of its own), and a process left
  after that, or a zombie with a thread still in the kernel anywhere in
  the guest, is reported, with every later test reported as not run.
  `rocm_xio_setup_tests_only` replaces the stage list for one caller: the
  vfu-doorbell rig, whose rocm-xio is another branch, runs `test-ep` alone.
- **The lane** is the storage lane's shape: `quick-start --flavor xio up`
  and `test --xio-test` in the fleet's QEMU image with `--in-network`, the
  `xio_fleet` network joined, `xio.md` in the step summary and the
  `report-xio` artifact, which also holds the logs. Push to main on the
  stack's paths, daily, by dispatch, and on a pull request that changes
  the xio fleet, its playbook, the rocm-xio role or the workflow (not for
  a change to qemu-tool alone). The concurrency group carries the ref, so
  a pull request's run does not cancel main's. `TheLane` holds it. The
  README has a status badge for it, and the site has a page,
  `reports/xio`, made from the `report-xio` artifact's `xio.md` like the
  other three reports (`REPORTS` in `render-site-reports.py`, a
  `fetch_report` line and a `workflow_run` trigger in publish-pages, the
  nav, and a committed placeholder). No tracked performance metric.
- **Since 2026-12-17 the lane drives the stack through
  `sbates130272/qemu-tool-action@v2.5.0`** (2.5.0, the first for qemu-tool 4),
  the first lane here that does. Two steps of the action replace the
  `nonroot-user` action, the install, the collections, `quick-start up`,
  the network join, `quick-start test`, the log dump and `quick-start
  down`:
  - `up` with `qemu-tool-source: ./qemu`, so it is this checkout's tool and
    not a release (the action's default is PyPI); `flavor: xio`;
    `stack-name: xio`, which keeps the stack at
    `/var/lib/qemu-tool/stacks/xio` where the report steps read it;
    `run-as: 1000`; and `gpu: false`, because the flavor's playbook stages
    the firmware and probes amdgpu, and the action doing it first would
    leave that path untested.
  - `operation: test` with `extra-args: --xio-test`, `continue-on-error`
    as before. The action takes the playbooks from the tree the source is
    in, installs its `requirements.yml` for the run-as account and passes
    `--repo-root`.
  - What differs from the hand-written steps: the action starts no
    Prometheus or Grafana (`--no-metrics` unless `metrics: true`), always
    passes `--clean-overlays`, keeps the key under
    `/var/lib/qemu-tool/keys/xio`, and puts quick-start's report in the
    step summary, so the lane adds `xio.md` there only when that report was
    not written. The workspace is no longer handed to uid 1000, so the
    report's commit line may be blank (`git` refuses a checkout another
    user owns); the site's page reads `xio.md`, which has none.
  - Teardown is the action's post step, after the upload. `TheLane` holds
    the inputs. Read from the action's source at v2.5.0; its own CI boots a
    container job with `run-as` and runs `operation: test` on a plain
    runner, not the two together.

**Seen on PR 277, 2026-12-11, two runs.** The first, at the earlier pin
(`edb4ab6`, `test-ep` and `ctest` only): 7 of 7 in nine minutes, the six
`test-ep` forms and `ctest` 75 of 75. The second, at `fb388d5` with the
Release build, the three QEMU globals and all six stages: 10 of 11 in
18 minutes — `test-ep`, `ctest` (73 of 73), `sdma` unit tests (2 of 2),
`nvme` (37 of 37) and `kv` (8 of 8) passed; `sdma-gpu` was stopped by the
watchdog after 240 s. No GPU page fault anywhere in either run; the
NVMe fix (`nvme.dbcs=off`) held.

**Reproduced and root-caused by hand the same day**, on the dev host once
Docker worked there: `sdma-gpu`'s hang traced into the emulator (above),
and `test-ep` and `nvme-ep` run directly under `strace` to confirm each
launches a real HIP kernel on the emulated GPU and completes. **Not run**: `kv` by
hand (only through the lane); the watchdog against a process that
really cannot be killed, as opposed to one `--to-host`'s `timeout`
simply ends.

### The vfu-doorbell overlay

`qemu/overlays/vfu-doorbell.xml` is an overlay, not a fifth stack: it adds a
`vfu-ringee` and a `vfu-ringer` to `xio.xml`'s `<devices>` (rocm-xio's
`tools/vfu-doorbell` servers) and nothing else. There is no
`qemu/compose/vfu-doorbell/`. **`qemu-tool quick-start --flavor xio
--vfu-doorbell` is the way to use it** (below); to render it by hand, to a
directory of your own: `gen-compose --xml qemu/stacks/xio.xml --xml
qemu/overlays/vfu-doorbell.xml --output-dir <dir>`.

- **Why an overlay and not entries in `xio.xml`.** The servers run from an
  image rocm-xio's CI has to have pushed (below). In the committed `xio.xml`
  a host that cannot pull it would have the default xio guest wait on two
  servers that never start.
- **The servers' binary is in `<doorbell-image>`, built by rocm-xio's CI.**
  `.github/workflows/vfu-doorbell-image.yml` and `tools/vfu-doorbell/Dockerfile`
  in ROCm/rocm-xio build `/opt/vfu/vfu-doorbell` on the libvfio-user fork image
  and push `ghcr.io/rocm/rocm-xio-vfu-doorbell`, tagged with the commit and
  with the branch name (slashes made hyphens; that tag moves). Nothing is built
  or mounted on the host, which is the point: a host-mounted `/tmp` directory
  was cleared by a WSL restart and Docker then created it empty and root-owned.
  The image is pulled at the first `up`, so the package has to be public. It
  is, and the workflow has run: `:feat-vfu-doorbell` was pulled and its servers
  ran healthy in a stack on 2026-11-25. The workflow only runs on changes to
  `tools/vfu-doorbell/**`, `kernel/vfu-dma/**` and itself, so a commit that
  touches rocm-xio elsewhere does not rebuild it.
- **Like `spdk`, a guest takes one of each**, with no count and no option
  elements. They are the only server types with an empty `SERVER_OPTIONS`
  table, which is why the help-fixture test skips an empty table. The ringee
  is the first of the two on `--vfio-userdev`, after SPDK's socket, because the
  order is the guest's device order. Services and sockets are `vfu-<role>-<n>`
  (`/run/vfu/vfu-ringee-1.sock`), though the binary's `--role` stays `ringee`
  or `ringer`, and addresses `.6.<n>` and `.7.<n>`.
- **`<doorbell-image>` is built on the fork's libvfio-user, `vfu.3719c3a`**,
  which has `vfu_mmio_write` and is the revision `xio.xml`'s QEMU is built
  against. Its CI tag names no `vfu.<sha>`, so `_check_image_coherence` cannot
  hold it to QEMU's and does not look at it. A base image that differs from
  QEMU's is the thing to suspect first if a ringer write fails on the wire.
  The base is a build argument of rocm-xio's `tools/vfu-doorbell/Dockerfile`,
  and has to be a public image: the `vfu-mmio-write` image this once named
  existed only in one developer's local Docker cache, which CI cannot pull.
- **The ringer needs a QEMU whose `vfio_user_dma_write` dispatches to MMIO**
  (the fork, from `c88c83ebe2`). Stock rejects it and every ringer write fails
  with `ENODEV`. **The `<qemu-ref>` `xio.xml` pins has it**: `vfu-ring
  selftest` passed all six ringer scenarios, ringer writes into the ringee's
  BAR with 0 failures, on 2026-11-25. The old rig ran a locally built
  `peer-mmio` branch.
- **`quick-start --flavor xio --vfu-doorbell` does all of it, with no ansible
  to run by hand.** It is a flag of the xio flavor, refused on any other
  (`_check_vfu_doorbell`), and it implies `--xio-test`, since the tools build
  from the checkout that play makes. On `up` and `all` it copies the shipped
  overlay into the stack directory as the layer `overlay-vfu-doorbell.xml`
  (`_set_doorbell_layer`, first in `_LAYER_ORDER`), so `up` and `test`, two
  processes, agree; an `up` without the flag takes a layer an earlier run
  left away, so a stack does not keep the rig by accident. `test` with the
  flag reads the rendered compose file and refuses a stack with no `vfu-ringee`
  and `vfu-ringer` service (`_check_doorbell_stack`), however it got them. It
  passes `quickstart_vfu_doorbell=true`, and a run that was asked for it and
  left no `vfu-doorbell: ` line in `<artifacts>/vfu-doorbell.md` fails
  (`_vfu_recorded`).
- **The overlay ships.** `qemu/overlays/` is a package of its own
  (`qemu_tool.share.overlays`, one entry in the wheel's allow-list and one
  line in the `.deb`'s install list, both checked in CI), because the flag
  reads the overlay from the install and an installed tool has no checkout.
  `resources.overlay_fleet()` finds it. **An XML comment cannot contain
  `--`**: the overlay writes the flags as `-\-flavor` for that reason, and
  the file is parsed on every `up`.
- **The guest half is `rocm_xio_setup`'s `doorbell` tasks**, the third play of
  `vm-xio.yml`, off unless `quickstart_vfu_doorbell` is true. It builds
  `vfu-ring` and the `vfu-dma` DKMS module in the guest from the rocm-xio
  checkout the role makes at `/usr/local/src/rocm-xio`, installs `vfu-ring` and
  `vfu-driver-select` in `/usr/local/bin`, requires the ringee and the ringer
  (`1de0:0001`, `1de0:0002`), sets bus mastering on the ringer, and runs
  `vfu-ring selftest` (two seconds). The module is built every run and never
  loaded: `vfu-driver-select`, run in the guest, loads it and binds the
  ringer. The servers come from the image, and nothing checks that image and
  the guest's tools are the same commit (the overlay names the branch for
  both), so the result line carries the guest's. There was a standalone
  playbook for this, `vfu-doorbell-guest.yml`; it is deleted, since a second
  way in is a second thing to keep right. Do not
  poll the ringer over MMIO while a job runs: its write waits on the socket
  that also carries the guest's accesses to it, and both stall until QEMU's
  message timeout. `vfu-ring` has the ringer store a completion word into
  guest RAM, which it polls instead. Restarting one server does not give the
  guest its device back; recreate the stack.
- **The overlay also names the rocm-xio the guest installs**, with
  `<xio-ref>feat/vfu-doorbell</xio-ref>` and no `<xio-commit>`. See below.
- **Checked:** the render, `docker compose config` and the unit tests. And on
  2026-11-25, on one guest of the xio stack with the overlay, the dev host:
  both servers healthy and both devices in the guest (`06:00.0` `1de0:0001`,
  `07:00.0` `1de0:0002`); rocm-xio from `feat/vfu-doorbell` built in the guest
  (`xio-tester` for gfx1250 after rocm-xio's `s_wait_storecnt` change, and the
  `rocm-xio` module on kernel 7.2.6, whose `dma_buf_attach_ops` renamed
  `move_notify` to `invalidate_mappings`); `vfu-dma` built with DKMS and loaded
  on 7.2.6; and **`quick-start --flavor xio --vfu-doorbell test`, twice, exit
  0**, 1 m 24 s, ending `vfu-doorbell: ready on xio-1: ringee=1de0:0001,
  ringer=1de0:0002, rocm-xio=af494a9e745d, selftest passed`, with all twelve
  scenarios of `vfu-ring selftest` passing (the ringer bound to `vfu-dma`, no
  IOMMU). **Not run:** `up --vfu-doorbell` end to end. The layer is
  unit-tested and `generate_stack` renders it (both servers, the image and
  `rocm_xio_setup_ref` in the inventory), but the stack the live runs used was
  brought up by hand with `--xml`. Also not run: the guest under a translating IOMMU, `vfu-driver-select vfio` and
  `physical`, and any lane.

**`<xio-ref>` and `<xio-commit>` name what the xio guest installs.** They are
flat sparse settings, and `gen-compose` writes them into the inventory as
`rocm_xio_setup_ref` and `rocm_xio_setup_commit`, the role's own variables:
an inventory var outranks a role default, so nothing in `vm-xio.yml` or the
role changes and `quick-start --flavor xio --xio-test` picks them up.

- **With neither set the inventory carries nothing** and the role keeps its
  pin, so every committed stack renders byte for byte as before.
- **A ref with no commit is built unchecked.** The role's empty commit is
  the only thing that turns its moved-branch check off, and `<xio-ref>` with
  no `<xio-commit>` renders exactly that. A commit with no ref is refused at
  render time, and so is anything that is not a plausible ref or a
  40-character commit id, since both reach git and a shell script.
- **A changed ref or commit rebuilds; a moved branch does not.** The role
  records `ref` and `commit_required` and builds when they differ from the
  record. An unpinned branch that has since been pushed to looks the same, so
  pick the new commit up with `-e rocm_xio_setup_force=true`, or pin it.
- **The branch has to build as the role builds it**: `xio-tester` and the
  `rocm-xio` kernel module, with ROCm and the kernel headers in the guest.
  `feat/vfu-doorbell` building that way is **not established**.

## The storage stack

`qemu/stacks/storage.xml` renders to `qemu/compose/storage/`, and
`qemu-tool quick-start --flavor storage` runs it: two guests that are not
alike, and a test of every storage path between them. Added on 2026-11-26,
asked for by the owner. It is the one shipped fleet whose guests differ,
and what made that expressible is under "Settings": the `vm` attribute of a
`<server>`, an integer for each guest in `<vm-nvme>`, and `<vm-nvme-size>`.

| Guest | How the fleet file says it | In the guest |
|---|---|---|
| `storage-client-1`, the GPU client | `<server type='ernic' id='mesh'/>`; `id='s3' vm='client'` with `<backend type='s3'>`; `id='nvmeof' vm='client'` with `<backend type='nvmeof'>`; `<server type='rocjitsu' id='gpu0' vm='client'/>`; `<server type='sdxi' id='sdxi0'/>`; the first value of `<vm-nvme>1,24` | `rocm-ernic0` (mesh, `192.168.100.11`), `rocm-ernic1` (S3), `rocm-ernic2` (NVMe-oF), a gfx1250 at `02:00.0`, `/dev/sdxi0`, one 8 TiB `nvme0n1` |
| `storage-server-1`, the storage server | the entries with no `vm`, and the second value of `<vm-nvme>` | `rocm-ernic0` (mesh, `192.168.100.14`), `/dev/sdxi0`, no GPU and no `/dev/kfd`, `nvme0n1` to `nvme23n1` at 8 TiB each |

- **The mesh NIC is first in the block**, so it is `rocm-ernic0` and the
  guest's address in both. `tests/test_storage_flavor.py` holds the role's
  NIC names (`rocm-ernic1` for S3, `rocm-ernic2` for NVMe-oF) to the fleet
  file's entry order.
- **The two stores inside the client's NICs are on different networks.**
  Both backends answer on `192.168.200.1` unless told otherwise, and one
  guest cannot have two NICs on one /24, so the S3 entry says
  `ip=192.168.201.1`. It also says `bucket=hipobj-test`: hipObject's
  `minio-getput-rdma` has that bucket name built in, and the backend's own
  default, `ernic`, makes every PUT a 400 (read from hipObject's
  `hipobject-hardware-test-s3-backend.yml`, not seen here).
- **The S3 store answers ARP itself and the NVMe-oF one does not**, so the
  client gives the S3 NIC an address and nothing else, and the NVMe-oF NIC
  an address and a permanent neighbour entry. The second is
  `rocm_xio_setup`'s `nvmeof` tasks, included with the storage role's
  variables.
- **The client has a Key Value namespace on each side of a fabric**: NSID
  2 of the NVMe-oF target in its NIC, over RDMA, and an SPDK vfio-user
  controller on PCIe (`<server type='spdk' id='nvme-kv' vm='client'>`,
  `[4e58:0001]` at `06:00.0`, model `SPDK bdev Controller`), added on
  2026-11-26 at the owner's request. It is the xio fleet's `<spdk-image>`;
  `SpdkImage` in `tests/test_image_tag_consistency.py` holds the two
  fleets to one image and to QEMU's `vfu`. Its server spins one host core
  and takes 1 GiB, as in the xio stack.
- **25 drives of 8 TiB are sparse files.** `run-vm` creates each on first
  boot, and one the tests never wrote was 320 KiB. After a clean `all` and
  a second `test` the whole images directory, the 7.5 GiB backing image
  included, was 9.3 GiB.
- **`<ernic-tap>` is on, and the tap goes to the mesh NICs only.** NVMe-oF
  and NFS between the guests need addresses that answer, which is the TAP.
  A NIC with a backend of its own gets no tapsetup sidecar, no `l2`
  network and no `-T tap0`: this stack is the first with both a TAP and
  backend NICs, so the generator learned the difference here.
- **`<vm-nvme-vram>` is on and reaches the client alone**: its drive may
  DMA into its GPU's BAR. The server has no GPU to point at.
- **No P4, and nothing in CI boots it.** `Gen Compose Check` renders it.

**`test` needs no switch**, unlike the xio flavor's `--xio-test`: testing
storage is what this flavor is for. `quick_start._STORAGE_PLAYBOOK` is
`vm-storage.yml`; it is not in `_RDMA_TEST_PLAYBOOKS`, so the default
flavor's optional tests are refused here and the ernic byte counter is not
asked. A run has to leave a `storage: ` line in
`<artifacts>/storage-<client>.md` for each client (`_storage_recorded`, and
the count of `client` in `<vm-roles>`), or it is not a pass.

**`vm-storage.yml` is four plays.**

1. `fleet`: requires at least one guest in each of the inventory groups
   `fleet_client` and `fleet_server`, which the generator writes from
   `<vm-roles>`.
2. `fleet_client`: the GPU firmware from the live rocjitsu and the amdgpu
   probe, as `vm-xio.yml` does for its guest.
3. `fleet_server`: `storage_setup` `tasks_from: server`.
4. `fleet_client`, `serial: 1`: `hipobject_setup`, then `storage_setup`
   `tasks_from: client` and `tasks_from: tests`, then the result written to
   the controller, `storage-<client>.md`, **before** it is asserted. One
   client at a time and each against the first server, because the tests
   write the server's namespaces raw. More than one of either has not been
   run.

**The server** (`roles/storage_setup/tasks/server.yml`):

- `storage-drives.sh` lists the guest's own drives: namespace 1 of each
  controller on the `pcie` transport that has a block device, **in the
  order of the number each controller's serial ends in**, not of the
  kernel's instance numbers. The kernel numbers controllers in probe
  order, which changed between two boots of the server: the export's
  drive was `nvme8n1` on one and another file on the next, and the role
  made a new filesystem. `run-vm` cuts a long name from the front to fit a
  serial, so only the number at the end is compared.
- `storage-nvmet-target.sh` makes the kernel's NVMe-oF target through
  configfs: one subsystem, `nqn.2026-11.io.qemu-tool:storage`, with the
  first `storage_setup_nvmet_drives` (8) drives as namespaces 1 up, on one
  RDMA port at the guest's mesh address, 4420. Not `nvmet-test`, which is
  the name of the target inside a NIC. It finds a target that is already
  as asked and refuses one that is not, since a host may be connected.
- The next drive gets ext4 and is the NFS export, `/srv/storage-nfs`.
  **`mkfs.ext4 -T largefile4` and `mount -o noinit_itable`, both on
  purpose**: ext4's defaults on 8 TiB are tens of gigabytes of inode
  tables, zeroed in the background into a sparse file on the host. That
  figure is arithmetic (65536 block groups of 2 MiB of inode table each),
  not something run. The mkfs took about a minute.
- NFS over RDMA is `/etc/nfs.conf.d/storage-rdma.conf` (`rdma=y`,
  `rdma-port=20049`), `rpcrdma` loaded, and an export to
  `192.168.100.0/24` in `/etc/exports.d`.
- Nothing is persisted: no fstab entry, no target service. A guest that
  restarts is put back by the next `test`.

**The client** (`client.yml`): `nvme-fabrics`, `nvme-rdma` and `rpcrdma`;
the NVMe-oF controller in its NIC; an address on the S3 NIC; `nvme connect
-t rdma` to the server's target; `mount -t nfs4 -o
rdma,port=20049,vers=4.2`. `storage-namespaces.sh` finds a subsystem's
block namespaces.

**The tests** (`tests.yml`): one script a path, each printing one line,
`storage <name>: ok ...` or `storage <name>: FAIL: ...`. Every test runs
whether or not the one before it passed; the play fails at the end.

| Test | What it does |
|---|---|
| `local-nvme` | `storage-test-lba.sh`: 16 MiB of random data to the client's own drive through `O_DIRECT`, read back, compared by digest |
| `nic-nvmeof-lba` | the same on the block namespace of the controller inside the NIC |
| `nic-nvmeof-kv` | `storage-test-kv.sh`: Store, Retrieve, Exist and Delete of one key in that controller's Key Value namespace, with `nvme io-passthru` on its generic device |
| `pcie-spdk-kv` | the same script on the SPDK NVMe controller on PCIe: its one namespace, `kv:mem`, NSID 1. `storage-kv-device.sh` finds the controller by its serial, `STORAGE-KV` |
| `server-nvmeof-first`, `-last` | the same block test on NSID 1 and NSID 8 of the server's target |
| `nfs-rdma` | the mount is `proto=rdma`; then `storage-test-file.sh`: a 32 MiB file written, the page cache dropped, read back and compared |
| `s3-http` | `curl` lists the bucket |
| `hipfile-local-nvme`, `hipfile-server-nvmeof`, `hipfile-nfs-rdma` | `storage-test-hipfile.sh`: a 32 MiB file read into GPU memory through hipFile and checked, from each of three filesystems; see below |
| `hipobject-s3-host`, `-gpu` | `storage-test-hipobject.sh`: `minio-getput-rdma` puts 1 MiB to the store and gets it back, from host memory and from GPU memory, as the login user |

- **hipObject's exit status is not the answer.** The program exits 0 when
  it fell back to plain HTTP. The script requires its `Data integrity
  check passed` line and, from its `hipobj-stats:` line, at least one PUT
  and one GET over RDMA and none over HTTP. It sets `HIPOBJ_NIC_HINT`:
  without it hipObject walks the GPU's topology for a NIC, which an
  emulated guest does not have.
- **The block tests refuse a device that is mounted**, since they write it
  raw.
- **Three hipFile tests, added at the owner's request the same day**:
  `hipfile-local-nvme`, `hipfile-server-nvmeof` and `hipfile-nfs-rdma`.
  `storage-test-hipfile.sh` runs the GEMM bench
  (`rocjitsu_setup/files/gemm-hipfile-bench.hip`, compiled in the guest
  with `hipcc -O2`), which writes a 32 MiB payload in a directory, reads it
  into a GPU buffer through hipFile and compares a GEMM over it with the
  host's. The directories are ext4 on the client's own drive, ext4 on the
  **second** namespace of the server's target (the raw tests write the
  first and the last), and a directory on the NFS mount. Both filesystems
  are made with `-T largefile4` and mounted `noinit_itable`, and unmounted
  in an `always` section.
  - **Each read has to take hipFile's direct path (AIS), and fails when it
    does not.** The owner's correction of 2026-11-26: hipFile falls back,
    silently, to reading into a bounce buffer in host memory and copying
    to the GPU, and a fallback verifies just as well, so "verified" alone
    says nothing about the path. The script therefore runs the bench with
    `HIPFILE_ALLOW_COMPAT_MODE=false`, last in its environment so a caller
    cannot turn it back on, and requires the bench's `compat_allowed=no`
    line, so a bench that ignored the variable is not a pass either.
  - **`HIPFILE_UNSUPPORTED_FILE_SYSTEMS=true` is what gives NFS the direct
    path.** hipFile takes the direct path for ext4 with ordered journaling
    and XFS, and refuses any other filesystem unless that variable is
    true. Seen on the client with the fallback refused: without it the NFS
    read failed, `warm hipFileRead block 0 returned -5030 of 1048576`,
    exit 2; with it, it passed. The first version of this test allowed the
    fallback and so passed without the variable, at half the rate
    (95.0 against 196.7 MB/s): that was the bounce buffer.
  - **The bench was changed to allow this.** `gemm-hipfile-bench.hip`
    refused to run with `HIPFILE_ALLOW_COMPAT_MODE` set false ("unset it or
    set it to true"). It now leaves a caller's value alone, prints
    `compat_allowed=yes|no`, and with the fallback refused does not retry
    an open without `O_DIRECT`. Unset, it still sets the variable true
    itself, so the daily report and `quick-start --hipfile-test` behave as
    they did; neither was rerun.
  - Not used, and why: hipFile's `ais-stats` tool and `HIPFILE_STATS_LEVEL`
    are in the guest (`/opt/rocm/core-10.2/bin/ais-stats`), and so is
    `hsa-snoop`. A counter read after the fact has to be matched to the
    process and the read; a read that fails is simpler to trust. The
    amdgpu line `AIS: registered 1024MB device memory` was in the client's
    dmesg.
  - The read is run under `timeout` (240 s), because a hipFile direct read
    from a target that is not a local NVMe has hung a guest for good (known
    issue 15). None hung here.
- No SDXI test: `/dev/sdxi0` was seen in both guests and nothing copies
  through it here.
- **hipObject's two tests are not held to a direct path the way hipFile's
  are.** They require every PUT and GET over RDMA and none over HTTP, from
  hipObject's own counters. Whether the `gpu` buffer was registered as a
  dma-buf or staged through host memory (hipObject has a "host-staged
  fallback" for registration) is not asked.

**`hipobject_setup`** builds hipObject at `develop`,
`eeb1eb938b7b6d9c3818a408d5390e4c3436a69f`, with the pin, fetch script and
stamp (`/etc/hipobject.json`) of `rocm_xio_setup`. CMake with Ninja:
`-DHIPOBJ_IONIC=ON -DHIPOBJ_BNXT=OFF -DHIPOBJ_MINIO_CLIENT=ON
-DBUILD_TESTING=OFF`, installed under `/opt/hipobject`, on no PATH, with
`minio-getput-rdma` copied into its `bin/`: hipObject builds that program
and does not install it.

- **It installs no rdma-core development package**, and must not: a golden
  guest has one rdma-core to build against. hipObject loads libibverbs
  with `dlopen`. hipObject's own Ansible playbook runs
  `sbates130272.batesste.rdma_setup`, which installs `libibverbs-dev`;
  that is why this is a role of our own.
- **The configure step fetches five more repositories from GitHub**
  (minio-cpp, curlpp, inih, nlohmann_json, pugixml), at tags or commits
  hipObject's CMake names. None is pinned here.
- It is after boot and not baked, by the owner's decision of 2026-11-25:
  the fleets' image does not have to move for the flavor to run.
- **The pin moved on 2026-12-01**, from `612d86f`, because the storage
  lane failed on main after #264 (run 46782515828): `develop` had moved,
  the fetch refused it ("The ref has moved ... Nothing was built") and no
  storage test ran. The one commit between the two changes a CodeQL
  workflow file and nothing that is built. The fetch script, run on the
  dev host, takes the new pin and refuses the old one. The storage flavor
  was not rerun there: its two guests want 16 GiB the host did not have
  free. The lane's next run is the proof.
- Until 2026-12-08 the role fetched `develop` by name and this lane went
  red on any push there (2026-12-01, and again on 2026-12-07). The default
  ref is now the commit, so it does not; see "perftest with ROCm memory
  support".
- The pin is the role's default alone. There is no `<hipobject-ref>`
  element; `-e hipobject_setup_ref=... -e hipobject_setup_commit=...`
  through `ANSIBLE_EXTRA_ARGS` is not wired either. Moving the pin is the
  two defaults, with the comment that ends the commit's line.

**Run on the dev host, 2026-11-26**, by hand, from this worktree, which was
uncommitted: scratch `--stack-dir`, `--key-dir` and `--images`, guests of
`20261119.g2aea67d` sized by `quick-start` to 8 vCPU and 8192 MiB each,
the fork pair, guest SSH on 2522 and 2523, Grafana moved to 3003.
`AMD_CERT` was set, so the playbook installed the corporate CA into the
scratch overlays. Docker 29.1.3 on WSL2. The guests of these first runs
were named `storage-1` and `storage-2`: `<vm-roles>` and the names it gives
came later the same day, with the three hipFile tests.

| Step | Result |
|---|---|
| `quick-start --flavor storage --clean-overlays all`, from new overlays and no drives | exit 0 in 7 m 39 s; `storage-1` ok=76 changed=26 failed=0, `storage-2` ok=25 changed=12 failed=0; `storage: pass, 9 of 9 tests passed, storage-1 to storage-2` |
| `test` again | exit 0 in 48 s; ok=66 and ok=24, failed=0; 9 of 9; hipObject `already built` |
| the server, before any playbook | 24 `QEMU NVMe Ctrl` drives of 8T, 24 controllers in `lspci`, `rocm-ernic0` at `192.168.100.14`, one HCA, `/dev/sdxi0`, no `/dev/kfd`, `is-system-running` `running` |
| the client, before any playbook | three HCAs, `rocm-ernic0` to `2` at `.11`, `.12`, `.13`, the GPU at `02:00.0`, SDXI at `05:00.0`, one 8T drive |
| the pinned kernel's config | `CONFIG_NVME_TARGET=m`, `CONFIG_NVME_TARGET_RDMA=m`, `CONFIG_NVME_RDMA=m`, `CONFIG_NFSD=m`, `CONFIG_NFSD_V4=y`, `CONFIG_SUNRPC_XPRT_RDMA=m` |
| the client's view of the server | `nvme connect` logged `new ctrl: NQN "nqn.2026-11.io.qemu-tool:storage", addr 192.168.100.14:4420`; eight 8T namespaces; `/mnt/storage-nfs` mounted `proto=rdma` |
| `qemu-tool list`, `inspect storage-2` | the server's GPU column is `-`, NVMe `emul*24`; `inspect` lists 24 drives at 8.0 TiB |

The nine lines of the clean run, each one run:

```
storage local-nvme: ok, 16 MiB written to /dev/nvme0n1 and read back identical, 394.1 MiB/s
storage nic-nvmeof-lba: ok, 16 MiB written to /dev/nvme1n1 and read back identical, 488.7 MiB/s
storage nic-nvmeof-kv: ok, 65536 bytes stored under a key in /dev/ng1n2 nsid 2, retrieved identical and deleted
storage server-nvmeof-first: ok, 16 MiB written to /dev/nvme2n2 and read back identical, 142.1 MiB/s
storage server-nvmeof-last: ok, 16 MiB written to /dev/nvme2n8 and read back identical, 139.6 MiB/s
storage nfs-rdma: ok, 32 MiB written to /mnt/storage-nfs (nfs4) and read back identical, 121.5 MiB/s
storage s3-http: ok, http://192.168.201.1:9000/hipobj-test/ lists the bucket
storage hipobject-s3-host: ok, 1048576 bytes put and got over RDMA on rocm-rdma-ernic1 (nogpu buffer), verified; hipobj-stats: rdma_put=1 rdma_get=1 http_put=0 http_get=0 rdma_bytes=2097152 http_bytes=0
storage hipobject-s3-gpu: ok, 1048576 bytes put and got over RDMA on rocm-rdma-ernic1 (gpu buffer), verified; hipobj-stats: rdma_put=1 rdma_get=1 http_put=0 http_get=0 rdma_bytes=2097152 http_bytes=0
```

The rates are a 16 or 32 MiB write and read timed together, once. They say
the path works, and are not benchmarks.

**What the runs before that one found**, each fixed and then seen passing:

- `/etc/exports.d` does not exist on the image; the role makes it.
- **The NFS package starts the server when it is installed**, before the
  RDMA settings are written, so "the settings did not change" on a rerun
  did not mean the running server had them: `/proc/fs/nfsd/portlist` read
  `tcp 2049` alone. The role asks the portlist and restarts the server
  when `rdma 20049` is not in it.
- `exportfs -v` puts a long path on a line of its own, so a match for the
  path followed by white space failed on a good export. The check reads
  `exportfs -s`.
- **The kernel's target is multipath-capable, and its namespaces hang off
  the subsystem.** `/sys/class/nvme/nvme2/` held only `nvme2c2n1` to `n8`,
  path devices with no node in `/dev`; the disks were `nvme2n1` to `n8`
  under `nvme-subsys2`. The first lookup walked the controller, as
  `rocm_xio_setup`'s does for the target in a NIC (which is not
  multipath, so that one is right), and found nothing.
  `storage-namespaces.sh` goes by `/sys/block/nvme*/device/subsysnqn`,
  which reads the same either way.
- **By NSID, not by name**: on the clean run NSID 1 of the server's target
  was `/dev/nvme2n2`.

**After the names, roles, hipFile tests and statistics were added**, the
same day and host: `all` from new overlays exited 0, ok=84 and ok=23,
`storage: pass, 12 of 12 tests passed, storage-client-1 to
storage-server-1`, and a second `test` passed 12 of 12. The three new
lines of the first:

```
storage hipfile-local-nvme: ok, 33554432 bytes read from /mnt/storage-hipfile-local (ext4) into GPU memory through hipFile and verified, 718.4 MB/s, compat_requested=self buf_registered=yes
storage hipfile-server-nvmeof: ok, 33554432 bytes read from /mnt/storage-hipfile-nvmeof (ext4) into GPU memory through hipFile and verified, 170.3 MB/s, compat_requested=self buf_registered=yes
storage hipfile-nfs-rdma: ok, 33554432 bytes read from /mnt/storage-nfs/hipfile (nfs4) into GPU memory through hipFile and verified, 198.7 MB/s, compat_requested=self buf_registered=yes
```

**After the SPDK controller and the refused fallback**, the same day: a
`test` on a stack recreated with the controller passed, `storage: pass, 13
of 13 tests passed`. The lines that were new or changed:

```
storage pcie-spdk-kv: ok, 65536 bytes stored under a key in /dev/ng0n1 nsid 1, retrieved identical and deleted
storage hipfile-local-nvme: ok, 33554432 bytes read from /mnt/storage-hipfile-local (ext4) into GPU memory through hipFile's direct path (fallback refused) and verified, 793.5 MB/s
storage hipfile-server-nvmeof: ok, 33554432 bytes read from /mnt/storage-hipfile-nvmeof (ext4) into GPU memory through hipFile's direct path (fallback refused) and verified, 157.5 MB/s
storage hipfile-nfs-rdma: ok, 33554432 bytes read from /mnt/storage-nfs/hipfile (nfs4) into GPU memory through hipFile's direct path (fallback refused) and verified, 174.3 MB/s
```

Two faults in the test tasks were found on the way, and each has a test:

- **A folded scalar keeps the line break after a more-indented line.** The
  SPDK test's `cmd: >-` had the NSID on a line of its own after a wrapped
  expression, so the script got two arguments and `1` was run as a
  command: exit 127, no result line. The NSID is on the expression's
  closing line now.
- **A test that failed with no line was not shown, and the summary said
  "12 of 12 tests passed" beside `FAIL`.** The script module runs on a
  terminal, so a script's stderr arrives in its stdout; the collector
  took `ok` lines from one stream and `FAIL` lines from the other. It
  reads both now, and the count is of the tests that ran
  (`storage_setup_ran_count`), not of the lines they left.

**NFS statistics need no exporter of their own.** node_exporter is in the
image and the `fleet-node` job scrapes it. Read off the live guests:

- the server exported 90 `node_nfsd_*` series, and
  `count(node_nfsd_requests_total)` answered 74 in Prometheus;
- the client exported 105 `node_nfs_*` series;
- the per-mount collector is off by default. `storage_setup`'s client tasks
  rewrite the `ARGS=` line of `/etc/default/prometheus-node-exporter` to
  add `--collector.mountstats` beside the textfile directory the image's
  line names, restart the service and require a `node_mountstats_nfs_`
  series. The client then exported 613, among them
  `node_mountstats_nfs_transport_connect_total{...,protocol="rdma"} 1`.
  `storage_setup_mountstats: false` leaves the line alone.
- No Grafana panel reads any of it, and there is no NVMe-oF target
  exporter: nothing reports `nvmet` statistics.

**The lane is `qemu-minimal-report-for-storage.yml`**: on pushes to main
that touch the stack, daily, and by dispatch; never on a pull request.
`quick-start --flavor storage up` and `test` in the fleet's QEMU image,
with `--in-network`, then `scripts/storage-report.py`, which reads every
`storage-<client>.md` and writes `storage-report.md` and one
`badge-storage-*.json` for each tracked rate of the first client. A badge
is written only for a test that passed and reported a rate. Two artifacts,
`report-storage` and `perf-storage`; publish-pages fetches the second by
name, `METRICS` in `render-site-perf.py` has the five (`storage-nic-nvmeof`,
`storage-nvmeof`, `storage-nfs`, `storage-hipfile-nvmeof`,
`storage-hipfile-nfs`), and the README has an endpoint badge for each and a
status badge for the lane. `TheLane` and `TheReport` in
`tests/test_storage_flavor.py` hold the names together. **The lane has
run once and failed, on the merge of PR #259** (run 45907872513): it
installed the collections as root, into a HOME the playbook, which runs as
uid 1000, never reads, so `vm-storage.yml` stopped at its first
`community.general.modprobe` task, on the server, before any test ran.
Both guests had booted and the GPU play had passed. The install now runs
as the playbook's user, and a test holds that. The golden report lane
installs the same way and gets away with it because `vm-quickstart.yml`
uses no module from a collection. **The run after that fix passed**, on the
merge of PR #260 (run 45911639057, 17 minutes): 13 of 13 tests, with the
guests at the 4 vCPU floor on a 4-core runner, two to one oversubscribed.
Its five tracked rates: NVMe-oF in the NIC 144 MB/s, NVMe-oF over RDMA to
the server 87.8 MB/s, NFS over RDMA 49 MB/s, hipFile from the server's
NVMe-oF 194 MB/s and hipFile from NFS over RDMA 153 MB/s. That is one run.
The rates are one small transfer each and will move between runs: a red
badge there is noise before it is a regression.

**Since 2026-12-17 the storage lane drives its stack through
`sbates130272/qemu-tool-action@v2.5.0`**, as the xio lane does (see "The xio
tests and the test-xio lane"): `up` with `qemu-tool-source: ./qemu`,
`flavor: storage`, `stack-name: storage`, `run-as: 1000`, `gpu: false` and
`metrics: true`, then `operation: test`. `metrics: true` because the
exporter check asks `storage-prometheus-1`; the stack name keeps that and
`storage-qemu-N-1` as the container names. The lane runs on push to main,
daily and by dispatch and **not on a pull request**, so a change to it is
tried by dispatching it from the branch. Read from the action's source and
not run: the first run of this form is the proof.

**Not run**: any lane, and the flavor on any other host; guests at the
fleet file's 4 vCPU; a hipObject object larger than 1 MiB (known issue 18's
16 MiB limit is the mesh's, and the S3 NIC is not on the mesh; untried
either way); fio or any sustained I/O; more than eight namespaces through
the target, so `storage_setup_nvmet_drives` at 23 is untried; the 15
drives the server neither serves nor exports, beyond their being listed;
a server guest restarted between `test` runs; `ansible-lint` in CI on the
two roles (locally they report only the `schema[meta]` finding for `noble`
that this host reports for every role); `storage-nvmet-target.sh`,
`storage-drives.sh`, `storage-test-lba.sh` and `storage-test-file.sh`
anywhere but on those guests, since they need root and block devices and
have no unit test; a `.deb` or wheel build with the new stack in it; and
nobody has looked at Grafana for this stack.

## `qemu-tool check`

One command that asks every host question the stacks depend on and prints a
line per answer: tools on PATH, the Docker daemon and your access to it, KVM
(the ioctl, not the node), `/dev/net/tun`, the uid the containers will run as,
which fleet XML is in force and whether each layer is valid (`FAIL`, one line
per problem, naming file and element), the vCPU budget against `nproc`, and whether
`<vm-images-dir>` has room and is owned by you. (`Gen Compose Check` greps
its output for `FAIL.*floor`, so keep the word in the `<vm-vcpus> floor`
label.) Read-only, no `sudo`, writes
nothing — safe on a host nobody has committed to yet.

`FAIL` sets exit 1; `warn` does not. That split is deliberate and worth
keeping: a checker that failed on a merely tight host would get disabled in
whatever runs it, and then catch nothing.

**It is the same code `quick-start` runs in its preflight, not a copy.**
`quick_start` imports `kvm_usable`, `docker_compose_ok` and `free_gb` from
`check_system`, and `tests/test_check_system.py` asserts *identity* (`assertIs`)  
rather than equality, so a second copy that happens to agree today still fails
the test. This repo has been bitten by a documented path and its CI equivalent
drifting apart — it is why `report-for-vm-rocm-golden` runs `qemu-tool quick-start`
itself rather than a reimplementation of its steps.

The one thing deliberately **not** shared is the tool list.
`quick_start._TOOL_HINTS` requires oras, ansible-playbook and ssh outright,
because the quickstart pulls a published qcow2, provisions the guests and
reaches them. `check_system` treats those as optional, because a host that
only runs `qemu-tool compose` against an image it already has needs none of
them and failing it would be wrong. Two lists because there are two
requirements; there is a test pinning that too, so nobody "fixes" it.

## A fresh host, and the PyPI install

**The documented install is from PyPI with uv, on a base Ubuntu 26.04
host**, since 2026-12-04, by the owner's decision: the README's Quick
Start, `docs/index.md`, `docs/quick-start/install.md` and the package's
PyPI page. A checkout install (`uv tool install -e ./qemu`) is the second
path, for working on the tool. `getting-started-2026-12-04.md` at the top
level is the record of the run the steps come from.

```bash
sudo apt-get install -y docker.io docker-compose-v2 qemu-utils oras
sudo usermod -aG kvm,docker "$USER"      # then log out and back in
curl -LsSf https://astral.sh/uv/install.sh | sh
uv tool install qemu-tool
uv tool install --with-executables-from ansible-core ansible
qemu-tool check
qemu-tool quick-start
git clone --depth 1 --branch v<version> https://github.com/sbates130272/qemu-minimal.git
qemu-tool quick-start --repo-root qemu-minimal test
```

**Run once, by hand, on 2026-12-04**: a new EC2 `m8i.2xlarge` in us-west-2
(8 vCPU, 32 GiB, Intel Xeon 6975P-C, nested virtualization turned on at
launch with `--cpu-options NestedVirtualization=enabled`), Canonical's
Ubuntu 26.04.1 AMI, a 120 GB disk, qemu-tool 3.0.0 from PyPI.

| Step | Result |
|---|---|
| `qemu-tool check` on the base image | 2 failures (`docker` not found, `/dev/kvm` Permission denied) and warnings for `oras`, `ansible-playbook`, `qemu-img` and no settings file |
| the same after the apt, group and uv steps | no blocking problem, the settings warning alone |
| `quick-start --yes` | exit 0 in 3 m 53 s, pulls included; guests of `20261119.g2aea67d` sized 4 vCPU and 8192 MiB; stack, key and images under `~/.local/state` and `~/.local/share`, with no root |
| the same, no checkout | "no checkout found, so the guests are up but not configured and no test ran" |
| `quick-start --yes --repo-root <clone of v3.0.0> test` | exit 0 in 1 m 14 s; ok=74 and ok=70, failed=0; `ib_send_bw` 1336.11 MiB/s; ernic 1 moved 65,536,000 bytes; NVMe write 49.0, read 486.0 and 515.0 MiB/s |
| the guests afterwards | `AuthenticAMD` family 23 on a `GenuineIntel` host, `amdgpu-probe --status` `loaded`, `is-system-running` `running` |

- **That is the first run on an Intel host**, and all it shows of "The
  guest is an AMD machine" is that the stated vendor reached the guests and
  the default tests pass there. `scripts/check-guest-cpu.sh` was not run,
  no dmesg was read, and no optional test ran.
- **No Ansible collection was installed** and the default test passed.
  The storage flavor and a bake still need them.
- **`oras` 1.3.0, Ubuntu 26.04's package, pulled the image and its keypair.**
  The "1.3.4 or later" in the README and in `quick_start._TOOL_HINTS` was
  not a requirement and is gone; `fetch_key` already reads both spellings
  of the referrers list.
- **Guest SSH came up on 2224 and 2225, not 2222 and 2223**, on a host
  where nothing was known to hold those ports. Not explained: the instance
  was terminated before anyone looked.
- **`2 x 9216m does not fit /dev/shm`** was printed on the 32 GiB host and
  the guests ran; see the `/dev/shm` note under "The stacks".
- Not run: `quick-start down`, any other flavor, any optional test.

**What `qemu-tool check` gained from that run.** It had caught both blocking
problems; its advice was what was wrong.

- A new line under Settings, `checkout for the playbooks`
  (`check_system._check_checkout`): `ok` with the path, or `warn` with
  `checkout_hint()`, the `git clone --branch v<version>` and `--repo-root`
  to use. A warning, since every flavor boots without one.
  `check_system.find_checkout` is the lookup, and `quick_start._repo_root`
  calls it: one implementation, as for the KVM check. `quick-start`'s "no
  checkout" note prints the same hint.
- The hints name packages: `docker.io docker-compose-v2`, `apt install
  oras`, `docker-compose-v2` for a missing plugin; Ansible is `uv tool
  install --with-executables-from ansible-core ansible` and no hint names
  Ansible Galaxy; a `/dev/kvm` failure gives the `usermod` line and names
  nested virtualisation; the missing-settings hint no longer names a
  checkout path.
- `TestFreshHost` in `tests/test_check_system.py` holds those.
- Not checked by it, on purpose: the images directory when no settings
  file names one (`quick-start` falls back and says so), and `/dev/shm`
  against a fleet nobody named.

**The lane is `qemu-minimal-getting-started-pypi.yml`**, nightly and by
dispatch, never on a pull request: nothing in one changes what PyPI
serves. It runs on `ubuntu-26.04` with no job container, as the runner's
user, and is the one lane that tests the released package against the
released guest image. Each step after the group change runs in a new login
session (`sudo -iu "$USER"`), which is the "log out and back in". It
clones the tag of the version it installed, so a release whose tag was
never pushed fails here.

- A runner is not a base image: Docker is preinstalled from Docker's own
  packages, so the job installs `docker.io` and `docker-compose-v2` only
  when `docker compose` is missing and prints a notice otherwise; Ansible
  is preinstalled through pipx and the job installs it with uv all the
  same, with `~/.local/bin` first on `PATH`.
- It frees disk first, and two guests on a 4-core runner are two to one
  oversubscribed, as in the daily report lane.
- Until a release with the new check line is on PyPI, its `qemu-tool
  check` step runs 3.0.0's.
- **It has not run.** The YAML parses; `actionlint` is not on the dev
  host. Whether a hosted runner's `/dev/kvm` opens for the runner's user
  after the group change, and whether `sudo -iu` there behaves as on a
  plain host, are unseen.

## GPU BARs, and rocjitsu's VRAM aperture

`qemu-tool inspect` reports each GPU's PCIe BARs under its row:

```
GPU:       gfx1250 (emulated, rocjitsu-1.sock)
             BAR0 256 GiB (64-bit prefetchable)
             BAR2 2 MiB (64-bit prefetchable)
GPU:       gfx908 (passthrough, 63:00.0)
             BAR0 32 GiB (64-bit prefetchable)
             BAR2 2 MiB (64-bit prefetchable)
             BAR5 512 KiB (32-bit)
```

Two sources, because there is no single one. A **passthrough** GPU's BARs come
off the host's own sysfs and need no agent. An **emulated** one's come from the
guest, reached through the KFD node's `location_id` — KFD packs the PCI address
as `(bus << 8) | (device << 3) | function` with `domain` separate, verified
against real hardware (`location_id 25344` = `0x6300` = `0000:63:00.0`, and
that device is there). Deriving it is necessary because the guest agent has no
readdir, so `/sys/bus/pci/devices` cannot be walked. rocjitsu's own config is
not an option: it lives inside the server's container, where `inspect` cannot
reach it.

Three things about a sysfs `resource` file are easy to get wrong and all three
are silent — `tests/test_inspect_devices.py::Bars` pins each, against a
verbatim MI100 fixture. Bounds are **inclusive**, so size is `end - start + 1`;
off by one reports every BAR one byte under a power of two, which looks
precise. A 64-bit BAR occupies **two** slots with the upper reading as zeros,
so anything inferring the index from position misnumbers every BAR after the
first 64-bit one. And only the **first six** lines are BARs; the rest are the
expansion ROM and bridge windows.

**Enabling the large BAR on rocjitsu, for P2P DMA.** It is a config-file field,
not a CLI flag — `rocjitsu --help` has no knob for it. From the shipped schema
(`/usr/local/share/rocjitsu/schemas/simulation_config.fbs`):

```
vram_aperture_bytes: uint64 = 0; // 0 = an implementation-chosen window, <= 256 MiB.
doorbell_aperture_bytes: uint64 = 2097152;
register_aperture_bytes: uint64 = 524288;
```

**The pinned rocjitsu image already serves the large BAR.** Read out of
`...-rocm-rocjitsu:20261112.gdca6903-rocjitsu.50be05a` on 2026-11-18:
`gfx1250_mi455x.json`, in `configs/` beside the schema, has
`vram_aperture_bytes: 274877906944`, 256 GiB, and `local_mem_size:
463856467968`. A guest of the default stack sees BAR0 as 256 GiB, and on
the fork QEMU the NIC's server maps it as one 262144 MiB
`/memfd:rocjitsu-vram` region. This section used to say the config shipped
`268435456`, 256 MiB, the small-BAR ceiling; that was an older image, and
the example above showed that BAR. The 2 MiB doorbell BAR is the "2 MiB
second BAR not mapped at all" of `.artifacts/vfio-user-p2p-dma.md`. For a
config of your own, set the field to the largest power of two **≤
`local_mem_size`**; for that `local_mem_size` (~432 GiB) it is **256 GiB**,
which is what ships.

Measured against the real binary rather than inferred, by serving each value
on a vfio-user socket:

| `vram_aperture_bytes` | rocjitsu |
|---|---|
| 128 GiB | clean, serves |
| 256 GiB | clean, serves |
| 512 GiB | `warn: the video memory aperture is larger than the memory itself` |
| 300 GiB | `warn: the video memory aperture is ... not a power of two` |

Both are warnings, not refusals — it still serves — so a wrong value here is
the quiet kind. Two things have to travel with large BARs. The 64-bit PCI
hole must cover them: one 256 GiB BAR a guest fits the machine default, which
is how `rocm-golden.xml` runs; `helios-tray.xml` and `mi355x-server.xml`, with
four and eight, set `<vm-pci-hole64-size>` and `<vm-cpu-phys-bits>` (`512G` is
the ceiling at the default phys-bits, see the MI355X README). And vfio-user
P2P DMA needs the fork QEMU image (issue 15), which all four fleet files pin.

The emulated NVMe reaching that BAR is a separate switch: `<vm-nvme-vram>`
in a fleet file, `--nvme-vram-dev` on `run-vm`, fork QEMU only. "The
stacks" describes the element and issue 15 what it measured.

## `qemu-tool list` where /proc does not hold the guests

**`list` finds QEMU in `/proc`, and under Docker Desktop the guests are not
in it.** Docker Desktop keeps its engine in a VM of its own (on Windows, a
`docker-desktop` WSL distro beside the one a shell runs in). `docker` reaches
it over a forwarded socket, published ports are forwarded too, and the
containers' processes are in a PID namespace the shell is not in. Until
2026-12-30 a healthy stack there listed as "No QEMU VMs running", and
everything that starts from `list_vms.collect()` followed it:

- `inspect` and `ssh` found no guest by name;
- `qcow` took every guest for stopped;
- **`down` and `quick-start down` found no guest to power off**, so compose
  stopped the containers at once and every teardown was a hard kill.

**The fix is `_via_containers()` in `list_vms.py`**, called by `collect()`
after the `/proc` walk. Three steps, each there because the one before is
not enough:

| Step | What | Why |
|---|---|---|
| `_in_this_proc(cid)` | Is the container's first process, by the PID the engine gives it (`.State.Pid`), in this `/proc` with the container's id in its cgroup? | The answer costs no subprocess: the PID and PID mode ride on the `docker inspect` `_container_addresses` already makes. A PID alone is not enough: the same number is some other process in another namespace |
| `_engine_qemu_pids(cid)` | `docker top` on each container out of view; which have a `qemu-system-*` | The engine runs `ps` itself, so no unrelated container is entered |
| `_container_qemu(cid)` | `docker exec <cid> python3 -I -c` of `_VIA_SCRIPT`, which walks the container's own `/proc` | `docker top` cannot give the command line: `ps` joins the words with spaces, and a `-device` for a vfio-user device is JSON with spaces in it |

What a change here has to keep true; `tests/test_list_via_containers.py`
has a test for each, and fifteen deliberate breakages of `list_vms.py` each
turned it red (run from a scratch copy):

- **A host that sees its containers makes no extra subprocess** and lists
  what it listed before. The fallback is for containers out of view only.
- **A guest found through its container has `"pid": None`**, and
  `container_pid` holds its PID inside the container (`None` on every other
  record). The table prints `-`.
- **Nothing may look a container's PID up in this `/proc`.** It is usually 1.
  `_describe(..., via=...)` takes the container, owner and uptime from what
  the container reported. `list_vms.argv_of(vm)` is the one way to a
  record's command line, and `inspect._vm_argv` takes the record, not a PID.
  A consumer that does read `/proc/<pid>` with `None` gets an `OSError` it
  already handles, which is why the field is `None` and not the container's
  number.
- **No guest twice, and a PID number alone never decides it.** A container
  can look out of view and still be in this `/proc`, two ways:
  - **the engine's PIDs are ours and the cgroup carries no container id**
    (rootless with no delegation). The walk has the QEMU under the PID
    `docker top` gives it;
  - **`qemu-tool` is itself in the container, which has the engine's
    socket.** That is a CI job container. Its first process is not in its
    own `/proc` under the engine's number, and asked for its QEMUs it
    reports the `/proc` being read. The walk has the QEMU under the PID
    the container gives it.

  So a QEMU a container reports is dropped when the walk has **that very
  command line** under either of those two PIDs. Each half is needed, and
  each has a test: a number alone is some other process in another
  namespace, and a command line alone is shared by two copies of one
  stack. Nothing compares what `ps` printed for the command, which it cuts
  and escapes.

  The first version compared PID numbers only, the engine's against the
  local ones. In a job container those are two numberings, so nothing
  matched and the guest was listed once from `/proc` and once from the
  container: `Smoke Test - x86 noble` failed on PR #294 at "Check the
  reported devices", where `inspect --json NAME` returned two records.
- **A container that shares a PID namespace** (`--pid=host`,
  `--pid=container:...`) reports only the QEMUs in its own cgroup
  (`OWN_ONLY` in the script). A private namespace is not filtered.
- **Order**: by PID, then the ones with none by container name, counted as
  a person counts (`qemu-2` before `qemu-10`).
- The script keeps to what an old `python3` has, and a container with no
  `python3` costs the listing that container and nothing else. Every
  generated stack's qemu container has one: it runs `python3 -m qemu_tool`.

What is weaker for such a guest:

- `list --summary` reports CPU and memory as unavailable. Both come from
  cgroup files, which are in the engine's VM as well.
- `qmp_available` and `ga_available` mean "configured", as they already did
  for any containerised guest read without root.

**The dev host's `qt-local` wrapper** (a `--pid=host` container around the
tool) is no longer needed for `list`, `inspect` or `ssh`.

**Run, 2026-12-30, the dev host (WSL2, Docker Desktop, engine 29.10.1), by hand**,
against the two guests of a running storage stack:

| Command | Result |
|---|---|
| `qemu-tool list` | both guests, PID `-`, in 1.0 s; the row otherwise what `qt-local list` had printed |
| `qemu-tool inspect storage-client-1` | the whole report, headed `(pid 1 in quickstart-storage-qemu-1-1)`, in 1.5 s |
| `qemu-tool ssh storage-server-1 -- hostname` | `storage-server-1` |
| `qemu-tool list --summary` | counts both guests; CPU and memory `unavailable` |
| `qemu-tool down --all --yes` | asked both guests to power off. `storage-server-1` did; `storage-client-1` had not after the 120 s wait and was stopped by compose |

The client's slow shutdown was not looked into. It holds an NFS-over-RDMA
mount and an NVMe-oF connection to the server, which was powering off at
the same moment; that is a guess.

**The job-container case, the same host, 2026-12-31**: `qemu-tool list
--json` in a container of the QEMU image with the Docker socket mounted, its
own PID namespace and a `qemu-system-x86_64` started beside it. The first
version's code listed that guest twice (`pid` 7, and `container_pid` 7 in
the job container); this one lists it once, and beside it the two guests of
a stack running in sibling containers, which no `/proc` walk in a job
container could see.

**Not run**: a live stack on a Linux host with Docker Engine, where the
claim is that nothing changes (held by stand-ins in the tests, and by the
dry-run workflow's `list` steps, which have no `docker`); Docker Desktop on
macOS; rootless Docker; a stack of more than two guests, so the cost of a
`docker top` for every container of a fleet is unmeasured; and an engine
reached with `DOCKER_HOST`, whose guests would now be listed with an SSH
address of `localhost` that is the wrong machine.

## Tearing a stack down

**`qemu-tool down`** gracefully shuts down guests via the QEMU guest agent and,
optionally, tears down the containing stack. With no argument it powers off
every running guest. With a VM name it powers off that guest. With a stack
name (the `STACK` column in `qemu-tool list`) it powers off that stack's guests
then tears it down. With `--all` it powers off everything and tears down every
owned stack. `--dry-run` lists what it would do and the exact commands; `--yes`
skips the teardown confirmation prompt, which never defaults to yes.

Both of its questions are answered from what compose records on each
container, so neither is a guess:

| Question | Answered by |
|---|---|
| Is this a qemu-tool stack? | `com.docker.compose.project.config_files` — the file carries the `gen-compose` provenance header (`# xml-sha256:`). Nothing else counts: not the directory name, not a service name, and not the project name |
| Is it yours? | `.Config.User`, the uid the containers really run as — which is what the `CONTAINER_USER` work put there |

**Do not "simplify" the first to a service-name match.** `qemu-1` is a name
anyone might use, and this command removes containers. Verified: an unrelated
compose project with a service called `qemu-1` is ignored, while a real fleet
beside it is found.

Ownership is *any* container as your uid, not all — a stack legitimately
mixes them, since the stats exporters are pinned to 65534 and
tapsetup/alloy stay root. The limitation worth knowing: a stack started
**before** the containers ran as the caller has every container as root, so a
non-root caller sees it as root's and skips it. That is correct — you cannot
stop them without root — and skipped stacks are listed with the reason rather
than passed over. `sudo qemu-tool down --all` takes everything, which is what
makes it the system-wide form.

**Containers are grouped by project name *and* compose file.** A stack's
project is its directory basename — `rocm-golden` for the committed default
stack, which no longer collides with the many things called `default`, but
any unrelated compose project in a directory of the same name shares it.
Grouped by name
alone, the foreign containers were counted into the fleet, their uid made a
root-era fleet read as yours, and listed first they hid the fleet altogether.
Each container is now judged by its own `config_files` label, and a stack
whose project name some other compose file also uses is torn down **without**
`--remove-orphans`: to compose the other project's containers are this one's
orphans. `--profile "*"` already covers every service in the file.

**A stack started by an older qemu-tool is not found.** One rendered with the
`# env-sha256:` header has no header this version recognises, and the
hand-written stacks' compose files are gone from the install, so a teardown
`-f` would have nothing to read. Use `docker compose -p <project> down`.

The teardown pins the project with an explicit `-p` and rebuilds the
invocation from the recorded `working_dir` and `config_files`, with
`down_all._teardown_env` supplying the interpolation variables through the
environment. The `environment_file` label is still honoured when a running
stack carries one — only a stack an older version started does, since nothing
passes `--env-file` now. That `-p` is the point: the project name is otherwise
derived from the working directory, which is the leading theory for the
41-hour survivors below.


**`qemu-tool compose down` and `stop` enable every profile**, which plain
`docker compose` does not, and say so on stderr. Pass `--profile` (or set
`COMPOSE_PROFILES`) to scope it deliberately; an explicit choice is respected.

**And a teardown that exits 0 while containers in its own project are still
running now warns**, naming them. That check is the useful half, because the
cause is not established. A fleet was found with prometheus, grafana and the
stats exporter alive **41 hours** after a `down --remove-orphans` that
reported success.

The obvious explanation — that profile-gated services are filtered out of
`down` — is **wrong**, and was tested rather than assumed: on compose v5.3.1,
`up --profile metrics` followed by a plain `down`, `down --remove-orphans` or
`stop` removes the gated container every time. So `--profile "*"` is
belt-and-braces; it costs nothing and makes `down` unambiguous, but it is not
the fix for what was seen.

The likeliest remaining candidate is a **project-name mismatch**. Compose
derives the project from the working directory, `compose.run` never passes
`-p`, and the stack-directory discovery order (`--stack-dir`, then
`$QEMU_TOOL_STACK`, then the cwd) can resolve differently between the `up` and
the `down` — in which case the down tears down an *empty* project and reports
success. If this happens again, the thing to capture before cleaning up is
`docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}'` on
a survivor, next to the directory the `down` ran from. That one comparison
settles it.

## Published ports, and who can reach a stack

**Every port a stack publishes is bound to `<publish-bind-addr>`, and the
default is `127.0.0.1`.** The generator writes exactly two kinds of `ports:`
entry, both through `ports.publish_mapping()`:

| Service | Mapping | What it is |
|---|---|---|
| `qemu-N` | `<addr>:<ssh-port-base + N - 1>:2222` | the guest's sshd |
| `grafana` | `<addr>:<grafana-port>:3000` | Grafana, anonymous admin |

Nothing else is published. Prometheus, Loki and the exporters have no host
port, and a `<vm-extra-hostfwd>` rule is a QEMU forward inside the qemu
container, scraped over the stack's own network.

**"This host only" is Docker Engine's doing, from 28.0.0 up.** The compose
mapping is the only host-facing listener, but QEMU's forward listens on the
qemu container's wildcard at a fixed bridge address (`172.31.3.N`), and
what keeps other machines off both is the engine. Its 28.0.0 release notes
list two fixes (moby/moby#49325): "allowing neighbor hosts to connect to
ports mapped on a loopback address", and "allowing remote hosts to connect
directly to a container on its published ports". On an older engine a
machine on the host's own network segment can reach a port published on
`127.0.0.1`. This host runs 29.1.3. `qemu-tool check` has a `docker engine`
line under Docker for it: `ok` from 28.0, `warn` below, `skip` when the
daemon reports no version, never `FAIL`
(`check_system.loopback_publish_is_local`).

**Measured on a running stack**, 2026-11-17, one guest from
`20261117.g481c892` under `quick-start`, which had moved the ports to 2226
and 3003 because Windows held 2222 and 3000:

| Asked | Answer |
|---|---|
| rendered mappings | `"127.0.0.1:2226:2222"`, `"127.0.0.1:3003:3000"` |
| `docker ps` | qemu `127.0.0.1:2226->2222/tcp`, grafana `127.0.0.1:3003->3000/tcp`; loki and prometheus unpublished |
| `ss -ltn` | `127.0.0.1:2226` and `127.0.0.1:3003`, nothing else on those ports; both `docker-proxy` with `-host-ip 127.0.0.1` |
| `nc -z` from the host | open on `127.0.0.1`; refused on the host's other addresses (`10.0.0.107`, `10.255.255.254`, `172.17.0.1`), both ports |
| Grafana `/api/health` | 200 on `127.0.0.1:3003`, no answer on `10.0.0.107:3003` |
| `qemu-tool list`, `inspect`, `ssh`, the inventory | reach the guest on `localhost`/`127.0.0.1` port 2226 |

All from inside WSL. Nothing was tried from another machine or from
Windows.

Until this was fixed (after v2.0.0) the SSH mapping had no address at all,
`"2222:2222"`, which docker publishes on every interface, and
`<publish-bind-addr>` reached Grafana alone and defaulted to `0.0.0.0`.
What that exposed, read off the published image rather than inferred
(`20261117.g80c17f8`, its root filesystem read without booting it, and the
`vm-info.json` of `20261117.g481c892`):

- the key that logs in is published beside the image, as a referrer;
- `vm-info.json` there carries `username: ubuntu` and the account's
  password, which is `<bake-password>`;
- the guest's sshd accepts that password: `gen_vm.py`'s cloud-config has
  `ssh_pwauth: true` and `lock_passwd: false`, so the image holds
  `/etc/ssh/sshd_config.d/50-cloud-init.conf` saying `PasswordAuthentication
  yes`, which sshd reads before the cloud image's own
  `60-cloudimg-settings.conf` saying `no`, and `ubuntu` has a usable hash in
  `/etc/shadow`. No play changes any of it;
- the account has `NOPASSWD` sudo.

So anything but loopback is root in every guest for whoever can reach the
host. `<vm-password>` plays no part: it never reaches a pulled guest.

The same was then asked of a booted `20261117.g481c892` guest, with no
password submitted: `ssh -v` with public keys off stops at `Authentications
that can continue: publickey,password`; `sshd -T` says
`passwordauthentication yes`; `passwd -S ubuntu` says `P`, a usable
password. **The image was what was open; loopback only kept people away
from it.** Every published image up to `20261202.gf268e1c` accepts that
password over SSH, so with one of them a wider `<publish-bind-addr>`, a
stack rendered before the loopback fix and a guest run on the host all
expose that login.

**Closed in the bake since 2026-12-02, and in `20261202.gfa32148`, the
image the fleet files pull.** The
golden slim play sets `image_slim_ssh_password_login: false`, and
`image_slim` then:

- writes `/etc/ssh/sshd_config.d/00-qemu-tool-no-password.conf`
  (`PasswordAuthentication no`, `KbdInteractiveAuthentication no`). sshd
  keeps the first value it reads for a keyword and reads `sshd_config.d`
  in name order, so the file has to sort before cloud-init's
  `50-cloud-init.conf`, which says yes; a test holds the name to that;
- asserts it on `sshd -T`, what sshd will run with, not on the file;
- removes `/var/lib/shim-signed/mok/MOK.priv`, the private half of the key
  DKMS signed the image's modules with (`image_slim_remove_mok_key`, on by
  default). The modules are signed already, no guest enrols the key, and
  DKMS makes another when it next builds, which a kernel-only run does;
  the slim pass at its end removes that one too.

The role's default leaves password login on: a guest `gen-vm` makes for
local use accepts the password its settings name, and `vm-basic.yml` does
not turn it off. `qemu/checks/rocm-golden.sh` asserts both on the booted
image, between its `image security` markers, so an image that takes a
password or carries the key is not published. The account's password is
still in `vm-info.json` and still works on the console; the published key,
which `qemu-tool ssh` finds, is the way in over SSH.

Seen on the dev host, 2026-12-02, on a copy-on-write image of a baked
golden image, the slim play alone rerun: the drop-in written, the assert
passing, the key removed (ok=31 failed=0). That image booted with
`run-vm`: the whole guest check exits 0 with `image security: sshd takes a
key and no password; no module-signing private key`; an SSH login offering
only a password ends `Permission denied (publickey)`; `sshd -T` says
`passwordauthentication no` and `kbdinteractiveauthentication no`;
`MOK.der` is left and `MOK.priv` is gone; `modinfo -F signer amdgpu` still
names the key. The publish run of `20261202.gfa32148` was then the
first full bake with it, and a pulled guest of that image in a stack
refused a password and had no `MOK.priv`; see "`20261202.gfa32148`, the
image the fleet files pull".

The rules that follow:

- **Never write a `ports:` entry without `publish_mapping()`**, and never
  default the address back to a wildcard. `tests/test_publish_bind.py` fails
  a committed stack with a mapping that has no address or a non-loopback
  one, and a shipped fleet file that does not state
  `<publish-bind-addr>127.0.0.1` itself.
- **The element is an address, validated at parse time** (the `addr` kind in
  `fleet_xml.py`): an IPv4 or IPv6 literal, brackets optional and dropped. A
  host name is a problem naming the element, and so is an IPv6 zone
  (`fe80::1%eth0`): Python's `ipaddress` parses one, the render came out as
  `"[fe80::1%eth0]:2222:2222"`, and `docker compose config` then said
  `invalid IP address`. An empty element is the
  default, loopback, never "every interface". IPv6 is written in brackets,
  `"[::1]:2222:2222"`; `docker compose config -q` accepts `::1`, `::`, a
  ULA and a plain IPv4 address in that position (v5.2.0, checked by
  rendering each).
- **The ports are baked into the rendered YAML.** A stack rendered before
  this change publishes on every interface until it is rendered again,
  whatever its fleet file now says. `compose.exposed_ports()` reads the
  rendered file and `qemu-tool compose up` warns, naming the services; it
  does not refuse.
- **What follows the address.** `quick_start._State.published_host` is where
  quick-start waits for and prints its guests (`localhost` for loopback and
  for a wildcard, the address itself otherwise); `--in-network` is
  untouched, since it uses each qemu container's own address and port 2222.
  The generated inventory's `ansible_host` is `ports.reach_address()` of the
  same value. `list_vms` reads the bound address out of docker's Ports
  column into `ssh_host`, and `inspect` and `ssh` use it. `qemu-tool check`
  has a `<publish-bind-addr>` line under Settings: `ok` for loopback, `warn`
  otherwise, never `FAIL`.
- **quick-start's port probe did not change.** `ports.port_bindable()` asks
  the wildcard and loopback. A listener on any address of a port fails the
  wildcard bind, so a port it calls free is free for a loopback publish.

**No CI lane reaches a published port, and none may start to.** Every lane
that boots a stack runs in a job container, where the docker host's loopback
is not the job's own, so a port on `127.0.0.1` is out of reach and a port on
`0.0.0.0` was reachable only by an address no lane used. Each joins the
stack's network instead and uses the qemu container on port 2222:
playbook-test, publish (its second boot), `quickstart-boot`,
`report-for-vm-rocm-golden` (`--in-network`) and the two-guest smoke lane.
The lanes that say `ubuntu@localhost -p 2222` (`ansible-setup-test`,
`smoke-test-qemu-tool`, `report-for-vm-basic`, publish's first boot) run
`run-vm` inside the job container, where the port is QEMU's own forward and
no docker publish is involved. `compose-tests` starts device servers only.

**A guest run on the host: `--ssh-bind-addr`, and a bake on loopback.**
`run-vm` forwards with `hostfwd=tcp:<addr>:<port>-:22`, and `<addr>` is
`VMConfig.ssh_bind_addr`, empty by default: every interface, as before.
Inside a stack that wildcard is required, since docker forwards to the
qemu container's own address, and the generator passes no flag: a stack's
`run-vm` is the one in its container, which may be a release that has no
such option, and a test fails a generated stack that names it.

- `run-vm --ssh-bind-addr 127.0.0.1` keeps a guest on the host to this
  host. An IPv4 literal only (`ports.ssh_bind_address`): the forward is
  SLIRP's, whose rule takes no IPv6 host address.
- **The guest `gen-vm` boots for a playbook is on `127.0.0.1` unless the
  flag says otherwise** (`gen_vm._start_qemu`). That guest accepts the
  password its settings name until the playbook has run, and only Ansible
  on this machine has to reach it. A bake on this host used to listen on
  `0.0.0.0:2226`; with this it was seen listening on `127.0.0.1:2223`.
- `list_vms._HOSTFWD_RE` reads the port with or without an address, so
  `list`, `inspect` and `ssh` find such a guest; seen with `run-vm
  --ssh-bind-addr 127.0.0.1`. `ports.ssh_hostfwd_refused` takes the
  address, since QEMU repeats the rule in its refusal.
- The default for `run-vm` on the host did not change, by choice: it is a
  minor release, and a guest of the next image takes no password.

**WSL2.** The owner reaches Grafana from a Windows browser. Checked on this
host (mirrored networking): a plain listener on WSL's `127.0.0.1` answers
`http://localhost:<port>` and `http://127.0.0.1:<port>` from Windows. A
docker publish on loopback is `docker-proxy` listening the same way
(`userland-proxy` is at its default here; the running stack above showed
it), and NAT mode's `localhostForwarding` is documented to cover a port
bound to localhost. **A Windows browser against a running stack is still
untried**: the stack above was reached from inside WSL only.

## The qemu-tool a stack's containers run

**A stack's containers install nothing, since 2026-12-08.** Each `qemu-N`
service and the stats exporter mount the `qemu_tool` package read-only at
`/opt/qemu-tool/qemu_tool` and run `python3 -m qemu_tool run-vm` (or
`ernic-stats`) with `PYTHONPATH=/opt/qemu-tool`. The owner asked for it
after the drift audit of that day.

**What it replaced.** `gen_compose._pipx_install`: with a checkout mounted
at `/qemu-tool-src` the entrypoint copied `qemu/` and installed it editable
into a venv; with none it ran `pipx install --force qemu-tool`, no version,
five tries. So a stack from a PyPI install, or an `--output-dir` render
whose default mount pointed nowhere, ran whatever PyPI served that day, and
every container start needed PyPI. Much of this file says a stack's
`run-vm` "is the one in its qemu container, which may be a release"; for a
stack rendered from here on it is the tool that starts the stack.

- **`gen_compose._tool_exec(subcommand)`** writes the entrypoint lines and
  `TOOL_VOLUME` the mount, `"${QEMU_TOOL_PKG:-../../qemu-tool}:/opt/qemu-tool/qemu_tool:ro"`.
  The default is the package for `qemu/compose/<stack>/` in a checkout, so
  plain `docker compose up` there still works with the two identity
  variables.
- **The package runs as it is.** Its one dependency, argcomplete, is
  imported only for shell completion. `PYTHONDONTWRITEBYTECODE=1` because
  the mount is read-only. `qemu-tool --version` in a container prints
  `unknown`: there is no distribution metadata, and nothing reads it there.
- **A mount with no package stops the container with a sentence.** Docker
  makes a missing bind source as an empty directory (root-owned, on the
  host), so the entrypoint tests for `__init__.py` first and says to use
  `qemu-tool compose` or set `QEMU_TOOL_PKG`.
- **`compose.tool_package(cfg)`** is the value: the directory of the
  running package (`Path(__file__).resolve().parent`), or
  `<qemu-tool-src>/qemu/qemu-tool` when the fleet names a checkout.
  `interpolation_vars` now takes `None` and still returns `QEMU_TOOL_PKG`,
  so a rendered stack driven with no layers gets it. `down_all` needs
  nothing: the mount has a default and a teardown does not care.
- **`<qemu-tool-src>` changed meaning and default.** It was the checkout
  the containers built from, default `../../..`; it is now empty by
  default, and when set names a checkout whose package is mounted in place
  of the running one. It is for a caller whose own files the docker daemon
  cannot see: the three lanes that stage a checkout under
  `/var/lib/qemu-tool/src` (playbook-test, publish, the two-guest smoke
  test) and the Gen Compose Check overlay set it and did not change.
  `rocm-golden.xml`, `xio.xml` and `storage.xml` lost their
  `<qemu-tool-src>../../..` line, so all five stacks' digests moved and
  were regenerated.
- **`quick-start` copies the package into the stack directory**
  (`<stack>/qemu-tool/qemu_tool`, `_staged_package`) on every render and
  names that copy, because under `--in-network` its own files are inside a
  job container. It needs no checkout for that any more, so an install
  from PyPI stages too. It removes the `<stack>/qemu` an earlier version
  staged. The copy is a snapshot: edit the tool and `up` again to refresh.
- **A stack rendered before this keeps its old entrypoint** until it is
  rendered again, and a 3.1.0 or earlier tool driving a new render supplies
  no `QEMU_TOOL_PKG`: the containers stop with the sentence above.

**Run, 2026-12-08, the dev host.** The unit suite (2939 tests);
`gen-compose --check` on the five stacks; and in the pinned QEMU image
(`20261112.gdca6903`, Python 3.12.3) with the package mounted read-only,
`--cap-drop ALL`: `run-vm --dry-run` as the caller's uid and `ernic-stats
--help` as 65534 both ran, and the missing-mount test fires. The image of
stamp `20261208.g3d69f19` has Python 3.14.4, pipx 1.8.0 and **no `uv`**.

**One guest booted from it, the same day**, by hand: the default fleet with
an overlay (`<vm-count>1`, a name prefix, `<fleet-prefix>172.29`), scratch
stack, key and images directories, guest image `20261202.gfa32148`, the
tool an editable install of this tree. `quick-start up` exit 0; the qemu
container's mount is `<stack>/qemu-tool/qemu_tool` at
`/opt/qemu-tool/qemu_tool`, read-only, and one `qemu-system` runs under it;
the stats exporter serves and Prometheus has `up{job="ernic-stats"}` 1.
`quick-start test` exit 0, ok=79 failed=0: `vector_add` ran, ernic 1 moved
65,536,000 bytes, NVMe write/read 152.0/310.0 MiB/s. `down` exit 0. One
run. A first attempt failed in the test's own setup: run through a symlink
to the package, `compose._compose_dir` finds no stack, since it does not
resolve the link. Not run: two guests, `--in-network`, a job container
with `<qemu-tool-src>`, plain `docker compose`, an install from PyPI, the
other flavors, and any lane.

## Container privilege

**Nothing in any stack runs as root by default except the two exemptions
below (`tapsetup-N`, `alloy`), and only `tapsetup-N` holds a capability.**
This changed on 2026-10-24; before that every service in every
stack ran as uid 0 with Docker's full default capability set, and the
`CONTAINER_USER` opt-in that existed to fix it was set by exactly two
committed overlays, both pinning one operator's ids.

The mechanism, and why it was off for so long: the value cannot be committed.
It differs per host, and `gen-compose --check` compares the rendered stack byte
for byte in CI, so a uid in the YAML fails that check everywhere but the
machine that generated it. What the render carries is a *reference* —
`user: ${CONTAINER_USER:?set CONTAINER_USER=<uid>:<gid>}` — and compose
resolves it at `up`. That is exactly what makes it safe to emit
unconditionally, which is the fix: the render stays machine-independent either
way, and `qemu-tool compose` now answers it from `compose._caller_identity()`
(`os.getuid()`/`os.getgid()`, and `CONTAINER_KVM_GID` from `stat /dev/kvm`).
`quick_start._compose` calls the same helper, because it builds its own
`docker compose` command rather than going through `compose.run`.

Precedence matches compose's own: the process environment first, and only an
unset name is filled in, from the caller's ids. There is no third source:
fleet XML has no element for either value, because a uid in a settings file is
a uid in a file someone commits. `qemu-tool check` reports which of the two
answered — "the environment" or "this user".

**`:?` and never `:-`.** Measured on compose v5.3.1: an unset variable
interpolates to the empty string, `user: ":"` is not an error to Docker, and
the container runs as root with one warning line as the evidence. A plain
`docker compose up` against a committed stack therefore *refuses*:

```
error while interpolating services.qemu-3.user: required variable
CONTAINER_USER is missing a value: set CONTAINER_USER=<uid>:<gid>
```

That is the designed behaviour, not a regression. Supply both and it works:

```bash
CONTAINER_USER=$(id -u):$(id -g) \
CONTAINER_KVM_GID=$(stat -c %g /dev/kvm) docker compose up -d
```

`CONTAINER_KVM_GID` is not optional with a uid set: a container given
`--user <uid>:<gid>` holds **no** supplementary groups, and `/dev/kvm` is
`crw-rw---- root:kvm`. Without it the guest silently falls back to TCG and runs
~20x slower, which presents as "the guests are hanging". The gid is read off
the device rather than from the group *name*, because a host can have the group
without the device or the device without that name — and what the container
needs is whichever gid opens that node.

**A uid is not a capability set.** A container can be uid 1000 and still hold
`NET_RAW`: Docker grants the default permitted set independently of the user.
So every service also takes `cap_drop: [ALL]` and
`security_opt: ["no-new-privileges:true"]`, which matters most in the
configuration where someone has deliberately pinned `CONTAINER_USER=0:0`.

Exemptions, each for its own reason:

| Service | Why |
|---|---|
| `tapsetup-N` | **Cannot** take a uid. `cap_add` raises only the bounding and permitted sets; Docker sets no AMBIENT capabilities, so a non-root uid holds nothing effective and `ip link add` dies with `RTNETLINK answers: Operation not permitted`. Compose cannot express ambient caps. What *was* fixable is the rest of the set: it now runs `cap_drop: [ALL]` then `cap_add: [NET_ADMIN]`, read-only rootfs, where it used to carry Docker's thirteen defaults as well. |
| `alloy` | Mounts `/var/run/docker.sock` to discover containers and ship their logs. The socket is root's, so it takes no `CONTAINER_USER`; it runs `cap_drop: [ALL]` and `no-new-privileges`. Only rendered with `--profile metrics` and `<logs-enable>`. |
| `*-stats-exporter` | Pinned `65534`. They create nothing on the host, so there is no ownership to fix and `nobody` beats "you". |

The two pairs that must not diverge: `x-ernic-common` and `x-qemu-common` carry
the same uid because **rocjitsu does not chmod its vfio-user socket**. It stays
0755 owned by its creator and `connect(2)` needs write on the inode, so a qemu
on a different uid cannot attach the GPU at all. rocm-ernic hides this by
chmodding its own to 0666 — do not generalise from it. And `TAP_OWNER` on the
tapsetup sidecar must be that same uid: `TUNSETIFF` on a *persistent* tap needs
a matching owner or `NET_ADMIN`, and the ernic deliberately holds neither.

**`:ro` on a Docker socket mount restricts the inode, not the API.** Anything
that can `connect()` to `/var/run/docker.sock` can create a privileged
container and own the host, whatever the mount flags say — so `alloy`, a
pipeline that parses untrusted container log content, holds a root-equivalent
credential. That is accepted in a lab stack, and the generated service says so
in its own comment. A `dockerapi` haproxy (`tecnativa/docker-socket-proxy`,
`POST=0`) once sat in front of the socket; it was removed because its access
log, about ten lines per container every 5 s, flooded `quick-start logs`. Do
not describe the stack as having no socket holder, and do not restore the
proxy without solving that: `tests/test_compose_user.py` pins the direct mount.

**Migrating a fleet that ran as root.** `qemu-tool compose up` creates
`<prom-data-dir>`/`<loki-data-dir>`/`<grafana-data-dir>` as the caller. The
paths are read back from the rendered `docker-compose.yml` (the host side of
the `/prometheus`, `/loki` and `/var/lib/grafana` mounts), not from the fleet
XML: the render supplies a default for an element the fleet leaves unset —
`rocm-golden.xml` sets neither of the first two on purpose — and a rendered stack
is driven with no settings at all (Docker would
otherwise create a missing bind-mount source root-owned, and the service that
cannot write it reports the problem several minutes later) and warns about
anything it finds owned by someone else. The one it cannot fix is a
`<vm>-nvmeN.qcow2` from a root run: 0644 root-owned, and QEMU opens a drive
read-write, so the guest does not boot **at all** rather than merely owning the
wrong file. Delete them; they are scratch.

**A mount inside a data directory gets its mount point made first, too.**
Grafana's dashboards are mounted at `/var/lib/grafana/dashboards`, which is
inside the `<grafana-data-dir>` mount. The container runtime makes a missing
mount point itself, as root, and through the bind mount it lands on the
host: every `quick-start up` left `<stack>/grafana-data/dashboards`,
root:root 0755 and empty, in a directory described as needing no root. It
stopped nothing, and an empty directory in a directory you own can be
removed without sudo. `compose._nested_mount_points` reads the rendered
file for any mount whose container path is under a data directory's, and
`_precreate_data_dirs` creates each as the caller; `quick-start` calls it
after rendering, since it never goes through `compose.run`. Not seen since:
`tests/test_compose_user.py` creates the directory, and no stack has been
started to show the runtime leaving an existing one alone.

Three layers report this now, at the three moments it can be noticed.
`qemu-tool check` flags a `<vm-images-dir>` that is unwritable or holds
files owned by someone else, before anything starts. `qemu-tool compose up`
warns and names them. And `run-vm` **refuses**, because by then it is the
last chance: it checks the images directory and every drive QEMU will open
read-write, and prints the owner, the mode and a fix. A backing image is
deliberately exempt from the write check -- a fleet shares one across every
guest and QEMU opens it read-only, so demanding write there would reject a
correct setup.

The wording distinguishes two causes, which is not cosmetic. A file owned by
someone else wants `chown` (or `rm`, if it is a `-nvmeN.qcow2`, which is
scratch and recreated -- and needs no sudo, since unlinking depends on the
directory). A file that is **yours** but mode 0444 wants `chmod`, and the
earlier wording for it read "owned by uid 1000, not read-write for uid 1000"
-- a true sentence that looks like a contradiction and names the wrong
remedy.

**Host-side `sudo` in `run_vm.py` is unchanged except for one thing.** The TAP
path still shells out to `sudo` for `ip`, `iptables` and a long-lived
`dnsmasq`. What changed is `net.ipv4.ip_forward`: it used to be an
unconditional `sysctl -w ...=1` with no matching restore, so running one VM
once left the host forwarding packets forever. It is now set only if it was
off, recorded as ours, and put back on teardown — and only when no other
`qemu-br*` bridge is left, because a second `run-vm` that found it already on
will not have recorded it and switching it off under them breaks a running
guest's networking.

## rocm-ernic driver and userspace provider (in-VM)

**rocm-ernic is now ionic-based.** Upstream deleted `driver/` and `rdma-core/`
on 2026-09-16. There is no `rocm_ernic_eth`, no `rocm_ernic_rdma`, and no
patched rocm_ernic verbs provider any more; anything still referring to those
is describing a tree that no longer exists.

What replaces them:

| Was | Is |
|-----|-----|
| out-of-tree `rocm_ernic_eth` + `rocm_ernic_rdma` | upstream `ionic` + `ionic_rdma`, two AMD patches on top |
| DKMS package `rocm-ernic` | DKMS package `ionic-ernic`, built by `scripts/setup-ionic-dkms.sh` |
| rdma-core ≥ 62 + `apply-rocm-ernic-dv.sh` | stock rdma-core ≥ 61, whose `providers/ionic` is upstream |
| emulated device `1022:8000` | Pensando `1dd8:1002`, subsystem `1dd8:5400` (was `1dd8:100a` before rocm-ernic@3fb74d1) |

`ionic_rdma` needs kernel ≥ 6.18 (`drivers/infiniband/hw/ionic` merged there)
and `ib_umem_get_va`, which landed after 7.0. No Ubuntu release ships one, so
the guest runs a pinned mainline kernel.

None of this is done by hand in this repo. Two pieces of automation own it:

- [`ansible/playbooks/roles/rocm_ernic_setup/`](ansible/playbooks/roles/rocm_ernic_setup/)
  prepares the guest image. Its `image_prep` tasks install the pinned mainline
  kernel from `kernel.ubuntu.com/mainline` and the build toolchain; `naming`
  installs the udev rules and the `modules-load.d` entry; `network` installs
  the boot-time addressing unit. It writes no pci.ids entry by default —
  upstream hwdata carries the device, see the PCI ID section. Upstream assumes
  a guest already prepared this way; this repo builds its own, so it owns the
  preparation.
- `rocm.ernic.ernic_guest_setup` from the collection builds and
  installs the DKMS package, the rdma-core provider and the NIC config. Its
  DKMS package is `ionic-ernic` with the **base** patch series, and the bake
  runs it once, in the first play. The "Build SRQ + P4 ionic stack" play then
  builds the same package name and version with the SRQ and P4 series, and
  that build is the one the image keeps. The configure stage runs the role
  for the NIC config alone, with `ernic_install_driver: false`: see known
  issue 16.

### Two pins of rocm-ernic: the roles and the sources

Two commits of rocm-ernic reach a bake, and they are not required to be the
same one. They were until 2026-11-17, when the collection moved alone.

| Pin | Where | What it is | Moves with |
|---|---|---|---|
| the collection | `version:` of the rocm-ernic entry in `ansible/requirements.yml`, now `bd90234` | the **roles**: `rocm.ernic.*` task files and defaults, plus the base ionic series and the two scripts `ernic_guest_setup` stages from the collection's own `files/` | nothing; bump it when the role logic is wanted |
| `ernic_source_pin` | top of `vm-rocm-golden.yml`, now `90434a2` | the **sources**: the checkout `ernic_source` makes on the controller, which the SRQ and P4 series, the scripts that fetch and build them, the rdma-core provider series, the `ernic_p4` module and the P4 client and headers are all read out of | the `ernic.<sha>` in every `<ernic-ref>` and `ERNIC_IMAGE`, and only with it |

**The rule: `ernic_source_pin` is the device's guest half and moves with the
server images; the collection pin is role logic and does not.** A guest
built from sources ahead of its server fails quietly (`ibv_create_srq()`
fails, UCX declines `rc_verbs`, traffic falls back to TCP), so
`tests/test_playbook_pins.py` still requires `ernic_source_pin` to begin
with every `ernic.<sha>` the fleet files and workflows name, with no waiver.
What it no longer requires is that the collection be that commit. In its
place: the collection pin is a 40-hex commit under `type: git` (`Pins`);
every play that runs a `rocm.ernic` role checks the sources out at
`ernic_source_pin`, and the playbook hands the SRQ, provider and P4 roles
paths under `ernic_source_dir` (`ErnicSources`). That last part is the
load-bearing one. The SRQ and provider roles default their scripts and
series to the collection's own `files/`
(`{{ role_path }}/../../files/...`), so an include that lost
`ernic_srq_dkms_scripts_dir` or `ernic_srq_provider_patches_dir` would build
that half from the collection's commit and say nothing.

Why moving the collection alone was safe on 2026-11-17, checked between
`90434a2` and `bd90234` in a clone of upstream:

- **No `.patch` file differs** anywhere under `ansible/files/patches`. The
  one file there that does is `srq/README.md`, a path in prose. So the base
  series the collection supplies to the first play is the one the sources
  have, and `setup-ionic-dkms.sh` is byte-identical too.
- **The roles that drive the sources' scripts changed in spelling only.**
  `ernic_srq_dkms`, `ernic_srq_provider` and `ernic_p4_dkms` differ in the
  form of fact references (`ansible_facts['kernel']` for `ansible_kernel`)
  and an author field, so they pass the scripts at `90434a2` the flags those
  scripts take. Every play that runs them gathers facts.
- **Every variable this repo sets is still read**, and the three paths the
  roles read out of the checkout (`udev/99-rocm-ernic.rules`,
  `scripts/find-rdma-device.sh`, `cmake/ErnicKernelModule.cmake`) exist at
  the older commit. `tests/test_source_clone.py` pins that list against the
  installed collection: a role that starts reading a fourth path needs it to
  exist at `ernic_source_pin`.
- **A mismatch between the two that matters fails loudly.**
  `ernic_srq_provider` takes the rdma-core base commit from its own defaults
  (the collection) and asserts it against the `README.md` beside the series
  it was given (the sources); the two agree today, on `bd3282a`.

What did change, and is from the collection's commit: `fetch-ionic-sources.sh`
for the first play's fetch (see "Where the ionic kernel sources come from")
and `ernic_source`'s clone (see "The controller's rocm-ernic clone"). The SRQ
and P4 fetches still run the script from the checkout, the older one.

**On every bump of either pin, compare `ansible/roles` and `ansible/files`
between the two commits.** The split holds only while the newer roles still
drive the older scripts and series the way those expect. Moving
`ernic_source_pin` is the bigger change: it needs server images at that
commit (the fork one, which is what every fleet and workflow now names),
the four `<ernic-ref>`s and the `ERNIC_IMAGE` lines, and a live boot.
**This host is the one place the rename can pass by accident**: a role
still named the old way resolves here for as long as the
old collection is installed, to the old roles, with no error.
`CollectionName` in `tests/test_playbook_pins.py` fails any tracked file but
`CHANGELOG.md` and `qemu/debian/changelog` that carries the old name.

The kernel ref is `ionic_kernel_pin`, defined once at the top of
[`vm-rocm-golden.yml`](ansible/playbooks/vm-rocm-golden.yml) and currently
`v7.2.6`. It feeds both `ernic_ionic_kernel_ref` and
`rocm_ernic_setup_kernel_ref`, so the sources and the guest kernel cannot
drift apart — `driver_ionic.yml` fails the build if they disagree on
major.minor. It has a second half, `ionic_kernel_pin_commit`, the commit the
tag peels to, which every fetch of the sources is checked against; the two
move together. See "Where the ionic kernel sources come from".

Device names are unchanged: Ethernet `rocm-ernic0`, IB `rocm-rdma-ernic0`, both
still set by `99-rocm-ernic.rules` (see udev section below), now keyed on
`1dd8:1002` with the `1dd8:5400` subsystem pair, and
`DRIVERS=="ionic|ionic_rdma"`.

## udev rules (in-VM)

`99-rocm-ernic.rules` gives the ernic devices stable names: Ethernet interface
→ `rocm-ernic0`, IB device → `rocm-rdma-ernic0`. Use the Ethernet one with
`ib_send_bw -d ...`; **do not use the IB one with anything built on UCX** —
see the UCX issue below.

**This repo carries the rules**, at
[`99-rocm-ernic.rules`](ansible/playbooks/roles/rocm_ernic_setup/files/99-rocm-ernic.rules),
and `rocm_ernic_setup`'s `naming` tasks install them.
`rocm_ernic_setup_udev_rules_src` defaults to that file. It used to default to
`""` and no playbook ever set it, so the role installed nothing and every guest
inherited whatever its image baked in; that is how a fleet ended up matching an
id upstream had retired. An empty `src` is still allowed, and says so in the
play output instead of skipping silently. `tests/test_ernic_identity.py`
asserts both stanzas match all four fields.

**Naming is never conditional.** The copy task once lived in a task file that
was included only when a patched-modules directory was set, and that directory
is empty by default — in-tree `ionic` binds the device natively. So the
documented setup installed no rules and no `modules-load.d` entry: on a
32-guest fleet, 64 NICs, none renamed, none addressed. Every id assertion in
the tests stayed green throughout, because they read the task and never asked
whether it runs; there is now a test that the `naming.yml` include carries no
`when:`.

**The published image `20261117.g80c17f8` carried rocm-ernic's copy of the
rules, not this repo's; `20261117.g481c892`, which the fleet files pull,
carries this repo's.** At
commit `80c17f8` `vm-rocm-golden.yml`'s SRQ + P4 play included `naming` with
`rocm_ernic_setup_udev_rules_src` set to
`{{ ernic_source_dir }}/udev/99-rocm-ernic.rules`, the file in the rocm-ernic
checkout at `ernic_source_pin`. At `90434a2` that file matches all four id
fields, as ours does, but its Ethernet stanza is `NAME="rocm-ernic%n"` — the
form the paragraph after next explains can name only one NIC per guest — and
its InfiniBand stanza takes the first free index, which two udev workers
race for. Measured on both guests of the default fleet, one ernic each,
before any playbook ran: the file in `/etc/udev/rules.d` is 2928 bytes (this
repo's is 9647), the netdev is `rocm-ernic0` and the IB device
`rocm-rdma-ernic0`. After `quick-start test` the file is this repo's,
because `vm-quickstart.yml` installs it.

The override is gone, so the include takes the role's default, and three
things keep another copy from coming back. Each ran, and passed, in the
publish run of `20261117.g481c892`: the first in its bake, the second in
the gate's configure stage, where the collection's copy and then this
repo's both reported changed, and the third on the boot with no device:

| Where | What |
|---|---|
| the bake | `rocm_ernic_setup`'s `naming_check` tasks, included by the play that records the bake, after every play that could have written the file. They run the install's own `copy` with `check_mode: true` and fail if it would change anything. The idiom was run on the dev host against two scratch files: it passes on this repo's rules, fails on rocm-ernic's, and leaves the file as it was |
| `--tags configure` | `rocm.ernic.ernic_guest_setup` copies rocm-ernic's rules over the image's whenever its driver path runs (`driver_common.yml`, "Copy the rocm-ernic udev rules"), with no variable of its own to stop it. The configure play now turns that whole path off (`ernic_install_driver: false`, known issue 16), so the copy no longer happens there; the `always` section of the block that runs the role still installs this repo's file, for the caller who turns the path back on with `-e`. In a bake the role never gets that far: it fails at its `lspci` check, which the play's rescue expects, 40 lines earlier |
| the booted guest | `qemu/checks/rocm-golden.sh` reads the installed file between its `ernic naming rules` markers: no `rocm-ernic%n`, no free-index `while`, `NAME="%c"`, and one walk of the PCI devices in each stanza. The playbook-test lane runs the whole check before its configure stage and those lines again after it |

`tests/test_ernic_identity.py` fails a playbook that sets
`rocm_ernic_setup_udev_rules_src` at all, a bake whose last writer of the
file is the collection, a live play that runs the collection's role and does
not end by putting the rules back, and it runs the check's own lines against
both files.

**What the configure play cannot promise**, for a run that turned the role's
driver path back on; with it off, as the play has it, the role copies
nothing. The put-back was in `post_tasks`, which do not run when the role
fails, and such a run does fail on a stack that offers P4 (known issue 16):
measured, it left rocm-ernic's rules on disk, 2928 bytes where this repo's
file is 9647. It is in the block's `always` section now, so it runs
either way; that has not itself been run against a guest. And that copy does not
rename anything while the play runs on a golden guest: the modules are
loaded and the devices named before it starts, and the role's `udevadm
trigger` sends `change` events, which rules matching `ACTION=="add"` ignore.

**batesste-ci-images runs the same check against the published image**, and
`20261117.g80c17f8` fails two assertions of it: these rules, and
`apparmor.service`. That is the check being right about that image.
`20261117.g481c892` passed the whole check in its publish run, before the
push; batesste-ci-images running it against the pulled image has not been
seen.

**On `20261117.g80c17f8`, nothing installed this repo's rules on a
`helios-tray` or `mi355x-server` guest.** Their `quick-start` flavors run no
playbook (`quick_start.VARIANTS` has `None` for both: boot only), so an
eight-ernic guest kept the `%n` rule that image shipped with, for good, and
should have had `rocm-ernic0` and seven NICs under kernel names. That is
read from the rules file and from the next paragraph's analysis. An earlier
version of this section said `vm-quickstart.yml` replaces the rules there.
It does not run there. The repair is the one above, in the bake, and it
reaches those guests now: all three fleet files pull `20261117.g481c892`,
which was baked with this repo's rules; on two pulled one-NIC guests of it
the installed file was the role's byte for byte and the NIC was renamed. No
multi-NIC guest has been booted from either image, so eight renamed NICs on the new one are as unobserved
as one renamed and seven not were on the old; one `helios-tray` boot is
what would confirm it. `rocm-ernic-netcfg.sh` addresses every
NIC by PCI identity under whatever name it has, so a missed rename costs the
name and not the address. The batesste-ci-images qcow2 the fleet files
pulled until 2026-11-17 shipped no rules at all, which is why every consumer
resolves names instead of assuming them, and should go on doing so.

**`NAME="rocm-ernic%n"` could only ever name one NIC per guest.** `%n` is the
kernel number — the trailing digits of the sysname — and every emulated NIC
comes up as `...np0`, so `%n` is 0 for all of them and the second rename fails
with the name already in use. Unreachable while every fleet had one NIC per
guest; `<ernic-per-vm>` made it reachable and the MI355X server shape, at eight
NICs per VM, makes it certain. This repo's rule does not search for the
first free index either, though an earlier version of it did and this
section went on saying so: a free-index search numbers in udev event order,
which is a race, and in the InfiniBand stanza it loses devices outright,
because two workers both settle on index 0 and one rename fails. Both
stanzas now give a device its position among the matching PCI devices, in
bus order, so `rocm-ernic<n>` and `rocm-rdma-ernic<n>` are the same device
by construction and the same one on every boot. The rules file carries the
measurements: 19 of 32 two-NIC guests wrong under the free-index form,
64 of 64 devices right under this one. Note udev applies `NAME=` only at
device-add and will not rename a live interface, so a re-trigger needs the
links down first.

**`rocm-ernic-netcfg.sh` configures every matching NIC**, not just the first.
It walks all of them and derives each address from that NIC's own MAC, which
matches `gen-compose` keying MACs and IPs on the global NIC ordinal — so VM
*n*'s devices land on consecutive addresses from `.11` up. It no longer names
the guest unless the host passed no name, and then from the first NIC only;
see "The guest's hostname".

`ernic_guest_setup` ships its own copy and reloads udev on its driver path —
which is why the configure play, though it now leaves that path off, still
puts this repo's back after the role, see above — and both renames
are confirmed working in CI — the ionic lane's
`Show NIC details` reports `rocm-ernic0` carrying `altname enp0s5np0`, which is
the pre-rename kernel name, and `ibv_devinfo` reports `hca_id: rocm-rdma-ernic0`.
The IB rename shells out to `/usr/bin/rdma`, which the gen-vm guest has.

**Resolve the IB device name from `ibv_devinfo -l`; never hardcode it.**
The rule comes from a guest where only half the rename happened: on
2026-10-16, both guests of a `quickstart` stack from the batesste-ci-images
qcow2 `20261014.geea0485` had the rules file, came up with the netdev as
`rocm-ernic0`, and reported `hca_id: rocep1s0` — the kernel name. Anything
passing `-d rocm-rdma-ernic0` failed there. On the image this repo
publishes the IB rename does fire: both guests of `20261117.g80c17f8`
reported `rocm-rdma-ernic0` at boot, before any playbook, in the one local
run recorded above. That is one image on one host, so the rule stands, and
`quickstart-boot` prints a warning annotation when the name it resolves is
not `rocm-rdma-ernic*`.
`vm-quickstart.yml`, `generate-vm-report.sh` and `quickstart-boot` all
resolve the name, which is why they work on a guest with either.

As of rocm-ernic@3fb74d1 the rules match on four attributes, not two —
`0x1dd8`/`0x1002` plus the subsystem pair `0x1dd8`/`0x5400`. This repo's
Ethernet stanza, with the program that computes the index left out:

```
SUBSYSTEM=="net", ACTION=="add", KERNEL!="rocm-ernic*", \
  ATTR{device/vendor}=="0x1dd8", \
  ATTR{device/device}=="0x1002", \
  ATTR{device/subsystem_vendor}=="0x1dd8", \
  ATTR{device/subsystem_device}=="0x5400", \
  DRIVERS=="ionic", \
  PROGRAM="/bin/sh -c '...'", \
  NAME="%c"
```

rocm-ernic's own copy has the same four matches and ends `NAME="rocm-ernic%n"`.

The subsystem pair is what distinguishes this device from a real Pensando
NIC, because `1dd8:1002` is a real one's id — see the PCI ID section. So a
guest that comes up with kernel names has a device that failed one of four
matches, not two; check all four before re-copying anything.

## The guest's hostname (in-VM)

**A guest's hostname is the name the host calls it by**, and the host tells
it. A stack's guests are `rocm-golden-1` and `rocm-golden-2` to the host:
`<vm-name-prefix>` plus an index, which is the name in `qemu-tool list`, the
`--vm-name` each `qemu-N` service gives `run-vm`, and the `vm_name` label in
Prometheus. Until 2026-11-18 they were `ernic-vm-1` and `ernic-vm-2` to
themselves. Every guest boots an overlay of one image, so nothing inside one
says which it is; `rocm-ernic-netcfg.sh` took an index from the first
emulated NIC's MAC and ran `hostnamectl set-hostname ernic-vm-<n>`, and the
configure stage's `ernic_guest_setup` then made it `rocm-ernic-vm-<n>`.

**With today's published image, `20261117.g481c892`, nothing a user sees
changes.** The guest half is in the image, and reaches guests with the next
one published: `vm-quickstart.yml` installs none of it, and should not start
to. Until then `run-vm` passes a name that nothing in the guest reads, and a
stack's guests are still `ernic-vm-<n>`.

**Since 2026-12-08 the host half is the `qemu-tool` that starts the stack**:
the containers mount its package and install nothing, so the next paragraph
describes stacks rendered before that; see "The qemu-tool a stack's
containers run".

**A stack needed both halves, and the host half was not the `qemu-tool` on the
host.** The `run-vm` that starts a stack's guest is the one inside its qemu
container. `gen_compose._pipx_install` built it from
`/qemu-tool-src/qemu` when that mount holds a `pyproject.toml`, and
otherwise runs `pipx install qemu-tool`. The mount is `QEMU_TOOL_SRC`,
`../../..` by default, which is a checkout only for `qemu/compose/<stack>/`;
`quick-start` from a checkout stages its own `qemu/` into the stack
directory, and from an installed tool with no checkout stages nothing. PyPI
serves `2.0.0` (asked 2026-11-18), the version string this tree still
carries, and that `run-vm` passes no `-smbios`. So such a stack keeps
`ernic-vm-<n>` on a new image until the first release after `2.0.0` is on
PyPI. Either half without the other changes nothing a user sees — the new
image under an old `run-vm` reads an empty serial and falls back — so the
release and the `<backing-ref>` move can go in either order; the fix shows
when both are in. In a guest, `sudo cat /sys/class/dmi/id/product_serial`
says which half is missing: empty is the host half, and no
`/usr/local/sbin/qemu-tool-hostname.sh` is the image.

**The host half is one argument.** `identity.guest_name_args()` returns
`-smbios type=1,serial=<vm-name>`, and three things add it: `run-vm`, last
on the command line so that a serial in a literal `--nvme` passthrough does
not outrank it, and both of `gen-vm`'s bake boots, so the image's unit meets
a name during the bake. The generated stacks do not change, since the name
was already `run-vm --vm-name`. Read off a guest (QEMU 10.2.1, q35):

| What | Measured |
|---|---|
| `sudo cat /sys/class/dmi/id/product_serial` | the VM name, as typed; mode 0400, root only |
| `sudo dmidecode -s system-serial-number` | the same |
| `sys_vendor`, `product_name` | still `QEMU` and `Standard PC (Q35 + ICH9, 2009)`: only the serial is named |
| `product_uuid` | still the value `-uuid` gave |
| with no `-smbios` | `product_serial` empty, `dmidecode` says `Not Specified` |

- **The system serial number, not `fw_cfg`.** The DMI attributes are in
  sysfs from the first instant with no module; `fw_cfg` would need
  `qemu_fw_cfg`, which is a module on the pinned kernel (it is loaded in the
  guest, so that route works too, it just has one more thing to lose).
- **amd64 only** (`identity.GUEST_NAME_ARCHES`). The one image that reads
  the field is amd64. `qemu-system-riscv64` 10.2.1 on the dev host accepts
  `-smbios` on its `virt` machine; older releases did not (QEMU 9.0 is where
  it arrived, from memory and not checked here), and whether a riscv64 guest
  under U-Boot then sees the table was not tried. No `qemu-system-aarch64`
  is on the dev host to ask. `identity_args()` stays the pair every target
  takes.
- **A comma is doubled**, which is QEMU's escape: `serial=a,b` is refused as
  `Invalid parameter 'b'`. The CLI already refuses a comma in `--vm-name`,
  so this is for a caller that builds a `VMConfig` itself. Spaces and `=` go
  through as they are.
- **cloud-init reads the same field.** `ds-identify` looks at
  `DMI_PRODUCT_SERIAL` for three things: ` ds=nocloud` after a space, a
  serial ending `.brightbox.com`, and one starting `GoogleCloud-`. A VM name
  of one of those shapes turns a datasource on. Any other is ignored:
  measured with the serial set and no seed, `No ds found`, and cloud-init
  disabled by its generator exactly as before; with a NoCloud seed attached,
  `Found single datasource: NoCloud`, by the `cidata` label. The bake's
  first boot is that second case.

**The guest half is `qemu-tool-hostname.service`**, a oneshot that runs
`/usr/local/sbin/qemu-tool-hostname.sh`
([source](ansible/playbooks/roles/rocm_ernic_setup/files/qemu-tool-hostname.sh)).
`rocm_ernic_setup`'s `hostname` tasks install and enable it and run it once,
so a bake fails there if the script cannot write; `network.yml` includes them
first, behind `rocm_ernic_setup_hostname` (on by default) and not behind the
netcfg switch.

- **Its own unit, not a step of netcfg**, which waits thirty seconds for an
  emulated NIC and exits 1 without one: a guest with no NIC has a name too.
  `DefaultDependencies=no`, after `local-fs.target`, wanted by and before
  `sysinit.target`, before `network-pre.target`, cloud-init and
  `rocm-ernic-netcfg.service`. So sshd, the exporters and a DHCP client all
  start under the new name. It ran 1.5 s after systemd started, 6 s into the
  boot.
- **What counts as a name.** Not a placeholder (empty, `Not Specified`,
  `To be filled by O.E.M.`, `0`, all zeros, four or more of one character,
  and the like). On a machine whose `sys_vendor` is `QEMU`: QEMU sets no
  serial of its own, so one that is there was given by whoever started it,
  where a real machine's serial number or a cloud's instance id is not a
  name anyone chose. Then made a hostname by rule: lower case, every
  character outside `[a-z0-9-]` a hyphen, no hyphen at either end, and the
  **last** 63 characters of a longer one, because a fleet's guests differ at
  the end. `Mixed_Case-Name-7` is `mixed-case-name-7`; a name that is
  already a hostname is unchanged.
- **A VM name that is itself a placeholder word is not passed through.**
  `none`, `null`, `empty`, `unknown`, `invalid`, `oem`, `na`, `0` or all
  zeros, four or more of one character (`aaaa`, `1111`) and `123456789` are
  hostnames, and the script cannot tell `run-vm --vm-name none` from a
  serial nobody set. The unit leaves the hostname alone, and the guest
  check fails such a guest, with the script's reason in the error, since it
  does not answer to the name the host calls it by. No stack makes one: its
  guests are `<vm-name-prefix>-<n>`. Run with the worktree script against
  fabricated trees, not on a guest.
- **Written directly**, to `/etc/hostname` and `/proc/sys/kernel/hostname`,
  not through `hostnamectl`: D-Bus is not up that early. `/etc/hosts` gets
  one `127.0.1.1 <name>` line, replacing any that is there. The image had
  none (its hostname resolved through systemd-resolved, and `sudo` did not
  warn either way); the line makes the name resolve without resolved and
  takes out the `127.0.1.1 rocm-ernic-vm-<n>` the collection used to write.
- **Every boot, and the name is kept.** An overlay booted under another
  `--vm-name` follows. A boot with no name leaves the hostname alone, so it
  is whatever `/etc/hostname` holds: the bake's name on a fresh overlay, the
  last name the host gave on a used one.
- **cloud-init is kept off the hostname while the host names the guest.**
  The script writes `/etc/cloud/cloud.cfg.d/99-qemu-tool-hostname.cfg`,
  `preserve_hostname: true`, and removes it on a boot with no name. Usually
  there is nothing to keep off: with no datasource cloud-init is disabled by
  its generator, and for the instance it already knows, `update_hostname`
  logs "assuming user maintained hostname" and changes nothing. A **new**
  instance is the case: its `set_hostname` wrote the datasource's name over
  the host's when forced to run without the file, and did nothing with it.
  Booted for real with a NoCloud seed saying `hostname: from-the-seed`: the
  guest stayed `seeded-guest` with `-smbios`, and became `from-the-seed`
  without.

**`ernic-vm-<n>` is now the name of a guest the host did not name.**
`rocm-ernic-netcfg.sh` asks the script (`qemu-tool-hostname.sh name`, which
changes nothing) before it renames, so a guest started by something that
passes no name, or an image without the script, is named from its first NIC
as before. And **the configure stage no longer renames the guest**:
`ernic_set_hostname: false` in that play's vars, which is the `when:` of
both tasks in the collection's `nic.yml` that touch the name.

What a guest gets from each way of starting it:

| Started by | Hostname |
|---|---|
| `run-vm`, a stack, `quick-start` | the VM name, made a hostname |
| `gen-vm --bake` | the bake's name, which cloud-init had already set |
| plain `qemu-system-x86_64` | what `/etc/hostname` holds, then `ernic-vm-<n>` if it has an emulated NIC |
| a libvirt domain, one from `--convert-to-libvirt` included: the XML it writes carries no serial | the same, by reading; not run |
| any of those with `-smbios type=1,serial=<name>` added by hand | that name |

`qemu/checks/rocm-golden.sh` asks in its `guest hostname` block: the script
is there, the unit is enabled and ran, and the hostname, `/etc/hostname` and
the one `127.0.1.1` line are the name. A serial that is already a hostname
is compared without the script, so a script that wrongly answered "no name"
does not pass as a boot nobody named; a boot with no name is noted and
passes. `ROCM_GOLDEN_EXPECT_HOSTNAME` is for a caller that knows the name:
the playbook-test lane runs the block again after the configure stage with
`$VM_NAME`, which is where the rename used to happen.

**Only the publish lane boots a baked image under a name that is not the
bake's**, and that is the boot that shows the unit renaming anything. The
image's `/etc/hostname` holds the bake's name, so a guest started under that
same name passes the check on what the bake wrote:

| Boot | Baked as | Started as | Shows |
|---|---|---|---|
| playbook-test, behind its stack | `rocm-golden-test-1` | `rocm-golden-test-1` | netcfg and the configure stage leave the name alone; not that the unit set it |
| publish, no device | `rocm-golden` | `rocm-golden` | the unit ran and the name agrees; not that it set it |
| publish, the gate stack, with a NIC | `rocm-golden` | `rocm-golden-1` | the rename, with netcfg and the configure stage after it |

The gate stack's step, "Verify the guest took the name the stack gave it",
runs the block with `ROCM_GOLDEN_EXPECT_HOSTNAME=${VM_NAME}-1` after the
configure stage and ahead of the push, so an image whose guests keep the
bake's name, or take `ernic-vm-1`, is not published. Its qemu container
builds qemu-tool from the staged checkout (`<qemu-tool-src>`), not from
PyPI. The lane never runs from a pull request, so before a merge the rename
is covered by `tests/test_guest_hostname.py` alone; making the playbook-test
lane boot a second overlay under another name would close that, and was not
done. Neither step has run.

Three things to know:

- **The first boot under a new name logs its first seconds under the old
  one.** systemd sets the hostname from `/etc/hostname` before any unit
  runs, so kernel and early-boot lines in that boot's journal carry the
  previous name (715 lines, up to the 6 s mark, on the measured guest).
  Later boots are right from the first line.
- **Two guests can have one name.** A scratch `run-vm --vm-name
  rocm-golden-1` beside a stack shows twice in `qemu-tool list`, and
  `inspect` takes one of them.
- **Proven on one guest with no device**, an overlay of
  `20261117.g481c892` with the role's network tasks applied, booted nine
  times: by `run-vm`, or by hand from its `--dry-run` command line where an
  argument had to change. The name set, followed under a second and third
  `--vm-name`, left alone with the argument removed, with a placeholder and
  under another vendor, and the two seeded boots above. Not run: a bake, a
  stack with two guests and
  NICs, the netcfg path with a NIC (its tests run the script against a
  fabricated sysfs with `ip` and `hostnamectl` stubbed), and
  `ansible-lint`, which does not start on the dev host.

## systemd-networkd and the NIC's address (in-VM)

**A restart of systemd-networkd took the emulated NIC's address away, and
the image now keeps networkd off the NIC.** Found on 2026-12-09, when the
storage lane failed on main at "Wait for the server to answer on the RDMA
network": the client could not ping the server at `192.168.100.14`.

- **The mechanism**, read off a guest of `20261202.gfa32148` on the dev
  host, where the lane's failure reproduced:
  - `rocm-ernic-netcfg` addresses each NIC once, at boot.
  - netplan's catch-all `en*` file also matches the NIC, through the
    kernel name that stays on it as an altname, so networkd lists it as
    its own (this file had that under `<ernic-mtu>` as "seen and left
    alone").
  - hipObject's package install upgraded `libzstd1` and others (security
    updates published after 2026-12-06), `needrestart` restarted
    `systemd-udevd` and `systemd-networkd`, and networkd reconfigured the
    three NICs from the netplan file. `192.168.100.11` was gone from
    `rocm-ernic0`; the two NICs the playbook addresses afterwards were
    fine, which is why only the mesh address was missing.
  - A plain `systemctl restart systemd-networkd` on a guest does the same.
- **The image's cure is one udev rule**, the first stanza of
  `99-rocm-ernic.rules`: for a net device with the four-field identity,
  `ENV{ID_NET_MANAGED_BY}="io.qemu-tool.rocm-ernic-netcfg"`. networkd (255
  and later; the guest has 259) then lists the link `unmanaged` and leaves
  its addresses alone. Seen on that guest: with the rule the address
  survives a networkd restart, without it it does not. An
  `Unmanaged=yes` `.network` file matched on `Driver=ionic` and the name
  works too and was not chosen: it matches by name, and the rule matches
  the identity the other two stanzas already use. The rule has no
  `ACTION` match, so a `change` event applies it to a running guest.
- **The guest check** asserts the rule's presence in its `ernic naming
  rules` block, whose last line now ends `, NIC unmanaged`.
- **Published images up to `20261203.g0a9f6c7` do not have the rule**, so
  `storage_setup` restarts `rocm-ernic-netcfg.service` on the server after
  its package install and on the client just before the ping. That is the
  unit's own job and changes nothing on a guest that still has its
  addresses. Drop the two tasks once the fleets pull an image with the
  rule.
- **Not covered**: the default flavor's playbook assigns the address
  itself, later than its installs, and the xio flavor has no peer, so
  neither was changed. A package upgrade in a guest outside a playbook
  still loses the address on today's images.

**Run**, 2026-12-09, the dev host, two guests of the storage flavor from
main: `test` failed at the ping as in the lane; with the client put back
in the broken state and this tree's playbook, `test` exit 0, 13 of 13
storage tests, ok=80 and ok=23, failed=0. The rule itself was tried by
hand on that guest. **Not run**: a bake with the rule, the guest check's
new assertion on a guest, and the lane.

## `<ernic-mtu>`: the NIC's MTU, from the fleet file

**`<ernic-mtu>` sets the MTU of every emulated ernic NIC in every guest,
1500 to 9198, and what it is mostly for is an RDMA `active_mtu` of 4096.**
A flat setting with a kind of its own (`mtu`, not sparse, one row of
`_SETTINGS` beside `<ernic-tap>`). The default, 1500, is the device's own
and renders nothing, so the four committed stacks are byte for byte what
they were. Asked for by the ROCm/nixl CI (its item 7).

**Why a netdev MTU.** `ionic_rdma` computes a port's `active_mtu` on every
query as the smaller of what `max_mtu` and the netdev's current `mtu` give
(`ionic_ibdev.c`, `iboe_get_mtu(ndev->mtu)`, in the patched v7.2.6 tree).
Nothing in a guest ever raised the netdev from 1500, so every fleet ran RDMA
at 1024, and perftest's `-m 4096` is clamped to the port without a word
(`Mtu : 1024` in its own output). The server cannot set a guest's initial
MTU: its identity reports a constant 1500 and the driver only logs it
(`ionic_eth_emu.c`, read at `ernic_source_pin`). The top of the range is the
device's: the server's default profile has `mtu_max = 9198`, the guest's
`ip -d link` shows `maxmtu 9198`, and `ip link set ... mtu 9199` is refused.

| Guest netdev MTU | `ibv_devinfo` `active_mtu` |
|---|---|
| 1500, 2143 | 1024 |
| 2144, 4191 | 2048 |
| 4192, 9000 | 4096 |

Those six were read off a guest. `config.rdma_active_mtu()` is the same
arithmetic (the MTU less 96 bytes of RoCE headers, rounded down to an IB
MTU); the 96 is from the two thresholds, not read from a header file, since
the sparse kernel tree on this host has no `include/rdma`.

**Which component sets what.** Three pieces, all rendered by
`gen_compose.py` and only for a value that is not 1500:

| Piece | What is rendered | Why it is needed |
|---|---|---|
| the guest's NIC | two `--qemu-arg` words on each `qemu-N` `run-vm`, after the fleet's own `<vm-qemu-args>`: `-smbios` and `type=11,value=io.systemd.credential.binary:udev.rules.70-qemu-tool-ernic-mtu=<base64>` (`ernic_mtu_qemu_args`) | the only piece `active_mtu` needs |
| the `l2` network, with `<ernic-tap>true` | `driver_opts: com.docker.network.driver.mtu: "<n>"` | Docker then creates the host bridge and both ends of every veth at that MTU. With the guests raised and the host path left at 1500, every larger frame was lost with no local error: a black hole |
| each tap, with `<ernic-tap>true` | `entrypoint: ["/bin/sh", "-c", "/usr/local/bin/setup.sh && ip link set tap0 mtu <n>"]` on each `tapsetup-N` | the tap is created at 1500 and the bridge in the ernic's netns follows its smallest port. With one tap put back to 1500 by hand, 8972-byte pings from the other guest were lost (below) |

- **The guest half is a systemd credential, and it needs no bake.** PID 1
  imports an SMBIOS type 11 string of that form as a credential, and
  `systemd-udev-load-credentials.service` (`udevadm control
  --load-credentials`, ordered before `systemd-udevd`) writes it to
  `/run/udev/rules.d/70-qemu-tool-ernic-mtu.rules`. The rule
  (`ernic_mtu_rule`) matches `ACTION=="add"`, `SUBSYSTEM=="net"` and the
  four PCI fields of `99-rocm-ernic.rules` on the parent (`ATTRS{...}`),
  and sets `ATTR{mtu}`. Base64 because a rule holds commas, which QEMU's
  option parser splits on. `/run` is a tmpfs: nothing reaches the guest's
  disk, and the same overlay booted without the element is at 1500.
- **The golden image still owns guest setup**: it is the image's own
  systemd that applies the rule, `vm-quickstart.yml` and the roles know
  nothing of an MTU (`tests/test_ernic_mtu.py` fails a playbook, template or
  rules file that names one), and `rocm-ernic-netcfg.sh` is untouched.
- **Which image.** Seen on `20261119.g2aea67d`, the image the fleet files
  pull (systemd 259): no re-bake, no publish. What an image has to have is
  that unit, loaded and run at boot; the unit file says `disabled` to
  `is-enabled` and runs all the same, pulled in by `systemd-udevd.service`.
  `qemu/checks/rocm-golden.sh` asserts it between its `udev credentials`
  markers (`LoadState` is `loaded`, `ActiveState` is `active`), which needs
  no device and no setting since the unit runs with no credential too, so a
  later image that lost or masked it is not published. Older published
  images were not booted with the element. The `.network.link` credential
  form does not work on this image: `systemd-network-generator.service` is
  disabled there.
- **The tap is set in the compose file, not in `setup.sh`**, so that the
  tapsetup image, whose one tag (`qemu-tool/ernic-tapsetup:2`; it was `:1` until the uplink's learning was turned off on 2026-12-15) every stack
  on a host shares, is the same image with and without the setting, and
  `qemu/compose/*/tapsetup` did not change. The entrypoint relies on
  `setup.sh`'s default tap name, which is `_TAP_IF`; a test holds both.
- **The mesh network is not touched.** `fleet` stayed at 1500 and carries
  the RDMA payload over TCP, length-framed; the server does not read the
  path MTU a queue pair is given (`ionic_adminq.c`, read).
- **Without a TAP only the guest half is rendered**, with a note on stderr:
  there is no Ethernet between guests to raise, and `active_mtu` follows the
  NIC. **A value under 4192 is noted** with the `active_mtu` it gives, and
  rendered. **Refused**: a `<vm-qemu-args>` that already holds the
  credential's name, since the guest would be handed two. A fleet's own
  `-smbios type=11` string under another name is left alone.
- **A running stack does not take a changed value.** Docker fixes a
  network's MTU when it creates it. `quick-start down` then `up`.
- **`run-vm --xml` outside a stack does not get it**: `settings.vm_overrides`
  does not map the element. Pass the two words with `--qemu-arg` there.
  `-smbios` is amd64 only in `run-vm`'s own use of it; the words go to any
  QEMU as written.
- **Known issue 18 is unchanged.** The 16 MiB limit on one RDMA message is
  the mesh's framing (`TCP_MAX_PAYLOAD_LEN`) and has nothing to do with the
  MTU. 8 MiB messages passed at `Mtu : 4096` in the study; 16 MiB was not
  tried at either MTU there. Nor does the setting make RDMA faster: the
  device ignores the path MTU, and every rate below is inside the spread
  this stack shows between runs.

**Measured**, 2026-11-21, the AMD development host, by hand: the default
fleet on the fork pair with an overlay (`<vm-count>2`, 4 vCPU and 3072 MiB a
guest, `<fleet-prefix>172.29`), guests of `20261119.g2aea67d`,
`--no-metrics`, the tool and the staged `qemu/` both this tree's. The guests
are smaller than the fleet file's because the host had 11 GB free. One boot
with `<ernic-mtu>9000` in a second overlay, then the same two overlays
booted with the element absent. Every `quick-start` command exited 0; each
rate is one run.

| | `<ernic-mtu>9000` | absent |
|---|---|---|
| each guest's `rocm-ernic0`, at first login, no playbook run | mtu 9000, `maxmtu 9198` | mtu 1500 |
| `ibv_devinfo -v` | `active_mtu: 4096 (5)`, `max_mtu: 4096 (5)` | `active_mtu: 1024 (3)` |
| `/run/udev/rules.d` | `70-qemu-tool-ernic-mtu.rules`, the rule as rendered | no such file |
| `docker network inspect <stack>_l2` options | `com.docker.network.driver.mtu: 9000` | none |
| host bridge of `l2`, and both host veths | 9000 | 1500 |
| in each ernic container: `tap0`, `br0`, the `l2` veth | 9000 | 1500 |
| the `fleet` veth and bridge | 1500 | 1500 |
| `ping -M do -s 1472` between the guests | 3 of 3 | 3 of 3 |
| `ping -M do -s 8972`, each direction | 3 of 3 | not sent; `-s 1473` 0 of 3, a local error |
| `ping -M do -s 8973` | 0 of 3 | |
| `quick-start test` | exit 0 in 2 m 22 s, ok=76 and ok=72, failed=0; its `ib_send_bw` at `Mtu : 4096`, 394.39 MiB/s; ernic 1 moved 65,536,000 bytes | not run |
| `ib_send_bw -s 65536 -n 1000` | `Mtu : 4096`, 399.47 MiB/s | `Mtu : 1024`, 330.48 MiB/s |
| `ib_write_bw -s 1048576 -n 300 -m 4096` | `Mtu : 4096`, 1170.95 MiB/s | not run |
| `ib_read_bw -s 65536 -n 1000` | `Mtu : 4096`, 433.58 MiB/s | not run |
| `systemctl is-system-running`, both guests | `running` | `running` |

Each guest answered to the name the stack gave it (`qmlive-1`, `qmlive-2`),
the NIC kept its rename and its address, and its RX and TX error and drop
counters read 0 after the runs. With `tap0` of the first NIC's container put
back to 1500 by hand (`br0` followed to 1500), `ping -M do -s 8972` from
guest 1 to guest 2 was 3 of 3 and from guest 2 to guest 1 was 0 of 3, a few
seconds apart; why the first passed was not looked into. The tap was put
back and the stack taken down.

The study that came before, the same day and host, on the stage before this
one with the MTU raised by hand: the thresholds above; a guest raised while
the host path stayed at 1500 losing every frame over 1472 bytes with no
local error; `iperf3` between the guests at 2.75 Gbit/s at 9000 against
578 Mbit/s at 1500; `ib_write_bw` and `ib_read_bw` of 8 MiB messages at
`Mtu : 4096`; and RDMA rates at 4096 and at 1024 overlapping across three
tools and two sizes. Its logs are in `~/.cache/qm-live/mtu`, this change's
in `~/.cache/qm-live/mtu-impl`.

**Not run**: a guest with more than one NIC (the rule fires once a NIC), so
`helios-tray`, `mi355x-server` and `xio`; the `nvmeof` and `loopback`
backends; a fleet with `<ernic-tap>false`; guests at the fleet file's
size or at 8 vCPU; nixl or UCX (`ucx_info` is not in the guest; that UCX
takes its path MTU from the port is from memory); a value other than 9000
through the element; the optional `quick-start` tests; a kernel other than
this host's 6.18 WSL2 one, a Docker daemon with its own network MTU default,
and rootless Docker; arm64 and riscv64 guests; a libvirt domain; any CI
lane; the guest check's new lines on a guest as a script (the two
`systemctl show` answers they ask for were read off a guest by hand); and
`ansible-lint`, which does not start on this host.

**Seen and left alone.** On the published image `networkctl` shows the NIC
managed by netplan's `en*` file through its altname, with DHCP and `UseMTU`
on. Nothing answers DHCP on `l2`, so nothing has overridden the MTU; a DHCP
server there that sent an MTU option would.

## PCI ID (in-VM)

**Nothing to do on a current guest: upstream hwdata already names this
device.** `rocm_ernic_setup_pciids` defaults to `false` and the entry stays
unwritten — not because writing it is unsafe, but because it is already
there.

What changed is the id. rocm-ernic@3fb74d1 moved the emulated NIC from
`1dd8:100a` to `1dd8:1002`, and `1dd8:1002` is **a real Pensando device id**
that hwdata has always carried. What identifies *this* device is the
subsystem pair, and that is what upstream now names:

```
1dd8  AMD Pensando Systems
	1002  DSC Ethernet Controller
		1dd8 5400  ROCm Emulated RDMA NIC
```

Confirmed three ways, rather than assumed: the entry is in
<https://pci-ids.ucw.cz/v2.2/pci.ids>; a fleet guest's
`/usr/share/misc/pci.ids` already contains the `5400` line; and `lspci -nn`
on that guest reports `AMD Pensando Systems DSC Ethernet Controller
[1dd8:1002]` with nothing injected. `update-pciids` refreshes it like any
other entry — so the old warning that `update-pciids` *destroys* our entry is
inverted: it now delivers it.

**The entry is three levels deep, and the device line is not ours.** Vendor
→ device (one tab) → subsystem (two tabs), tabs and not spaces. hwdata has
named `1dd8:1002` for years, so the only line this repo could ever contribute
is the `1dd8 5400` subsystem line nested under it. `rocm_ernic_setup` writes
exactly that shape, and its presence check asks for the **subsystem** line: a
check that stopped at the device would see upstream's `1002`, skip forever,
and never write the one line that is ours.

Four parse rules, measured against pciutils 3.14 on a fleet guest and 3.10 on
the dev host rather than assumed, and pinned by `tests/test_ernic_identity.py`:

| Input | Result |
|---|---|
| correct three-level entry | parses, `-nn` names the device, `-v` names the subsystem |
| duplicate at any level | `lspci: Duplicate entry at <file>, line N`, rc 1 |
| subsystem line with no device line above it | `lspci: Parse error`, rc 1 |
| spaces instead of tabs | `lspci: Parse error`, rc 1 |

**The three refusals are version-dependent, and only the first row is a
property to rely on.** A GitHub runner's `lspci` returned 0 for the duplicate
case, which turned those three assertions red on a PR that touched none of
this. The test now probes the local `lspci` and skips the refusal cases,
naming the version, when it accepts a malformed file — and that skip is worth
reading, because on such a host `rocm_ernic_setup`'s "validate the merged
file with `lspci -i` before installing it" step cannot catch a duplicate. The
positive row stays asserted everywhere: it is the behaviour this repo
depends on.

A failure is never local to the entry — after any of those, `lspci` resolves
no names for *any* device on the bus:

```
$ lspci -i /tmp/merged.ids -nn
lspci: Duplicate entry at /tmp/merged.ids, line 27685
$ echo $?
1
```

That is why the role builds the merged file beside the real one, runs `lspci
-i` against the candidate, and only then installs it — and still parse-checks
the installed file afterwards. The merge `awk` exits 3 rather than succeeding
if it inserted nothing, because a silent no-op reads as a successful merge.

`rocm_ernic_setup_pciids` defaults to `false` all the same — on a current
guest hwdata is right and there is nothing to add. The machinery is kept,
off, because the id has moved twice already (`1022:8000` → `1dd8:100a` →
`1dd8:1002`). If it moves again to something hwdata does not carry, set
`rocm_ernic_setup_pciids` true and the four `rocm_ernic_setup_pciids_*` ids to
the new ones; the role inserts whichever of the device and subsystem lines is
missing, directly under its parent, since `pci.ids` is parsed sequentially and
an append at the end of the file lands under the class section and never
matches.

**A second thing follows from the id move.** The in-tree `ionic` driver's PCI
table has always held `1dd8:1002` and `1dd8:1003`, so the device it would not
previously bind — `100a` — is now one it claims natively:

```
$ modinfo ionic | grep 1DD8
alias: pci:v00001DD8d00001002sv*sd*bc*sc*i*
alias: pci:v00001DD8d00001003sv*sd*bc*sc*i*
```

So the `new_id` workaround described under known issues is obsolete on a
current image. The DKMS modules are still required, but for SRQ rather than
for the device appearing at all.

## The amdgpu probe (in-VM): firmware first, then the probe

The golden image carries no `/lib/firmware/amdgpu/ip_discovery.bin`, on
purpose: it belongs to the rocjitsu build serving the guest. `amdgpu-probe`
loads the driver with `discovery=2`, which reads it. So the order on a guest
with a GPU is fixed:

1. **Firmware, from the host.** `qemu-tool quick-start test` (it runs
   `vm-quickstart.yml`, whose first GPU step is `rocjitsu_setup`'s `firmware`
   tasks with `rocjitsu_setup_firmware_live`, and then probes), or
   `ansible-playbook -i HOST, vm-rocm-golden.yml --tags firmware`, or a blob
   written by `rj-ip-discovery gfx1250 FILE` in the rocjitsu container
   serving the guest and copied in by hand. The command takes an output
   path and prints nothing to copy: `rj-ip-discovery gfx1250` alone exits 1
   with `Required arguments: <generation> <output-path>`. The probe's
   refusal, `WELCOME.md` and the firmware directory's README in
   `20261117.g481c892` and every earlier image spell it without the path;
   corrected in the role, so in the next published image.
2. **The probe**, `sudo amdgpu-probe` in the guest — which step 1's first
   form has already done.

The login hint used to skip step 1: it saw a GPU and no driver and said
"sudo amdgpu-probe". The probe then failed in the driver (`-22` in dmesg)
and left amdgpu **resident with no device bound**; a second run said only
"no render nodes found", and `rmmod` of this module has been seen to GPF. The
scripts are `roles/rocjitsu_setup/files/amdgpu-probe` and `amdgpu-probe-motd`.

**`amdgpu-probe --status` prints one of six words**, changes nothing and
exits 0. The hint calls it and restates none of the detection:

| Word | State | Hint |
|---|---|---|
| `absent` | no AMD accelerator (`0x1002`, class `0x1200xx`) on the bus, amdgpu not loaded | silent |
| `nofirmware` | a GPU, amdgpu not loaded, no blob | cannot be probed yet; the host command |
| `ready` | a GPU, amdgpu not loaded, blob staged | `sudo amdgpu-probe` |
| `loaded` | amdgpu resident with the script's parameters and no accelerator left without a driver, or a load with those parameters still running | silent |
| `unbound` | resident with the right parameters, an accelerator has no `driver` link: a probe failed | the host command, then `sudo amdgpu-probe`; never rmmod |
| `stranded` | resident with other parameters | reboot |

`stranded` outranks `unbound`. `loaded` used to be printed for `unbound` too.

**A load in progress is `loaded`, not `unbound`.** `/sys/module/amdgpu` is
there for the whole of module init and the device probe runs inside it, so
until `modprobe` returns a GPU has no `driver` link. The script reads
`/sys/module/amdgpu/initstate`: anything but `live` (`coming`, or `going`
during an unload) is `loaded` from `--status`, so the hint stays silent, and
a plain run says the module is not live yet and exits 1 without writing to
`bind`. A tree with no `initstate` file is taken as live. That the kernel
shows `coming` for the length of the probe is its documented behaviour, not
something run here.

What the probe itself does in each:

- **`nofirmware`: refuses**, exit 1, before `sudo` or `modprobe` is reached,
  and prints the three ways to stage the blob. With no GPU on the bus it
  loads as it always did; the guard is about a probe that would fail.
- **`unbound`, blob present: binds without a reload.** It writes each
  unbound accelerator's address to `/sys/bus/pci/drivers/amdgpu/bind` — the
  write the last task of `firmware.yml` makes, limited to the accelerator
  class — and reports per device whether a `driver` link appeared, then
  whether there is a `/dev/dri/render*` node. Exit 1 if any did not bind.
  The write is `sudo tee`, of a name that has the form of a PCI address and
  nothing else.
- **`unbound`, blob absent:** says the blob is what is missing and that
  nothing was changed, exit 1.
- **`stranded`: lists the parameters that differ**, exit 1, and says
  reboot. It used to offer `sudo rmmod amdgpu && sudo amdgpu-probe` first,
  against its own hint for the same state.
- There is no rmmod path and no rmmod advice, and none is to be added. The
  playbook-test lane's retry loop used to `rmmod amdgpu` between attempts;
  it runs the probe again, which is the bind above.

**"Blob present" is four names**: `ip_discovery.bin` and `ip_discovery.bin.xz`
in `/lib/firmware/amdgpu` and in `/lib/firmware/updates/amdgpu`, each a
non-empty regular file (`-f` and `-s`: a directory of that name passes `-s`
alone, and a symlink to a real blob counts).
The role installs only the first. The other three are accepted because the
repo already relies on them for the packaged blobs (`updates/` searched
first, shipped as `.xz`); `.zst` and the per-kernel directories are not,
since nothing here establishes this kernel reads them. A guard that is too
narrow refuses a probe that would have worked, and there is no override
flag, so widen it if a blob is ever installed somewhere else.

**The test seam is `AMDGPU_PROBE_TEST_ROOT`**, a root prefix for every path
both scripts read, honoured only when that directory holds the marker file
`.amdgpu-probe-test-root`; the variable alone is ignored. `sudo` resets the
environment and pam_motd does not pass a caller's, so neither reaches a real
run. With a test root the `bind` write is a plain `tee`, never `sudo tee`,
so the seam cannot have root write into a tree the caller built; the load
is still `sudo modprobe`, which is why every caller asks `--status` before
it runs the probe. `tests/test_amdgpu_probe.py` runs both scripts through it
in every state, with stub `sudo`, `modprobe` and `tee` first on `PATH`. The
same seam is how
an image without the guard is kept from being published: `rocjitsu_setup`'s
`amdgpu.yml` during the bake, and `qemu/checks/rocm-golden.sh` on the booted
image before the push, build a scratch tree with a GPU and no blob and
require `nofirmware`, a refusal that calls nothing, and a hint that names the
host command and does not offer the probe. Each asks `--status` first, so a
copy with no seam fails there and never reaches the run that would load a
driver.

**A with-device run of `rocm-golden.sh` passes
`ROCM_GOLDEN_EXPECT_PROBE=nofirmware`, not `ready`.** The check asserts the
image has no blob, so `ready` cannot be true where it runs. The playbook-test
lane was changed; a caller outside this repo that still passes `ready` will
fail against a new image.

**`vm-quickstart.yml` probes an `unbound` guest, and waits for a GPU, not
for `/dev/kfd`.** amdgpu creates `/dev/kfd` before it registers with the PCI
bus, so the node is there after a probe that bound nothing. The play gated
the probe on that node being absent and then waited for it, so on a guest
that was unbound with a blob that already matched — the firmware tasks
re-bind only when they installed something — it skipped the probe, passed
the wait, and failed in the GPU tests with nothing naming the cause. It now
asks `amdgpu-probe --status` of a resident module and runs the probe when
the answer is `unbound`; any other resident state is left alone, as before,
because a published image's probe exits 1 on a second run when it finds no
render node and a consumer may have loaded the driver with their own
parameters. The wait is for a named node under
`/sys/class/kfd/kfd/topology/nodes`, the test the playbook-test lane and the
report script already use, and its failure prints the status word.
`--status` is asked only when `/dev/kfd` exists: a probe from before the
flag takes it for a plain run, which on a resident module loads nothing.

**This is in `20261117.g481c892`, which the fleet files pull, and not in
the image before it.** The image
published as `20261117.g80c17f8` has the old hint and the old probe: a
guest from it says "sudo amdgpu-probe" with no blob staged, and doing so
strands it as above. `qemu-tool quick-start test` from the host recovers
such a guest without a reboot — the firmware tasks install the blob and
re-bind — as long as nobody has unloaded the module. The exception is a
guest from that image whose blob was then staged by hand: the install
changes nothing, so nothing re-binds, and its probe reports `loaded` and has
no bind of its own. The wait above fails on it and says so; it needs the
guest restarted, or the `bind` write above made by hand.

What the publish run of `20261117.g481c892` ran of this: the bake's two
assertions and the guest check's, each against the installed scripts and a
scratch tree, and the probe's ordinary load of amdgpu in the gate's GPU test
stage, after the firmware stage had staged the blob. Not in that run: the
refusal with a real GPU on the bus and no blob, the hint at a real login,
and the `bind` recovery after a failed probe. The playbook-test lane asks
the first of those, since it runs the check with the GPU attached and
`ROCM_GOLDEN_EXPECT_PROBE=nofirmware`, and it passed on the pull request
that made this change; its log was not read for this. All three have since
been seen on pulled guests of that image, by hand on the dev host: the
refusal with `lsmod` counting no amdgpu before or after, the hint at a real
pty login, and the recovery from a real failed probe both ways, through
`quick-start test` and through the probe's own `bind` after a blob staged
by hand, with no reload and no oops. See "`20261117.g481c892`, pulled and
booted" above. Not seen: more than one GPU on the bus, and the `stranded`
state on a real guest.

## ROCm 10.2 and amdgpu-dkms 7.2.3

**The golden bake installs ROCm 10.2 and amdgpu driver release 31.70 since
2026-11-19**: `rocm_line_pin` and `rocm_setup_amdgpu_driver_version` in
`vm-rocm-golden.yml`, which were `10.1` and `31.60`. The two pins are
independent; the owner moved them together. 31.70 is amdgpu-dkms 7.2.3
where 31.60 was 7.1.9. **Every published image, and so every fleet guest,
is still 10.1 and 7.1.9**, and much of this file records what was measured
on those: a figure or path that says 10.1 is that image's.

What the driver move changed in `amdgpu-emu-patches.py`, each found by a
bake that stopped:

| Patch | On 7.2.3 |
|---|---|
| `kfd_atomics`, `ras_vbios`, `panel_type` | apply as on 7.1.9 |
| `kfd_ptrace_gate` | **not needed**. 7.2.3 no longer open-codes the gate; `kfd_process_queue_manager.c` calls `kcl_task_ptrace_dumpable_denied()`, a helper in the driver's own compatibility layer, and the module links on kernel 7.2.6. The script recognises the call and leaves the file alone |
| `amd_vsdb_freesync`, new | **needed**. `get_amd_vsdb()` copies four freesync members out of `display_info.amd_vsdb` under `HAVE_DRM_DISPLAY_INFO_AMD_VSDB`, whose probe says yes on mainline; mainline's struct has `replay_mode` and `version` and none of the four, so `amdgpu_dm_connector.c` does not compile. The patch adds a probe and guards the four lines. The same kind of bug as `panel_type`, nothing to do with emulation |

- **A patch function returns True, False or None**, printed as `patched`,
  `already applied` and `not needed`. `rocjitsu_setup`'s `dkms` tasks write
  the last two sets to `/etc/amdgpu-emu-patches.json` (`carried`,
  `not_needed`) and the stamp's `amdgpu_patches` and
  `amdgpu_patches_not_needed` are read from it. The list used to be typed
  into the playbook, and on the first 7.2.3 image it named four patches,
  one of which had applied nothing, and left out the fifth. The record
  and the stamp fields were first written by the CI bake below.
- **A patch whose target is gone prints the source it found**
  (`near()` in the script), and a failed `dkms build` prints the errors of
  `make.log` and its last 30 lines. The guest is gone by the time a bake's
  failure is read, and both were added because the reason was in it.
- **`qemu/checks/rocm-golden.sh` accepts either the ptrace patch's marker
  or the driver's helper**, with a message; that assertion was a bare
  `grep -q` and failed the whole check on a 7.2.3 image in silence. It also
  fails a source that reads the freesync members with no guard. Its amdgpu
  assertions were run against a guest of the image below and pass; the
  whole check was run there with the old ptrace line removed and exits 0.

**The versionless `/opt/rocm` has seven links from the next bake, where it
had two.** A user building against `/opt/rocm/include` on 2026-11-26 found
only `bin` and `lib`. Upstream's install page says to set `ROCM_PATH`,
`PATH` and `LD_LIBRARY_PATH`, which the image does (`/etc/environment`),
and says nothing of the layout. The names come from the postinst of
upstream's `amdrocm-core<line>-gfx*` metapackage, read on the dev host
(`/var/lib/dpkg/info/amdrocm-core10.2-gfx1250.postinst`): it registers
`bin`, `lib`, `include`, `llvm`, `amdgcn`, `libexec` and `share` under
`/opt/rocm` with `update-alternatives`, plus `core` and `core-10`. The
bake's minimal install does not pull that package (it would bring every
math library). Since `sbates130272.batesste` 4.0.0 `rocm_setup` registers
the same names with `update-alternatives` on a minimal install, and
exports `ROCM_PATH` from `/etc/profile.d/rocm.sh`; `rocjitsu_setup`'s
`rocm_env` tasks, which linked the seven by hand and wrote
`/etc/profile.d/rocm-path.sh`, now only check both for the pinned line
and remove that file from a guest that has it. They still write
`/etc/environment`, which the role does not. The guest check requires each
name to resolve into `ROCM_PATH`. Not baked.
`perftest_setup` and `fio_hipfile_setup` still take the versioned path;
their comments that `/opt/rocm` has no `include` describe images up to
`20261119.g2aea67d`.

**One image, baked by hand on the dev host on 2026-11-19, and it is not one
clean bake**: a full `gen-vm --bake` that stopped at the ptrace patch, then
four `--ansible-only` reruns from the rocjitsu play
(`ANSIBLE_EXTRA_ARGS='--start-at-task "Generate and install the GPU
firmware"'`), the last of which finished: 6.66 GiB compacted to 2.16 GiB.
Baked at 24 vCPU and 24576 MiB from an uncommitted tree.

A guest of it with no device, read over SSH:

| What | Measured |
|---|---|
| ROCm | eleven `amdrocm-*` packages at `10.2.0-2`, `/opt/rocm/core-10.2` and nothing of 10.1 or 10.0 |
| HIP and hipFile | `libamdhip64.so.7.17.26434`, `libhipfile.so.0.6.0`; 10.1 had 7.16 and 0.5.0, on the dev host. `hipcc` compiled `vector_add.hip` for gfx1250 |
| amdgpu | `amdgpu/7.2.3-2428518.26.04` installed for `7.2.6-070206-generic`, loaded from `updates/dkms`; one kernel; `amdgpu-probe --status` says `absent` |
| ionic, `ionic_rdma`, `ernic_p4` | the `srcversion`s of `20261117.g481c892` |
| perftest, fio | the ROCm perftest at the pin, validator `sse4.2`; `fio-3.43` with `libhipfile` at `/opt/fio-hipfile/bin/fio`, a bare `fio` still `/usr/bin/fio`. The first image with the baked fio |
| failed units | `rocm-ernic-netcfg.service` alone, as expected with no NIC |

Also seen there, and not changed then (both were closed on 2026-12-02; see
"Published ports, and who can reach a stack"): password SSH login is still
open, as on the published images; `/var/lib/shim-signed/mok/MOK.priv`, the
key DKMS
signs modules with, is in the image and would be published with it
(whether earlier images have one was not checked); `/etc/motd.d/qemu-minimal`
prints the bake's hostname and `ROCm prefix: unknown`; about 327 MB of
uv-installed ansible is in the baked account's home; and
`amdrocm-blas-dev10.2` is headers with no library.

**Two guests of it under `quick-start`, the default fleet on the fork
pair, 8 vCPU and 8192 MiB each, one boot, every run exit 0:**

| Run | Recap, guest 1 / guest 2 | Result |
|---|---|---|
| `test` | ok=76 / ok=72, failed=0, 1 m 34 s | amdgpu 7.2.3 bound the pinned rocjitsu server and `vector_add` passed; `ib_send_bw` 568.98 MiB/s, ernic 1 moved 65,536,000 bytes; NVMe write/read 141.0/183.0 and 142.0/190.0 MiB/s |
| `test --sdxi-test --p4-test --hipfile-test` | ok=114 / ok=99, failed=0, 2 m 26 s | SDXI copy verified on both; P4 fp8 202.5 MB/s, avg 1.295 ms; hipFile read 297.6 and 307.5 MB/s, verified; fio 340.7 and 338.9 MB/s |
| `test --rocm-rdma-test --rocm-rdma-mode dmabuf` | ok=94 / ok=71, failed=0, 1 m 18 s | 656.57 MiB/s, `VALIDATION: PASSED - 7 chunks, 58720256 bytes` |

- **That is the first run of the hipFile play on a guest**, mkfs, mount,
  compile, both reads and the baked fio included, and the first
  `--rocm-rdma-test` on an image that carries the ROCm perftest, with no
  role applied by hand.
- **The hipFile rates are below the 831 and 959 MB/s recorded for 10.1,
  and two guests reading at once is part of why, not all of it.** The
  option was on (`vram-dev=rocjitsu-1,vram-bar=0` on the QEMU command
  line). The play runs on both guests at the same moment; the 10.1 figures
  were one guest at a time. So the same test was run three more times on
  the same boot, twice with `ANSIBLE_FORKS=1` in the environment, which
  makes Ansible take the guests one after the other, and once more as
  before:

  | Run | hipFile read, guest 1 / 2 | fio, guest 1 / 2 |
  |---|---|---|
  | both guests at once, first | 297.6 / 307.5 MB/s | 340.7 / 338.9 MB/s |
  | one at a time | 450.4 / 535.4 | 497.1 / 520.2 |
  | one at a time, again | 477.1 / 501.9 | 512.3 / 438.6 |
  | both at once, again | 300.2 / 308.9 | 340.7 / 340.7 |

  The NVMe is emulated and its file is in the host's page cache, so a
  read is a copy inside QEMU from memory into the GPU's mapped VRAM, and
  two guests doing it together run at about 0.6 of the rate of one. The
  owner's reading is that they contend for the host; which resource was
  not measured. What is still unexplained is the rest: one guest alone
  reads 450 to 535 MB/s here against 831 on 10.1. What differs there:
  hipFile 0.6 and HIP 7.17, fio 3.43 baked where it was a master commit
  built in the guest, and the play where it was the report script. The
  report benches were not run on this image, which is the like-for-like
  comparison.
- Each guest took the name the stack gave it (`g102-1`), the first time
  the rename has been seen in a stack.
- **`quick-start` has no way to be given a local backing file.** This run
  staged one by hand in a scratch directory: a copy of the image as
  `<prefix>-1-backing.qcow2`, two overlays made with `gen-vm
  --backing-file`, the image's key linked as `<key-dir>/id_rsa`, and
  `<key-dir>/image-ref` holding the fleet's `<backing-ref>` exactly, so
  that `fetch_key` leaves the key alone. A wrong `image-ref` makes `up`
  pull the published image's key over it, and the guests then refuse the
  login.

**A clean bake at these pins has passed in CI once**: PR #241's playbook-test run at `67259e3` on 2026-11-19 (run 44602137682),
from the cloud image, in 34 m 31 s for the job. The bake's recap was
`ok=585 changed=211 failed=0`; the guest check passed whole and unmodified
on the amdgpu-dkms 7.2.3 guest; the configure and firmware stages passed
and the lane's steps after them found the baked SRQ + P4 driver still
loaded, this repository's naming rules, no git URL rewrite and the guest's
name; and amdgpu loaded with a KFD node behind the stack. The compiler
cache hit 554 of 2286 calls and missed 1732: the driver release is in the
key, so amdgpu compiled cold and the bake saved a new entry. That lane
renders `<p4-enable>false` and runs none of the optional `quick-start`
tests, so P4, hipFile and the GPU-memory RDMA test on a 10.2 guest are
still the by-hand boot above alone.

Not run: `helios-tray` and `mi355x-server`, guests at 4 vCPU, and the
report benches on a 10.2 guest.

**`gen-vm --ansible-only` after a failed bake logs in with the generated
key.** A bake writes the sidecar only on success, so the image a failed one
left has none, and the rerun offered the guest no key and would have waited
out its 600 s. `_inherit_key` now falls back to
`<images>/keys/<vm-name>_id_rsa` when both halves are there.

**`gen-vm` installs the collections once per `requirements.yml`.**
`ansible-galaxy` reinstalls a git requirement on every run, 37 s measured
for the rocm-ernic entry. `_ensure_ansible_collection` records the file's
sha256 in `<collections>/ansible_collections/.qemu-tool-requirements.sha256`
and skips galaxy when it matches; remove that file to install again. It
does not notice a collection changed or removed by hand.

**A run holds the collections directory while its playbook reads from
it**, since 2026-12-02: a shared `flock` on
`<collections>/.qemu-tool-collections.lock`, kept open by the `ExitStack`
of `_run_ansible` until the playbook is over; installing takes it
exclusively. What a run with another `requirements.yml` does when it
cannot have the lock:

| Directory | Then |
|---|---|
| galaxy's default, `~/.ansible/collections` | installs into `$XDG_CACHE_HOME/qemu-tool/collections/<first 12 of the digest>` and gives galaxy and the playbook `ANSIBLE_COLLECTIONS_PATH=<that>:/usr/share/ansible/collections` |
| one the caller named in `ANSIBLE_COLLECTIONS_PATH` | stops, naming the directory, before a guest is booted |

- A directory nobody holds is reinstalled in place, as it always was: one
  checkout whose pin moved, and two checkouts that bake in turn.
- Two runs of one `requirements.yml` share the directory.
- Two runs that start at the same moment on a directory that needs
  installing: one installs, the other takes a directory of its own. That
  is one install more than needed and nothing worse.
- A private directory is kept, and found again by a later run that is
  turned away the same way. Nothing removes one.
- A filesystem with no `flock`, or a directory that cannot be made, is
  used unheld, as before.
- Seen with two real processes and a stand-in `ansible-galaxy`: the second,
  with another file, went to its own directory and left the first's
  record alone; a third, after the first had finished, reinstalled in
  place. **Not run**: two real bakes at once.

## The batesste collection at 4.1.0

`ansible/requirements.yml` pins `sbates130272.batesste` at 4.1.0 since
2026-11-30; it was 3.4.0. 4.0.0 is the major. The owner took every new
default, so the playbooks turn nothing off, and three of them are stated in
the golden ROCm play so that they read as decisions.

| What the roles now do | Here |
|---|---|
| `rocm_setup` runs `apt autoremove --purge` after the ROCm install (`rocm_setup_autoremove_rocm`) | **on, and an autoremove in a bake is allowed.** The rule was "never autoremove". What stays: the kernel purge in `image_slim` and the rdma-core purge pass `autoremove: false`, because each guard is shown an exact list |
| `rocm_setup_package_state: latest` | on. No difference from the cloud image; an `--ansible-only` rerun takes newer patch revisions of the pinned line |
| the `rocm-version` textfile collector: `/usr/local/bin/rocm-version.sh`, `rocm-version.service` and an hourly `rocm-version.timer`, `rocm_version_*` and `amdgpu_dkms_*` through `fleet-node` | on. The bake runs it once while amdgpu-dkms is still unbuilt, so the baked `rocm-version.prom` says no DKMS module until the timer runs, two minutes after a boot |
| `rocm_setup` registers `/opt/rocm/{bin,lib,include,llvm,amdgcn,libexec,share}`, `/opt/rocm/core`, `/opt/rocm/core-<major>` and `/usr/bin` links for `hipcc`, `rocminfo`, `amd-smi` and the clang tools, and exports `ROCM_PATH` from `/etc/profile.d/rocm.sh` | `rocjitsu_setup`'s `rocm_env` tasks check both and no longer make either |
| `gh` from GitHub's APT repository (the `github_cli` role, included by `fave_packages` and by `git_setup`) | taken: the image has `/etc/apt/sources.list.d/github-cli.sources`, its keyring and `python3-debian`, `gh` is whatever was latest on the bake's day, and a bake has to reach `cli.github.com` |
| `fave_packages` removes the apt `pipx`, and `ansible`, `ansible-core`, `ansible-lint` if apt has them | `pipx` is gone from `qemu/packages.d/rocm-golden.txt` |
| `fave_packages` installs ansible, ansible-core and ansible-lint in one uv tool environment for the login user, and the uv tools `pyspelling`, `codespell` and `yamllint`; apt gains `jq`, `shellcheck`, `python3-jinja2` and `python3-pytest` | taken. The size was not measured, and the slim pass does not touch `~/.local/share/uv` |
| roles include `check_platform` and `github_cli` by short name | resolves inside the collection ahead of `ANSIBLE_ROLES_PATH`: run on ansible-core 2.21.7 with a scratch collection and a same-named role on the roles path |

`user_setup` changed only in `| bool` guards: it still removes snapd
without a purge, at the same two lines.

**`gen-vm --ca-cert` tells the playbook, not only the guest.** The flag
writes the certificate into the guest's system trust store at first boot.
uv has a root list of its own and ignores that store, and 4.x runs
`uv tool install` for ansible and the extra tools, so the first bake on the
dev host (behind ZScaler, 2026-11-30) failed at "Install ansible and
ansible-lint for the login user via uv" with `invalid peer certificate:
UnknownIssuer` for `pypi.org`, the `github_cli` downloads before it having
passed. `gen_vm._ca_extra_vars()` now passes
`-e fave_packages_uv_system_certs=true` whenever a CA is named, ahead of
`ANSIBLE_EXTRA_ARGS`, and nothing otherwise, so a bake in CI writes no
`~/.config/uv/uv.toml` into a published image.

- `--ansible-only` needs the flag again: that run does no cloud-init and
  only reads the flag to know what to tell the playbook.
- The file's name must end `.crt`: `gen-vm` keeps the name and
  `update-ca-certificates` reads no other suffix. On the dev host that is
  `/usr/local/share/ca-certificates/amd-corp-cert-zscalar.crt`. `AMD_CERT`
  there is the certificate's base64 text, not a path.
- It covers uv run as the login user, which is every uv call in a bake.

**Baked twice on the dev host, 2026-12-01, by hand, and the guest check
passes on both.** Each from the cloud image with `gen-vm --bake --xml
qemu/stacks/rocm-golden.xml --no-compact --ca-cert <the ZScaler cert>`, a
scratch images directory, a cold compiler cache of its own, and
`ANSIBLE_COLLECTIONS_PATH` naming a collections directory of its own (next
paragraph). Each image was then booted with `run-vm`, no device attached,
and `qemu/checks/rocm-golden.sh` run against it over `qemu-tool ssh`.

| | stock kernel | the dma-buf kernel |
|---|---|---|
| tree | the bump and the `--ca-cert` change | the same with the dma-buf kernel commit, packages from a local directory (`rocm_ernic_setup_kernel_debs_dir`) |
| recap | ok=621 changed=194 failed=0 rescued=1, over two runs: the first stopped on one package `archive.ubuntu.com` did not serve, and `--ansible-only` resumed the guest | ok=626 changed=212 failed=0 rescued=1, one run |
| guest check | exit 0, on `7.2.6-070206-generic` | exit 0, on `7.2.6-dmabuf` |
| image, uncompacted | 6.65 GiB | 7.08 GiB |

The one rescue in each is the collection's device check with no NIC, as
before. What the three open questions turned out to be, the same in both:

- **The autoremove removed nothing**: the task reported `ok`. It runs
  before the kernel purge, which is what orphans the eleven packages the
  finished image can still autoremove (`apt-get -s autoremove` counted 11
  on the first image), so it does not reach those.
- **`rocm-version.service` exits 0 with no GPU.** The timer is enabled and
  active. On the booted image the file read `rocm_version_info
  {version="10.2.0"}`, `rocm_hip_version_info
  {hip_version="7.17.26434-0000000"}`, `amdgpu_dkms_present 1` and
  `amdgpu_dkms_version_info{dkms_version="31.70.0.0"}`.
- **Size**: the uv tool environments are 318 MB in the login user's home
  (ansible 15.0.0, codespell, pyspelling, yamllint). No image from before
  the bump was baked the same way to compare the whole with.

Also read off the first image: `gh` 2.106.0 from `github-cli.sources`;
`pipx` not installed; all seven `/opt/rocm` names and `core`, `core-10` as
alternatives links, `/usr/bin/hipcc` resolving into the prefix, no
`rocm-path.sh`, and a login shell's `ROCM_PATH` `/opt/rocm/core-10.2`; the
only failed unit `rocm-ernic-netcfg.service`, as on any boot with no NIC.
Both images carry the corporate CA and `system-certs = true` in the login
user's `uv.toml`, so neither is one to publish.

**Two checkouts with different pins share one collections directory, and a
bake in one breaks a bake in the other.** `gen-vm` installs into
`~/.ansible/collections` whenever `requirements.yml` differs from what it
recorded there. On 2026-11-30 a bake in a worktree that still pinned 3.4.0
started while a bake of 4.1.0 was in its ROCm play: it reinstalled 3.4.0,
and the running play, which had the 4.1.0 task list in memory, failed at
"Install the rocm-version collector script" with `Could not find or access
'rocm-version.sh'`. The published 4.1.0 has the file. `gen-vm` now holds the
directory while a playbook reads from it and sends the other run to a
directory of its own; see "`gen-vm` installs the collections once per
`requirements.yml`". `ANSIBLE_COLLECTIONS_PATH=<dir>` still gives a bake
its own by hand: `gen-vm` installs into the first entry and the playbook
reads from it.

**Not run with 4.1.0**: a guest with its devices attached (`quick-start
test`), so amdgpu binding under this bake and the collector's series
through Prometheus are unseen; a bake with no `--ca-cert`, which is every
CI bake; and any lane.

### 4.3.0, since 2026-12-16

`ansible/requirements.yml` pins 4.3.0; it was 4.1.0. Read between the tags
in the collection's repository (`git diff v4.1.0 v4.3.0`), not run:

| What 4.2.0 and 4.3.0 add | Here |
|---|---|
| `fave_packages` removes old kernels and their DKMS leftovers (`kernel-cleanup.sh`) | **off.** `fave_packages_kernel_cleanup_enable` is false by default and no playbook here sets it, so it neither runs in a bake nor fights `image_slim`'s purge. Were it turned on: it keeps the running kernel and the newest two, and its patterns match Ubuntu ABIs and release names (`7.0.0-48-generic`), which the mainline `7.2.6-070206-generic` also fits |
| `rocm_setup` raises the GPU-mappable memory limit (`rocm_setup_gtt_size_gib`) | off: deliberately undefined, for unified-memory hosts only |
| `rocm_setup` fails on an empty `rocm-latest` version, and `rocm-latest` curls with retries | on, and only when a `latest` lookup is asked for; the bake pins `rocm_line_pin` |
| `rocm_setup` drops a ROCm sources file only when one of its repos is named in apt's error | on; the old probe dropped it on any failure |
| `rocm_setup` skips the GPU checks when every AMD GPU is bound to `vfio-pci` or `pci-stub` | on; a bake has no GPU |
| `python3-argcomplete` named in `fave_packages`; `go_setup`, the lemonade changes and check-mode fixes | the first is taken, the rest are roles or modes no playbook here uses |

`requirements.yml` is in the compiler-cache key, so the first bake after
this is cold. **Not run**: a bake or a guest on 4.3.0. The playbook-test
lane on the pull request that moved the pin is the first.

## quick-start: ssh with a full agent, and a second `up`

Two faults a first-time user reported on 2026-11-26, both silent, both
fixed on `fix/quick-start-ssh-and-rerun` and both seen on a live guest on
2026-11-27 (one scratch guest of `20261119.g2aea67d`, the dev host).

**Every ssh that names a key passes `IdentitiesOnly=yes`.** ssh offers an
agent's keys before a key given with `-i` that the agent does not hold, and
the guest's sshd allows six attempts. With six keys in an agent the wait
for the guests could never log in, printed dots for fifteen minutes at a
healthy guest, and ran up sshd's per-source penalties.

- The sites: `quick_start._SSH_PROBE_OPTIONS` (the wait, which also has
  `IdentityAgent=none` and `BatchMode=yes`, and a closed stdin),
  `inspect.SSH_ONLY_THIS_KEY` (`qemu-tool ssh` and the command `inspect`
  prints, only when a key was found), `gen_vm._ssh_identity_args`, and the
  two playbook runs, through `ANSIBLE_SSH_EXTRA_ARGS` in the child's
  environment (`quick_start._playbook_env`, and `gen-vm`'s `ansible_env`).
  In the environment so that `_playbook_command` and the generated
  inventory do not change; a value the caller exported is kept.
- It does not turn agent forwarding off: `qemu-tool ssh VM -- ...` with
  `-A` still forwards.
- The wait keeps ssh's last line and prints it when it gives up, and every
  five seconds asks `_running_guests`: a guest whose `qemu-N` container has
  exited fails at once with its last log lines.
- Seen: with a throwaway agent of six keys, the old probe's command got
  `Too many authentication failures` and the new one logged in; `ansible -m
  ping` through the stack's inventory was `UNREACHABLE` without the
  variable and `SUCCESS` with it.

**A stack's own ports are its own, and a changed render is never handed to
compose under running guests.** `_resolve_ports` and the re-check in `up()`
asked only whether a port could be bound, so a second `up` saw the ports
the stack's own qemu containers publish as taken, moved them and
re-rendered. Compose then recreated the qemu services alone, and a guest
cannot attach to device servers an earlier QEMU used.

- `quick_start._own_ports(state)` reads the host ports of the project's
  running containers; a port in it is not "in use", on the Linux side or in
  the Windows listing.
- `_refuse_recreate` sits between `generate_stack` and `up`: when the
  rendered `docker-compose.yml` differs from the one that was there and
  `_running_guests` is not empty, it stops with nothing started or stopped.
  That covers every way a rerun can differ (another `--filesystem`,
  `--vfu-doorbell`, `--no-metrics`, an edited fleet file), not only ports.
  The layers in the stack directory are the new settings by then; the
  message says to `down` first or to use the stack's flags.
- `up()` no longer answers a failed `compose up` with a `down` when the
  stack was running before the command started.
- Seen on a one-guest scratch stack: `up` again with the same flags printed
  "already running", left the qemu container's id and start time as they
  were and exited 0; `up` without the share it was started with exited 1
  with the container untouched.
- Not covered: servers left up after their guests exited. `up` then starts
  the guests against used servers, they exit, and the wait now says so
  within seconds. `down` and `up` is the cure.

## A host directory shared with a guest

`run-vm --filesystem DIR [--filesystem-readonly]`, a fleet's
`<vm-filesystem>` with `<vm-filesystem-writable>`, and `quick-start
--filesystem DIR [--filesystem-readonly]`. The channel is virtio-9p with the
mount tag `hostfs` (`run_vm.HOSTFS_TAG`); the golden image's
`qemu-tool-hostfs` unit mounts it at `/mnt/host`. Asked for by the same
user; the owner's requirement was that the guest user has good permissions
and ownership and the host is not messed up, with QEMU usually in a
container.

**The host side: QEMU does every access as itself.**

- `run_vm.virtfs_security_model(euid)`: `none` when QEMU is not root, which
  is every stack (the qemu container runs as `CONTAINER_USER`) and every
  ordinary `run-vm`. A file a guest makes is the caller's on the host, with
  its real mode and real symlinks, whoever made it in the guest; a guest
  `chown` gets EPERM. Root: `mapped-xattr`, so root in the guest cannot
  leave root-owned or setuid files on the host. It was `passthrough`,
  which wants a root QEMU.
- `multidevs=remap`, and `readonly=on` for a read-only share. The
  `memory-backend-memfd,id=mem0,size=2G` object that rode along with every
  share is gone: nothing used it.
- `run-vm` refuses a share that is not a directory (in a stack, inside the
  qemu container) and a path with a comma.
- **A fleet's share is read-only unless `<vm-filesystem-writable>true`.**
  That default predates this and is deliberate: N guests mount one
  directory. Read-only renders `:ro` on the bind mount and
  `--filesystem-readonly` on each `qemu-N`; writable renders neither.
  `settings.vm_overrides` follows it, so `run-vm --xml` outside a stack is
  read-only too, where it used to be writable. `run-vm --filesystem` typed
  by hand is writable unless `--filesystem-readonly`.
- `gen_compose._check_filesystem` refuses a share that is not an absolute
  path or has a colon (compose would take a relative one for a named
  volume), and `<vm-filesystem-writable>` with no share.
- No committed stack sets either element, so none was regenerated.

**`quick-start --filesystem DIR` shares writable**, which is what the flag
is for. It writes `overlay-share.xml` (in `_LAYER_ORDER` after the images
layer) on `up` and `all`, and an `up` without the flag takes an earlier
run's layer away, as the doorbell layer is. It notes on stderr, and does
not refuse, a share that holds the caller's home. `_share_note` prints the
directory and the by-hand mount command after `up` and in the summary.

**The guest side is `rocm_ernic_setup`'s `hostfs` tasks**
(`files/qemu-tool-hostfs.sh`, `/etc/default/qemu-tool-hostfs`,
`qemu-tool-hostfs.service`), included from `network.yml` behind
`rocm_ernic_setup_hostfs`, not behind the NIC switch.

- With no 9p channel (virtio device type `0x0009`) the script says so and
  exits 0, which is every guest without a share.
- **`cache=mmap` is required.** Measured: 5.3 MB/s write and 6.6 MB/s read
  of 100 MiB with no cache option; 161 and 288 MB/s with `mmap`; 185 and
  199 with `loose`, which can show a stale file and is not used.
- **The uid.** The guest sees the caller's uid as the owner of everything.
  When that is the login user's uid the share is mounted as it is. When it
  is not, the login user is "other" to every file. 9p has no id-mapped
  mounts (`v9fs_fs_type` has no `FS_ALLOW_IDMAP`, read at mainline), so
  the share is mounted at `/run/qemu-tool/hostfs/raw`, under a directory
  only root can enter, and shown at `/mnt/host` through `bindfs
  --map=<host uid>/<user uid>:@<host gid>/@<user gid>`. A share owned by
  root is not mapped. `bindfs` is in the package manifest and the tasks
  install it; without it the share is mounted and the script says what is
  missing.
- `qemu/checks/rocm-golden.sh` asserts, between its `host share` markers
  and with no share needed: the script, the unit enabled and not failed,
  `bindfs`, the two modules, and that a guest that has a channel has it
  mounted.
- **Nothing installs the unit after boot**, so guests of
  `20261119.g2aea67d` mount by hand until an image baked from this is
  published and `<backing-ref>` moves. `tests/test_host_share.py` fails a
  playbook run after boot that names it.

**Why not virtiofs.** It would do the id mapping on the host
(`virtiofsd --translate-uid`), and faster. The QEMU image has the
`vhost-user-fs` device and no `virtiofsd`, and its Ubuntu 24.04 archive's
1.10 predates the translate options (from memory, not checked). That is a
batesste-ci-images change.

**Seen**, 2026-11-27, the dev host, guests of `20261119.g2aea67d` with the
script copied in and `bindfs` installed by hand:

| Run | Result |
|---|---|
| host QEMU as uid 1000, `none`, guest user 1000 | reads and writes; host files uid 1000, modes and symlinks as made |
| the same, guest root | writes land as uid 1000 on the host; `chown` refused |
| the same, a guest user of uid 4242, no mapping | reads world-readable files; cannot write, cannot enter a 0700 directory |
| the script with that user as the login user | `bindfs` view; the user reads, writes, makes symlinks and directories; host files uid 1000; `/run/qemu-tool/hostfs/raw` denied to them |
| `run-vm --filesystem --filesystem-readonly` | mounts; the user and root both get "Read-only file system" |
| `quick-start --filesystem` on a one-guest stack, QEMU in the container as 1000:1000 | writable bind mount; guest user and guest root files both uid 1000 on the host; 100 MiB with fsync at 104 MB/s |

**Not run**: a bake, so the tasks, the unit at boot and the guest check's
block have run against nothing but the tests; a host uid that really
differs (the dev host's is 1000, so the mapping was shown with a second
guest user); a root QEMU and `mapped-xattr`; a per-guest list of shares;
two guests writing one share; a build in the share; SELinux or rootless
Docker; `ansible-lint` on the new tasks.

## Known issues / open bugs

See `rocm-ernic-enablement.md` for the full tracking list. Short version:

1. Worker `server_ip` ARP hijack when VM IP = `192.168.100.1` — use `.11`/`.12`
2. The collection is not on Galaxy and will not be — upstream renamed it
   `rocm.ernic` (0.3.0) and stopped publishing; what Galaxy still has is
   0.1.0 under the old name, the pre-ionic collection. `requirements.yml`
   pins an upstream git SHA. Upstream means to attach a built collection to
   a GitHub release tagged `ernic-ansible-v<version>`; no such tag exists
   yet, so there is nothing but a commit to pin
3. **Killing perftest mid-run breaks VM device context** — killing `ib_send_bw`
   or any perftest process mid-operation (SIGTERM/SIGKILL) leaves the guest
   RDMA driver in a broken state. `ibv_devinfo` reports "Failed to open device"
   or "wasn't found". `rmmod`/`modprobe` hangs for 2 min (DSR timeout) and the
   device does not recover. **Full stack restart required** (`docker compose down
   && up`). Avoid killing tests; let them run to completion or use `ib_send_bw
   --iters 100` to keep runs short.

4. **A mesh-manager crash requires full stack restart** — if the manager
   (`ernic-1`; `ernic-hub` in the old hand-written two-VM stack) crashes and
   restarts (visible in `docker compose logs ernic-1` as a re-initialization
   from the top), the guest driver enters a DSR initialization timeout
   (`-ETIMEDOUT`) on the next `modprobe ionic_rdma`. The vfio-user session
   held by QEMU becomes stale and cannot be recovered by reloading modules alone.
   **Fix: `docker compose down && docker compose up`** (all containers, not just
   the qemu ones). Restarting only the QEMU containers is insufficient because
   every worker also needs a fresh TCP mesh connection to the new manager.

5. **perftest server dies if SSH session closes** — `nohup`/`disown` is not
   sufficient; the server exits with no output when the parent SSH session ends.
   Workaround: keep the SSH session alive (run server in foreground in a
   background job `&` and let the shell wait) or use `screen`/`tmux` inside
   the VM. Example:
   ```bash
   # terminal 1 — server (keep session open)
   ssh -p 2223 local-vm "ib_send_bw -d rocm-rdma-ernic0"
   # terminal 2 — client
   ssh -p 2222 local-vm "ib_send_bw -d rocm-rdma-ernic0 192.168.100.12"
   ```

6. **Pinning the collection does not pin the sources** — `ernic_source`
   clones rocm-ernic again on the controller, at `ernic_source_repo_version`,
   which has no default: the role fails when it is unset. Every play that
   runs a `rocm.ernic` role sets it to
   `ernic_source_pin`, in
   [`vm-rocm-golden.yml`](ansible/playbooks/vm-rocm-golden.yml). That is on
   purpose a different commit from the collection's; see "Two pins of
   rocm-ernic".
7. **`ernic_nic_subnet` is now a role default upstream** (rocm-ernic@1484557),
   but it still has to be repeated at play-var level in `vm-rocm-golden.yml`'s
   configure play because role defaults are not in scope when play vars are
   evaluated. The upstream commit documents this explicitly.
8. **A rebooted ernic guest is device-present but not fully test-ready.**
    As of rocm-ernic@1484557, `ernic_guest_setup` writes persistent
    `/etc/modules-load.d/` entries for `ionic` and `ionic_rdma` (via
    `modprobe persistent:`), so the RDMA device comes back after a reboot.
    `rocm_xio` is deliberately excluded — it is hand-copied into the running
    kernel's `extra/`, not DKMS-managed, so a persistent entry would outlive
    the module across a kernel upgrade. The address on `rocm-ernic0`, bringing
    the netdev up and the counters symlink are still run-time only; re-run the
    configure play to restore full test-readiness after a reboot.

    That is the collection's role on its driver path, which the configure
    stage here no longer runs (issue 16). A guest baked by this repo gets the
    same from the image at every boot: `rocm_ernic_setup`'s `naming` tasks
    write the `modules-load.d` entry and its `network` tasks the unit that
    brings each NIC up and addresses it.
9. **The mesh allocates a new node id on every reconnect and never reclaims
    the old one.** This is the fact that decides how large a fleet can be. A
    worker that dies and is restarted by Docker does not resume its old id; it
    consumes the next one. The topology payload caps at 64 nodes
    (`rdma_backend_tcp.c:2570`), so a fleet does not have 64 VMs' worth of
    headroom — it has 64 *connection events*. Measured: a 48-VM fleet whose
    workers flapped during start reached node id 61 before settling.

    The corollary is that anything causing worker churn shortens the fleet. The
    one that bit here was Docker's embedded DNS: one resolver per network, and a
    144-container start burst saturates it, so workers died with `Failed to
    resolve host 'ernic-1': Temporary failure in name resolution`, restarted,
    and burned ids. Every generated stack therefore pins a static address on
    every service and resolves no service names at run time. A fleet
    that reintroduces name resolution on the start path will hit this again.

    Secondary symptom of the same churn: `depends_on: service_healthy` against
    a flapping ernic makes compose abort the whole `up` with `dependency failed
    to start: container fleet-ernic-10-1 is unhealthy`, leaving containers in
    `Created` and guests dead with `vfio-user: timed out waiting for reply`.
10. **The mesh manager's 20 s heartbeat timeout turns CPU oversubscription into
    lost VMs, and it is not tunable.** `rocm-ernic --help` exposes no knob. When
    a fleet allocates more vCPU than the host has cores, the manager slips past
    20 s and declares live nodes dead (`Node N failed health check (last
    heartbeat: 20 seconds ago)`). The evicted worker exits, its vfio-user socket
    disappears, and the guest attached to it dies with `vfio-user: timed out
    waiting for reply` — lost guests match restarted ernics one for one.

    Measured on a 128-core / 503G host at 4 vCPU per VM: 40 VMs boot clean in
    117 s, 44 lose 3, 48 lose 7. Memory is never the constraint (48 VMs used
    107G of 503G). Budget by `<vm-vcpus>` × `<vm-count>` ≤ `nproc` plus about
    25%, not by RAM, and remember `<vm-vcpus>` cannot go below 4 on an ernic
    stack.
11. **The manager leaks a file descriptor per evicted node, and Docker's
    default soft `nofile` is 1024.** This, not CPU directly, is what actually
    kills a large fleet — issues 13 and 14 are the two halves of the mechanism
    and this is where they land.

    The cascade, observed end to end on a 40-VM fleet: the manager slips its
    20 s heartbeat under CPU pressure and evicts live workers (issue 14) —
    eighteen of them before its own guest had even attached. Each evicted
    worker reconnects, takes a fresh node id (issue 13) and a fresh socket,
    and **the manager never closes the old one**. At about one leaked fd per
    eviction the 1024 default is reached well inside a normal run. The first
    casualty is the manager reopening its own stats file:

    ```
    ERROR: rdma: Failed to open stats file /run/ernic-stats/ernic-1.stats: Too many open files
    ERROR: rdma: TCP: Failed to accept connection: Too many open files
    ```

    after which it spins in an `accept()`→EMFILE loop with no backoff — **3.3 GB
    of log in 12 hours**, measured. The manager then goes unhealthy, and because
    it is `restart: "no"` (issue 7) the guest attached to it dies:
    `qemu-system-x86_64: ../util/error.c:62: error_setv: Assertion *errp == NULL failed`.

    `gen_compose.py` now sets `ulimits.nofile` on every ernic service from
    `<ernic-nofile>` (default 65536). That does **not** fix the leak, which is
    upstream's; it moves the wall out far enough that a fleet-length run
    finishes first. A fleet that churns hard enough will still get there.

    **Correction: evictions were not the main source.** The manager also
    never closes a connection that disconnects *without registering*, and our
    own manager healthcheck connected to the mesh port every 2 seconds. That
    leaked a descriptor per probe regardless of churn: measured at **28/min on
    a 32-VM fleet with zero evictions and zero restarts**, 1118 sockets in
    `CLOSE_WAIT`, all from `127.0.0.1:<tcp_port>`. On Docker's 1024 default
    that alone is EMFILE in about 37 minutes. The healthcheck now reads
    `/proc/net/tcp` for a `LISTEN` rather than connecting; re-measured after,
    the manager sits at **50 descriptors, flat, zero CLOSE_WAIT**. Anything
    that periodically opens and closes the mesh port will reintroduce this.

    Re-measured at 40 VMs with the limit raised: manager steady at 165 fds,
    zero EMFILE, max node id 31 of 64 (it reached 50–61 before). The long-run
    death is gone. **The boot ceiling is not** — the same run still lost 3
    guests to 24 heartbeat evictions, with the lost guests matching the
    restarted ernics one for one, and load peaked at 417 on 128 cores. Budget
    by issue 14 regardless of what `<ernic-nofile>` says.
12. **Stock in-tree `ionic` drives the emulated device — and since
    rocm-ernic@3fb74d1 it binds with no help at all.** On a mainline kernel
    (verified on 7.2.4) no DKMS build and no AMD patch is needed to bring the
    NIC and the RDMA device up. This used to need the id adding to the
    driver's table by hand:

    ```
    echo "1dd8 100a" > /sys/bus/pci/drivers/ionic/new_id   # NO LONGER NEEDED
    ```

    The device moved to `1dd8:1002`, which the in-tree table already held
    (alongside `1dd8:1003`), so it binds natively. `new_id` is now a no-op.
    What the DKMS modules are still needed for is SRQ — see below.

    That yields `ionic 0000:00:05.0: FW: rocm-ernic-1.0`, `Link up - 100 Gbps`,
    an `enp0s5np0` netdev and an `ibv_devinfo` reporting `PORT_ACTIVE` over
    Ethernet (RoCE). `ib_send_bw` then runs and the ernic byte counters move.
    Whether the AMD patches matter for correctness beyond the id table has not
    been established here — but "needs the DKMS package to come up at all" is
    not true on a mainline guest.

    Two caveats on a guest that has only had `new_id` done to it: the udev
    rules are not installed, so the devices keep kernel names (`rocep0s5`, not
    `rocm-rdma-ernic0`), and **IP traffic does not cross the mesh** — ARP goes
    unanswered and ping gets 100% loss even with static neighbours seeded. So
    inter-VM `ib_send_bw` does not work; a loopback run on one guest does, and
    is enough to exercise the QPs and light up the counters. Full inter-VM
    testing still needed the `ernic_guest_setup` configure play, which built
    the driver in those days. It builds none now, and refuses a guest this
    repo did not bake (issue 16).
13. **The mesh saturates at about 40 registered nodes — the 64-node protocol
    cap is not reachable.** Measured by asking for 64 VMs on a 128-core host.
    It settled at **40 of 64**; the other 24 workers never registered, dying in
    a permanent restart loop on:

    ```
    ERROR: rdma: TCP: Registration timeout
    ERROR: rdma: Backend tcp init failed: -1
    Failed to realize PVRDMA device with backend 'tcp:worker:172.31.1.1:6320'
    ```

    **This is not CPU starvation.** Load peaked at 843 during the boot burst,
    but the stragglers still failed identically once the host was back to load
    16, and freeing a slot by stopping a healthy worker let others in — so it
    is a capacity wall in the mesh, not a scheduling delay.

    The cause is that the mesh is a **full mesh**. A worker holds ~N+2 sockets
    where N is the *registered* size, not `<vm-count>`: 42 sockets measured at
    both the 40-VM and the 64-VM fleet. So registering node N+1 costs N new
    connections and touches every existing node, through a single-threaded
    manager, against a fixed wall-clock registration timeout. The cost per
    registration grows with the mesh until registration cannot finish — around
    40 on this host.

    The 64-node topology payload cap (`rdma_backend_tcp.c:2570`) never came
    into it: max node id reached **30**. The mesh dies of connection
    establishment cost well before its own advertised limit, so treat ~40, not
    64, as the real ceiling and expect it to move with host speed.

    Two consequences worth knowing:

    - **A stuck worker retried forever; its guest got one chance.** `ernic`
      was `restart: on-failure` then and `qemu` `restart: "no"`, so by the
      time a worker on its fifteenth attempt registered, the VM it existed to
      serve had been dead for ten minutes. The 24 stuck workers matched the
      24 dead guests exactly. Workers are `restart: "no"` now, so one that
      fails to register exits and stays down.
    - **Failed registrations leak manager fds too, and faster than evictions
      do.** Measured over a six-hour run parked above the wall: **8006 worker
      restarts** and **50 fds/min** at the manager, reaching 18164 open
      descriptors. Extrapolated, that is Docker's 1024 default in **20
      minutes** and issue 15's `<ernic-nofile>` of 65536 in about **22 hours** — so
      raising the limit buys a working day, not an indefinite reprieve. A
      fleet left above the wall will eventually reach EMFILE whatever the
      limit is; the fix is to size the fleet below it.

14. **The TCP backend resolved every GID to the same node — fixed upstream.**
    This is why inter-node RDMA never worked on a fleet larger than two nodes,
    and why the hand-written two-VM stack (`vfio-user-ernic-2vm`, since
    deleted) was the only stack that ever appeared healthy: with a single
    peer, the wrong answer is also the right one.

    Caught by comparing what the manager assigned against what the resolver
    returned, in the same run:

    ```
    TCP: Registered node 1 at 172.28.1.2        <- ernic-2
    TCP: Registered node 2 at 172.28.1.3        <- ernic-3
    TCP: Registered node 3 at 172.28.1.4        <- ernic-4

    TCP: Resolved GID 254.109.0.3 -> node 1     <- should be node 2
    TCP: Resolved GID 254.109.0.4 -> node 1     <- should be node 3
    ```

    Three distinct GIDs, one answer each time: the first other node that
    instance knew about, regardless of which GID was asked for. The payload
    reached a node with no matching queue pair and the client saw `Completion
    with error at client` (`ib_send_bw` exit 17).

    Fixed upstream by resolving against a per-node advertised GID set, which
    this repo now supplies as `ERNIC_TCP_GUEST_GIDS` — see the default stack's
    README. Re-measured on 32 nodes against the fix: **16 concurrent disjoint
    pairs pass, 8-to-1 incast passes 8/8 at ~11.4 GB/s into one node, 1.72 TB
    moved in a 25-minute soak with zero evictions.**

    Measured performance once it works, so there is a baseline to regress
    against: `ib_send_bw` scales 3.19 MiB/s at 64 B to 4028 MiB/s at 4 MB;
    Above about 256 KB the three bandwidth verbs are
    indistinguishable: repeated sampling shows up to 39% run-to-run spread,
    which swamps any difference between them, so do not quote verb ordering
    or a per-size ranking from a single run. Concurrency is close to linear -- 16 disjoint
    pairs (every node at once) give **20.51 GB/s** aggregate, per-pair sagging
    only ~23% from one pair.
    Latency is 260 us typical at 1 KB; quote `t_typical`, not `t_max`, which
    is nearly 3x higher. TCP/IP over the same L2 runs 200-270 MiB/s at 0.66 ms
    RTT -- about 6x slower than RDMA, since Ethernet crosses the TAP and
    bridge while RDMA goes over the mesh.

    Two things worth keeping from the hunt. **Mesh size is the trigger, not
    the cause** — 2 nodes passes everything, 4/8/32 fail identically, so a
    two-node reproduction will never show it. And **node-id assignment order
    is a red herring**: ids are handed out in connection order and do not
    match node index unless starts are serialised, which is true and
    irrelevant, because the resolver never consulted the id. Serialising
    worker startup costs about 56 s of boot at 32 nodes and fixes nothing.

15. **vfio-user P2P DMA needs a QEMU patch the stock image does not carry,
    and every shipped stack now pins the fork that has it.**
    Anything that has one vfio-user device DMA into another's BAR — a peer
    reading GPU memory over the ernic, most obviously — does not work on
    the stock QEMU image, and does not complain: the BAR window is
    simply never advertised to peer servers.

    The fix is `a2ee87e` on `sbates130272/qemu`, branch
    `dev/stephen/pci-mmio-bridge-submit`: *"hw/vfio: assign region fd to
    RAMBlock for vfio-user P2P DMA"* (`hw/vfio/region.c`, +17). This entry
    named it `31e3d06a` until 2026-11-18, and that id was wrong: `a2ee87e`
    is the commit with that subject, and it is an ancestor of the
    `qemu.4cb9698` the pinned image is built from.
    `vfio_user_dma_map` skips the fd in DMA_MAP when
    `memory_region_get_fd()` returns -1, and for vfio-user mmap regions the
    fd arrives from GET_REGION_INFO into `vbasedev->region_fds[]` but is
    never propagated to the RAMBlock.

    **The fork image now carries it.** This used to say that every tag of
    `...-qemu-libvfio-user-sbates-fork` was built from `qemu.d757fa6`
    (2026-09-22), one commit short, and needed a rebuild. That rebuild has
    happened, and the fork has been rebuilt on later tips since. (It also
    said the rebuilt tag "read `qemu.31e3d06`, which is this patch"; the
    patch is `a2ee87e`, as above, so do not read a tag's `qemu.<sha>` as the
    patch's id.) Until 2026-11-18
    `qemu/stacks/mi355x-server.xml` alone pinned the fork, and
    `rocm-golden.xml` and `helios-tray.xml` the stock image. **All three pin
    the fork now**, with the ernic server built against its libvfio-user,
    and so does every workflow; "The stacks" has the rule and its tests.
    (`overlay-mi100.xml`, which used to carry the fork pin for the 32-VM
    fleet, is deleted; a local overlay on a shipped fleet file inherits it.)

    The stock image still cannot do it, so a fleet of your own that names it
    has no P2P DMA. Do not be misled by `pci-mmio-bridge`, which the fork
    images *also* have and stock does not — it is a different mechanism in
    the same branch, not the one P2P DMA needs.

    **Measured, 2026-11-18, on the dev host**: the default fleet, two
    guests of `20261117.g481c892`, booted once on the stock pair and once
    with only `<qemu-ref>` and `<ernic-ref>` changed to the fork pair.

    | | Stock pair | Fork pair |
    |---|---|---|
    | what `ernic-1` has mapped, from its `/proc/<pid>/maps` | guest RAM only (`memfd:memory-backend-memfd`) | guest RAM and one 262144 MiB `/memfd:rocjitsu-vram` region |
    | `ib_write_bw --use_rocm=0 --use_rocm_dmabuf` between the guests | first work request fails, `remote access error (10)`; `ernic-1` logged `could not gather` 100 times | 548.89 MiB/s, exit 0; no `could not gather` line in the boot |
    | `quick-start test` | passes; `ib_send_bw` 514.35 MiB/s | passes, ok=75 and ok=71, failed=0; `ib_send_bw` 453.12 MiB/s |

    "perftest with ROCm memory support" has the rest of the fork's runs.
    That is the NIC reaching GPU memory with each device on its own root
    port. Not run: the same across a PCIe switch (`mi355x-server`,
    `helios-tray`), and GPU to GPU.

    **hipFile's direct path, the NVMe reaching GPU memory, is not this
    mechanism. It works on both QEMUs, is slower than the copy it avoids
    unless the NVMe is told which BAR to map, and is fast when it is.** The
    NVMe is QEMU's own device, not a vfio-user server, so the region-fd
    patch does nothing for it. What does is the fork QEMU's `vram-dev`
    property on the NVMe device, which `run-vm --nvme-vram-dev` sets and
    `<vm-nvme-vram>` renders into a stack; see "`<vm-nvme-vram>`" under
    "The stacks". All figures 2026-11-18, dev host, by hand, guests of
    `20261117.g481c892` at 8 vCPU, the scratch NVMe mounted at `/mnt/nvme`
    (ext4):

    | QEMU, NVMe | GEMM bench's hipFile read | fio through hipFile |
    |---|---|---|
    | stock, no `vram-dev` | 13.2 MB/s, 160 AIS ioctls all returning 0 | 12.6 MiB/s, 64 AIS ioctls and no `pread64` of the data |
    | fork, no `vram-dev` | 11.4 to 12.8 MB/s | 12.4 to 13.2 MB/s before the element; which QEMU each of those runs was on is not recorded here |
    | fork, `run-vm --nvme-vram-dev`, an earlier boot | 919 to 1002 MB/s between the two benches, not split here | |
    | fork, the default stack with `<vm-nvme-vram>true` | 831 MB/s: `read_bytes=33554432 seconds_per_pass=0.0404 read_gbs=0.831`, `buf_registered=yes`, `max_absolute_error=0 failures=0` | 959 MB/s: fio-3.42, `read_bytes=67108864 seconds=0.07 read_gbs=0.959` |

    The last row is one boot of `rocm-golden.xml` as committed plus an
    overlay setting only `<vm-name-prefix>`: each QEMU's command line
    carried `-device nvme,...,vram-dev=rocjitsu-1,vram-bar=0` (guest 2:
    `rocjitsu-2`), `quick-start test` passed first (ok=76 and ok=72,
    failed=0, in 2 m 11 s; NVMe write/read 154.0/211.0 and 161.0/193.0
    MiB/s), the GEMM bench ran on guest 1 and the fio bench on guest 2, and
    dmesg on both said `AIS: registered 1024MB device memory` with no
    virtio or oops line. Each figure is one run. The fio bench's first
    attempt failed in its own in-guest `git fetch` of fio from GitHub
    (`Connection timed out after 300010 milliseconds`, exit 128: this
    host's network); the figure is the second attempt, minutes later. The
    guest scripts were sent over ssh by hand with the image's published
    key, not through the lane's `generate-vm-report.sh` invocation.

    For scale, on the stock boot: forcing the copy path
    (`HIPFILE_FORCE_COMPAT_MODE=true`) read the fio file at 77.5 and 79.3
    MiB/s in 64 `pread64` calls of 1 MiB with no AIS ioctl, and the GEMM
    read at 103.7 MB/s; `HIPFILE_ALLOW_COMPAT_MODE=false` gave 11.8 MiB/s;
    a plain O_DIRECT read of the file into host memory was 955 MiB/s. So
    without `vram-dev` the direct path is taken, returns success, and runs
    at about a sixth of the compat rate; with it, it is about seventy
    times faster than without. The daily lane's hipFile figures were the
    slow path until this change.

    **Why the slow path is slow is inferred, not profiled**: DMA to a
    vfio-user BAR lands on a `ram_device` region, which QEMU's NVMe reaches
    through its 4 KiB bounce buffer, one page a round trip. Nothing was
    traced to confirm it; what is measured is that naming the BAR removes
    it.

    **A hipFile direct read of a file that is not on an NVMe namespace can
    hang the guest for good.** AIS accepts any PCI block device, and a
    virtio disk cannot DMA to a GPU BAR address. Seen once, on the fork
    boot before the element existed: no NVMe volume was mounted
    (`hipFile-capable volume : False`), a direct-only fio read was aimed at
    the virtio root disk, the guest logged `virtio: bogus descriptor or out
    of resources` and never answered again. Nothing about the fork should
    be read from that: it was the volume. Both hipFile benches now refuse
    it, between the markers `# begin: hipfile target is on nvme` and
    `# end: ...` in the `run_rocjitsu_hipfile` heredoc of
    `scripts/generate-vm-report.sh` and in
    `scripts/vm-report/fio-hipfile-bench.sh`: `findmnt -n -o SOURCE` of the
    target has to be `/dev/nvme<N>n<M>`, else one line naming what it is on
    and exit 1. `HipfileTargetTest` in `tests/test_vm_report_bench.py` runs
    the lines against a stand-in `findmnt`. On the boot above the check
    passed in both benches (`/dev/nvme0n1`); the refusal has not been
    triggered on a guest. The hipFile play of `vm-quickstart.yml`
    (`quick-start test --hipfile-test`) runs the same lines, from
    `roles/rocjitsu_setup/files/hipfile-target-check.sh`, and the test
    holds all three copies equal.

    **The fio of the figures above was built in the guest; the golden bake
    now builds it.** `fio-3.42` in the table is what a master commit
    between releases printed (`6bc57a9`, the benchmark script's old
    `FIO_COMMIT`). The bake installs the release that first has the engine,
    `fio-3.43`, under `/opt/fio-hipfile`, and the script's `FIO_COMMIT` is
    now that tag's commit, so a guest of such an image runs it without
    building; see "fio with the libhipfile engine". No figure has been
    taken with `fio-3.43`, baked or built in the guest.

16. **`ernic_guest_setup` does not build SRQ, without SRQ there is no
    one-sided RDMA through UCX, and run after the bake the role takes SRQ and
    P4 away.** SRQ ships as two separate upstream roles —
    `ernic_srq_dkms` (kernel) and `ernic_srq_provider` (rdma-core) — driven by
    a playbook the galaxy build of the collection does not package.
    `vm-rocm-golden.yml` runs both, together with `ernic_p4_dkms`, in its
    "Build SRQ + P4 ionic stack" play, so the published image has them.

    The failure on a guest without them names nothing it is about:
    `max_srq: 0`, so UCX's `rc_verbs` (which is built on a shared receive
    queue) is declined and only `ud_verbs` is left, which has no one-sided
    RDMA — with the RDMA device present, `PORT_ACTIVE` and perfectly healthy.

    `ernic_srq_dkms_reload` defaults to **false**, and the bake leaves it
    there because no device is attached: the modules land in `updates/dkms`
    and are what the guest loads on its next boot. On a live guest, building
    without the reload is indistinguishable from the build never having
    happened. With it, `max_srq` goes to 256 and `rc_verbs` appears — and
    `rc_verbs` appearing is the proof. The reload drops the netdev's address
    and link.

    **Three things must come from one tree, and "both halves" undercounted
    them.** The kernel half is `ionic-ernic` with `patches/srq` and
    `patches/p4`; the provider half is `patches/rdma-core`, installed under
    `/usr/local`; and the device half lives in the ernic server container. The
    first two are built from the checkout at `ernic_source_pin`, so that pin
    and the `ernic.<sha>` in `<ernic-ref>` move together. The collection SHA
    is not one of the three: it is the roles that run those builds, and moved
    alone on 2026-11-17 (see "Two pins of rocm-ernic"). `ernic_p4` hangs off
    the first: it is built
    against that ionic and the kernel compares symbol versions when it loads
    (`CONFIG_MODVERSIONS=y`, read from the `.config` in the 7.2.6-070206
    mainline headers `.deb`, as is `CONFIG_MODULE_SRCVERSION_ALL=y` below).

    **The configure stage replaced the baked kernel half on every run, until
    2026-11-17, and nothing said so.** Read from the collection at `90434a2`,
    and all of it still so at `bd90234`, where
    `tests/test_configure_keeps_baked_driver.py` now reads it:

    - `ernic_guest_setup`'s `main.yml` includes `driver.yml` when
      `ernic_install_driver` is set, which is its default, and `driver.yml`
      is `driver_ionic.yml` then `driver_common.yml` with no switch between:
      the build and the reload come as one.
    - `driver_ionic.yml` runs `fetch-ionic-sources.sh` with `--patches-dir
      /tmp/ionic/patches` plus `ernic_guest_ionic_extra_patches`, which
      defaults to `[]`: the base series, one patch. The tree is
      `/var/tmp/ionic-src`, the **base** tree the bake's first play left and
      `image_slim` keeps, and its sentinel names the repository and that same
      series, so the script says `nothing to do`. The SRQ + P4 tree was never
      in the guest under that path: `ernic_srq_dkms` fetches it on the
      controller and stages it under `/var/tmp/srq-p4`, which the play
      removes.
    - It then runs `setup-ionic-dkms.sh`, whose package is `ionic-ernic` at a
      version taken from the kernel ref, `7.2.6`. That is the package the SRQ
      + P4 play installed. The script removes the registration (`dkms remove
      ionic-ernic/7.2.6 --all`), deletes `/usr/src/ionic-ernic-7.2.6`, stages
      the base tree there, and builds and installs it.
    - It unloads `ionic_rdma` and `ionic`, and `driver_common.yml` loads them
      again: the base build.

    Two CI runs of 2026-11-17 show it, the playbook-test run 44188004072 (at
    `6ad9599`) and the publish run 44191151977 (at `25bb72b`). In the
    configure stage of each: "Fetch and patch the upstream ionic sources" is
    `ok`, "Install the ionic-ernic DKMS package" is `changed` and takes 19 s
    and 48 s, "Unload any running in-tree ionic modules" is `changed` for
    `ionic_rdma`, and "Load the guest kernel modules" is `changed` for
    `ionic`. `changed` alone would prove little, since the install task is
    `changed_when: true`; the seconds are a build. **Neither log contains
    `max_srq`.** The role prints `ibv_devinfo | head -20` with no `-v`, and
    the lanes' own step looked for `PORT_ACTIVE`.

    **What the guest was left with, measured 2026-11-17.** `max_srq` had
    never been read after a configure stage before this change. It was read
    then, on one guest booted from the pulled `20261117.g481c892` (kernel
    7.2.6-070206-generic), a fresh overlay for every run, with the old
    playbook taken from a `git archive` of `aff9955` and the lanes' own
    invocation (`--tags configure,firmware`). At boot, every time: `max_srq`
    256, `PORT_ACTIVE`, all three modules under `updates/dkms`, file and
    loaded `srcversion` equal (`ionic` `44164456D34C01FB438D570`,
    `ionic_rdma` `24E57766CB83B79E273C7B0`, `ernic_p4`
    `66D2E2195859E80AE848D07`). **The answer depends on whether the stack
    offers the guest P4**, which the sources did not suggest:

    | Stack | Old stage | `max_srq` after | Driver after |
    |---|---|---|---|
    | no P4 (`<p4-enable>false`: both lanes) | green, rc 0, 92 s | **0**, port still `ACTIVE` | `ionic` `87C1704273B10896BAA6924` and `ionic_rdma` `58788FA0F3A54BD064AC464`, on disk and loaded; no `ionic_create_srq`; no P4 text in `ionic.ko`; `modprobe ernic_p4` fails, `Invalid argument` (dmesg: `disagrees about version of symbol ionic_adminq_post_wait`) |
    | P4 offered (`rocm-golden.xml` as shipped) | **fails**, rc 2, 63 s, at the role's "Load the guest kernel modules": `could not insert 'ionic_rdma': Invalid argument` | `No IB devices found` | the base build on disk; the baked `ionic` still loaded, `ionic_rdma` not loaded at all; `/dev/ernic-p4` and `ionic.p4.1` still there; rocm-ernic's naming rules left in place |

    The second row is the mechanism the first hides. With P4 offered,
    `ernic_p4` is loaded and holds `ionic`, so the role's unload removes
    `ionic_rdma` alone, and the rebuilt base `ionic_rdma` then fails symbol
    versions against the baked `ionic` that is still loaded. With no P4
    nothing holds `ionic`, both modules are swapped, and the stage is green
    on a guest with no shared receive queue.

    So in the lanes the inference held exactly: every with-device step of
    both lanes after the configure stage ran on a driver the image does not
    carry, with `max_srq` 0, and said nothing. Someone following the README's
    `--tags configure` against the default stack got a failed play and a
    guest with no RDMA device instead, which is at least loud. `dkms status`
    shows none of it: its three lines (`amdgpu`, `ernic-p4/0.2.0`,
    `ionic-ernic/7.2.6`) were identical before and after every run. The
    published qcow2 was not touched: what is published is the bake, and the
    stage runs on an overlay.

    The new stage, same guest, same invocation: rc 0 in 82 s with P4 and
    52 s without, no "Install the ionic-ernic DKMS package" task, `max_srq`
    256 and `PORT_ACTIVE` after, file and loaded `srcversion` unchanged,
    `rocm-ernic0` holding both `192.168.100.11/24` from the boot unit and
    `192.168.200.10/24` from the role. Both lanes' assertion steps, run as
    written after it in each shape, passed; the same driver step after the
    old stage in the lane shape failed with four `FAIL` lines. With
    `-e ernic_install_driver=true` the new stage fails as it should: at the
    last check, with the blame, on a stack with no P4 (123 s, `max_srq` 0),
    and inside the role at `modprobe ionic_rdma` on a stack with P4 (70 s).
    That last run is why the put-back and the last check are in an `always`
    section; see below.

    What changed:

    - The configure play includes `ernic_guest_setup` with
      `ernic_install_driver: false`. That leaves the role's preflight, the
      memlock limit and the NIC address. Nothing in the stage fetches the
      ionic sources any more, so its git rewrite, the removal and the commit
      check are gone from that play; the bake keeps all three.
    - `rocm_ernic_setup`'s `driver_load` tasks are the half of the driver
      path a live guest still wants: `modprobe` of what is not loaded, every
      emulated NIC up, every RDMA port active. No rocm-ernic udev rules, no
      `update-pciids`, nothing unloaded.
    - `driver_check` tasks run `files/ernic-driver-check.sh` in the guest.
      The stage runs them first with `installed` and last with `live`; a
      failure of the last one whose verdict is "has been replaced" says the
      stage replaced the baked SRQ + P4 driver, and a device that offers no
      SRQ is not blamed on the stage. A guest this repo did not bake fails
      the first: there is no driver for the stage to configure, and it
      builds none.
    - The role runs in a block, and the naming put-back and the last check
      are that block's `always` section, not `post_tasks`. They were
      `post_tasks` first, and the run with the driver build turned back on
      against a stack that offers P4 showed why that is wrong: the role
      fails at its own `modprobe`, tasks after a failed one do not run, and
      the guest was left with rocm-ernic's naming rules and no word about
      the driver. The move to `always` is pinned by tests and has not been
      run against a guest.
    - The bake records `ionic_srcversion`, `ionic_rdma_srcversion` and
      `ernic_p4_srcversion` in `/etc/ionic-srq-p4.json`, and runs the
      `installed` stage against what it has just written.
    - Both lanes run the step "Verify the configure stage left the baked SRQ
      + P4 ionic driver loaded" straight after their configure step, the
      publish workflow well ahead of its push. It sends the same script over
      ssh.

    What the script asks, and why each is asked that way. Nothing here needs
    a debug tool the image lacks; `nm` and `zstd` are what the guest check
    already uses.

    | Question | How | Why not something simpler |
    |---|---|---|
    | is the installed module the DKMS one | `modinfo -n` is under `updates/dkms` | |
    | is it the build the bake made | `modinfo -F srcversion` equals the record | `CONFIG_MODULE_SRCVERSION_ALL=y`, so every module carries one, DKMS builds included. A rebuild from the same sources has the same value, which is the right answer: it is the same driver |
    | is that what is loaded | `/sys/module/<m>/srcversion` equals the file's | a stale module, from an initramfs or from before a rebuild, passes every check of the file |
    | SRQ | `nm` shows `ionic_create_srq`, the whole name | `strings \| grep -i srq` hits BTF names on a module with no SRQ; see `qemu/checks/rocm-golden.sh` |
    | P4 in ionic | the module holds the text `Failed to add p4 aux device` | ionic exports nothing new for P4. `ionic_adminq_post_wait`, which the bake's "P4 symbol" task counts, is in the base driver too: that task says `ernic_p4` can link, not that the series was applied |
    | `ernic_p4` | `modprobe ernic_p4` succeeds | symbol versions are compared at load and nowhere else. It binds nothing unless ionic made a P4 device, and the script unloads it again when it loaded it and there is none: left in, it holds `ionic` (measured: `ionic 233472 2 ernic_p4,ionic_rdma` after the check, `1 ionic_rdma` before), on exactly the stacks where nothing else loads it |
    | the device | every emulated NIC, by the four-field tuple, reports `max_srq` above 0 in `ibv_devinfo -v` | |

    `max_srq` 0 with the driver intact is reported as the device's doing,
    with `<ernic-ref>` named, not as a rebuild. `/dev/ernic-p4` is asked for
    only when the device offers the guest the P4 engine, which rocm-ernic
    does exactly when given `--p4-guest-scope` (`ionic_device_attach_p4`
    registers the handler the capability bit is keyed on). The lanes read
    that off the stack they rendered; a by-hand run takes the script's
    `auto`, which asks for the node when ionic created the auxiliary device.
    **Both lanes render `<p4-enable>false`, so no lane asserts
    `/dev/ernic-p4` after a configure stage.** The step would start to, with
    no other edit, the day an overlay stops turning P4 off.

    Not chosen: handing the role the SRQ and P4 series through
    `ernic_guest_ionic_extra_patches` so that a rebuild comes out the same.
    The base series is always applied first and is the same patch as
    `srq/0009`, so `git am` would meet it twice; the sentinel would differ,
    so every configure run would fetch; and a rebuild is a second definition
    of the driver that can drift from the bake's, at 19 to 48 s a run.

    Left as it was: the bake's first play still builds the base `ionic-ernic`
    that the SRQ + P4 play replaces a few plays later. That is one wasted
    build per bake and harms nothing. Turning it off there is a larger
    change than here: that play's mirror rewrite, its source check of
    `/var/tmp/ionic-src` and its rescue are all written around the role's
    fetch, build and failed device check.

    A guest an earlier configure stage already ran on still carries the base
    driver in its overlay. The check fails it and says so; a new overlay on
    the baked image carries the SRQ + P4 driver again.

    **`vm-quickstart.yml` never had the fault.** What `qemu-tool quick-start
    test` runs on pulled guests includes no role of the collection, builds
    nothing with DKMS and unloads no module: of the ernic it installs the
    naming rules, an address and the exporter, and it says of the modules
    "No module loading here". `tests/test_ionic_source_mirror.py` fails any
    playbook but the golden one that names `ernic_guest_setup`,
    `ernic_srq_dkms` or `ernic_p4_dkms`. It does not ask the driver check
    either, so a pulled guest's `max_srq` is still read by nothing in CI.

    `tests/test_configure_keeps_baked_driver.py` holds the collection facts
    above against the installed collection, the shape of the play, the
    script against a fabricated guest (a baked one, the rebuilt one, a stale
    module, a device with no SRQ), and the lane step, which it also runs
    with a stand-in `ssh`. Restoring the old play, turning the switch back
    on, dropping or softening either lane's step each turn it red; that was
    tried on a scratch copy.

    **What has run against a guest, and what has not.** The by-hand runs
    above settled what the first version of this note listed as unproven:
    the baked modules carry a `srcversion` and sysfs shows the same one;
    `ionic.ko` holds the P4 warning text; `nm` lists `ionic_create_srq`;
    `modprobe ernic_p4` succeeds with no P4 device; the role with its driver
    path off leaves `rocm-ernic0` addressed and the port active; and
    **`max_srq` is 256 after the configure stage**. The script passed on the
    fresh guest with `ERNIC_DRIVER_EXPECT_P4=device`, printing three
    `records no srcversion` notes, since that image predates the record. The
    recorded-srcversion path was exercised with a record carrying the baked
    values on a rebuilt guest: `the installed DKMS build has srcversion
    58788...; the bake recorded 24E57.... It was built again after the bake`.

    Still unproven:

    - **The bake side.** No bake has run from this change, so nothing has
      written the three `*_srcversion` fields or run the `installed` check
      straight after. If the P4 text is not found there the bake fails at
      that check, which is the cheap place to find out.
    - **What changed after the guest runs**, all of it covered by unit tests
      against a fabricated guest only: the `always` section; the blame made
      conditional; the unload of `ernic_p4`; the record read off one line
      (a controller on ansible-core 2.16 writes `/etc/ionic-srq-p4.json`
      as a single line, where 2.21 writes it as the playbook has it, both
      measured with the task's own `copy` shape; the first `recorded()`
      read it by line, so every srcversion came back empty and the
      comparison with the bake fell away to a note; CI's controller is
      newer); `nm` missing reported as that and not as a rebuilt driver; and
      `driver_load` saying what it looked for when a guest has no emulated
      NIC, which the collection's preflight used to say and now comes too
      late to.
    - No CI lane has run it, one guest only, so no mesh worker and no
      inter-guest RDMA, and `rc_verbs` was not read: `ucx_info` is not in
      the guest.

    The role with its driver path off still stages `/tmp/ionic` in the guest
    (patches and two scripts) though nothing is built from it. It no longer
    sets the hostname to `rocm-ernic-vm-<index>`: the play turns that off
    (`ernic_set_hostname`), see "The guest's hostname". And `/var/tmp/ionic-src` has no
    reader left once the bake is over; `image_slim` still keeps it, so the
    published image does not change shape with this fix. Dropping it
    (`image_slim_drop_ionic_src`) is a decision about the image.

17. **UCX cannot open an IB device whose name contains `-` or `_`, so the
    udev rename silently disables RDMA.** `ernic_guest_setup`'s rule names the
    IB device `rocm-rdma-ernic0`; UCX derives a memory-domain name from it and
    fails to find it:

    ```
    ib_md.c:1122 IB device rocm-rdma-ernic not found
    # < failed to open memory domain rocm-rdma-ernic for component ib >
    ```

    and then enumerates **no verbs transport at all**. Nothing notices:
    `ibv_devinfo` works, the port is `PORT_ACTIVE`, and NIXL comes up and
    moves every byte over TCP — a cache hit on every lookup and zero RDMA
    bytes on the ernic counters. Observed by accident, as 4/4 chunks hit with
    a counter delta of zero.

    Measured by renaming the same device and re-running `ucx_info -d`:
    `rocm-rdma-ernic0` and `rocm_rdma_ernic0` give no verbs transport;
    `rocmernic0` and `ernic0` give `rc_verbs` + `ud_verbs`. So it is the
    separators, not the trailing digit. Anything using UCX has to rename the
    device first; nothing in this repo does so any more.

    This conflicts with the `ib_send_bw -d rocm-rdma-ernic0` the udev section
    above recommends: a guest set up for UCX will not answer to that name.

18. **A single RDMA READ of 16 MiB tears down the mesh connection.**
    `TCP_MAX_PAYLOAD_LEN` in `rdma_backend_tcp.c` bounds one wire message at
    16 MiB, and the receiver drops the connection on anything over it. The
    initiator sees `NIXL_ERR_REMOTE_DISCONNECT`, and the responder's log fills
    with `SEND from node N to unknown QP M` as the connection is rebuilt.

    Bisected on fresh servers, one READ per request: 8, 12, 14 and 15 MiB all
    pass; 16 MiB (2^24) fails. It is a **per-request total**, not per-chunk —
    16 MiB fails both as 4 × 4 MiB and as 2 × 8 MiB, while 14 MiB passes as
    2 × 7 MiB. So chunking does not get you under it.

    The device advertises `max_msg_sz: 0x80000000` (2 GiB) while the mesh can
    carry 16 MiB, so UCX sizes transfers to a figure the device cannot honour
    and is given a connection teardown rather than a completion with error.
    Keep per-request payloads under ~15 MiB until this is fixed upstream;
    note the fleet's default KV geometry is far larger.

    `<ernic-mtu>` does not move this limit: it is the mesh's message
    framing, not a path MTU. See "`<ernic-mtu>`: the NIC's MTU, from the
    fleet file".

19. **The emulated NIC's PCI id moved and the guests' udev rules did not —
    32 guests sat unusable for 18 hours.** Found 2026-10-20 on `mi100-fleet`.
    The mechanism is worth keeping because every step of it was silent.

    rocm-ernic@3fb74d1 moved the device from `1dd8:100a` to `1dd8:1002`. The
    guests' `99-rocm-ernic.rules` still said `ATTR{device/device}=="0x100a"`,
    so udev matched nothing and renamed nothing. The netdev came up as
    `enp0s6np0` and the IB device as `rocep0s6`. `rocm-ernic-netcfg.service`
    hardcoded `NIC=rocm-ernic0`, waited 30 s for a name that was never going
    to appear, and exited 1 — so no address was assigned, no counters symlink
    was made, and every `-d rocm-rdma-ernic0` in the test drivers failed. The
    guests were up, SSH answered, and the fleet script of the time
    (`scripts/fleet.sh`, since removed) called them ready, because it polled
    sshd. Nothing reported a wrong id; the only symptom was
    a missing device name, which says nothing about why.

    **The subsystem is now part of the identity, and that is the lasting
    change.** `1dd8:1002` is a real Pensando DSC Ethernet Controller id that
    physical cards ship with — hwdata lists ~23 real subsystem variants of it
    — so vendor+device no longer means "the emulation". Only
    `1dd8:5400` does. A rule that matched just the new device id would be
    correct on this host and would rename a real Pensando NIC on a host that
    had one.

    What changed in the repo:

    - `99-rocm-ernic.rules` is carried here now, matching all four
      fields in both stanzas, and `rocm_ernic_setup` installs it rather than
      defaulting to `""` and inheriting the image's copy.
    - `rocm-ernic-netcfg.sh` finds the device by tuple and addresses it under
      whatever name it has, warning when the rename is missing. A missed
      rename degrades; it no longer takes the network down.
    - The `rocm_ernic_setup` module check no longer greps the alias table for
      `d0000100A`. That had become a hard failure that aborted provisioning
      before the rules were installed — and it never proved what it claimed:
      in-tree `ionic` advertises `1002` too, so no PCI id distinguishes the
      patched build. SRQ does.
    - Readiness is the tuple *and* an address, not sshd: `quickstart-boot`
      asserts the full tuple and `PORT_ACTIVE`, and `scripts/check-vm-devices.sh`
      checks what `list` and `inspect` report against the live guests.
    - `tests/test_ernic_identity.py` pins all of it.

    **Where a looser match is still right:** driver binding. `ionic`'s table
    is `pci:v00001DD8d00001002sv*sd*bc*sc*i*` — it wildcards the subsystem
    because the same driver drives real Pensando cards, and it cannot tell
    them apart. That is upstream's and should not be tightened. udev is the
    only layer that can discriminate, so the tuple discipline belongs there
    and in anything scanning sysfs or `lspci`, not in the driver.

## SDXI metrics

Each golden guest exports its SDXI device's counters to Prometheus through
node_exporter's textfile collector, the way the GPU presence metrics get
there. `roles/sdxi_setup/tasks/metrics.yml` installs
`/usr/local/bin/sdxi-textfile-metrics.py`, a oneshot service and
`sdxi-textfile-metrics.timer`; the script writes
`/var/lib/prometheus/node-exporter/sdxi.prom`, the `fleet-node` job scrapes
it, and the **SDXI** row of the home dashboard reads it.

| Series | Meaning |
|---|---|
| `sdxi_up` | 1 when every configured context was read, else 0. Always written |
| `sdxi_<stat>_total{context="N"}` | the 14 counters of `sdxi_cli.ioctl.STAT_NAMES`, per context; absent when `sdxi_up` is 0 |

29 series with the default contexts. Two role variables:
`sdxi_setup_metrics_contexts` (`[0, 1]`) and `sdxi_setup_metrics_interval`
(30, seconds; the amdgpu timer's). `sdxi_setup_metrics: false` leaves it all
out, and a guest with no node_exporter is skipped with a message.

What the numbers mean, measured on a live golden guest by the owner on
2026-11-18, not read off the SDXI repo:

- **Context 0 is the driver's admin ring; every client operation — copy,
  compress, decompress, elementwise — is counted in context 1.** The
  dashboard's throughput panels select `context="1"` for that reason.
  `num_cxt_start` is counted on context 0, which issues it.
- **`bytes_compressed` counts the INPUT of compress and `bytes_decompressed`
  the OUTPUT of decompress**, so both are uncompressed bytes. The counter
  table in the SDXI repo's own AGENTS.md says input for both and is wrong
  for decompress: its `src/sdxi_regs.h` says output and
  `src/sdxi_engine.c` adds `out`.
- A failed operation increments `num_errors`.
- **The counters live in the SDXI server and restart from zero with it**,
  so across a stack restart a series goes backwards. `rate()` and
  `increase()` treat that as a counter reset; a graph of the raw value
  steps down.

**The counters are not read through `sdxi_perf`.** That module serves the
same two registers through debugfs, but it is a second PCI driver for the
same device and cannot bind while `sdxi_char` holds it, it knows 12 of the
14 counters, and it reads the select/value register pair under no lock
`sdxi_char` shares. It stays installed and blacklisted.

**The unit runs as root**, as `amdgpu-textfile-metrics.service` does. The
collector directory is root's, mode 0755, as the package and
`rocjitsu_setup` leave it, and an atomic replace needs write on the
directory, not on the file. A user in the `sdxi` group could open the
device and could not write the result without loosening a directory this
role does not own.

**Sampling takes the driver's one lock.** Read from
`drivers/sdxi_char/sdxi_char.c` at `sdxi_source_pin`:

- `open()` and `close()` do nothing to the device. `sdxi_char_fops`
  (line 1118) has no `.open` and no `.release`; both contexts are set up
  once, in `sdxi_hw_init()` at probe (line 1217 submits the one
  `CXT_START`). A sample starts and stops no context.
- The STATS ioctl takes `sdev->lock` (line 600), the mutex every ioctl
  takes and a data-path ioctl holds for its whole operation, `poll_csb()`
  included (line 159, up to `CSB_TIMEOUT_MS`, 5 s). So a sample waits for a
  running copy and the next copy waits for the sample: `handle_stats()`
  (line 483) is 14 register writes and 14 reads per context, each trapped
  and forwarded to the server. Nothing is corrupted; one operation per
  sample is delayed by that long. How long was not measured.
- The io_uring path submits under `mutex_trylock()` (line 753) and returns
  `-EAGAIN` when a sample holds the lock. What io_uring then does was not
  verified here; from memory it retries once from a worker thread and a
  second collision completes the request with `-EAGAIN`. `sdxi-cli`'s
  ioctl commands and `generate-vm-report.sh`'s SDXI step use the ioctl
  path, which blocks instead.
- The server is one thread (`vfu_run_ctx` then `sdxi_engine_poll`), so a
  counter read is whole; the 14 values of a context are read one after
  another, so `bytes_moved` and `num_copy` of one sample can differ by an
  operation that completed between them.

So a sample can add its own duration to one operation of a benchmark. The
two-second SDXI benchmark has about a 1 in 15 chance of meeting one. To
rule it out, in the guest:
`sudo systemctl stop sdxi-textfile-metrics.timer` (back at the next boot,
or `start`). node_exporter then keeps serving the last file, so the panels
go flat rather than empty; `node_textfile_mtime_seconds` says how old it is.

**The SDXI rate panels use a fixed `[2m]` window, not `$__rate_interval`,
and the window is tied to the interval.** `$__rate_interval` is four
*scrapes*, 60 s at the stacks' 15 s, but the counter only moves when the
guest rewrites the file: node_exporter re-serves the last file on every
scrape, so a 60 s window holds two real updates. Worked through
Prometheus's `rate()` extrapolation in a simulation (true rate 1.0, 15 s
scrape, one hour), not measured on a guest:

| Guest writes every | Rate window | A steady workload reads |
|---|---|---|
| 30 s | 60 s (`$__rate_interval`) | 0.67 to 1.34, alternating: a sawtooth |
| 30 s | 2 m | 0.86 to 1.15 |
| 30 s | 5 m | 0.95 to 1.06 |
| 15 s | 60 s | 1.00 while the timer stays in phase with the scrape; 0.68 to 1.01 once it drifts |
| 15 s | 2 m (what the role and the panels use) | 0.87 to 1.02 |
| 5 s | 60 s | 0.92 to 1.04 |

The mean is right in every row, and no window is ever empty. The role
samples every 15 s, the owner's choice on 2026-11-18 (it was 30), and the
panels keep the two-minute window: a steady workload then reads up to 13%
low and never high, and a short burst shows as its bytes spread over two
minutes. **Sampling every 15 s is not a cure on its own**, over the
one-minute `$__rate_interval`: `OnUnitActiveSec` counts from the previous activation, so the real
period is 15 s plus the run time, it beats against the 15 s scrape, and
every time a scrape sees one value twice the window reads a third low. The
steady options are a longer window or a period well under the scrape
interval, and the second is that many more samples against the lock.
`tests/test_sdxi_metrics.py` fails if the window is less than four times
the default `sdxi_setup_metrics_interval`, so raising the interval means
widening the window in the three dashboards, the README query and that
test. A fixed window does not grow when the dashboard is zoomed out: past a
range where Grafana's step exceeds two minutes (a day or more, depending
on the panel's width), work between the steps is not drawn. The timer sets
`AccuracySec=1s`, because a timer's default accuracy is a minute.

**The home dashboard is four committed copies, not a generated file.**
`qemu/compose/<stack>/grafana/dashboards/fleet/quickstart.json` is the same
file in each stack; `gen-compose` only mirrors a stack's `grafana/` into an
`--output-dir` render. `tests/test_guest_exporters.py` holds the three
equal, so an edit goes to all four. `fleet.json` is four copies
too, and `tests/test_quickstart_dashboard.py` holds those equal and both
dashboards to the layout rule in "Test results on the home dashboard". On
a fleet with `<sdxi-per-vm>0`
(`mi355x-server.xml` sets none) the row is still there: "SDXI Device Up"
reads "no counters" per guest, in blue, and the other panels read "No
data". The tile is blue and not red because `sdxi_up 0` is the right
answer there, and it does not say "no device" because the exporter writes
the same 0 for a device it could not read (no permission, no `sdxi_cli`,
an ioctl error); `journalctl -u sdxi-textfile-metrics.service` in the
guest has the one line saying which.

**A guest of today's `<backing-ref>` has no exporter until
`qemu-tool quick-start test` runs**: `vm-quickstart.yml` includes the same
task file (`tasks_from: metrics`) for images baked before it, as it does
for the other two exporters.

The guest check is the "sdxi metrics" block of `qemu/checks/rocm-golden.sh`
and, the same lines, `roles/sdxi_setup/files/sdxi-metrics-check.sh`, which
the role runs last, as root, since that is who the unit is. It needs no
device: with none it asks for `sdxi_up 0`, exit 0 and silence, and with
one for all 14 counters of contexts 0 and 1.
`tests/test_sdxi_metrics.py` runs the script against a stand-in `sdxi_cli`
and the block against a scratch tree.

**That `sdxi.prom` exists proves nothing on a booted image, so the check
asks systemd.** The bake's own run of the unit writes the file and
`image_slim` sweeps only `/tmp` and `/var/tmp`, so every guest boots with
the bake's `sdxi_up 0` already in place; and a timer is `active` whether
or not its service ever succeeds. The check therefore waits (60 s) for
`systemctl show -P ExecMainExitTimestampMonotonic
sdxi-textfile-metrics.service` to be non-zero — it is 0 until a run has
ended since boot — and then requires `-P Result` to be `success`. The
script exits 0 only after replacing the file, so those two together mean
the file is this boot's. Read off systemd 259 on the dev host, for timer-run
oneshot units: one that has run reports a non-zero time and `success`; one
that has not run since boot reports `0` and `success` too, which is why
`Result` alone would not do.

**Not run on a guest as of this writing.** The script's read path is the
owner's, proven by hand on a live guest; the role, the units, the timer
firing, the check block (its `systemctl show` answers included, which the
tests stub) and the panels against live series have run only against
stand-ins.

## Test results on the home dashboard

The home dashboard has a **P4** row, a **hipFile** row and, in its SDXI
row, an "SDXI Copy Verified" tile. None reads a counter: each reads a
figure the optional test itself left in the guest. The owner ran
`quick-start test --sdxi-test --p4-test` on 2026-11-18, both passed, and
Grafana showed neither.

| Series, job `fleet-node` | Written by | Meaning |
|---|---|---|
| `quickstart_p4_fp8_bytes_per_second{device}` | `--p4-test`, first guest | fp8 result bytes per second, the bench's MB/s times 1e6 |
| `quickstart_p4_fp8_operation_seconds{device}` | | average time of one reduction |
| `quickstart_p4_fp8_elements{device}`, `quickstart_p4_fp8_iterations{device}` | | the size of the run |
| `quickstart_p4_fp8_timestamp_seconds{device}` | | the guest's clock when it was recorded |
| `quickstart_sdxi_copy_bytes`, `quickstart_sdxi_copy_timestamp_seconds` | `--sdxi-test`, every guest | bytes copied and compared equal, and when |
| `quickstart_hipfile_read_bytes_per_second` | `--hipfile-test`, every guest | bytes per second the bench read from the NVMe namespace into GPU memory and verified, its MB/s times 1e6 |
| `quickstart_hipfile_read_bytes` | | bytes in each pass of that read |
| `quickstart_hipfile_fio_bytes_per_second` | | bytes per second fio's libhipfile engine read; **absent** on a guest whose image has no such fio |
| `quickstart_hipfile_timestamp_seconds` | | the guest's clock when it was recorded |

`device` is the IB device the bench ran on. The tiles read "no test run"
when the series is absent, in blue: a test nobody ran is not a failure.

**A tile is the last run that PASSED, and its title says so** ("(last
pass)", "(time since last pass)"). A run that fails stops at the test's
assert, before the record play, so the file is the previous pass's: put
through the real tasks against stand-ins, a pass at 201.0 MB/s followed by
four kinds of failing run left the 201.0 and its timestamp in place. Only
the growing age shows that no newer run has passed. A failure is not on the
dashboard at all; showing one means recording every attempt (a 0/1 gauge
and its time, written for a failed guest too, from plays that must stay
without `become`), which is the owner's call and is not done. The three
age tiles are `clamp_min(time() - <timestamp>, 0)`: the timestamp is the
guest's clock and `time()` is Prometheus's, so a guest that runs ahead
reads 0 s and not a negative age. One that runs behind still reads too
old; nothing bounds that.

**The hipFile row** ("hipFile — NVMe To GPU Memory", panel ids 80 to 83) is
under the NVMe Storage row, one band of three tiles: "hipFile Read Rate
(last pass)", "hipFile fio Read Rate (last pass)" and "hipFile Measured
(time since last pass)". The fio tile's empty text is "no fio result" and
not "no test run", because it has two causes: no test has passed, or the
test passed on an image with no fio that has the engine, which is every
fleet guest until `<backing-ref>` moves to an image baked with it. The
script leaves the fio series out in that case; a zero would read as a
measurement. A hipFile read does move the guest's NVMe counters, for the
fraction of a second it takes, which the NVMe panels' rate draws as next
to nothing: the same reason as the SDXI test's, below. Its three queries
are pinned by their text in `HIPFILE_QUERIES`, beside `HOME_QUERIES`,
which stays what the dashboard had at a7b33fe. **Not seen on a guest or in
a browser**: the record task, the series in Prometheus and the tiles have
run against stand-ins and the file's JSON only.

**Why a recorded figure and not a live one.** A reduction moves no byte
counter, read from the server at `ernic_source_pin` and then seen on a
stack:

- `process_sq_wqe()` (`src/ionic/ionic_datapath.c`) calls
  `ionic_dp_p4_policy()` before it dispatches a work request anywhere. When
  the program's extern did the operation, the policy sets `done` and the
  WQE is completed there. `ionic_dp_rdma_bytes(..., ERNIC_STAT_RDMA_WRITE,
  ...)` is called only on the transfer paths after it, and
  `ionic_datapath_fp8_map()` calls no stats function. So
  `total_bytes_rdma_write`, and with it `ernic_rdma_bytes_write_total` and
  the guest's `rdma_total_bytes_rdma_write_total`, do not move.
- The P4 engine's own counters (`struct p4_stats`, readable through
  `P4_EP_STATS`) count frames; `p4_engine_process_rdma()` touches none.
- What does move is the work request count, taken before the pipeline:
  `ernic_qp_wqes_by_opcode_total{opcode="RDMA_WRITE"}`. A reduction is one
  such request and so is an ordinary RDMA WRITE, so it cannot tell them
  apart; and per-QP statistics go when the queue pair is destroyed
  (`ernic_stats_qp_forget()`), about three seconds after the bench creates
  it, against a 15 s scrape. One sample at most, and a rate needs two.
- On the owner's running default stack, ten minutes after that passing
  test (`p4 fp8 bench: 262144 elements x 2000 iters, avg 1.355 ms, 193.5
  MB/s` in guest 1's summary): `total_bytes_rdma_write : 0` in
  `ernic-1.stats`, and
  `max_over_time(ernic_rdma_bytes_write_total[2d])` 0 for both NICs, while
  the same two days held one sample of
  `ernic_qp_wqes_by_opcode_total{ernic_id="1",opcode="RDMA_WRITE",qp="2"}`
  at 1933, a bench caught part-way.

So no panel shows "RDMA WRITE throughput" beside the P4 figure: it would
read zero during a reduction and say so with a straight face.

**The SDXI test is a blip, not a load.** The same stack had
`sdxi_num_copy_total{context="1"}` at 1 and `sdxi_bytes_moved_total` at
4194304 on each guest, and the most
`rate(sdxi_bytes_moved_total{context="1"}[2m])` ever read was 37.9 and
35.9 kB/s: 4 MiB over the 120 s window is 35 kB/s, for two minutes. Every
SDXI query returned series; the row was neither collapsed nor filtered out
by `$vm`. The throughput panels are right to read zero and their
descriptions now say why. The test stays a check and not a benchmark, for
the reason in its play's comment, so what is recorded is that a copy was
verified, how big and when, not a rate.

**How it gets there.** `vm-quickstart.yml` has a play for it, "Record
what the optional tests measured for the dashboard", after the facts play
and before the GPU-memory RDMA play, which stays last. It runs
`roles/rocjitsu_setup/files/quickstart-test-metrics.py` in the guest with
`ansible.builtin.script`, handing it the line the test printed
(`quickstart_p4_bw`, the `sdxi copy: ` line of `quickstart_sdxi_copy`, and
the hipFile play's two lines, `quickstart_hipfile_read` and
`quickstart_hipfile_fio`);
the script parses the line, and replaces `quickstart_p4_fp8.prom`,
`quickstart_sdxi_copy.prom` or `quickstart_hipfile.prom` in node_exporter's
textfile directory by a rename. Nothing is installed and no image changes.

- **A play of its own because it is the one step that needs root.** The
  collector directory is `root:root` 0755, as `rocjitsu_setup` makes it,
  and replacing a file needs write on the directory. The SDXI and P4 test
  plays run as the login user with no `become`, which
  `tests/test_quickstart_optional_tests.py` holds (the hipFile play takes
  it task by task, for mkfs, mount, the cache drop, fio and the unmount);
  the three record tasks carry `become: true` themselves.
- A run with none of the three switches skips all three tasks and reaches
  no guest. A guest
  whose test failed left the run at the assert, so only a passing result is
  recorded. A record that cannot be written is `ignore_errors`: shown, and
  the run still passes.
- A guest with no collector directory has no node_exporter: the script says
  so, exits 0 and does not make the directory.
- **The files outlive the boot.** `quick-start` keeps a guest's overlay
  across `down` and `up`, so after a restart the tiles show a figure from
  before it, while the program is no longer in the NIC. The "time since"
  tiles are how a reader tells; `--clean-overlays` removes the files with
  the disk.
- A play var outranks an inventory host var, so a test that wants the
  script to write somewhere else passes `quickstart_record_dir` as an extra
  var. Run with it as a host var, the play went for the real
  `/var/lib/prometheus/node-exporter` of the machine running the tests.

**The layout rule.** `quickstart.json` placed panels by hand and three
bands were wrong: two status tiles started at `x=1` and ran into the next
row's heading, the two tiles under that heading filled 12 of 24 columns,
and two graphs ran into the row after and the panels under it. Grafana
does not refuse an overlap, it pushes panels down, so what was drawn was
not what the file said. Every dashboard under `grafana/dashboards/fleet/`
is now rows of bands: one `y`, one height, widths from column 0 to 24, each
band starting where the one above ends. `layout_faults()` in
`tests/test_quickstart_dashboard.py` is the rule, for `quickstart.json` and
`fleet.json` in all four stacks, and it also fails a duplicate or missing
panel `id` and a collapsed row. The Fleet tiles are six of width 4 (they
were 3, 3, 6, 4, 4, 4); "IB Port Active" and "Link Speed" moved up beside
the other two status tiles under "Network & Driver Status"; the CPU and
memory row is two bands of two. No id, title or query changed.
`fleet.json` was already sound; its panels had no `id` at all and now have
1 to 12. Both files are what
`json.dumps(indent=2, ensure_ascii=False)` writes, so an edit is best made
by loading, changing and dumping.

**"No query changed" is held by the text of every query**, `HOME_QUERIES`
and `FLEET_QUERIES` in the same test file: the 46 expressions
`quickstart.json` had at a7b33fe and `fleet.json`'s 17, by panel id. It was
first held by their number, and a count passes a metric renamed in all
three copies: `node_network_info`, `rdma_port_info`,
`ernic_rdma_bytes_total`, `node_load1` and `fleet.json`'s
`ernic_instances`, each misspelt by a text swap, went through the whole
suite. A query changed on purpose is changed in the table in the same
commit.

**Seen on guests on 2026-11-18, not in a browser.** A scratch two-guest
stack of the pulled image `20261117.g481c892` (`rocm-golden.xml` plus an
overlay setting only `<vm-name-prefix>`, guests sized to 8 vCPU and
8192 MiB, this branch's tool), `quick-start test --sdxi-test --p4-test`:

| What | Measured |
|---|---|
| the bench | `p4 fp8 bench: 262144 elements x 2000 iters, avg 1.373 ms, 191.0 MB/s`; a second run 191.9 MB/s, avg 1.366 ms |
| the record play, over SSH with `become` | `changed` on "Record the verified SDXI copy" for both guests and on "Record the P4 fp8 rate" for guest 1, guest 2 skipping; `ignored=0` |
| Prometheus, 45 s later | nine `quickstart_*` series: the five P4 ones on guest 1 (191000000, 0.001373, 262144, 2000 and the time), and the two SDXI ones on each guest (4194304 and the time) |
| `node_textfile_scrape_error` | 0 on both guests; the files are root's, 0644 |
| the second run | replaced the values: 191900000, 0.001366 and a new time |
| a plain `quick-start test` | both record tasks `skipping` on both guests |
| `ernic_rdma_bytes_write_total` after the reductions | still 0 on both NICs, which is the reason the figure is recorded |
| Grafana 13.2.4 | provisioned the 44 panels as the file has them; every Prometheus query answered through its datasource proxy with no error, before the tests, after them and at the end; the five new tiles returned no series before the tests |

What that run did not cover:

- **Nobody has looked at the tiles.** What they show ("191 MB/s",
  "1.37 ms", an age, "no test run" in blue) is read from each panel's unit
  and the value its query returned.
- **Four edits were made after it** and have run against stand-ins only:
  the "(last pass)" titles and their sentence, `clamp_min` in the two age
  expressions, the scratch file made with `mkstemp` instead of a fixed
  `<file>.tmp`, and the pinned query text. `promtool` is not on the dev
  host, so the `clamp_min` expressions were not parsed by Prometheus.
- A guest whose clock differs from the host's.

## The bake's compiler cache

The plays that build kernel modules — amdgpu, ionic-ernic twice, `ernic_p4`,
SDXI — are about fourteen minutes of a 26-minute `vm-rocm-golden` bake, and
the sources they compile change only when a pin does. **Both workflows that
bake the guest keep a ccache directory across runs, and it is one cache**:
the playbook-test lane, and the publish workflow. The publish workflow used
to bake without it, on the rule that a published image is always compiled
from source; the owner reversed that, to make the publish bake faster and
so that main always holds an entry pull requests can read. One flag turns
the cache on: `qemu-tool gen-vm --bake --cache-dir DIR` names a directory on
the controller, which `gen-vm` creates and hands to the playbook as the
extra var `bake_cache_dir`. Without it the restore and the save are skipped
and the bake compiles everything, which is still what a bake by hand does.
`tests/test_bake_ccache.py` pins that exactly those two workflows pass it.

**What a published image is built from now.** A kernel module in a published
image may be linked from objects compiled in an earlier run on main, not in
the run that published it. `20261117.g481c892` is the first such image:
1788 of the 2053 cacheable compiler calls of its bake were answered from an
entry a dispatched run of the lane on main had saved earlier that day. That
is the trade, and these are its terms:

- ccache returns a stored object only for the same compiler, the same
  command line and the same source. The compiler is identified by its
  content (`compiler_check = content`); the source is the file and every
  header it includes, by content, or else the preprocessed output. What it
  is told not to look at is in the settings table below: the working
  directory, header timestamps, and `__DATE__`/`__TIME__`.
- Those settings are the role's because the archive's are discarded.
  ccache reads `<cache_dir>/ccache.conf` as well as `/etc/ccache.conf`,
  and the one in the cache wins: measured on ccache 4.12.3 on the dev host,
  a `compiler_check` and a `max_size` there replaced the system file's. The
  cache directory is the restored archive, so a `ccache.conf` at the top of
  an entry would be the configuration of a published bake, and a
  `prefix_command` or a command-valued `compiler_check` in it would run as
  root at every compile. `restore.yml` deletes that file after the unpack
  and before the wrappers go in, whether or not an archive was unpacked,
  and `save.yml` leaves it out of the tar. Only the precedence was
  measured; the deletion has run against no guest. Nothing else in the
  archive is filtered: it is unpacked as root with the owners and modes it
  carries, and removed with the rest before the image is finished.
- Nothing compares a cached object with a fresh compile. A wrong object in
  the cache would be published. No such object has been seen, and no test
  here could see one.
- ccache itself must not reach the image. The playbook removes it, and
  `qemu/checks/rocm-golden.sh` fails an image that still carries the
  symlinks, `/etc/ccache.conf`, the cache or the tar. The publish workflow
  runs that check on the device-less boot, before the push, and
  `tests/test_bake_ccache.py` fails if the check is moved after the push,
  given a condition or made `continue-on-error`.
- Who can write what a publish reads is decided by GitHub's cache scopes,
  as its documentation states them; none of this was tested here. A run
  reads entries saved on its own ref and on the default branch. A publish on
  a push to main therefore reads only entries saved by runs on main. Today
  those are earlier publishes and either workflow dispatched there, and no
  other workflow names a `bake-ccache` key. But the restore falls back to
  the bare `bake-ccache-v1-` prefix and an entry is matched on key and path
  alone, so **any workflow that runs on main can save what a publish
  restores**, not only these two. A workflow on main that executed
  untrusted input (`pull_request_target`, or `workflow_run` on content it
  fetched) would be able to. **A run on main
  cannot read an entry saved by a pull request**, whose runs save under the
  pull request's own merge ref, so a pull request cannot put an object into
  a published image through the cache. **A publish dispatched by hand from
  another branch can read that branch's entries** as well as main's: those
  are what earlier dispatched runs on that branch saved.
- To publish an image compiled entirely in its own run, delete main's
  entries first (`gh cache list --key bake-ccache-v1-`, `gh cache delete`).
  There is no input on the workflow for it.

**The cache is switched by a flag or a fleet element, never by the
environment.** The owner does not want settings driven by environment
variables, and an exported variable would reach every `ansible-playbook` in a
job, where the flag reaches one bake; the playbook has no `lookup('env')`.
`<bake-cache-dir>` is the element (a path, `~` and
variables expanded, read by `gen-vm --bake` only, the flag wins);
**`qemu/stacks/rocm-golden.xml` must not set it**: a directory is a fact
about one host, that file is read by every bake, and a bake by hand would
start caching into whatever path was committed. The two workflows pass the
flag, in the bake step's own environment and nowhere else in the job; a
local overlay sets the element. `gen-vm`
refuses `--cache-dir` without `--bake`, because the element is a bake
element and the flag follows it, and refuses a cache when the bake has no
playbook to hand it to. The extra var is passed as JSON, not `key=value`,
which splits a path at its first space. A playbook that does not read
`bake_cache_dir` ignores it.

`--cache-replace` (extra var `bake_cache_replace`) is the second switch and
has no element: it is a fact about one run — the cache handed over was saved
for other pins — not a setting. The tool cannot derive it: what knows is
whoever fetched the cache, which in the two workflows is the key comparison
the restore action makes.

**What has been measured.** Fourteen minutes is those plays' wall time, not
what the cache saves. All of this is from GitHub's runners, 2026-11-16 and
17. A bake there makes 2053 cacheable ccache calls and some 330 uncacheable
ones, warm or cold.

| Run | Time | ccache, of 2053 |
|---|---|---|
| the lane on a pull request, cold | 27m27s for the run; the amdgpu play 7m49s | |
| that pull request, a later run, on an entry saved under another key prefix | 17m46s for the run; the amdgpu play 2m27s | 1812 hit, 241 missed |
| the lane, cold, on a slower runner | 35m01s for the run; the amdgpu play 15m17s | |
| the lane, cold, dispatched on main at `80c17f8` | 30m42s for the bake | 220 hit, 1833 missed |
| the lane on a pull request, on the entry main held (#238, its rerun) | 13m26s for the bake | 1818 hit, 235 missed |
| the publish workflow with no cache, 2026-11-16 and the morning of 11-17 | 24m33s and 25m08s for the bake step | |
| the publish workflow on the entry main held, at `481c892` | 18m25s for the bake step | 1788 hit, 265 missed |

A cold bake misses 1833 and hits 220. Both are read from one run's
statistics, the 30m42s one in the table: the lane dispatched on main at
`80c17f8` (run 44106616336), which found no entry to restore ("Cache not
found") and printed `Hits: 220 / 2053`, 219 of them direct, and `Misses:
1833 / 2053`, with 334 uncacheable calls. The 220 can only be compiles the
bake itself repeats, a cold cache having nothing else to answer from. The
other cold runs' statistics were not read.

So the cache took the lane's bake from 30m42s to 13m26s and the publish
bake step from 25m08s to 18m25s. The publish bake also compacts the image,
which the lane's does not, and the cache does nothing for that. Runner
speed moved the cold lane runs by seven and a half minutes between
themselves, so read those two ratios loosely. The publish run restored
main's entry and saved a new one there; the pull request's run was the
first to start from an entry a run on main had saved, which is the path
every pull request now takes.

The three warm runs each started from an entry a cold bake had saved, and
missed 235 to 265 calls. A warm bake that starts from an entry another warm
bake saved has not been seen; the next bake will be one, because main's
newest entry is the one the publish at `481c892` saved. See the threshold
below for why that matters.

ccache removes the compiler and nothing else. What stays: amdgpu's
`configure`, some 290 separate kbuild invocations whose start-up cost is
paid hit or miss; objtool on every object (`CONFIG_OBJTOOL`); the link,
`modpost`, signing and zstd compression of each module; and the package
installs, clones and the reboot the same plays do.

**The hook is a symlink per compiler name in `/usr/local/bin`, plus
`/etc/ccache.conf`.** Nothing narrower reaches every build, and this was read
off the code rather than assumed:

| Candidate | Why not |
|---|---|
| `PATH` / `CCACHE_*` in the task environment | the collection's scripts run `sudo dkms`, and sudo resets the environment to its `secure_path` |
| `/etc/dkms/framework.conf` | dkms 3.2.2 reads it in a subshell and copies out a fixed list of its own variables; an `export PATH=` there is dropped |
| `CC=` for make | dkms unsets `CC` and exports the first word of `CONFIG_CC_VERSION_TEXT`; kbuild's own `CC = $(CROSS_COMPILE)gcc` then outranks the environment, and amdgpu's top Makefile says `CC := gcc` |

What all of them do is resolve a bare compiler name through `PATH`, and
`/usr/local/bin` precedes `/usr/bin` in sudo's `secure_path` and in a login
`PATH`. The role links every name the ccache package wraps in
`/usr/lib/ccache`, so `gcc`, `cc` and `x86_64-linux-gnu-gcc-15` are all
covered. SDXI's plain `make` under `become` resolves the same way.

The settings. `hash_dir` and the path behaviour were measured on the dev
host; the rest follow from ccache's documentation and have not been:

| Setting | Why |
|---|---|
| `compiler_check = content` | every bake installs gcc afresh, so the default `mtime` never matches |
| `hash_dir = false` | ccache hashes the working directory of a `-g` compile. The modules build at fixed paths, but amdgpu's `configure` compiles ~300 feature tests each in a `mktemp -d` directory |
| `sloppiness = time_macros,include_file_mtime,include_file_ctime` | headers unpacked or generated seconds before the build are "too new" for ccache by default |
| `umask = 000` | root and the login user both build into the one cache |
| `max_size = 1G` | ages out a moved pin's objects, and bounds the GitHub cache entry |
| no `base_dir` | not needed, and the one setting that can store a wrong object |

Two facts about amdgpu-dkms 7.1.9 that decide the hit rate, read from the
package. It builds with `M=$(mktemp -t amd.XXXXXXXX)`, a **symlink** to the
DKMS build directory under a random name — harmless, because kbuild
`realpath`s `M`, and measured so on the dev host: a second build through a
differently named symlink hit 25 of 25. And its `configure` runs the feature
tests in parallel, building each test's source from whichever results are in
so far, so some of those sources differ run to run and **a warm bake still
misses a little**. A GitHub cache entry cannot be overwritten, and re-saving
a few hundred MiB per run for throwaway test objects would crowd out the
repository's other caches, so the role replaces the saved archive only when
one of three things holds:

| Condition | What it catches |
|---|---|
| no archive was handed over | the first bake |
| `bake_ccache_replace`, from `gen-vm --cache-replace` | a moved pin: the restore action sets it when the entry it restored was not saved under this run's key prefix, or nothing was restored |
| at least `bake_ccache_save_misses` (500) invocations missed | drift no pin records, such as a new gcc in the archive |

**The threshold is 500, set from the runs above, and the second row is not
redundant.** It was 100, chosen before any bake had been counted, from an
estimate that a bake makes some 6,400 compiler probes which all hit when
warm. The runs do not bear that out. A bake makes 2053 cacheable calls, and
a warm one misses 235, 241 or 265 of them, so every warm bake was over 100
and saved again. One of the three would have saved anyway, its key prefix
having changed; the other two, with unchanged pins, are what the rule
exists to stop. Each wrote an entry of about 390 MiB, 14 MiB more than the
376 MiB cold entry it had restored, and six entries were stored within two
days.

What 500 separates, and what it does not:

| Bake | Misses | At 500 |
|---|---|---|
| warm, pins unchanged | 235, 241, 265 measured | not saved |
| a new gcc in the archive | every entry stops matching, `compiler_check` being `content`, so a cold bake's 1833 | saved |
| amdgpu-dkms repackaged under the same driver release | the largest of the five builds recompiled; how many of the 1833 are amdgpu's has not been counted, and the amdgpu play is the one that goes from 7m49s to 2m27s | expected saved, not measured |
| a bumped ernic or SDXI pin, or a kernel or amdgpu release | a module of tens of files, or all of them | saved whatever it missed: the key prefix changes and the restore action passes `--cache-replace` |
| one small module recompiled with no pin moved | tens over the warm figure | not saved, and recompiled in every bake until something else saves |

The last row is the cost, and no count avoids it: the spread between warm
bakes, 30, is already the size of such a module, so a threshold low enough
to see one sits inside the noise, which is where 100 was. Nothing known
produces that row; every source a bake compiles is named by a pin in the
key. 500 leaves the warm figure room to nearly double, three runs being no
distribution, and is under a third of the nearest thing it has to catch. If
a warm bake is ever seen above it, that run saves, the next one says
whether it was drift or noise, and the figure moves.

It is a count and not a share because the question is how much this bake
compiled that the archive did not hold. The statistics every bake prints,
and both workflows copy into their step summary, are what to tune it
against; their last line says "ccache invocations", not compiles, since
ccache counts calls it could have cached and a call is not always a source
file.

**What a warm bake's misses are has been read, not measured.** amdgpu's
`configure` builds each feature test's source from whichever results are in
so far, which is the reason given above, and nothing has compared two warm
bakes' missed objects. There are two readings and the runs so far cannot
tell them apart, because all three started from a cold bake's entry. If the
sources differ at random, every warm bake misses its 240 whatever it
restored, and saving them is waste. If they differ with how fast results
come in, a warm bake's differ from a cold bake's in much the same way each
time, an entry a warm bake saved already holds most of them, and a bake
starting from one misses few. 500 is right under both: under the first
nothing saves, under the second nothing needs to. The next bake starts from
a warm bake's entry, the one main holds, and its miss count says which.

Transport is one uncompressed tar file, `ccache.tar`, in that directory:
unpacked into `/var/tmp/bake-ccache` after the reboot into the pinned kernel,
fetched back by a play that sits after SDXI and the perftest and fio builds
and before the stamp and the slim pass. The fetch runs with `become: false` on purpose — with become, `fetch`
slurps the file as base64 in memory. That play's `always` section then runs
the role's `remove` tasks, which take out the symlinks, `/etc/ccache.conf`,
the cache and the tar. **The removal is the one part that is not gated on a
cache directory**: a cached bake that fails between the restore and the save
leaves the hook in the guest, and an `--ansible-only` rerun without
`--cache-dir` would otherwise finish an image whose `gcc` is ccache. Every task in it is a
no-op on a guest that never had the hook, so a bake given no cache runs them
and changes nothing. `qemu/checks/rocm-golden.sh` asserts all four are
absent, so both the lane and the publish workflow fail on an image that
carries any of it — the publish workflow before it pushes.

**The two workflows reach `actions/cache` through two composite actions and
name nothing themselves.** `.github/actions/bake-ccache-restore` names the
cache, restores it and marks the start of the bake;
`.github/actions/bake-ccache-save` reports the statistics and saves. Each
workflow has three steps in a row: the restore action, its own bake step,
the save action. An entry is found by its key and by the path it was saved
from, so two workflows that each spelled a key or a directory would stop
sharing the cache the first time one was edited, and nothing would fail.
Hence one copy: the restore action has no inputs, its `dir` output is the
only place the directory is written, and `tests/test_bake_ccache.py` fails
a workflow that passes it a `with:`, calls `actions/cache/restore` or
`save` itself, or spells a key. Both jobs run in the same container image,
which matters for the same reason: the compression tool `actions/cache`
finds is part of what it matches on.

The key ends in the run id and attempt, since an entry is never
overwritten; its prefix hashes the kernel, ernic, SDXI, perftest and fio
pins, the amdgpu driver release, `requirements.yml` and `amdgpu-emu-patches.py`, with
`restore-keys` falling back to any earlier cache so a pin bump still starts
warm — and, because a restore that fell back that far passes
`--cache-replace`, saves once under the new prefix so the next run is warm
for the bumped module too. The save action runs under `always()`, on the
calling step and on its own two steps, and saves only when the bake wrote a
new archive.

**Main holds an entry because the publish workflow runs there.** It runs on
every push to main that touches `ansible/**`, and every input of the key
prefix is under `ansible/`, so a merged pin bump is followed by a publish
that restores main's last entry through the fallback, bakes with
`--cache-replace` and saves under the new prefix. It also runs on a push
that changes either composite action, which is where the `v1` of the key
and the directory are: a merge that moves one of those is followed by the
publish that saves the first entry under the new naming, at the cost of one
publish per such merge. GitHub lets a pull request
read entries saved by itself or by its base branch, so a pull request's
first lane run starts from what main's last publish saved. Nobody has to
dispatch the lane on main any more, after a merge or after a pin bump. What
that does not cover:

- A pull request that itself moves a pin compiles the moved module on its
  first run, then saves under its own prefix.
- Main has no entry until a publish there has got as far as its bake. An
  entry unread for seven days is evicted, and the next publish is then cold
  and saves again.
- A publish with unchanged pins saves nothing unless five hundred
  invocations missed, which no warm bake has, so main's entry can be several
  publishes old. That is the same rule the lane has. An entry nothing has
  read for seven days is evicted whatever its age, and a publish reads
  main's, so it is publishes on main that keep it alive.
- GitHub looks for every key in the pull request's own scope before it
  tries the base branch. A pull request that holds an entry of an old
  prefix restores that one, not main's newer one; it then saves under the
  new prefix. From GitHub's documentation, not seen here.
- A change to the `v1` in the key, or to the directory, starts every reader
  cold, the publish that follows the merge included. An entry is matched on
  the path it was saved from, so `tests/test_bake_ccache.py` pins
  `/var/cache/bake-ccache` as it pins the prefix.

Each entry is 376 to 391 MiB of the repository's 10 GiB. Six were stored
by the evening of 2026-11-17: three from cold bakes, one from a warm bake
whose prefix had changed, and two from warm bakes with unchanged pins,
saved because the threshold was then 100. Later runs restore main's
newest; the rest go seven days after their last read.

The save action dates what the bake wrote against a marker in
`$RUNNER_TEMP`, which the restore action touches as its last step — the
reason the bake has to be the step straight after it. Not in the cached
directory: there it is restored with the cache, older than the files it is
meant to date.

The lane also bakes with `--no-compact`: nothing publishes its image, and the
recompress was most of the three minutes after the playbook. The backing
image's "disk size" in its `Report VM image size` step is therefore the
uncompacted allocation, 2.3–2.5x the published figure and not comparable with
runs before the flag. The publish workflow still compacts, and still bakes
with the key `gen-vm` generates.

**What CI has shown, and what it has not.** Both workflows have baked with
the cache, with the figures above. The hook gets in front of dkms and
kbuild in the guest; the tar and `actions/cache` round trips work; the two
composite actions hand the directory and the key to the bake and to the
save, in both workflows; the publish workflow restored an entry the lane
had saved on main, which is one workflow reading the other's; a pull
request's run restored an entry saved on main; and runs that restored an
entry of their own prefix missed 235 and 265, which is the case the miss
rule is about. An output that resolved to nothing would not have shown
before: `gen-vm` takes `--cache-dir ""` for the current directory and the
save action would have looked in `/` and reported nothing to save. So both
bake steps stop on an empty `BAKE_CCACHE_DIR` before anything is created,
and the save action fails on an empty directory or key once the marker says
the bake ran. Not yet seen in any run:

- a warm bake that does not save. Every warm bake so far ran with the
  threshold at 100 and saved. At 500 the role should report the archive
  "left as it is" and the save action "nothing to save"; that path has been
  run by the tests and by no workflow;
- a pull request restoring an entry a *publish* saved on main. The one seen
  restored an entry a dispatched lane run had saved there. The publish at
  `481c892` has since saved one, so the next pull request's first run is
  it, and is also the first warm bake to start from a warm bake's entry;
- the restore deleting a `ccache.conf` from an unpacked cache, and the save
  leaving one out of the tar;
- a bake with a moved pin, and so `--cache-replace` passed by the restore
  action because the prefix changed, in the publish workflow.

**Every counter zero means the hook did not intercept** — the bake is
correct and no faster — and the role's last line and a workflow warning
both say so rather than leaving it to be noticed.

## Git / GitHub

- Default GitHub account: `sbates130272` (verify with `gh auth status`)
- GPG signing required on all commits (`-S`), signoff required (`-s`)
- Main branch: `main`
- Never use `--no-verify` or `--no-gpg-sign`

## Cutting a release

`scripts/release.sh <version>` from a clean `main`. It stamps the version in
`qemu/pyproject.toml` and in line 1 of the man page (the `.TH` line, with the
month), generates the `qemu/debian/changelog` stanza from the
`CHANGELOG.md` `[Unreleased]` section, retitles that section as the new
version, commits signed-off, and makes a signed tag. Run it with `--dry-run`
first to see the generated stanza.

It never pushes; it prints the `git push origin main v<version>` that does.
Pushing the tag is what triggers `qemu-minimal-release.yml`, whose `Verify Version` job
refuses to build anything unless the tag, `pyproject.toml`,
`debian/changelog` and the man page's `.TH` line agree and `CHANGELOG.md` has
a heading for the tag. That gate exists because v1.3.0 shipped with no tag at
all and nothing noticed; the man page joined it because its version is a
literal nothing else writes, and `tests/test_man_page.py` holds it equal to
`pyproject.toml` between releases.

That workflow then builds the wheel, the sdist and the `.deb`, attaches all
three to one GitHub Release, and publishes to PyPI last — a PyPI version can
never be reused, so it goes after everything repeatable has succeeded. PyPI
uses Trusted Publishing against the `pypi` environment, so there is no API
token anywhere in the repo.

## The controller's rocm-ernic clone

`rocm.ernic.ernic_source` keeps a clone on the **controller** at
`ernic_source_clone_dir` (default `/var/tmp/rocm-ernic-src`). Until the
collection moved to `bd90234` it updated that clone with
`ansible.builtin.git`, which runs `git fetch --tags origin`. Upstream
moves tags — its `nightly` did — and git then refuses:

```
 ! [rejected]        nightly    -> nightly  (would clobber existing tag)
```

That killed a bake after 118 tasks, over a tag the bake never reads: it
checks out `ernic_source_pin`.

**The role runs git itself now, and the guard is kept for its fallback.**
Read from the role at `bd90234`, not run: an experiment against scratch
repositories was not possible in the session that made the bump.

| Step | What the role does | A moved tag |
|---|---|---|
| main path | `git fetch --no-tags --filter=blob:none origin -- <version>`, then a detached checkout of what it fetched | cannot fail it: no tag is fetched. A bake takes this path, since `ernic_source_pin` is a full commit id and GitHub serves a reachable commit by id |
| fallback | when that fetch fails for any reason, with its error discarded: `git fetch --tags --filter=blob:none origin '+refs/heads/*:refs/remotes/origin/*'`, then resolve the version locally | fails it, as before: the tags are fetched unforced |

So the guard is redundant on the path a bake takes and still needed on the
other, which is reached on an abbreviated version, on a remote that will not
serve a commit by id, and on a failure of the first fetch that the second
survives. `Role` in `tests/test_source_clone.py` reads the installed
collection and fails when the fallback stops being an unforced fetch of
every tag, which is the day the guard, its script and that file can go.

Three more things about the new clone:

- **It is blob-less, and an existing clone is converted.** The first run
  against the full clone an earlier bake left records a `blob:none` filter
  for `origin` and makes it a partial clone; the checkout stays where it
  was. The guard's own `git fetch --tags origin` names no filter and takes
  the recorded one. `/var/tmp/rocm-ernic-src` on this host had not been
  converted when the bump was made.
- **It checks out `ernic_source_pin`, not the collection's commit**, so the
  shared clone does not move under another worktree's bake.
- **A clone with local changes to tracked files fails the role**, unless
  `ernic_source_force_clone` is set, which discards them. That is not new:
  `ansible.builtin.git` failed the same clone with "Local modifications
  exist". Nothing in this repo sets the variable, and the same test fails a
  playbook or role that does. The answer to that failure is to look at the
  changes, not to force.

So `rocm_ernic_setup`'s `source_clone` tasks
run immediately before every include of `ernic_source` in
`vm-rocm-golden.yml` — the first play, the SRQ + P4 play, and as a `pre_task`
of the configure play, whose `ernic_guest_setup` includes the role itself
whatever else is switched off in it —
and take a moved tag with `git fetch --tags --force origin`, after which the
role's own fetch succeeds. `tests/test_source_clone.py` fails an include with
no guard in front of it.

**Nothing is removed, by the script or by the tasks.** An earlier version
deleted the clone and let the role clone afresh. The directory is shared by
every bake and configure run on the controller, and `vm-rocm-golden.yml`
reads patches, scripts and udev rules out of it for the length of the SRQ +
P4 play, so a second run starting after a tag moved would have deleted the
tree under the first — and taken any uncommitted or unpushed work in it. A
forced fetch rewrites tags and remote-tracking refs only: the work tree,
`HEAD`, local branches and uncommitted changes stay as they were, which the
test checks. The one thing it overwrites is a local tag that has the same
name as an upstream one.

| State | When | What happens |
|---|---|---|
| `healthy` | the fetch succeeded | nothing |
| `absent` | nothing there, a directory that is not a clone, or a repository with no `origin` | nothing; the role clones or reports |
| `repaired` | git said `would clobber existing tag` and the forced fetch succeeded | the tags now match upstream; the task reports `changed` |
| `offline` | the fetch timed out; or it failed and `git ls-remote` of the same URL, run from outside the clone, does not answer either | nothing |
| `broken` | any other failure: an unreadable clone, a ref lock held by another git, a full disk, permissions, or a forced fetch that failed | nothing; the role's own fetch reports it, or succeeds if the fault was passing |

**A timeout is `offline` whatever the probe says.** A remote slow enough to
run out the 300 s fetch can still answer a 60 s `ls-remote`, and that is a
slow network, not a fault in the clone. `offline` and `broken` differ only in
what the line tells the reader; neither changes anything on disk. The role
then makes its own fetch and fails if that fails too, a clone already at the
pinned commit included: it fetches before it looks at what the clone holds,
as `ansible.builtin.git` did. Corruption that
`git fetch` does not trip over is not detected at all; neither does the
role's own fetch.

The guard is skipped when `ernic_source_dir` names a checkout of the
caller's own, which the role never updates, and once `ernic_source_resolved`
is set — so the second include in a bake costs nothing, and does the work
when a rerun starts at that play.

## Where the ionic kernel sources come from

rocm-ernic's `fetch-ionic-sources.sh` fetches three directories of the stable
kernel tree at `ionic_kernel_pin` and applies a patch series. Its default
repository is `git.kernel.org`. **A golden bake fetches from a GitHub mirror
instead, `ionic_kernel_mirror` (`https://github.com/gregkh/linux.git`), and
checks each fetched tree against `ionic_kernel_pin_commit`.** The owner chose
the mirror over a tarball.

Why: twice in two days a GitHub runner could not open a TCP connection to
`git.kernel.org:443` (75 s connect timeouts, four attempts, then the script's
fallback, twelve minutes gone) and the playbook-test lane failed, while
GitHub answered in the same job. Measured **from the dev host, not a
runner**, 2026-11-17, for the script's own sparse depth-1 fetch of `v7.2.6`:

| Source | Time | Size |
|---|---|---|
| `git.kernel.org` | 57.6–57.8 s | 292 MB `.git` |
| `github.com/gregkh/linux` | 11.7–14.3 s | 15 MB `.git` |
| `cdn.kernel.org` tarball | 77.9 s | 160 MB |

`git.kernel.org` ignores `--filter=blob:none` and sends every blob of the
commit; GitHub honours it.

**The commit is what makes a mirror safe to use.** `git ls-remote <repo>
refs/tags/v7.2.6` prints `c148318444bab91e4768a04aad6a18f8d974ecf7` from
`git.kernel.org`, `github.com/gregkh/linux` and `kernel.googlesource.com`
alike, and that is the **tag object**. The commit is the `refs/tags/v7.2.6^{}`
line, `500df175a7f9e6bc1a9c328590ca5150f84f9ff0`, the same from all three
that day. A tree patched on anything else fails the bake, naming both commits
and the repository.

| Fetch | Runs | Script from | Reaches the mirror by | Tree checked |
|---|---|---|---|---|
| `ernic_guest_setup`, first play | guest, root | the collection (`bd90234`) | `url.*.insteadOf` rule | `/var/tmp/ionic-src` |
| `ernic_srq_dkms` | **controller** | the checkout at `ernic_source_pin` | `--repo`, via `ernic_srq_dkms_sources` | `/tmp/ionic-srq-src-controller/<ref>` |
| `ernic_p4_dkms` | guest, root | the checkout at `ernic_source_pin` | `--repo`, via `ernic_p4_dkms_kernel_repo` | `/usr/src/ionic-ernic-p4` |

The configure stage was a fourth row, the same fetch as the first. It builds
no driver now (known issue 16), so it runs the role with the driver path off
and fetches nothing.

`ernic_p4_dkms` fetches in the guest and has no switch for anything else.
The playbook used to pass it `ernic_p4_dkms_fetch_on_controller: true`,
with `ernic_p4_dkms_install` and `ernic_p4_dkms_reload`; no role read any of
the three at `90434a2` or at `bd90234`, and they are gone.
`ernic_p4_dkms_kernel_repo` is the control that is real.

**The collection's script has a second host of its own now, and only the
first play's fetch runs that script.** Since `bd90234` it asks whether the
repository answers before each fetch (`git ls-remote`, 30 s), and a
`git.kernel.org` repository that has not answered in four tries (up to
about three minutes, where an unreachable host used to cost thirteen) is
followed by the
same path on `kernel.googlesource.com`, with `origin` repointed there. That
list is built from the URL the script was *given*, so:

- under the rewrite, the first play's fetch probes and fetches the mirror
  as before (the probe's URL is rewritten like any other);
- **with the mirror down, that fetch succeeds from Google**, which the
  rewrite does not cover and nobody chose. The sentinel is the one a fetch
  from the mirror leaves, so a later run says `nothing to do`.
  `ionic_source_check` fails it on the origin, and the bake with it. That is
  deliberate: a loud failure is what choosing one mirror means. The check
  removes the tree before it fails (see "The check" below), or a rerun on
  that guest would find the sentinel, fetch nothing and fail the same way
  with the mirror long back. `test_a_mirror_that_never_answers_...` in
  `tests/test_ionic_source_mirror.py` runs the real script through exactly
  this, with local repositories standing in for both hosts;
- a fetch given `--repo`, which is the other two, has no second host, and
  those two run the older script anyway.

The role also has `ernic_guest_ionic_fetch_on_controller` now, off by
default: the controller fetches and ships the tree to the guest without its
`.git`. It takes no repository either, and nothing rewrites the controller's
git, so turned on it would fetch from kernel.org, and the commit check would
then refuse a tree with no `.git`. No playbook sets it and a test fails one
that does. Adopting it in place of the rewrite is an open question, not
something to do in passing: it has not run in a bake.

**The rewrite.** `ernic_guest_setup` runs the script with no `--repo` and no
variable for one, so `rocm_ernic_setup`'s `ionic_mirror` tasks write
`url.<mirror>.insteadOf <kernel.org URL>` into `/etc/gitconfig` before the
role, and `ionic_mirror_remove` takes it out in the `always` section of the
same block, with the file if that leaves it empty. System scope, because the
fetch runs as root under become; nothing is written on the controller.
`qemu/checks/rocm-golden.sh` fails a baked guest with any URL rewrite at
system scope. The first play includes the role from a block in `tasks:` for
this: only a block has an `always`.

- **The script does not know.** Its sentinel and its messages carry the URL
  it was *given*, so under the rule it still prints `already at v7.2.6 from
  https://git.kernel.org/...`. The check's line says where the tree is from.
- **So the rule causes no refetch and is not needed to skip one**: fetch with
  it, rerun with it, remove it, rerun, and both reruns say `nothing to do`
  (run against the pinned script). That is what the configure stage used to
  meet on a guest baked from the same checkout: `nothing to do`, on the base
  tree, and then a build of it.
- **The match side is the script's own default**,
  `rocm_ernic_setup_ionic_upstream`, the only non-comment line in a bake path
  that names kernel.org. A rule matching another URL redirects nothing and
  says nothing; `tests/test_ionic_source_mirror.py` holds both, the second
  against the installed collection's script, so only where one is installed.
  `Gen Compose Check` installs it and those tests fail there rather than
  skip.
- **`--tags configure` writes no rule**, since it no longer fetches. The
  full guest check runs before that stage in both lanes, and the
  playbook-test lane still sends the check's lines between `# begin: git url
  rewrites` and `# end: git url rewrites` again after it: a driver build
  that came back would bring the rule with it. The publish workflow does
  not: what it publishes is the bake, which the full check has already
  passed, not the overlay the configure stage ran on.

**The check**, `ionic_source_check` (`files/ionic-source-base.sh`), follows
each of the three, also when the script fetched nothing. HEAD is no use: the
script applies the series with `git am`, so HEAD is the last patch. After the
depth-1 fetch the base is the one line of `.git/shallow`, since such a fetch
brings exactly one commit; after the script's fallback fetch of every tag it
is the first commit on the first-parent chain not committed as
`rocm-ernic@localhost`, the identity the script pins. The origin is compared
as well, as git resolves it, so a role that stopped passing the repository
on fails instead of fetching from kernel.org; the guest check therefore sits
inside the block, while the rule is installed. It runs after the role, so a
wrong tree has been built by then; the bake fails and nothing is published.

**A guest's tree that fails the check is removed; a controller's is not.**
The script names its sentinel after the ref, the series and the repository
it was *given*, and neither guest fetch is run with `--force`
(`ernic_guest_setup` has no switch for it; `ernic_p4_dkms_force_fetch` is
false). So a failed tree left in the guest is the tree
`gen-vm --ansible-only` finds "already there": it fetches nothing and fails
the check again, whatever was put right in between. The removal runs only
on the script's own `FAIL:` line, never when the script printed no verdict,
and deletes the directory the check was told to read, which is the script's
`--source-dir` and which the script itself deletes whenever it fetches. The
rerun then fetches again, and `setup-ionic-dkms.sh` removes and rebuilds the
DKMS package from what it fetched, so the driver built from the failed tree
does not survive it either. The controller's tree under
`/tmp/ionic-srq-src-controller` stays, because it is on the host running
the bake, where another run may be reading it; the failure names it and
says to remove it. Run by Ansible against scratch
trees in `tests/test_ionic_source_mirror.py` (`RoleTasks`), not on a guest.

**A pin bump moves `ionic_kernel_pin` and, on the next line,
`ionic_kernel_pin_commit` and the `# <tag>^{}` comment that ends it.** The
commit is what `git ls-remote <the stable tree> 'refs/tags/<tag>^{}'`
prints. `tests/test_playbook_pins.py` fails when the comment names another
tag, when the commit is not 40 hex digits, or when a play holds a literal
instead of the alias. It cannot ask a server: a commit left at the old value
passes the tests and fails the bake at its first fetch.

Side effects, read off scratch trees on the dev host and not off a guest:
the two guest trees are real partial clones now, about 18 MB each where
kernel.org's were about 296 MB; and a git command in one that needs a file
outside the three directories would fetch it from the tree's origin, which
in the shipped image is the kernel.org URL with no rule. Nothing here or in
the collection's roles runs one.

`kernel.ubuntu.com`, where the mainline kernel `.deb` files come from, is a
different host and not part of this. The other mentions of kernel.org a bake
can see are the collection's defaults, overridden or rewritten as above, and
`sbates130272.batesste`'s `kernel_setup`, which no playbook here uses.

**Not yet seen on a GitHub runner or in a guest.** The pinned script was run
on the dev host against the mirror with each series a bake applies, with
`--repo` and under the rule. The role's three task files are run by the unit
suite through `ansible-playbook` on the local connection, in the block and
`always` shape the playbook uses, with a scratch file as git's system
configuration and become switched off (`RoleTasks` in
`tests/test_ionic_source_mirror.py`); once by hand they were run that way
around a real fetch by the pinned script with no `--repo`, which sent five
requests, all to `github.com`, and passed the check. That the guest's git
reads `/etc/gitconfig` under become, that a runner reaches GitHub where it
did not reach kernel.org, and the block, rescue and always structure of the
first play around the collection's own role are read from code.

## One kernel in the baked image

The golden image carried two kernels: the pinned mainline one it runs, and
the Ubuntu release kernel the cloud image came with — about 370 MB, and the
entry grub offers next. No module in the image is built for that kernel, so
a guest that fell back to it would boot with no ionic, no amdgpu and no SDXI
and say nothing about why. The golden slim play now sets
`image_slim_purge_old_kernels: true`; the role default stays `false`, and
`vm-basic.yml` does not set it.

**"Old" means every kernel but the RUNNING one**, so the play first asserts
the guest is running `ionic_kernel_pin`. Without that, a bake that somehow
reached the slim play on the release kernel would purge the pinned one.

What the role does with the flag on, in order, each step there because the
one before it is not enough:

| Step | Why |
|---|---|
| assert an image and a modules package are installed (`ii`, not merely known to dpkg) for the running kernel | the purge leaves one kernel; it must be a real one |
| `apt-mark manual` the running kernel's packages | a kernel installed from `.deb` files is manual already; this makes it so however it got there, so no later autoremove can take the only kernel |
| `files/kernel-purge-guard.sh` | `apt-get --simulate purge` first. apt removes **reverse dependencies** silently, so a package depending on a kernel metapackage would leave with it. Fails unless everything removed is a stale package or is named for a version being purged; fails on any `Inst`, and on anything named for the running kernel |
| purge, `autoremove: false` | the stale packages, the six metapackages included — a metapackage left behind pulls a release kernel back on the next upgrade, and it would sort above a mainline build |
| `files/kernel-leftovers.sh`, then remove what it lists | dpkg removes only files a package owns. Left behind: `/lib/modules/<old>` (depmod and DKMS output), `/boot/initrd.img-<old>*`, `/var/lib/dkms/<module>/<version>/<old>` and its `kernel-<old>-<arch>` link. The script lists and deletes nothing; a kernel whose module tree a package still owns is left whole |
| `update-grub`, then the check | headers present, one `linux-image` installed, one `/lib/modules` tree, the running kernel's image and initramfs in `/boot` and no other, and every `linux` line in `grub.cfg` loading it |

The package hooks do the rest: `/etc/kernel/prerm.d/dkms` runs `dkms
kernel_prerm` for the kernel being removed, `postrm.d/initramfs-tools` deletes
its initramfs, and `zz-update-grub` regenerates the menu. The running
kernel's initramfs is not regenerated — nothing about it changes.

**The boot entry is pinned by name, in `rocm_ernic_setup`'s `kernel.yml`, not
in the slim play.** That is where the kernel is installed and first booted,
and every later reboot of the bake relies on it. It writes
`/etc/default/grub.d/99-rocm-ernic-kernel.cfg`:

```
GRUB_TOP_LEVEL="/boot/vmlinuz-7.2.6-070206-generic"
GRUB_DEFAULT=0
```

`GRUB_TOP_LEVEL` (GRUB 2.12 and later; read from resolute's
`/etc/grub.d/10_linux`, `grub2-common 2.14-2ubuntu2.1`) moves the named
kernel to the front of the version-sorted list, so it is the top-level entry
whatever else is installed, and `GRUB_DEFAULT=0` boots the top-level entry. A
kernel that is no longer there is ignored and the order falls back to
version, so the pin cannot produce an unbootable menu. A drop-in sorting
last, because the cloud image's own `50-cloudimg-settings.cfg` is read after
`/etc/default/grub` and an edit to that file could be outranked. Not
`GRUB_DEFAULT=saved`: that puts the answer in `grubenv`, state that outlives
the bake. The pin sits outside the install block, so a guest already on the
pinned kernel is pinned too, and ahead of the reboot, so the reboot into the
new kernel is the pin's first test — `kernel.yml` then asserts what booted.

`qemu/checks/rocm-golden.sh` asserts all of it on the booted guest, in both
the playbook-test and the publish lane, before anything is pushed: one
installed kernel image and it is `uname -r`; no kernel metapackage; one
`/lib/modules` tree; no other `vmlinuz` in `/boot`; no DKMS build or `dkms
status` line for another kernel; the two lines of the drop-in; and that
**grub's default resolves to the running kernel**. The last reads the
generated `grub.cfg` (root-only on resolute, hence `sudo -n`), not
`/etc/default/grub`: it takes the `set default` grub would execute, goes
through `grub-editenv` when that is `${saved_entry}`, walks the default down
the menu by index, id or title, and requires every `linux` line of the entry
it lands on to load `vmlinuz-$(uname -r)`. A default that names no entry is
a failure, not a fall-back to entry 0, and a one-shot `next_entry` is a
failure too — it would outrank the default for exactly the first boot a
consumer makes.

**It has run against both bakes that were published.** The publish
run on main at `80c17f8` had `image_slim_purge_old_kernels: true` in its
slim play and ran `qemu/checks/rocm-golden.sh`, these assertions included,
on the booted guest before it pushed `20261117.g80c17f8`; the push
happened, so the purge, the guard, the leftovers removal, the `GRUB_TOP_LEVEL`
pin and the resolver all passed on a real guest and real `grub-mkconfig`
output. Two guests booted from that published artifact on the dev host then
reported `7.2.6-070206-generic` and one installed kernel image. The publish
run at `481c892` did the same before it pushed `20261117.g481c892`, and its
check printed `kernel: 7.2.6-070206-generic is the only kernel installed and
the one grub boots`. What that
does not cover: the purge, the guard and the leftovers script are otherwise
tested against fixtures (`tests/test_kernel_purge.py`), and the resolver
against `grub.cfg` text written out the way resolute's templates write it,
so a cloud image whose kernel packages differ from that day's, or a
`grub.cfg` laid out differently, is still first met in a bake — where the
guard fails loudly if apt wants anything the purge list does not expect.

## Two images: rocm-golden and rocm-golden-dma-buf

**Since 2026-12-04 this repository publishes two guest images, by the
owner's decision, and `rocm-golden` is the clean one.** It boots the
mainline build of `ionic_kernel_pin` from kernel.ubuntu.com
(`7.2.6-070206-generic`). `rocm-golden-dma-buf` is that same bake with the
io_uring dma-buf kernel put into it. The section after this one, "The guest
kernel", is the state between 2026-11-30 and this change, when the playbook
pinned the dma-buf kernel for the one image; read it for the kernel itself
and for what was measured, not for where the pin is.

| | `rocm-golden` | `rocm-golden-dma-buf` |
|---|---|---|
| repository | `docker.io/sbates130272/qemu-tool-qcow-images`, tags `rocm-golden-...` | the same repository, tags `rocm-golden-dma-buf-...` |
| settings | `qemu/stacks/rocm-golden.xml` | that, then `qemu/bake/rocm-golden-dma-buf.xml` |
| kernel | the mainline build; the playbook's three `golden_kernel_*` anchors are empty strings | `<bake-kernel-ref>`, kernel-tools' Docker Hub artifact by digest, now `7.2.6-dmabuf3-b1`; `<bake-kernel-release>7.2.6-dmabuf3` |
| made by | `gen-vm --bake`, from the cloud image | `gen-vm --bake --ansible-only --ansible-tags kernel --derive-from <the clean bake>` |
| guest check | the default, `ROCM_GOLDEN_EXPECT_DMABUF` unset or `no` | `ROCM_GOLDEN_EXPECT_DMABUF=yes` |
| key published | the one `gen-vm` generated for the bake, no `--key` | the same pair, named with `--key` |
| what the fleets pull | this one, all five | nothing pulls it |

**The pieces, and what each has to keep true:**

- **The playbook pins no kernel build.** `golden_kernel_release`, `_url`
  and `_sha256` are still anchors every later play reads, each `""`:
  `rocm_ernic_setup`'s `kernel.yml` takes the mainline mirror when the URL
  and the directory are empty, and with an empty release "already on the
  pinned kernel" is the version alone. The slim play's assert is `release
  empty or equal to the running kernel`. A given kernel still arrives as
  facts through the first play, which also takes `bake_kernel_ref` into
  `golden_kernel_ref` for the stamp. `CleanImage` in
  `tests/test_golden_dma_buf.py` fails an anchor that is not empty.
- **The compiler-cache key still reads the two kernel anchors**, which are
  now two lines that never change. It was left alone so the count of eight
  holds; the mainline kernel is in the key through `ionic_kernel_pin`.
- **`<bake-kernel-ref>` and `gen-vm --kernel-ref`** are a third kernel
  source beside the URL and the directory. The form is
  `registry/repository[:tag]@sha256:<64 hex>` (`config.KERNEL_REF_FORM`):
  the digest is required, and `config.kernel_problem` refuses a tag alone,
  since a tag can be moved. `gen_vm.fetch_kernel_ref` drops the tag and
  runs `oras pull <repository>@<digest>` into
  `$XDG_CACHE_HOME/qemu-tool/kernels/<first 16 of the digest>`, made by a
  rename and reused when it holds a `linux-image` package; the playbook
  gets that directory as `bake_kernel_debs_dir` and the ref as
  `bake_kernel_ref`. So the roles did not change: to them it is a
  directory. The artifact's `.deb` files are at its top level, with a
  config, its diff and a patches tar file beside them, which the role's
  `linux-*.deb` pattern leaves out. `quick_start._kernel_identity` names a
  derived image by the digest alone.
- **The schema patterns do not check the ref.** The element is kind `str`;
  the form is checked where the kernel is used, as the URL's is.
- **`gen-vm --derive-from FILE`**, with `--bake --ansible-only`
  (`VMConfig.derive_from`, `gen_vm._derive_backing`): removes any earlier
  `<name>-backing.qcow2`, its `.image-ref`, overlay and sidecar, makes the
  backing file a copy-on-write image of FILE, and takes FILE's key from
  its sidecar. It reports the key as **not generated**, on purpose:
  `publish-qcow` publishes a key without being told only with the image it
  was generated for, so the dma-buf image is published with `--key`.
  `_compact_backing`'s `qemu-img convert` then copies both layers into one
  file, which is what makes it publishable (`publish-qcow` refuses an
  overlay). Compaction never fails a run by design, so a derived image
  that is still an overlay afterwards is an error here, with the
  `qemu-img convert` to run by hand. FILE is read and not written; gen-vm
  puts its mtime back from a float, so compare whole seconds.
- **`quick_start.derive_kernel_image` was not moved onto `--derive-from`.**
  It makes its overlay itself and keeps it an overlay (`compact=False`),
  since its guests want the pulled image underneath.
- **`qemu/bake/` is new, and holds settings for images, not fleets.** It is
  not `qemu/stacks/` (no compose stack is rendered from it, and
  `tests/test_bake_kernel.py` fails a file there that names a kernel) and
  not `qemu/overlays/` (that directory ships in the wheel and the `.deb`
  from exact lists). Nothing under it ships: a bake is a from-a-checkout
  operation. `Settings` in the test file parses the one file there, alone
  and layered, and holds the artifact's tag to `<release>-b<N>` and the
  release to `ionic_kernel_pin`'s version.
- **The same two files given to `quick-start` inject the kernel locally**,
  on top of the published `rocm-golden`, through `derive_kernel_image`. No
  fleet file pulls the published dma-buf image: there is none to name
  until the first publish, and a `<backing-ref>` in the bake settings file
  would also be read by the bake's own layers. A consumer overlay that
  pulls it is a change for after that publish.
- **The guest check's `dmabuf io_uring` block is a switch** on
  `ROCM_GOLDEN_EXPECT_DMABUF`. `no`, the default: the stamp names no kernel
  and the running kernel has no `bdev_init_dma_buf_io_ctx`. `yes`: the
  uapi constant, the symbol, the stamp's release equal to `uname -r`, and
  `IORING_FEAT_REGBUF_TYPES`, bit 18 of the features `io_uring_setup`
  (x86-64 syscall 425) fills in, which fio's dma-buf path requires and the
  `7.2.6-dmabuf` and `-dmabuf2` builds did not report. Any other word is
  an error. batesste-ci-images, which runs the check on the published
  `rocm-golden`, wants the default. **Every image published before this
  fails the default**, having the series and a named kernel.
- **The publish workflow publishes the clean image first**, then:
  derive (and require a standalone file and an untouched bake), boot with
  no device, the guest check with `=yes` and `uname -r` against
  `<bake-kernel-release>`, the stamp, `publish-qcow` with both `--xml`
  layers and `--key "$GUEST_KEY"`, and the prune for the second
  repository. A failure there leaves the clean image published and the
  run red. **No with-device stage runs on the dma-buf image** and its
  derivation uses no compiler cache. `PublishWorkflow` in the test file
  holds the order and the flags. `qemu/bake/**` is a trigger path.
- **The kernel inject lane's default kernel is the dma-buf image's**:
  `scripts/kernel-inject-overlay.py` takes the settings file where it took
  the playbook and writes `<bake-kernel-ref>`. `WEAK_FORM` is always `no`
  now. With the three inputs it still writes a URL and checksum.
- **The README's badge is "Golden DMA-buf Kernel"**, held to the settings
  file by `tests/test_readme_badges.py`; the release link is
  `linux-<the artifact's tag>`.

**The kernel, read on 2026-12-04.** kernel-tools publishes each build
twice: a tar file on a GitHub release (`linux-7.2.6-dmabuf3-b1`, sha256
`19999503...c8169`) and an OCI artifact at
`docker.io/sbates130272/batesste-ci-images-linux-golden-kernel`, pushed by
its `golden-kernel.yml` workflow and `scripts/publish-golden-kernel.sh`.
The Hub has `7.2.6-dmabuf1-b1`, `-dmabuf2-b1` and `-dmabuf3-b1`; the last
is manifest `sha256:cc74b716...ade8e7`, 25 patches on `v7.2.6`. `dmabuf3`
adds two mainline fixes the earlier builds missed (`21662435a5ee`,
`801bddbf1e41`). oras 1.3.6 takes both `repo@digest` and
`repo:tag@digest`.

**Run, on the dev host, the same day, and nothing more**: the unit suite;
`tests/test_golden_dma_buf.py`, which pulls with a stand-in `oras`, derives
and compacts real qcow2 files with `qemu-img` (the result is standalone,
both layers' data reads back, the base's size and mtime second are
unchanged), and runs the check's block in both modes against stand-ins;
the `io_uring_setup` probe on the host's 6.18 kernel, which answers
`0x3ffff`, no bit 18; and `gen_vm.fetch_kernel_ref` on the real ref, which
pulled the five files into `~/.cache/qemu-tool/kernels/cc74b716fec29381`
(a 131,827,638-byte image package and an 11,336,512-byte headers package)
and found it again on a second call. **Not run**: a bake of the clean image on the
mainline kernel from this tree (it was the bake's kernel until 2026-11-30,
and the 4.1.0 collection was baked on it once on 2026-12-01); the
derivation on a real bake; those packages installed by the playbook; the
`dmabuf3` kernel in any guest, so the four drivers building against its
headers is unseen; the check's `yes` mode on a guest; either workflow; and
the first push to the new repository, which has to exist or be creatable
with the token the clean image is pushed with.

**The `dmabuf3` kernel in a guest, through `quick-start`, the same day**,
by hand on the dev host: `quick-start up` with `rocm-golden.xml`, the
settings file and a one-guest overlay (name prefix `kdma3`,
`<fleet-prefix>172.29`), scratch stack, key and images directories,
`--ca-cert`, `--repo-root .`. That is the injection path
(`derive_kernel_image`), on the published `20261202.gfa32148`, which boots
`7.2.6-dmabuf`; it is not `--derive-from` and not the clean bake.

| Step | Result |
|---|---|
| first `up` | exit 1 before any guest booted: `ansible-galaxy` got `Errno 104, Connection reset by peer` from galaxy.ansible.com, and `gen-vm` ended in a traceback, not a message |
| `up` again | exit 0; the kernel-only run `ok=281 changed=51 failed=0`, the packages from `~/.cache/qemu-tool/kernels/cc74b716fec29381` |
| the guest | `uname -r` `7.2.6-dmabuf3`, the only `vmlinuz-*` and the only `/lib/modules` tree; amdgpu 7.2.3, `ernic-p4` and `ionic-ernic` installed for it under DKMS, `sdxi_char` under `updates/`; `is-system-running` `running` |
| the stamp | `golden_kernel_release` `7.2.6-dmabuf3`, `golden_kernel_ref` the ref with its digest, `golden_kernel_url` empty |
| `io_uring_setup` features | `0x7ffff`, `REGBUF_TYPES True` |
| the check's `dmabuf io_uring` block, `=yes` | exit 0: `kernel: 7.2.6-dmabuf3 has the io_uring dma-buf series (IO_REGBUF_TYPE_DMABUF) and reports IORING_FEAT_REGBUF_TYPES (features 0x7ffff)` |
| the same block, default | exit 1: `the bake was given kernel '7.2.6-dmabuf3'; the rocm-golden image names no kernel build` |
| `quick-start test --sdxi-test --hipfile-test` | exit 0, ok=107 failed=0: `vector_add` ran, ernic 1 moved 65,536,000 bytes, NVMe write/read 160.0/224.0 MiB/s, SDXI copy verified, hipFile read 572.9 MB/s verified, hipFile fio 528.4 MB/s |

One run of each, one guest. So the four drivers build against the
`dmabuf3` headers and bind. Still not run: the clean bake, `--derive-from`
on a real bake, the whole guest check on either image, fio's dma-buf
engine, and either workflow.

**Both images made and checked from this tree, 2026-12-08**, by hand on
the dev host, from the branch rebased onto main (perftest fetched from
upstream by commit). Scratch images directory, `--ca-cert`, a compiler
cache copied from an earlier bake, so neither image is one to publish.

| Step | Result |
|---|---|
| `gen-vm --bake --xml qemu/stacks/rocm-golden.xml --no-compact`, from the cloud image | exit 0, `ok=627 changed=213 failed=0 rescued=1`; ccache 1876 of 2288 hits |
| that image booted with `run-vm`, no device | `7.2.6-070206-generic`; the stamp's four `golden_kernel_*` fields empty |
| the whole guest check on it, default mode | exit 0 |
| the same with `ROCM_GOLDEN_EXPECT_DMABUF=yes` | exit 1: the kernel headers have no `IO_REGBUF_TYPE_DMABUF` |
| `gen-vm --bake --ansible-only --ansible-tags kernel --derive-from <that bake>` with the settings file | exit 0, `ok=281 failed=0`; the result is a standalone 2.16 GiB file, the base's size and mtime unchanged, the sidecar's `ssh_key_generated` false |
| the derived image booted, no device | `7.2.6-dmabuf3`, the only kernel; the stamp names the release and the ref with its digest |
| the whole guest check on it, `=yes` | exit 0: `kernel: 7.2.6-dmabuf3 has the io_uring dma-buf series (IO_REGBUF_TYPE_DMABUF) and reports IORING_FEAT_REGBUF_TYPES (features 0x7ffff)` |
| the same in default mode | exit 1: `the bake was given kernel '7.2.6-dmabuf3'; the rocm-golden image names no kernel build` |

One run of each. That settles the clean bake, `--derive-from` on a real
bake, and the whole check in both modes on both images. Still not run:
either image with its devices attached, fio's dma-buf engine, either
workflow, and the first push to the new repository.

**One repository for every image, and the kernel is `dmabuf5`, since
2026-12-09**, both by the owner's decision, made before the first publish
of the second image. Where this section and "The published guest image"
name `qemu-tool-rocm-golden-dma-buf`, or tags with no image name, or
`7.2.6-dmabuf3`, that is how the branch stood before.

- **The repository is `docker.io/sbates130272/qemu-tool-qcow-images`**,
  `<publish-ref>` in `rocm-golden.xml`; the bake settings file names none
  and inherits it. The owner created it, public.
- **Every tag begins with the image's name**: `<image>-<YYYYMMDD>.g<sha7>`,
  `<image>-latest`, `<image>-qm.<sha7>`, where `<image>` is `<bake-name>`
  (`rocm-golden`, `rocm-golden-dma-buf`). The publish workflow writes them
  from `VM_NAME` and `DMABUF_NAME`.
- **The shapes are in `vm_artifact.py`**: `VM_DATED_TAG`, `VM_COMMIT_TAG`
  and the new `VM_LATEST_TAG` each take an optional name in front, group
  `image`; `tag_image()` and `image_tags()` beside them. A name is
  lower-case letters, digits and single hyphens. A tag with no name is
  still valid: it is the form of a repository of one image.
- **`gen-compose`'s pin rule follows**: a named dated tag is `published`,
  a named `latest` or `qm.` tag is `rolling` and refused, and the near
  misses are `malformed` with or without a name. A batesste-ci-images
  qcow2 tag has a dot before its `-qm.`, which no image name has, so it is
  still `other`; the first version of the rule caught it and failed 179
  tests.
- **The prune keeps the newest N of each image**, grouped by the name in
  front (`publish_prune.plan`). Counted together, an image published
  often would push another's only tags out.
- **The fleets still pull `qemu-tool-rocm-golden:20261202.gfa32148`**, in
  the old repository, which stays as it is. The tests that hold a fleet's
  guest (`GuestImage` in `tests/test_image_tag_consistency.py`, its
  workflow twin, `test_fleet_xml`, `test_quick_start`) accept two forms:
  `<publish-ref>:rocm-golden-<dated>`, or the old repository with the
  dated tag alone. The next `<backing-ref>` move is to the first.
  `PulledGuest` reads the commit from either.
- **Consumers have to follow**: batesste-ci-images pulls
  `qemu-tool-rocm-golden` by name, and qemu-tool-action's docs name it.
- **The kernel pin is `7.2.6-dmabuf5-b1`**, manifest
  `sha256:24bac936...843e1e`, 36 patches: `dmabuf4` added upstream
  filesystem and RDMA dma-buf work and `dmabuf5` dma-buf I/O on ublk, by
  kernel-tools' commit subjects. Derived from the 2026-12-08 clean bake on
  the dev host: `ok=281 failed=0`, a standalone file, the base untouched;
  the guest boots `7.2.6-dmabuf5` as its only kernel with amdgpu,
  `ionic-ernic` and `ernic-p4` installed for it under DKMS; the whole
  guest check with `ROCM_GOLDEN_EXPECT_DMABUF=yes` exits 0 and reports
  features `0x7ffff`. One run. `dmabuf4` was not installed.
- **Not run**: a push to the new repository, the prune against it, and
  the publish workflow.

## The guest kernel: 7.2.6 with the io_uring dma-buf series

**Superseded on 2026-12-04; see "Two images" above.** What follows is the
one-image state it replaced.

**The golden bake installs `7.2.6-dmabuf`, not the stock mainline 7.2.6**,
on this branch since 2026-11-30: `v7.2.6` plus the io_uring dma-buf storage
series, so a guest can register a dma-buf with io_uring and do NVMe and XFS
direct I/O into GPU memory. The series is in io_uring, block, iomap, XFS
and nvme-pci, which are in the kernel image, so it is a kernel of our own
and not another DKMS module. **No published image has it**: every fleet
still pulls `20261119.g2aea67d`, which boots `7.2.6-070206-generic`, and
what this file records of that kernel is that image's.

The owner's three decisions, of 2026-11-30:

| Question | Answer |
|---|---|
| where CI gets the kernel | kernel-tools builds it and publishes a release asset; the bake pulls it by URL and sha256 |
| which images | every golden image |
| shipping the series | it is merged upstream for 7.4. Checked: `io_uring/dma-buf.c` is in `v7.4-rc5` and not in `v7.3.7` |

**It stays on v7.2.6.** The ionic SRQ and P4 series, amdgpu-dkms 7.2.3 and
`ionic_kernel_pin` are tied to it. What else was looked at that day, by
applying kernel-tools' `patches/dmabuf-72x-backport` (20 patches) with
`patch -p1 --fuzz=0`, each in order on a clean tree:

| Base | Result | Upstream |
|---|---|---|
| `v7.2.6` | all 20 apply | 7.2 is end of life |
| `v7.2.15`, the last 7.2 | 19 of 20; fixup 0019 fails its hunk in `io_uring/rw.c` | end of life since 2026-11-01 |
| `v7.3.7` | 0001, 0004, 0005, 0016 and the fixups 0018 and 0019 fail | current stable |

kernel.ubuntu.com has amd64 builds of all three. The next base is 7.3 or
7.4, as a change of its own, once an amdgpu-dkms release builds against
it; that was not tried.

**The pin is three values in `vm-rocm-golden.yml`**, anchors on the first
play beside `ionic_kernel_pin`:

| Anchor | Value | Read by |
|---|---|---|
| `golden_kernel_release` | `7.2.6-dmabuf`, the exact `uname -r` | `rocm_ernic_setup_kernel_release`, the slim play's assert, the stamp, the guest check |
| `golden_kernel_url` | the tar file of kernel-tools' release `golden-kernel-7.2.6-dmabuf-1` | `rocm_ernic_setup_kernel_url`, the stamp, the README's "Golden Kernel" badge |
| `golden_kernel_sha256` | `99a4ef25...05d59a`, the sha256 GitHub records for that asset | `rocm_ernic_setup_kernel_sha256`, the stamp |

- **A placeholder checksum fails a test on purpose**
  (`GoldenKernel.test_the_checksum_is_a_sha256_somebody_read_off_a_release`
  in `tests/test_playbook_pins.py`); the pin was 64 zeros until the
  release existed. kernel-tools published `golden-kernel-7.2.6-dmabuf-1` on
  2026-12-01, a 143,441,920-byte tar file, and the checksum here is the
  digest GitHub reports for it. A build is not reproducible (the module
  signing key is generated for each), so the checksum is the published
  file's and no other's.
- **`release` and `sha256` are in the compiler-cache key**
  (`bake-ccache-restore`, eight pins now): every module is compiled
  against the kernel's headers, so a new build is a cold bake that has to
  save.
- A new build of the same kernel is a new kernel-tools release (`-2`), and
  the URL and the checksum here. The release string changes only with the
  kernel or the build's `LOCALVERSION`.
- `ionic_kernel_pin` and its commit still pin the ionic *sources*, and
  `kernel.yml` still compares the part of `uname -r` before the first
  hyphen with it.

**What changed in the roles.**

- `rocm_ernic_setup`'s `kernel.yml` has three sources, in this order:
  `rocm_ernic_setup_kernel_debs_dir` (a directory on the controller), then
  `rocm_ernic_setup_kernel_url` with `rocm_ernic_setup_kernel_sha256` (a
  tar file the guest downloads; `get_url` checks it before anything is
  unpacked, and a URL with no 64-hex checksum is refused), then the
  mainline mirror. All three default to empty, so the role alone still
  installs the mainline build.
- From a directory or a tar file it takes `linux-image-<n>` and
  `linux-headers-<n>` packages and nothing else: no `-dbg`, and no
  `linux-libc-dev`, which would replace the release's. It installs the
  packages it selected by name, where it used to install `*.deb`.
- **A kernel built with the tree's own packaging has no `linux-modules`
  package**: the modules are in `linux-image`. The mirror path still
  requires one. `image_slim` asked for a `linux-modules-` package of the
  running kernel before its purge; it now asks dpkg which package owns
  `/lib/modules/<running>/kernel` and requires that to be a `linux-image-`
  or `linux-modules-` one.
- `rocm_ernic_setup_kernel_release`, when set, is what "already on the
  pinned kernel" means, what the grub pin looks for
  (`/boot/vmlinuz-<release>`, not the version's glob) and what the guest
  has to boot. So an `--ansible-only` rerun against a guest on the
  mainline 7.2.6 installs the pinned build. Both kernels are then
  installed and of one version, which the slim pass keeps as "the running
  kernel's" and then fails on at its one-kernel check: loud, and not run.
- The stamp, `/etc/rocm-golden-guest.json`, gains `golden_kernel_release`,
  `golden_kernel_url` and `golden_kernel_sha256`. They are the pin;
  `kernel_debs` is what was installed, which differs for a bake handed a
  directory.

**The guest check** has a block between `# begin: dmabuf io_uring` and its
`# end`, after the one-kernel assertions, and it needs no device:
`IO_REGBUF_TYPE_DMABUF` in the io_uring uapi of the headers the modules
were built against, `bdev_init_dma_buf_io_ctx` among the running kernel's
symbols (`sudo -n cat /proc/kallsyms`), and the stamp's
`golden_kernel_release` equal to `uname -r`. A stock 7.2.6 boots, loads
every module and passes everything else, so without it an image with no
series would be published. **The check therefore refuses every image
published so far**; only the lanes that bake run it here, and
batesste-ci-images has to move to an image baked from this before it takes
this version.

**The kernel is kernel-tools' to build**, with
`scripts/build-golden-kernel.sh` and `.github/workflows/golden-kernel.yml`
there, both written in this session and uncommitted when this was written.

- Not `ktool dmabuf-test`, which takes a running VM's config and runs
  `localmodconfig`. This starts from the mainline build's config, taken
  from the `linux-modules-7.2.6-070206-generic` package, so the whole
  module set is there (nvmet, nvmet-rdma, nfsd, 9p, null_blk).
- **How the config differs from mainline's**, from `scripts/diffconfig`:
  `CONFIG_RUST` and what hangs off it are gone, because the build host has
  no rustc (`DRM_NOVA`, `NOVA_CORE`, `AMCC_QT2025_PHY` and the Rust
  options); `SYSTEM_TRUSTED_KEYS` and `SYSTEM_REVOCATION_KEYS` are empty,
  since the files they named are Canonical's; `LOCALVERSION` is `-dmabuf`;
  and the compiler and pahole version strings. Whether the published
  kernel gets Rust is open, and kernel-tools' to settle.
- The script refuses a config that lost `MODVERSIONS`,
  `MODULE_SRCVERSION_ALL`, `PCI_P2PDMA`, `OBJTOOL` or BTF.
- The mainline config it starts from is byte for byte the
  `/boot/config-7.2.6-070206-generic` of a golden guest (sha256
  `3599ef6c...c17d`, read off the running guest `nixl-dmabuf-1`, which was
  itself booted on a mainline 7.4-rc5 at the time).
- The tar file holds the image and headers packages, the config, its diff
  and `kernel-build.json`.

**fio's dmabuf support will refuse this kernel as it stands.** Read, not
run: `ROCm/fio` `feat/rocm-dma-buf` (at `5bb9129`, six commits on fio
master of 2026-11-30) asks `io_uring_params.features` for
`IORING_FEAT_REGBUF_TYPES`, bit 18 in `v7.4-rc5`, and says "has to be Linux
7.4 or later" without it. The backport is RFC v11 and does not define the
bit; in v7.2.6 bit 17 is the highest. `struct io_uring_regbuf_desc`,
`enum io_uring_regbuf_type` and `IORING_RSRC_UPDATE_EXTENDED` are the same
in both. A 21st patch in kernel-tools that advertises the bit was asked
for on 2026-11-30, ahead of the first release. The owner means that fio
branch to be the image's one built fio (it has `libhipfile` too) and the
storage stack to test with it; neither is done, and `fio_hipfile_setup`
still builds `fio-3.43`.

**Run on 2026-11-30, on the dev host, by hand, from this worktree.** One
kernel build, one bake, one boot of each kind; each figure is one run.

| Step | Result |
|---|---|
| the series on `v7.2.6` | all 20 apply, with `patch --fuzz=0` and with the build script's own index apply |
| the kernel build | exit 0 with gcc 15.2.0-16ubuntu1: `linux-image-7.2.6-dmabuf_7.2.6-dmabuf.1_amd64.deb` (132 MB) and the headers package (11 MB); the build tree was 34 GB |
| the bake, from the cloud image, 16 vCPU and 16384 MiB, `--cache-dir` (cold) | exit 0, recap `ok=592 changed=212 failed=0 rescued=1`, the one rescue being the expected no-NIC check; 2058 of 2286 ccache calls missed; 6.76 GiB compacted to 2.10 GiB |
| amdgpu-dkms 7.2.3 against the new headers | built; `amdgpu-emu-patches.py` carried the same four patches and found `kfd_ptrace_gate` not needed, as on the mainline kernel |
| the baked guest, no device | `uname -r` is `7.2.6-dmabuf`; `dkms status` has amdgpu, ernic-p4 and ionic-ernic installed for it; `ionic`, `ionic_rdma` and `ernic_p4` have the srcversions of the published images; one kernel image and one headers package, `linux-libc-dev` still the release's 7.0.0-43 |
| `qemu/checks/rocm-golden.sh` on that boot | exit 0, whole and unmodified: `kernel: 7.2.6-dmabuf has the io_uring dma-buf series`, `grub: default '0' is 'Ubuntu', which loads vmlinuz-7.2.6-dmabuf`, `7.2.6-dmabuf is the only kernel installed and the one grub boots` |
| two guests of it in the default stack (fork pair, 8 vCPU and 8192 MiB each), `quick-start up` | both guests up; `kdma-1` took its stack's name; `max_srq` 256, `PORT_ACTIVE`, the three ionic modules loaded from `updates/dkms` with the installed srcversions, `amdgpu-probe --status` `loaded`, `is-system-running` `running` |
| `quick-start test` | exit 0, ok=76 and ok=72, failed=0; `vector_add` ran; ernic 1 moved 65,536,000 bytes; NVMe write/read 171.0/165.0 and 173.0/166.0 MiB/s |
| `test --sdxi-test --p4-test --hipfile-test --rocm-rdma-test --rocm-rdma-mode dmabuf` | exit 0, ok=133 and ok=99, failed=0. SDXI copy verified on both; P4 fp8 201.7 MB/s, avg 1.300 ms; hipFile read 983.4 and 887.6 MB/s, verified, both guests at once; hipFile fio 883.0 and 1016.8 MB/s; `rocm rdma: pass, mode dmabuf`, 528.30 MiB/s, `VALIDATION: PASSED - 7 chunks, 58720256 bytes` |
| kernel-tools' `test_p2p_io` in guest 1, built there with `make CXX=<rocm>/bin/hipcc` | on `/dev/nvme0n1`: `Success: 4194304 bytes transferred directly into AMD VRAM`, exit 0. On a 16 MiB file on XFS on the same namespace: the same line, exit 0. The program reports the bytes the read returned and does not compare them with the file |
| the unit suite, `CI=true python3 -m unittest discover tests` | 2845 tests on the final tree, and one failure: the placeholder test, as above. An earlier run also failed two tests that count the cache key's pins, which were corrected |

The hipFile figures are well above the 300 MB/s this file records for two
guests reading at once on ROCm 10.2. That is one run on another kernel and
another day; nothing was done to find out why.

**How that bake differs from a lane's**, each because of this host:

- The kernel came from a directory, with
  `ANSIBLE_EXTRA_ARGS="-e rocm_ernic_setup_kernel_debs_dir=<dir>"`. **The
  URL path has run against nothing but the unit tests**: no download, no
  checksum, no unpack.
- `--ca-cert` put the corporate CA in the scratch image. Without it the
  bake stops in the collection's `fave_packages` at "Download uv release
  tarball", the guest having no way to verify TLS through the proxy.
- `-e '{"fave_packages_ansible_enable":false}'`: the collection's
  `uv tool install ansible` in the guest fails behind the proxy with
  `invalid peer certificate: UnknownIssuer` even with the CA installed,
  since uv does not read the system store. So that image has no ansible in
  the account's home. The inner quotes matter: `gen-vm` splits
  `ANSIBLE_EXTRA_ARGS` as a shell would, and
  `-e {"fave_packages_ansible_enable":false}` reaches Ansible with its
  quotes gone and is ignored; `key=false` is a string, which Ansible
  refuses as a condition.
- `python3 -m qemu_tool` on this host resolves to the main checkout's
  package, not the worktree's, so the tool that ran was main's. The
  playbook, roles and guest check were the worktree's; nothing under
  `qemu/qemu-tool/` is changed here.
- `quick-start` was given the image the way "ROCm 10.2 and amdgpu-dkms
  7.2.3" describes: a copy as `<prefix>-1-backing.qcow2`, two overlays
  made with `gen-vm --backing-file`, the bake's key linked into the key
  directory and `image-ref` holding the fleet's `<backing-ref>`.

**Not run**: a bake that downloads the kernel, so the published file has
been installed by nothing here (the release exists since 2026-12-01; how it
was built was not looked at from this repository); either bake lane, and so the
compiler cache with the new key; `helios-tray`, `mi355x-server`, `xio`
and `storage` on this kernel, the storage flavor's nvmet, NFS-over-RDMA
and hipObject among them; rocm-xio and vfu-dma built against it; guests
at 4 vCPU; `quick-start test` asked for the four optional tests one at a
time; and anything on an Intel host.

## Two rdma-cores, one to build against

**The golden image has two rdma-cores. One runs, and only that one can be
built against.**

| | Where | What is there | Why it is there |
|---|---|---|---|
| the archive's 61 (`61.0-2ubuntu3`) | `/usr` | the runtime packages: `rdma-core`, `ibverbs-utils`, `ibverbs-providers`, `libibverbs1`, `librdmacm1t64`, `libibumad3`. **No headers, no `lib*.so` link, no `.a`, no `.pc`** | see "what stays" below |
| rocm-ernic's 66 | `/usr/local` | a whole install from source, by the collection's `ernic_srq_provider`: 30 headers in `include/infiniband` and four in `include/rdma`, `libibverbs`, `librdmacm`, `libibumad` with their unversioned links, the pkg-config files, the providers with the SRQ-capable ionic one, `ibv_devinfo` and the rest | it is the provider the emulated NIC needs for SRQ |

**66 is what runs.** `/etc/ld.so.conf.d/libc.conf` has `/usr/local/lib`
ahead of the multiarch directory, so the loader gives every program the
`/usr/local` libraries, and `/usr/local/bin` is ahead of `/usr/bin` on every
PATH the image has.

**The archive's development packages are gone:** `libibverbs-dev`,
`librdmacm-dev` and `libibumad-dev`. With them the image had two rdma-cores
to *build* against and the toolchain did not pick one: gcc reads
`/usr/local/include` ahead of `/usr/include` (66), ld searches
`/usr/lib/x86_64-linux-gnu` ahead of `/usr/local/lib` (61), and the loader
gives 66. A program built with no flags compiled against 66, linked 61 and
ran against 66. That is what broke the perftest link (`undefined reference
to ibv_alloc_buf`, which only 66 has; see the next section), and where it
does not fail it silently compiles out what the newer library has. Without
them all three answers are `/usr/local`, with no flag.

**What stays, and why.** The runtime packages: `libibverbs1` is depended on
by `perftest`, `fio`, `librados2`, `libpcap0.8t64`, `ibverbs-utils`,
`librdmacm1t64` and `ibverbs-providers`; the `rdma-core` package carries the
udev rules and `rdma-hw.target`, `rdma-load-modules@.service` and
`rdma-ndd.service`; `vm-quickstart.yml`'s RDMA test runs
`/usr/bin/ib_send_bw` by path; and `provider.stamp` and
`rocm-golden.sh`'s provider checks read the archive's `libionic` and the
package version. Also `libnl-3-dev` and `libnl-route-3-dev`, which
`libibverbs-dev` used to pull in: the rdma-core 66 build needs them, fio's
configure links them, and the check's `pkg-config --exists` reads them, so
both are named in the manifest and in `rocm_ernic_setup_packages`. And the
29 kernel uapi headers in `/usr/include/rdma` (`ib_user_verbs.h` and so on),
which are `linux-libc-dev`'s and which 66's `verbs.h` includes.

**How the image gets there.** Nothing installs the three, and a purge makes
it true for a guest that has them anyway:

| Piece | Where |
|---|---|
| not installed | gone from `qemu/packages.d/rocm-golden.txt`, from `rocm_ernic_setup_packages`, and from `perftest_setup_packages` |
| the purge | the play "Take the archive's rdma-core development packages out of the guest", after everything that compiles and after the compiler cache is saved, before the stamp. `rocm_ernic_setup`'s `rdma_dev_purge` tasks |
| the guard | `files/rdma-dev-purge-guard.sh` asks `apt-get --simulate purge` first and fails unless what goes is exactly the packages asked for. No companion is allowed: there is none. Before that, the purge is refused unless `/usr/local` has a header and a link library for each of libibverbs, librdmacm and libibumad (`include/infiniband/verbs.h`, `include/rdma/rdma_cma.h`, `include/infiniband/umad.h`, `lib/<library>.so`) |
| no `autoremove` in this purge | so that what goes is the list the guard was shown. On the published image an autoremove would have taken eleven unrelated packages that were already marked automatic (`hwdata`, `pnp.ids`, the `linux-tools-7.0.0-43` set and others). An autoremove in a bake is allowed since 2026-11-30, by the owner's decision: `rocm_setup` runs one after the ROCm install; see "The batesste collection at 4.1.0" |
| the check | the `# begin: rdma-core` block of `qemu/checks/rocm-golden.sh`, and the same lines as `rocm_ernic_setup/files/rdma-core-check.sh`, which is the last task of the stamp play |

On this bake's own guest the purge finds nothing and says so. It is there
for a bake given another manifest, an `--ansible-only` rerun against a guest
baked before this, or a role that puts one back; all end in the same state.

**The check needs no device.** The three packages are not installed and the
runtime ones are; no `/usr/include/infiniband`, no `/usr/include/rdma/rdma_cma.h`,
and for each of the three libraries no `.so`, `.a` or `.pc` under
`/usr/lib/<multiarch>`, `/usr/lib`, `/usr/lib64` or `/usr/share/pkgconfig`;
pkg-config's `libdir` and `includedir` for each are `/usr/local/lib` and
`/usr/local/include`; a three-line program per library, compiled and linked
with no flag but `-l` and never run, reads its header from
`/usr/local/include`, links and loads one file, and that file is under
`/usr/local/lib`; and the stamp names both rdma-cores as they are. It tests
files, not `ldconfig -p`, which went on listing the removed links after the
purge until `ldconfig` was run (the purge tasks run it).
`tests/test_rdma_dev_packages.py` holds the block and the script byte for
byte equal and runs them against stand-ins and against the host's real
toolchain.

**The stamp records both.** `/etc/rocm-golden-guest.json` had one field,
`rdma_core_version`, which is the archive package's version, although 66 is
what runs. It now has `rdma_core_archive_version` (`61.0-2ubuntu3`),
`rdma_core_local_version` (`66.0`) and `rdma_core_local_libibverbs`
(`/usr/local/lib/libibverbs.so.1.18.66.0`). The local two are read off
`ibv_devinfo`: the file its `libibverbs.so.1` resolves to, whose name ends
in its rdma-core's version. `rdma_core_version` is kept, still the
archive's, because the record is published in `vm-info.json` under `guest`
and its names are added to and not renamed; nothing in this repository
reads it, and a code search of the owner's other repositories found no
reader.
`publish_qcow.py` carries the stamp whole and names none of these, so it
did not change.

**What a consumer building against verbs in the guest must know.**

- Use no flags: `gcc prog.c -libverbs`, or `pkg-config --cflags --libs
  libibverbs` (`-I/usr/local/include -L/usr/local/lib -libverbs`). Both
  give 66 all the way.
- **Do not `apt install libibverbs-dev`** (or the other two). It installs
  cleanly and restores the mix. rocm-ernic's own
  `ansible/playbooks/s3-tests.yml` installs it in a guest, and so do
  `sbates130272.batesste`'s `rdma_setup` and `nfs_rdma_setup`; run against a
  golden guest, each puts it back. `qemu/checks/rocm-golden.sh` then fails.
- `perftest_setup` has `perftest_setup_rdma_core`. `local`, which the
  golden playbook sets, installs no rdma-core package and sends the linker
  to `perftest_setup_rdma_lib_dir`. `archive`, the role's default, installs
  the three, for a guest whose only rdma-core is the archive's; it is
  refused, before anything is installed, on a guest that has
  `<lib dir>/libibverbs.so`.
- Two things went with the packages: the verbs API man pages (the 66 build
  is `-DNO_MAN_PAGES=1`, so `man ibv_reg_mr` finds nothing) and static
  linking against rdma-core (no `.a` in `/usr/local`). The saving is 3.1 MB.
- The P4 client and benchmark were never on the 61 link path: they are
  built through pkg-config, which resolved to `/usr/local` with the packages
  present too. fio, which `scripts/vm-report/fio-hipfile-bench.sh` builds in
  the guest, probes verbs by itself with bare `-l` flags and so was the mix
  on the old image; on this one it is 66.

**A `vm-basic.yml` image is not touched.** It has no rdma-core in
`/usr/local`, and its manifests (`packages-default`, `packages-minimal`)
name no rdma package, so there is nothing to purge. A basic guest that
wants to build against verbs installs the archive's `-dev` packages, and
there they are the only rdma-core and correct.

**Measured on a live guest, not in a bake.** On one guest from the
published image `20261117.g481c892` (2026-11-17, kernel
`7.2.6-070206-generic`, gcc 15.2.0, binutils 2.46, the emulated NIC
attached): `apt-get purge` of the three removed those three and nothing
else, 482 paths, and the autoremove list was the same eleven packages
before and after. Then, with them gone: perftest built through the role
(`ok=23 changed=3 failed=0`, the probe printing `ok: one rdma-core: headers
/usr/local/include/infiniband/verbs.h, library
/usr/local/lib/libibverbs.so.1.18.66.0` with and without the `LDFLAGS`) and
moved 1000 iterations of `ib_send_bw` over the NIC from both
`/usr/local/bin` and `/usr/bin`; the P4 client and benchmark rebuilt
byte-identical to the image's and ran; rocm-ernic's rdma-core 66 built in a
mount namespace with no rdma-core header, link or `.pc` anywhere (360 of
360 ninja steps), so nothing before it in a bake needs the packages; the
`ionic-ernic` DKMS package built; fio configured with `libverbs yes`,
`rdmacm yes`; and an earlier form of the check block passed there.

**What has not run:** a bake with any of this. The purge tasks and the
guard have run against stand-ins and, for the no-op and the two refusals,
through `ansible-playbook` on the dev host; the check as it is now has run
against stand-ins and the dev host's toolchain, not on a guest (the form
that ran on the guest had the same compile, link and load steps and no
error messages, no stamp comparison and fewer directories). The stamp's new
fields have been evaluated by Ansible with made-up facts. The first
playbook-test bake is the proof: read the purge play's report, which should
say there was nothing to purge, and the last task of the stamp play.

**The guest check now refuses the published image**, which has the three
packages and the one-field stamp, as it already refuses it for want of
`/etc/perftest-rocm.json`. Only the lanes that bake run the check here.

## perftest with ROCm memory support

Ubuntu's `perftest` is built without ROCm, so its `ib_send_bw` has no
`--use_rocm`. The golden bake builds the tools from source with the
`perftest_setup` role and installs them in `/usr/local/bin`. What it builds
by default is the owner's fork, <https://github.com/sbates130272/perftest>,
branch `feat/rocm-data-validation-legacy` at
`6e33b8c523cd4d63f5530801d96887d2aa6c2814` — the head of the open upstream
pull request linux-rdma/perftest#419, which adds `--data_validation` for
`--use_rocm`. `--enable-rocm` itself is upstream (#418).

**Fetched by commit from upstream since 2026-12-08.** linux-rdma/perftest#419
was merged on 2026-12-07 and the fork's branch was deleted, so a fetch of
`feat/rocm-data-validation-legacy` by name found nothing and the next
golden bake would have stopped there. `6e33b8c` is on upstream `master`
(the merge is `8bf320a`), so `perftest_source_repo` is now
`https://github.com/linux-rdma/perftest.git` and `perftest_source_ref` is
the pin itself, by alias; the role's default ref is
`{{ perftest_setup_commit }}`. What is built did not change. **Where this
section says the ref is a branch that fails the bake when it moves, that
is the behaviour for a ref given by name**, which nothing here does any
more. `hipobject_setup` and `rocm_xio_setup` default their ref to their
commit the same way: hipObject's `develop` had failed the storage lane
three times. The cost is that nothing says when upstream moves, and a
commit has to stay reachable from a branch or tag: rocm-xio's is on a
feature branch that a rebase would orphan. The real fetch scripts were run
with each commit as the ref and pass; no bake, guest or lane has run it.

**The pin moved on 2026-12-03, from `e68c74e`**, and most of what this
section records was measured on that commit and names it. The branch had
been rebased onto upstream master (68 commits ahead of the old pin, 2
behind), so the old commit was no longer its head and the next bake would
have stopped at the fetch. What the move found:

- **Upstream gave `--data_validation` a value**, and `usage()` now prints
  `--data_validation[=async|sync]`. The role's verify step, the guest
  check and the GPU-memory RDMA play each looked for the text
  `--data_validation ` with a space after it, so the role built the new
  tree and then failed its own check. All three take either spelling now
  (`'--data_validation ' '--data_validation['`), since fleet guests have
  either build; a longer name that only starts the same,
  `--data_validation_debug`, is not it. Bare `--data_validation` is the
  `async` kind, which is what the old flag did, and the play still passes
  it bare.
- **The tree declares `_mm_pause` itself** (upstream's 67cb9c1). The
  role's check says so: `this tree declares _mm_pause by itself, so
  perftest_setup_mm_pause_workaround can be turned off`. It is still on,
  which is harmless; turning it off is a change to the role's default, the
  stamp and the guest check's expected line, left for its own change.
- **Run, on the dev host, by hand.** The role with the new pin on one
  guest of `20261202.gfa32148` booted on QEMU's default CPU model, as a
  bake's is (`run-vm --qemu-arg=-cpu --qemu-arg=qemu64`, no `sse4_2` in
  the guest): ok=29 failed=0, stamp `commit` the new pin, `simd` `sse4.2`,
  `device_code` true, libibverbs `/usr/local/lib/libibverbs.so.1.18.66.0`.
  Then two guests of that image in the default stack (8 vCPU, 6144 MiB),
  the role applied to both, and `quick-start test --rocm-rdma-test`:
  `dmabuf` 488.19 MiB/s and `host-alloc` 539.57 MiB/s, each `VALIDATION:
  PASSED - 7 chunks, 58720256 bytes`, recap ok=94 and ok=71, failed=0.
  One run each.
- **Not run**: a bake with it, the guest check's perftest block on a guest
  (that image's stamp names the old pin, so the block refuses it; the
  block's two spellings are held by tests against stand-ins), live
  validation, `ib_read_bw`, and any lane.
- **The fetch hung once, for 25 minutes, in both guests of the stack**:
  `git fetch --depth=1` sat in `git-remote-https` while `curl` to GitHub
  from the same guest answered in two seconds. Killing the transport let
  the fetch finish. `perftest-fetch.sh` (and its copies for fio, rocm-xio
  and hipObject) sets no stall timeout; `http.lowSpeedLimit` and
  `http.lowSpeedTime` on that fetch would turn a hang into a failure. Not
  changed.

**Both builds are in the image, and which one runs is by path.** The
archive's package stays, in `/usr/bin`; the ROCm build is in
`/usr/local/bin`. A bare `ib_send_bw` is the ROCm build in every shell that
has a PATH of its own, and `qemu/checks/rocm-golden.sh` asserts each: the
non-login SSH session (`/etc/environment` through pam_env, which
`rocjitsu_setup` writes as `<rocm>/bin:` plus the cloud image's line), a
login shell, and sudo's `secure_path`. All three have `/usr/local/bin` ahead
of `/usr/bin` (seen on a guest of the published image: `command -v
ib_send_bw` gave `/usr/local/bin/ib_send_bw` in each); it is the same fact
the bake's ccache hook rests on. The
package was kept on purpose: `vm-quickstart.yml`'s RDMA test names
`/usr/bin/ib_send_bw`, so `quick-start test` and the daily lane run the
stock build exactly as before, and it is the baseline to compare a
work-in-progress branch against. The check fails an image that has lost
either copy. The stock build prints its help in 5 ms and the ROCm one in
32 ms (measured on a guest): it loads libamdhip64 and, through it, LLVM.

`make install` puts more under the prefix than the eight `ib_*` tools the
role checks: `raw_ethernet_bw`, `raw_ethernet_lat`, `raw_ethernet_burst_lat`
and `raw_ethernet_fs_rate`, the scripts `run_perftest_loopback` and
`run_perftest_multi_devices`, and 13 man pages in
`/usr/local/share/man/man1`. They shadow the archive's copies the same way,
and nothing asserts them. No library and no header is installed.

**The guest check now refuses an image baked before this.** Its first
assertion is that `/etc/perftest-rocm.json` exists, and the image
`<backing-ref>` pulls today has none. Inside this repository the check runs
only against a fresh bake (the playbook-test and publish lanes), so nothing
here turns red; batesste-ci-images runs the same file against the
*published* image, and has to move to an image baked from a commit that has
this before it takes this version of the check.

**The recipe**, from the repository's own ROCm workflow
(`.github/workflows/ubuntu24_04_rocm7_2.yaml`, green on #419 for gfx950 and
gfx1250) and `configure.ac`:

```
./autogen.sh
./configure --prefix=/usr/local --enable-rocm --enable-rocm-dmabuf \
    --with-rocm=/opt/rocm/core-10.2 --with-rocm-arch=gfx1250 \
    HIPCC=/opt/rocm/core-10.2/bin/hipcc LDFLAGS=-L/usr/local/lib \
    cross_compiling=yes SIMD_CFLAGS=-msse4.2 \
    'CPPFLAGS=-DHAVE_SSE42=1 -include xmmintrin.h'
make -j"$(nproc)" && make install
```

The last two lines are not in the repository's workflow. They name the SIMD
level of the host-memory validator, which `configure` otherwise takes from
the CPU of the machine that builds; see "The CPU the tools are built for"
below.

**`LDFLAGS=-L/usr/local/lib` was not optional on the golden guest as it
was published, and the first version of the role, which lacked it, failed
there.** What follows is that image, which had the archive's rdma-core
development packages; "Two rdma-cores, one to build against" above is what
replaced it, and on an image without them the linker finds `/usr/local/lib`
by itself. The flag stays on the configure line for the guest that still
has them. That image had two rdma-cores to build against: the archive's 61
under `/usr` (`libibverbs-dev 61.0-2ubuntu3`), and the whole of rocm-ernic's
patched rdma-core **66** under `/usr/local` — headers in
`/usr/local/include/infiniband`, `libibverbs.so.1.18.66.0`, `librdmacm`,
`libibumad` and the providers in `/usr/local/lib` — which
`ernic_srq_provider` installs and every tool on the image loads. "rdma-core
61 plus a patched provider" undersells it. Three search orders then
disagreed:

| | searches first | so it uses |
|---|---|---|
| gcc, for `<infiniband/verbs.h>` | `/usr/local/include` | 66 |
| ld, for `-libverbs` (perftest's `configure` uses `AC_CHECK_LIB`, no `-L`, no pkg-config) | `/usr/lib/x86_64-linux-gnu` | 61 |
| the loader (`ld.so.conf`) | `/usr/local/lib` | 66 |

Measured on both guests of a stack from the published image
`20261117.g481c892` on 2026-11-17, with the role's defaults as they then
were: `configure` succeeded, defined `HAVE_CC_UNPROTECTED_ALLOC` from the
66 headers, and the link of all eight tools failed after 18.94 s with

```
perftest_resources.c:2370: undefined reference to `ibv_alloc_buf'
perftest_resources.c:2402: undefined reference to `ibv_free_buf'
collect2: error: ld returned 1 exit status
```

because 61 has neither function. With `LDFLAGS=-L/usr/local/lib` and
nothing else changed the same guests built it: `ok=19 changed=3 failed=0`
on both, 18.76 s for the build task on 8 vCPUs with no compiler cache,
5.10 s for the fetch, `libibverbs.so.1 => /usr/local/lib/libibverbs.so.1`,
and a rerun compiled nothing (`ok=12 changed=0`). The loud failure is the
lucky case. Where the newer headers declare nothing the older library
lacks, the mix links, and a feature the loaded library has is compiled out
without a word: under the same mix `configure` printed `checking for
ibv_dm_export_dmabuf_fd in -libverbs... no`, and with the `-L` it printed
`yes` and the tools gained `--use_ib_dm_dmabuf`.

So the role has `perftest_setup_rdma_core`, which the golden playbook
sets to `local`, and `perftest_setup_rdma_lib_dir` (`/usr/local/lib`), which
then becomes that `LDFLAGS`, and `files/perftest-rdma-probe.sh`, which runs
before the build with the arguments `configure` is about to get. It
compiles, links and resolves one two-line program and prints the
`infiniband/verbs.h` the compiler read, the `libibverbs.so` the linker took
and the `libibverbs.so.1` the loader gives; the role stops unless link and
load are one file and the headers are from the same prefix, in seconds and
with a sentence instead of sixty undefined references. With `local` the
library linked also has to be in that directory, so a guest that has only
the archive's rdma-core is refused and told to say `archive`, which installs
the archive's development packages and adds no `LDFLAGS`. After the build
the role compares
what `ib_write_bw` loads with what the probe linked, records both the
headers and the library in the stamp, and `qemu/checks/rocm-golden.sh`
compares the stamp's library with the one the booted image loads.

**That fix ran on a live guest only as the configure line**
(`-e '{"perftest_setup_configure_extra":["LDFLAGS=-L/usr/local/lib"]}'`,
which gives the byte-identical line the role now builds itself, and
`tests/test_perftest_setup.py` holds it to that line). The variable, the
probe, the post-build comparison and the new stamp fields have not run on a
guest or in a bake. What they ran on is the dev host, the image's Ubuntu
release with the same `libibverbs-dev 61.0-2ubuntu3` (gcc 15.2, binutils
2.46), with an rdma-core 66 tree put ahead of the archive's by
`C_INCLUDE_PATH` and `LD_LIBRARY_PATH`: without the directory
the pinned commit failed at the same two source lines as on the guest and
the role stopped at the probe; with it the role built, recorded
`libibverbs.so.1.18.66.0`, and a rerun compiled nothing. The first
playbook-test bake is still the proof; read the probe's `ok:` line in it.

Since then the role as it stood at `5f2dd6b` has run end to end on a guest,
with the archive's development packages purged and its package list given
without them (see the section above): the probe, the post-build comparison
and the stamp all ran there. What has run nowhere but against stand-ins and
`ansible-playbook` on the dev host is what was added for that change:
`perftest_setup_rdma_core`, the refusal of `archive` beside another
rdma-core, and the probe's check that the library is in the directory named.

`--with-rocm=DIR` adds `DIR/include` and `DIR/include/hsa` to the include
path and `DIR/lib64` and `DIR/lib` to the link line and to the tools'
RUNPATH. With `--enable-rocm`, `configure` looks for `hipcc`
(`AC_CHECK_TOOL`), and what it finds decides which of two builds results:

| | with hipcc | `HIPCC=no`, or none found |
|---|---|---|
| `src/rocm_kernels.hip` | compiled for one GPU and linked into every tool (`HAVE_ROCM_KERNELS`) | not built |
| `--data_validation` with `--use_rocm` | a kernel resident on the GPU checks each cycle as it lands; falls back to the other column when the kernel will not launch | the buffer is copied to the host once, after the run, and compared there |
| the stamp's `device_code` | `true` | `false` |

`PERFTEST_ROCM_VALIDATION=staged` selects the right-hand behaviour in a
build that has both. Which path ran is printed: `[DATA_VALIDATION] rocm:
live GPU validation` or `... host-staged validation`.

**The role's variables** (`roles/perftest_setup/defaults/main.yml`):

| Variable | Default | |
|---|---|---|
| `perftest_setup_repo` | `https://github.com/sbates130272/perftest.git` | the repository |
| `perftest_setup_ref` | `feat/rocm-data-validation-legacy` | what is fetched, at depth 1: a branch, a tag or a full commit id |
| `perftest_setup_commit` | `e68c74e9…a372` | the commit that ref has to be. Compared before anything is compiled. Empty turns the check off, and nothing else does |
| `perftest_setup_rocm_path` | `/opt/rocm` | the ROCm tree, or a path whose `bin/` links into it; the bake passes `/opt/rocm/core-<line>` |
| `perftest_setup_prefix` | `/usr/local` | install prefix |
| `perftest_setup_rocm_kernels` | `true` | build the HIP device code |
| `perftest_setup_rocm_arch` | `gfx1250` | the GPU it is built for; required with the line above |
| `perftest_setup_rocm_dmabuf` | `true` | `--enable-rocm-dmabuf`, which adds `--use_rocm_dmabuf` |
| `perftest_setup_rdma_lib_dir` | `/usr/local/lib` | the directory of the libibverbs the tools link, as `LDFLAGS=-L<dir>`; empty adds nothing |
| `perftest_setup_configure_extra` | `[]` | arguments added to the configure line; a `CFLAGS=` or `LDFLAGS=` here replaces the one before it. A `CPPFLAGS=` is refused: the role writes that one |
| `perftest_setup_cppflags` | `[]` | preprocessor flags added to the role's `CPPFLAGS=`, `-I<dir>` for one; the rdma-core probe reads them |
| `perftest_setup_simd` | `sse4.2` | the SIMD level of the host-memory validator: `sse4.2`, `avx2`, `none`, or empty to leave it to `configure` and the build machine's CPU |
| `perftest_setup_mm_pause_workaround` | `true` | add `-include xmmintrin.h`, for a bug in the pinned tree; cannot be turned off while the tree has it |
| `perftest_setup_keep_source` | `false` | keep `/usr/local/src/perftest` (`perftest_setup_source_dir`); the role removes the tree only in a run that fetched it |
| `perftest_setup_force` | `false` | build even when the stamp says there is nothing to do |

It records the build in `/etc/perftest-rocm.json` — repository, ref, the
commit built and the commit required, the configure line, the ROCm tree,
the rdma-core headers and the libibverbs it was built against
(`rdma_headers`, `libibverbs`, real paths, so the library's version is in
the name), whether the binaries carry device code, read off the binary
with `nm` and not copied from the request, the SIMD level the validator was
configured for and whether the role named it (`simd`, `simd_forced`), and
whether the `_mm_pause` workaround was applied (`mm_pause_workaround`). A
rerun that finds the stamp describing
the build it was asked for, and the tools in place, compiles nothing; the
tools are checked either way.

**The pin is `perftest_source_pin` in `vm-rocm-golden.yml`**, an anchor on
the perftest play beside `perftest_source_repo` and `perftest_source_ref`,
and the stamp play reads it by alias. A branch is a name for whatever was
pushed last, so `files/perftest-fetch.sh` compares what the fetch brought
with the pin and a moved branch **fails the bake**, naming both commits,
before a line is compiled. That will happen: this branch is the head of an
open pull request. Three ways on, in order of preference:

- move the pin to the new head: `git ls-remote <repo> <ref>` prints it. The
  comment that ends the pin's line names the ref and
  `tests/test_perftest_setup.py` fails when the two disagree. The role's
  defaults and the README's "Golden perftest" badge are held equal to the
  playbook's values by the same test, so a move is the playbook's lines,
  the two defaults and the badge, and the test names whichever was missed;
- keep building the old commit: set `perftest_source_ref` to the commit id
  as well. GitHub serves a commit by id for as long as it holds it, which
  for one a force-push orphaned is not for ever. A tag in the fork would
  make a pin durable;
- another branch, `feat/rocm-data-validation` at
  `9ed580b03bfd4a9c6855b0f2d604a4515635d906` for one: the same three lines,
  or for one bake `-e perftest_source_ref=... -e perftest_source_pin=...`
  (`ANSIBLE_EXTRA_ARGS` with `gen-vm`), which reaches both plays.

`qemu/checks/rocm-golden.sh` spells no pin. It compares
`/etc/perftest-rocm.json` with the `perftest_source_pin` the bake wrote to
`/etc/rocm-golden-guest.json`, and refuses a build made with the commit
check off.

**No device is needed, and each part of that was established**, not
assumed. The ROCm probes in `configure` compile and link and run nothing;
the two programs it would run ask the CPU about AVX2 and SSE4.2, and the
role stops it running them (next section). hipcc
compiles for the GPU it is told. The role runs each tool with `--help` and
nothing else; perftest prints its usage while parsing arguments, and a
binary carrying a HIP kernel registers it at load without touching the GPU.
Run end to end in an `ubuntu:26.04` container with the ROCm 10.1 tree
mounted and no `/dev/kfd`, `/dev/dri` or `/dev/infiniband`: the pinned build
took 23 s, a rerun compiled nothing, a pin the branch was not at failed
before the build and left no tree, and the check's block passed. That
container had no rdma-core in `/usr/local`, which is why it did not see the
link failure above.

### The CPU the tools are built for

**The first golden bake with this role failed in the compiler**, in the
playbook-test lane of pull request #240 (run 44329944669), eleven minutes
in:

```
checking for AVX2 runtime CPU support... no
checking for SSE4.2 runtime CPU support... no
src/host_validation.c:33:23: error: implicit declaration of function '_mm_pause'
```

Two things, and neither is the build machine being short of anything:

- **A bake's guest has QEMU's default CPU model.** `gen-vm` boots the image
  it bakes with `-machine q35,accel=kvm` and no `-cpu`
  (`gen_vm._arch_args_for_gen`), which under KVM is still `qemu64`: the
  guest's kernel prints `AMD QEMU Virtual CPU version 2.5+ (family: 0xf,
  model: 0x6b)` and `x87 FPU will use FXSAVE`, and of `ssse3 sse4_1 sse4_2
  popcnt avx avx2 xsave` its `/proc/cpuinfo` has none, only `pni`.
  `run-vm`, and so every stack, passes `-cpu EPYC,vendor=AuthenticAMD`,
  a model that has `sse4_2` and `avx2`. So anything in a bake that asks
  the CPU what it has is told "x86-64 baseline", whatever the host is.
- **perftest's `configure` asks.** `configure.ac` decides `HAVE_AVX2` and
  `HAVE_SSE42` with `AC_RUN_IFELSE`: it compiles a program that returns
  `__builtin_cpu_supports("avx2")` and runs it, with no switch and no
  cache variable. Makefile.am then gives `-mavx2` or `-msse4.2` to
  `host_validation.o` alone. On the bake's CPU both programs exit 1
  (`config.log`: the link succeeds, `./conftest`, `$? = 1`), neither macro
  is defined, and the tree then does not compile at all: `cpu_relax()` is
  `_mm_pause()` for every x86 build, and the header that declares it is
  included only under `HAVE_AVX512`, `HAVE_AVX2` or `HAVE_SSE42`. gcc 14 and
  later make an implicit declaration an error; gcc 13 only warns and the
  build then stops in the linker, on an undefined reference to `_mm_pause`.

Measured on 2026-11-18 on one scratch guest of the published image, no
device attached, booted both ways. The same test program, built by hand
with and without the ROCm libraries on its link line, exits 1 on the
default model and 0 on EPYC, so it is the CPU and nothing about ROCm or a
missing `/dev/kfd`. The role as it was at `40eb051` fails there exactly as
the lane did, and on the EPYC boot it builds and installs **AVX2** code:
`#define HAVE_AVX2 1`, and 29 instructions on `ymm` registers in
`ib_write_bw`. That is why it had built on two live guests and in a
container the day before, and it is the other half of the problem: an image
carried whatever its bake machine's CPU was.

**An AVX2 build on a CPU without AVX2 does not crash; it refuses.**
`host_validation_runtime_supported()` in `src/perftest_parameters.c` asks
the CPU it is started on for the level it was compiled for, and
`--data_validation` on host memory then exits 1 with `--data_validation
requires host CPU SIMD support (AVX2/SSE4.2/NEON)` before a device is
looked for. Seen with the AVX2 build on the default model. `--use_rocm`
validation does not go through it. So the cost of a level the CPU lacks is
a missing feature, with a message.

**The level is `perftest_setup_simd`, and the image's is `sse4.2`.**

| Level | Needs | Where host-memory `--data_validation` is refused |
|---|---|---|
| `sse4.2` | x86-64-v2 | a CPU whose CPUID has no `sse4_2`: QEMU's default model, and hardware older than 2008 (Intel) or 2011 (AMD) |
| `avx2` | x86-64-v3 | any CPU or CPU model without AVX2, Intel before Haswell and QEMU models older than that included |
| `none` | nothing | everywhere: there is no validator |
| empty | the build machine's | wherever the CPU lacks what the build machine had |

`sse4.2` because it is the lowest level the tree has a validator for, every
CPU a fleet can run on has it, QEMU's EPYC model has it, and a host without
AVX2 runs the same code as one with it. What it costs is the rate of
host-memory validation and nothing else: 16 bytes a compare where AVX2 does
32. `none` would give the feature up to save nothing. The validator's
instructions at this level are `movdqu`, `pcmpeqb`, `pmovmskb` and one
`pshufb`, read off the binary.

**How the level is named, without touching the tree.** No patch: the stamp
says the tools are the pinned commit, and they are.

| On the configure line | What it does |
|---|---|
| `cross_compiling=yes` | autoconf's word for "the machine that builds is not the one that runs". `AC_RUN_IFELSE` then runs nothing and takes its cross-compiling answer, which `configure.ac` gives as "no" for both. That is why both `runtime CPU support` lines read `no` in the output at any level |
| `SIMD_CFLAGS=-msse4.2` | `configure.ac` sets the variable only when a probe says yes, so the value given survives to `AC_SUBST` and to the one object |
| `CPPFLAGS=-DHAVE_SSE42=1 ...` | the macro `config.h` would have defined. One `CPPFLAGS=`, written by the role, which is why `perftest_setup_configure_extra` may not carry another |

None of the three is an interface the tree promises, so
`files/perftest-simd-check.sh` reads the result back between `configure`
and `make`: the `HAVE_` macros a file that includes `config.h` sees with
the flags make gives `host_validation.o`, taken in the order
`host_validation.c` takes them, and the Makefile's `SIMD_CFLAGS`. The flags
are the Makefile's `DEFS`, `CPPFLAGS`, `CFLAGS` and `SIMD_CFLAGS`, in
automake's order, and not `CPPFLAGS` alone: the role refuses a `CPPFLAGS=`
in `perftest_setup_configure_extra` but still takes a `CFLAGS=`, and with
only `CPPFLAGS` read a `CFLAGS=-DHAVE_AVX2=1 -mavx2` there was reported as
`sse4.2` while the compile line built AVX2: `host_validation.o` compiled
with those flags from the pinned source has 29 instructions on `ymm`
registers, and none with the role's own line (the object alone, with gcc
15.2 on the dev host; no build was run that way, so that the register
count below then fails it is by construction and not something seen). A
level other than the one asked for stops the build before it compiles,
with the reason. What the script cannot see is a `CFLAGS=-mavx2` or
`-march=` with no macro, which leaves the validator at its level and lets
the compiler use AVX in the other objects (`ymm` instructions in four of
the seven other sources that compile on the dev host); that one is the
register count's. After the build,
`verify.yml` counts instructions on `ymm` and `zmm` registers in
`ib_write_bw`, which are there exactly when the level is AVX2 or AVX-512,
and the role fails when that disagrees with the level. The guest check
then requires `simd` to be `sse4.2` and `simd_forced` to be true, and
counts the same instructions itself. That one rule is spelled in the check
on purpose: a level passed in from the playbook would pass whatever it was.

`cross_compiling=yes` also makes `configure` warn `using cross tools not
prefixed with host triplet`; the compiler is still `gcc`. A function-like
`-D__builtin_cpu_supports(x)=...` to answer the probes was not usable: the
tools call the builtin at run time for the refusal above.

**The `_mm_pause` workaround is `perftest_setup_mm_pause_workaround`**, on
by default: `-include xmmintrin.h` in `CPPFLAGS`, the header that declares
it. At `sse4.2` and `avx2` the tree compiles without it, because the SIMD
header brings the declaration in, so it only decides whether `none` and an
empty level on a CPU with neither can build. It is on at every level so
that changing the level does not trip over it. **Turn it off when the pin
moves to a commit with the fix.** The check script compiles
`src/host_validation.c` with no SIMD macro and no forced include, and a
tree that still has the bug with the variable off fails the bake there, in
words; a tree that no longer has it says so in the play output while the
variable is still on. That compile carries
`-Werror=implicit-function-declaration`, so the answer is the tree's and
not the compiler's default: without it gcc 13 compiled the pinned file
with a warning, the script reported no bug and said the workaround could
go, and a build that believed it would have failed at link (run with
gcc 13, 14 and 15 against the pinned source and against the source with
the fix; all three now agree both ways). The fix in the fork is one line, `#include
<immintrin.h>` where `cpu_relax()` is defined, and a `--with-simd=LEVEL`
switch in place of the run-time probe would turn the three arguments above
into one. Both were built on the scratch guest as patches against
`e68c74e`, at every level, and written up for the owner; nothing was pushed
to the fork.

What ran, on 2026-11-18, on that scratch guest with the fix: on the default
model, the role built `sse4.2` (`validate_sse42` in the symbol table, no
`ymm`), a rerun compiled nothing, the workaround turned off was refused
before the compile, and `avx2`, `none` and empty each built what they name;
on the EPYC model, where the unfixed role had built AVX2, it built
`sse4.2` again, and `ib_write_bw --data_validation` got past the SIMD
refusal to `Unable to find the Infiniband/RoCE device`. The `ib_write_bw`
of the two builds is the same file, byte for byte. The perftest block of
the guest check passed against that build, refused an `avx2` build by its
stamp, and refused the same binary under a stamp edited to say `sse4.2`
(`29 instructions on ymm or zmm registers`). The rest of the guest check
was not run there: the guest was the published image, which it refuses for
other reasons. **No bake has run with it**,
and no `--data_validation` transfer has: the runs recorded for 2026-11-17
were on builds made with the probes saying yes, which is AVX2. The ROCm
ones do not use the host validator. The host-memory ones do, and at
`sse4.2` they compare half as many bytes at a time.

**`gen-vm` was left alone.** A bake on QEMU's default model is the
portable direction: whatever compiles for "this CPU" there compiles for
baseline x86-64. Giving the bake boots `run-vm`'s `-cpu EPYC,...` would
have made this role build, and published AVX2 tools.

**Why `perftest_setup_rocm_arch` is required.** Without `--with-rocm-arch`,
`configure` asks `rocm_agent_enumerator`, which prints nothing with no
device, and leaves the target to hipcc; hipcc 10.1 with no target and no
device compiles for **gfx906** (measured). A kernel for the wrong GPU builds
cleanly and fails at launch. Every fleet here serves gfx1250.
`--with-rocm-arch` takes one GPU: `configure` tests the value unquoted, so
a list is not expressible through it.

**The compiler cache covers the C sources and not the HIP one.** `gcc` is
resolved through PATH, so it is ccache when the bake put one there; hipcc
runs its own clang by path (`<rocm>/lib/llvm/bin`), which no symlink in
`/usr/local/bin` shadows. Measured with the hook in place: 164 ccache calls
a build, 70 of them cacheable; a cold build missed 63 and took 39 s, a warm
one hit 69 of 70 and took 22 s. So it adds 70 calls to a bake's 2053 and
about one miss to a warm bake. `perftest_source_pin` is in the cache key
(`bake-ccache-restore`, as `fio_source_pin` is) for the reason the ernic
and SDXI pins are: 63
misses is below what the save's miss count notices, and without the key a
moved pin would recompile in every bake.

**The test on a live stack is `quick-start --rocm-rdma-test`, off by
default.** It opens the last play of `vm-quickstart.yml`, which runs
`ib_write_bw --use_rocm=0 --data_validation` from the first guest to the
last. "Do we do that already" has an exact answer: the play existed, gated
by the extra var `quickstart_rocm_rdma`, and nothing but a hand-typed
`ansible-playbook -e quickstart_rocm_rdma=true` reached it, because in the
form it had it failed on every stack this repository then shipped. The switch
passes that extra var; no workflow and no script does, so no lane runs it.

**Where the buffers are is `--rocm-rdma-mode`, and the default is the one
that passes on any QEMU.** Each mode is a row of the table below, and the
play's `quickstart_rocm_rdma_modes` holds what each adds to both command
lines. The shipped stacks pin the fork QEMU since 2026-11-18, and `dmabuf`
passes on the default one, by hand with perftest's own command lines and
twice through this switch. **`host-alloc` is still the default, and
changing that is the owner's call**: it is the one mode that passes on a
fleet that pins stock QEMU, and `dmabuf` has not run on `helios-tray` or
`mi355x-server`, at 4 vCPU or in a lane.

| Mode | Both sides run | On the default stack |
|---|---|---|
| `host-alloc`, the default | `PERFTEST_ROCM_HOST_ALLOC=1 PERFTEST_ROCM_VALIDATION=staged ib_write_bw --use_rocm=0 -F --data_validation -t 128 -n 1000 -s 65536` | passes. 2026-11-18, through the switch, three runs in one boot: 580.63, 554.96 and 602.63 MiB/s, each `VALIDATION: PASSED - 7 chunks, 58720256 bytes`. Without `-F`, 2026-11-17: 642 MiB/s |
| `dmabuf` | the same with `--use_rocm_dmabuf` and no `PERFTEST_ROCM_HOST_ALLOC` | **passes on the fork QEMU, which the stack now pins**. 2026-11-18, through the switch, two runs in one boot: 486.26 and 460.21 MiB/s, host-staged, each `VALIDATION: PASSED - 7 chunks, 58720256 bytes`. By hand the same day: 535.35 MiB/s host-staged and 515.71 MiB/s with the live kernel. On a stack that pins stock QEMU it registers, then the first work request fails with `remote access error`: the NIC's server cannot read the GPU's memory |
| `vram` | the same with neither | refused at registration, `Couldn't allocate MR with error=14`, on any QEMU |

`host-alloc` is `hipHostMalloc`: host memory the GPU can address, not VRAM.
It proves HIP, the registration, the transfer and the validator, everything
but the NIC reaching the GPU's own memory, and the result says "not VRAM" in
as many words. A failure in `dmabuf` or `vram` that carries its line above
(`quickstart_rocm_rdma_modes.<mode>.known`) is the verdict `known
limitation`, reported with that line; anything else there is `fail`. Either
way the play fails and `quick-start` exits non-zero. There is no flag that
turns a known limitation into a pass: an exit status that says a transfer
into VRAM worked when it did not is worth less than a red run that says
why. `quick-start` prints a `note:` naming the expected failure before it
starts anything: for `vram` always, and for `dmabuf` only when the fleet's
`<qemu-ref>` is not the fork, with the ref and the layer that set it.

**The play cannot see which QEMU a stack pins; `quick-start` can.** So the
play calls a `dmabuf` access error the known limitation `on a stack that
pins stock QEMU` (the mode's `where`), and tells the reader to look at
`<qemu-ref>`. `quick_start._rocm_rdma_failure` then says, when the fleet it
read pins the fork, that the run FAILED with stock QEMU's access error and
that this is a failure and not the limitation. It reads the settings this
invocation names, like every other check there, so a stack rendered from
other settings is the one case it gets wrong, and it says so. The stand-in
`ib_write_bw` of `tests/test_perftest_setup.py` passes a dma-buf, and fails
it the stock way under `FAKE_ROCM_STOCK_QEMU`.

It is `ib_write_bw` and not `ib_send_bw`: validation is for the WRITE and
READ verbs, bandwidth tests, RC only, with `-t` and `-n` of at least 32;
`ib_send_bw` lists the flag in its help and exits 1 with `--data_validation
is only supported with WRITE or READ verb` (seen on a guest). For a WRITE
the **server** validates and prints the verdict, and does not fail its exit
status on a failed one, so the play reads the server's output from a file
and takes `VALIDATION: PASSED` from either side and no other verdict from
both. The server runs as root in a transient unit and the client as the
login user. Validation is host-staged (`quickstart_rocm_rdma_validation`,
`live` for the kernel on the GPU; both passed), a play variable and not a
switch.

**What has to be true before it starts, and who checks it:**

| What | Checked by | When it is not |
|---|---|---|
| two guests | `quick_start._check_optional_tests`, from `<vm-count>` | refused before anything starts, naming the layer that set it |
| a flavor with a playbook | the same | refused: `mi355x` and `helios` run none |
| `--rocm-rdma-mode` only with the test | the same | refused |
| the ROCm perftest in both guests: `/etc/perftest-rocm.json`, the tool under `/usr/local/bin`, and `--use_rocm`, `--data_validation` (and `--use_rocm_dmabuf` in that mode) in its `--help` | the play, in the guest | fails at its fourth task, before a server is started: "This guest's image predates the perftest_setup role" and how to get one |
| amdgpu bound on both (`amdgpu-probe --status` is `loaded`) | the play | fails, naming the guest and what the probe said |

The image check cannot be a pre-check: nothing in a fleet file says what
its guests' image contains. **The image `<backing-ref>` pulls,
`20261117.g481c892`, was baked before the role**, so on today's fleet
guests the test stops there. To put the build on two scratch guests of that
image, apply the role, as on 2026-11-17 (the configure line was given by
hand then; `perftest_setup_rdma_core: local` now writes the same one):

```yaml
- hosts: fleet
  become: true
  roles:
    - {role: perftest_setup, perftest_setup_rocm_path: /opt/rocm/core-10.2, perftest_setup_rdma_core: local}
```

```bash
cd ansible && ANSIBLE_ROLES_PATH=playbooks/roles ansible-playbook \
    -i <stack dir>/fleet-inventory.yml --private-key <key> /tmp/perftest.yml
```

**The verdict is one of five, worked out by two tasks from what both sides
printed and the client's exit status:**

| Verdict | When |
|---|---|
| `pass` | the client exited 0, a `VALIDATION: PASSED` line is there, no `VALIDATION: FAILED`, `WARNING` or `ERROR` is, and **each** side printed `Use ROCm memory : ON`, which perftest prints once a side |
| `no verdict` | the client printed `Can't produce a report` (below) |
| `known limitation` | the mode's measured failure, by its text |
| `no server` | the server never listened on port 18516 |
| `fail` | anything else: a failed or missing validation, a client that was timed out, an access error in `host-alloc` |

The result is one line, `rocm rdma: <verdict>, mode <mode>, ib_write_bw
<first> -> <last>` and then the rate and the validation line or the reason.
The play writes it, with both sides' output, to `<artifacts>/rocm-rdma.md`
**before** it asserts it: its play is after the facts play, so the per-guest
summaries cannot carry it, and a file written first is there to be read
when the play fails. `report()` takes every `.md` in that directory, so it
is in the report. On a pass `quick-start` prints
`<first> -> <last>: ib_write_bw with ROCm buffers (host-alloc), <rate>
MiB/s, 58720256 bytes in 7 chunks validated`; on a failed playbook it dies
with the verdict and the reason instead of "the configure-and-test playbook
failed" (`_rocm_rdma_failure`), and a run that was asked for the test and
has no validated transfer on file fails even if the playbook exited 0.

**The calibration flake, and why `-F` is in the options.** Read from the
pinned commit. `-F` itself ran on guests on 2026-11-18 and every run
calibrated, so the failed calibration under it (`rate not measured`) has
still not been seen:

- `print_report_bw()` (`src/perftest_parameters.c`) calls `get_cpu_mhz()`,
  whose regression returns 0 when its r² is under 0.9
  (`src/get_clock.c`, `Correlation coefficient r^2: ... < 0.9`). On 0 it
  prints `Can't produce a report` and calls `exit(1)`, **unless
  `cpu_freq_f` is set, which is what `-F` does**; then the rates are
  computed from 0 and the report line reads `0.00`.
- In `src/write_bw.c` and `src/read_bw.c` that call is after the transfer
  and **before** the handshake after which the validating side prints its
  verdict. So without `-F` a noisy calibration ends the client first, the
  server's `ctx_hand_shake()` fails, and nobody prints `VALIDATION:`
  anything. "The transfer completed and validated, and then perftest
  exited 1" is therefore not an outcome this perftest has: the exit 1 comes
  with no verdict, and treating it as a pass would pass a run nobody
  checked.
- So the play passes `-F` on both sides. A noisy calibration then gives an
  exit 0, a verdict, and a rate of 0.00, which is `pass` with `rate not
  measured` in the line and in what `quick-start` prints. A run without
  `-F` (an overridden `quickstart_rocm_rdma_options`) that ends in `Can't
  produce a report` is `no verdict`: a failure that says the transfer was
  not what failed and to run it again.

**The server is started and reaped as the stock RDMA test's is**, with
three differences. Its output goes to a file (`StandardOutput=file:`),
since it prints the verdict. It is waited for after the client: as long as
the client was allowed when the client exited 0, since a WRITE's server
copies the buffer back and compares it after the client is done; 150 s
when the client failed, which is perftest's own 120 s wait for a message
and a little more (it was the full ten minutes); one look when it never
listened. And it is never stopped: the one `systemctl stop` is of a unit an
earlier run left, before this run's server exists. One no client reached
is waiting in `accept()` with no queue pair or memory region made
(`src/write_bw.c` opens the device, then waits, then creates them), and
stopping it interrupts nothing. One left by a client that was timed out or
killed, or still running when its wait ran out, does hold a queue pair; the
run that left it failed telling the reader to recreate the stack, and the
stock RDMA test makes the same stop.

**Two things the live run found in the server's side of the result**, both
changed after it. The fork boot's two passing dmabuf runs went through
both; no failing run has:

- The unit has one name, so its journal holds every run of the boot, and
  `journalctl -n 40` put the `status=1/FAILURE` of the two failed modes
  into the passing run after them, in `rocm-rdma.md` and in the report.
  The verdict was not affected. The task that clears a leftover unit now
  ends with `date +%s.%6N` on the server's guest, and the journal is read
  with `--since @<that>`; a stdout that is not a number reads it unbounded,
  as before. `journalctl` took a fractional `@` time on the dev host
  (systemd 259), and the fork boot's passing runs read the journal that
  way on a guest; what it returned was not inspected.
- `/var/tmp/quickstart-rocm-rdma-server.log` stayed on the last guest,
  root's, after every run, until the next run cleared it. It is now removed
  once it has been read, unless the unit is still `active`: a server that
  outlasted its wait is still writing it, and it is left for whoever looks.

`tests/test_perftest_setup.py` holds the play: its gate, its mode table,
the checks, and the play run on the test host against stand-ins for a
guest's tools (`ib_write_bw` standing in for the default stack: a
host-mapped buffer works, a dma-buf fails at the first work request, a GPU
address at registration), and the verdict for nineteen ways a run can end,
each put through the two real tasks.
`tests/test_quickstart_optional_tests.py` holds the switch, the extra vars,
the refusals and what `quick-start` prints.

**The switch on guests, 2026-11-18.** The same scratch stack as "Test
results on the home dashboard": two pulled guests of `20261117.g481c892` at
8 vCPU, stock QEMU, this branch's tool, every step through `quick-start`
unless it says otherwise.

| Step | Exit | What it said |
|---|---|---|
| `test --rocm-rdma-test` on the pulled image | 1 | stopped at the fourth task, "Fail with the reason when one does not": `/etc/perftest-rocm.json is absent: no perftest built with ROCm`, for both guests; no unit, process or log left |
| the three-line playbook above, `perftest_setup_rdma_core: local` | 0 | 40 s, `ok=29 changed=4` on each guest. It built with the archive's `libibverbs-dev`, `librdmacm-dev` and `libibumad-dev` 61.0-2ubuntu3 still installed, which had not been tried; the stamp records `/usr/local/lib/libibverbs.so.1.18.66.0` |
| `test --rocm-rdma-test` | 0 | `rocm rdma: pass, mode host-alloc, ib_write_bw qmdash-1 -> qmdash-2, 580.63 MiB/s, VALIDATION: PASSED - 7 chunks, 58720256 bytes`; again in the same boot 554.96 MiB/s; a third time after both failing modes, with `--sdxi-test --p4-test`, 602.63 MiB/s |
| `ansible-playbook -e quickstart_rocm_rdma=true -e quickstart_rocm_rdma_validation=live` | 0 | `[DATA_VALIDATION] rocm: live GPU validation`, the same verdict line, 490.11 MiB/s |
| `--rocm-rdma-mode dmabuf` | 1 | the `note:` first, then the known limitation with `Failed status-remote access error (10): wr_id 0 syndrom 0x9`; `ernic-1` logged `could not gather 65536 bytes` 128 times |
| `--rocm-rdma-mode vram` | 1 | the known limitation with `Couldn't allocate MR with error=14`, from both sides |
| a plain `test` after each failing mode | 0 | `ib_send_bw` at 557.92 and 698.42 MiB/s; `PORT_ACTIVE` and `max_srq` 256 on both guests, no restart of any container in the boot |

Only the server (the last guest) prints a `VALIDATION:` line for a WRITE,
and both sides printed `Use ROCm memory : ON` and
`PERFTEST_ROCM_HOST_ALLOC: host-mapped GPU buffer`. A P4 program loaded
earlier in the boot was still in the first NIC for every one of these and
changed nothing. Not covered: the failed calibration under `-F`, guests at
the fleet file's 4 vCPU, and, by that boot, the switch on the fork QEMU,
which a later boot the same day ran; see "The switch on the fork" below.

**What a live default stack measured on stock QEMU**, 2026-11-17:
`rocm-golden.xml` as it then was (stock QEMU), two guests of 8 vCPUs from
the published image
`20261117.g481c892`, the role applied to both by a scratch playbook with
the `LDFLAGS` above, perftest 6.31 against the archive's 6.24. Guest 2 was
the server and guest 1 the client, the device `rocm-rdma-ernic0` as
`ibv_devinfo -l` gave it, every process left to exit on its own. The RDMA
port stayed `PORT_ACTIVE` and amdgpu `loaded` throughout.

| Run | Result |
|---|---|
| `/usr/bin/ib_send_bw --iters 1000 --size 65536` | 484.27 MiB/s, exits 0/0 |
| `ib_send_bw`, the ROCm build, host memory | 525.30 MiB/s, `Use ROCm memory : OFF`, exits 0/0 |
| `ib_write_bw --data_validation -t 128 -n 1000 -s 65536`, host memory | 466.12 MiB/s, `VALIDATION: PASSED - 896 chunks, 58720256 bytes`, exits 0/0 |
| `ib_send_bw --use_rocm=0`, between guests and in loopback | **fails at registration**, both sides, exit 1 |
| `ib_write_bw --use_rocm=0 --data_validation`, live and `PERFTEST_ROCM_VALIDATION=staged` | **fails at registration**, the same way |
| `ib_send_bw --use_rocm=0 --use_rocm_dmabuf` | registers; **first work request fails**, client exit 17; the server exits 17 after perftest's own 120 s wait |
| `ib_write_bw --use_rocm=0 --use_rocm_dmabuf --data_validation` (staged) | registers; **first work request fails**, both exit 1 within seconds |
| `PERFTEST_ROCM_HOST_ALLOC=1 ib_send_bw --use_rocm=0` | 552.44 MiB/s, `Use ROCm memory : ON`, exits 0/0 |
| `PERFTEST_ROCM_HOST_ALLOC=1 PERFTEST_ROCM_VALIDATION=staged ib_write_bw --use_rocm=0 --data_validation ...` | 642.09 MiB/s, `[DATA_VALIDATION] rocm: host-staged validation`, `VALIDATION: PASSED - 7 chunks, 58720256 bytes` |
| the same without `staged` | 440.58 MiB/s, `[DATA_VALIDATION] rocm: live GPU validation`, `VALIDATION: PASSED - 7 chunks, 58720256 bytes` |

So, on the default stack with stock QEMU; the fork's results follow the
list:

- **Does `--use_rocm` move data from VRAM? No, and it fails in two
  different places.** Plain `--use_rocm` gets as far as HIP coming up and
  `hipMalloc` succeeding (`Using ROCm Device with ID: 0, Name: AMD Radeon
  Graphics, PCI Bus ID: 0x2, GCN Arch: gfx1250`, `allocated 131072 bytes of
  GPU buffer at 0x...`), and then `ibv_reg_mr` of that address is refused:

  ```
  Couldn't allocate MR with error=14
  failed to create mr
  Failed to create MR
   Couldn't create IB resources
  ```

  Errno 14 is EFAULT, it comes back inside the guest, and the NIC's server
  logs nothing, so the device is never asked. That is the guest kernel
  declining to pin a GPU mapping for an ordinary memory registration, which
  makes this form **independent of which QEMU is pinned**: the fork image
  cannot change it. (The cause is read from where the error comes from, not
  from a trace of the kernel.)
- **`--use_rocm_dmabuf` is the form that reaches the NIC**, and the one
  issue 15 is about. `ionic_rdma` imports the dma-buf (`Calling
  ibv_reg_mr_ex with dmabuf(offset=0, size=131072, ...)`), the queue pairs
  connect, and the first work request fails:

  ```
   Completion with error at client
   Failed status-remote access error (10): wr_id 0 syndrom 0x9
   scnt=128, ccnt=0
  ```

  while the sender's `ernic-N` logs `WARN: ionic_datapath: QP 2 could not
  gather 65536 bytes`, 128 times, and `CQ 5 completing QP 2 in error: status
  9`. In loopback on one guest it is `local access error (8) ... syndrom
  0x7` and `RDMA write rkey=0x10e va=... moved 0 of 65536 bytes`. The NIC's
  server cannot read the GPU's memory: one vfio-user server reaching into
  another's BAR, on a QEMU that does not hand it the region. **The fork
  QEMU makes this pass**; see the table after this list.
- **Does `--data_validation` pass with `--use_rocm`? Not reached for VRAM**:
  the transfer fails first. It passes on plain host memory, which also
  shows the emulated NIC does the atomics validation signals with, and it
  passes with `PERFTEST_ROCM_HOST_ALLOC=1`, both host-staged and with the
  live kernel on the GPU, so rocjitsu launches and retires the gfx1250
  validation kernel.
- **`PERFTEST_ROCM_HOST_ALLOC=1` is the control.** It allocates with
  `hipHostMalloc`, host memory the GPU can address, and with it everything
  works: HIP, the registration, the transfer, both validation paths. A stack
  that passes only with it set has a NIC that cannot reach VRAM and is
  otherwise sound, which is this one. It was run with `--use_rocm` alone;
  exporting a host-mapped buffer as a dma-buf has not been tried, which is
  why the `host-alloc` mode passes no `--use_rocm_dmabuf`.
- **Further GPU processes in one boot are fine.** After `quick-start`'s
  `vector_add`, about a dozen more HIP processes ran on each guest, two at
  once in loopback, with no hang, and `amdgpu-probe --status` stayed
  `loaded`. The only new kernel lines were `amdgpu 0000:02:00.0: query gpu
  clock counter is not supported`.
- The guest's GPU has a 256 GiB BAR0 at `0x4000000000`, the kernel is
  7.2.6 with `CONFIG_PCI_P2PDMA=y`.

**The same stack on the fork pair, 2026-11-18**, by hand on the dev host:
two guests of `20261117.g481c892` at 8 vCPU, `rocm-golden.xml` with only
`<qemu-ref>` and `<ernic-ref>` changed to the fork images, the
`perftest_setup` role applied to both guests, guest 2 the server. Every
line is perftest's own command, not the play. Stock was booted again
first, the same day, as the control.

| Run, `-s 65536` | Stock pair | Fork pair |
|---|---|---|
| `ib_write_bw --use_rocm=0 --use_rocm_dmabuf`, 100 iterations | fails at the first work request, `remote access error (10)`, `scnt=100, ccnt=0`, client exit 1 | **548.89 MiB/s**, exit 0 |
| the same with `--data_validation`, 1000 iterations, host-staged | not run: the transfer fails first | **535.35 MiB/s**, `VALIDATION: PASSED - 7 chunks, 58720256 bytes` |
| the same with the live kernel on the GPU | not run | **515.71 MiB/s**, the same verdict line |
| `ib_read_bw --use_rocm=0 --use_rocm_dmabuf --data_validation` | not run | **483.70 MiB/s**, validated on the GPU, the same verdict line |
| `ib_send_bw --use_rocm=0 --use_rocm_dmabuf`, 100 iterations | not run this boot; failed on 2026-11-17 | **490.13 MiB/s**, exit 0 |
| `ib_write_bw --use_rocm=0`, no dma-buf | `Couldn't allocate MR with error=14`, both sides | the same refusal |
| `quick-start test` | passes | passes: ok=75 and ok=71, failed=0 |

Every side printed `Use ROCm memory : ON` and `using DMA-BUF for GPU buffer
address`. On the fork `ernic-1` maps a 262144 MiB `/memfd:rocjitsu-vram`
region beside the guest's RAM and logged no `could not gather` line; on
stock it has no such mapping and logged 100. So `ib_read_bw` and the
dma-buf SEND, both listed as not run above, have run on the fork. Each
figure is one run; the spread between runs of this stack is tens of
MiB/s, so they do not rank the verbs.

**The switch on the fork, 2026-11-18**, a later boot the same day:
`rocm-golden.xml` as committed (fork pair, `<vm-nvme-vram>true`) plus an
overlay setting only `<vm-name-prefix>qmfork`, two pulled guests of
`20261117.g481c892` at 8 vCPU and 8192 MiB, scratch `--stack-dir`,
`--key-dir` and `--images`, every step through `quick-start` but the role.

| Step | Exit | What it said |
|---|---|---|
| `test` | 0 | 2 m 11 s; `qmfork-1` ok=76 changed=21 failed=0, `qmfork-2` ok=72 changed=18 failed=0 |
| the three-line `perftest_setup` playbook, `perftest_setup_rdma_core: local` | 0 | ok=29 changed=4 failed=0 on each guest |
| `test --rocm-rdma-test --rocm-rdma-mode dmabuf` | 0 | `rocm rdma: pass, mode dmabuf, ib_write_bw qmfork-1 -> qmfork-2, 486.26 MiB/s, VALIDATION: PASSED - 7 chunks, 58720256 bytes`; recap ok=94 and ok=71, failed=0; `quick-start` printed `ib_write_bw with ROCm buffers (dmabuf), 486.26 MiB/s, 58720256 bytes in 7 chunks validated` |
| the same again | 0 | 460.21 MiB/s, the same verdict line |

Each side ran `PERFTEST_ROCM_VALIDATION=staged ib_write_bw --use_rocm=0
--use_rocm_dmabuf -F --data_validation -t 128 -n 1000 -s 65536`, so the
validation was host-staged. No `note:` about an expected failure was
printed, the fleet pinning the fork, and `ernic-1` logged no `could not
gather` line. The two rates are below the by-hand 535.35 MiB/s; they are
single runs on another boot, and the difference is inside the spread this
stack shows between runs.

Not run on the fork: `dmabuf` through the switch with live validation,
`host-alloc` and `vram` through the switch, guests at 4 vCPU, a stack with
a PCIe switch, and exporting a host-mapped buffer as a dma-buf.

The play as it was before these results (plain `--use_rocm`) failed as the
table says, rc 2 with both sides shown; with `PERFTEST_ROCM_HOST_ALLOC=1`
added to its environment it passed. That was the one run of the play on
guests in that form, on 2026-11-17. It then passed `--use_rocm_dmabuf` by default
(`quickstart_rocm_rdma_dmabuf`, a variable that is gone: the mode replaced
it), and now defaults to the form that passed, with the other two as
modes.

**perftest can exit 1 after a transfer that completed.** The first
`quick-start test` of that run failed at the *existing* stock RDMA step,
before any of this was applied: `Correlation coefficient r^2: 0.457788 <
0.9` / `Can't produce a report`, rc 1; the same command two minutes later
gave 484 MiB/s and exit 0. That is perftest's CPU-frequency calibration on a
busy host, not the transfer. The optional play passes `-F`, which keeps the
report from exiting (above). **The default RDMA test does not, and can
still go red on it**: its plays run `/usr/bin/ib_send_bw` with no `-F` and
assert a non-zero rate, which under `-F` and a failed calibration would be
0.00, so adding the flag there means deciding what that test asserts
instead.

**Still unproven:**

- **The role in a bake.** It ran on live guests of the published image
  (device present, amdgpu loaded, no compiler cache) and not through
  `gen-vm --bake`; and in the form that is committed, with the probe and
  the variable, only on the dev host. The first playbook-test run is the
  proof.
- **The guest check on a baked image.** Its block passed on a live guest
  against a scratch root holding the stamp and a copy of
  `/etc/rocm-golden-guest.json` with the pin added (the role alone does not
  write that key), before the block compared the stamp's `libibverbs`.
- **The dma-buf mode anywhere but the default stack at 8 vCPU.** Through
  the play it has passed twice there on the fork QEMU, host-staged; not
  with live validation, not behind a PCIe switch, and in no lane.
- **The dma-buf export of a host-mapped buffer.**
- **A failed calibration under `-F`**, and the two edits made to the play
  after its first run on guests (the server's journal read from this
  run's start, and its log removed once read): the fork boot's passing
  runs went through both, what they left in the guest was not inspected,
  and no failing run has gone through either.

To repeat the measurements on two guests of a running stack, each line on
the server first and then on the client with the server's ernic address
appended (`DEV` from `ibv_devinfo -l`):

```bash
/usr/bin/ib_write_bw -d DEV -n 1000                                  # the stock build, as a baseline
ib_write_bw -d DEV -n 1000                                           # the ROCm build, host memory
ib_write_bw -d DEV -n 1000 -t 128 --data_validation                  # the NIC's atomics
ib_write_bw -d DEV -n 1000 --use_rocm=0                              # error=14 at registration, any QEMU
ib_write_bw -d DEV -n 1000 --use_rocm=0 --use_rocm_dmabuf            # the NIC reaching VRAM: passes on the fork QEMU, issue 15
PERFTEST_ROCM_HOST_ALLOC=1 ib_write_bw -d DEV -n 1000 -t 128 --use_rocm=0 --data_validation   # the control
```

Let each run finish. A perftest killed mid-run leaves the guest's RDMA
device broken until the stack is recreated (issue 3). Every failure above
ended on its own; the slowest was the `ib_send_bw` server, which waits 120 s
for a message before it gives up.

## fio with the libhipfile engine

Ubuntu's `fio` (3.41-2 on resolute) has no `libhipfile` ioengine, the one
that reads from an NVMe namespace straight into GPU memory through hipFile.
The golden bake builds fio from source with the `fio_hipfile_setup` role and
installs it under **`/opt/fio-hipfile`**. What it builds is the release tag
`fio-3.43` of <https://github.com/axboe/fio>, the first release that has
`engines/libhipfile.c` (3.42 does not), at the commit the tag peels to,
`d2dcd7e053d1902d2420f151c83990e6acdd9f8c`.

Until this role the engine was built in the guest by
`scripts/vm-report/fio-hipfile-bench.sh`, on every run of the daily lane,
from a fetch of a master commit from GitHub. That fetch timed out once on
2026-11-18 (five minutes, then exit 128).

**The role has baked twice, both on 2026-11-19**: once by hand on the dev
host and once in CI, in PR #241's playbook-test run at `67259e3` on 2026-11-19 (run 44602137682),
where the guest check's fio block passed on the booted image. A guest of
the hand-baked image read through the engine at 340 to 520 MB/s
(`quick-start test --hipfile-test`; "ROCm 10.2 and amdgpu-dkms 7.2.3").
What follows was written on 2026-11-18 against fio's source at the tag,
before either, and says where something is read and not run.

**Both fios are in the image, and a bare `fio` is the archive's.** That is
the opposite of perftest, and deliberate:

| | Path | What runs it |
|---|---|---|
| the archive's, no engine, installed by `sbates130272.batesste.fave_packages` in `vm-basic.yml` | `/usr/bin/fio`, on PATH | `vm-quickstart.yml`'s default NVMe test (`fio --filename=/dev/nvme0n1`, under `become`), and anybody who types `fio` |
| the build, with `libhipfile` | `/opt/fio-hipfile/bin/fio`, on no PATH | `scripts/vm-report/fio-hipfile-bench.sh` and the hipFile play of `vm-quickstart.yml`, each by that path |

`/usr/local` would have put the build ahead of `/usr/bin` on every PATH the
image has, sudo's `secure_path` included, and the default NVMe test would
then have changed which fio it runs. The role refuses `/usr` and
`/usr/local` as a prefix, and `qemu/checks/rocm-golden.sh` asserts a bare
`fio` resolves to `/usr/bin/fio` in the three shells the perftest block
checks: a non-login session, a login shell, and sudo.

**The recipe**, which is the one the benchmark script has always used in
the guest, with the prefix given to configure as well:

```
ROCM_PATH=/opt/rocm/core-10.2 ./configure --prefix=/opt/fio-hipfile \
    --disable-native --enable-libhipfile
make -j"$(nproc)" && make install prefix=/opt/fio-hipfile
```

- `--enable-libhipfile`, not the probe's own "if it is there": with the
  flag a probe that fails stops configure (`feature_not_found`), where
  without it the engine is dropped and the build succeeds with nothing the
  role exists for. The role does not trust the flag either: it reads
  `config-host.mak` back between configure and make and stops unless
  `CONFIG_LIBHIPFILE=y` is there.
- `--disable-native`, because fio's configure turns on `-march=native`
  (`CONFIG_BUILD_NATIVE`) by itself and an image is built on one machine
  and run on others. A bake's guest has QEMU's default CPU model; see "The
  CPU the tools are built for" under perftest. The same read-back refuses
  `CONFIG_BUILD_NATIVE=y`, and the guest check requires the flag in the
  recorded configure line.
- No CUDA: `--enable-cuda` and `--enable-libcufile` are refused in
  `fio_hipfile_setup_configure_extra`, and a binary linked against
  `libcuda` or `libcufile` fails the role's check.
- The probe reads `ROCM_PATH` (default `/opt/rocm`) and compiles
  `#include <hipfile.h>` with `-I$ROCM_PATH/include`, linking
  `-lamdhip64 -lhipfile` from `$ROCM_PATH/lib` with an rpath there. The
  versionless `/opt/rocm` has `bin/` and `lib/` and no `include/`, so the
  playbook passes `/opt/rocm/core-<line>`, as it does to perftest, and the
  role follows a path's `bin/` to the tree when given the versionless one.
  The therock packages ship the header flat at `include/hipfile.h`, which
  is where the probe looks; a layout that nests it under `include/hipfile/`
  is not one fio's configure finds, and the role says so by naming the four
  files it wants.

**The role's variables** (`roles/fio_hipfile_setup/defaults/main.yml`):

| Variable | Default | |
|---|---|---|
| `fio_hipfile_setup_repo` | `https://github.com/axboe/fio.git` | the repository |
| `fio_hipfile_setup_ref` | `fio-3.43` | what is fetched, at depth 1: a release tag, or a full commit id |
| `fio_hipfile_setup_commit` | `d2dcd7e0…9f8c` | the commit that ref has to be. Compared before anything is compiled. Empty turns the check off, and nothing else does |
| `fio_hipfile_setup_rocm_path` | `/opt/rocm` | the ROCm tree, or a path whose `bin/` links into it; the bake passes `/opt/rocm/core-<line>` |
| `fio_hipfile_setup_prefix` | `/opt/fio-hipfile` | install prefix; `/usr` and `/usr/local` are refused |
| `fio_hipfile_setup_configure_extra` | `[]` | arguments added to the configure line |
| `fio_hipfile_setup_stamp` | `/etc/fio-hipfile.json` | the record of the build |
| `fio_hipfile_setup_commit_file` | `share/fio-commit.txt` | under the prefix: one line, the commit, where the benchmark script reads it |
| `fio_hipfile_setup_keep_source` | `false` | keep `/usr/local/src/fio-hipfile` (`fio_hipfile_setup_source_dir`); the role removes the tree only in a run that fetched it |
| `fio_hipfile_setup_force` | `false` | build even when the stamp says there is nothing to do |
| `fio_hipfile_setup_packages` | `build-essential`, `git`, `pkg-config`, `libaio-dev`, `libnuma-dev`, `zlib1g-dev` | what the build needs |

**Build dependencies: nothing was added to the image.** fio's configure has
no hard dependency beyond a C compiler. `build-essential`, `git` and
`pkg-config` are in `qemu/packages.d/rocm-golden.txt`; `libaio-dev`,
`libnuma-dev` and `zlib1g-dev` are `rocjitsu_setup_tools_packages`, which
the bake's rocjitsu play installs before this one and which were put there
for this same engine's in-guest build. The role names all six so that it
stands on its own, and `tests/test_fio_hipfile_setup.py` fails if one of
them is in neither place. The hipFile SDK (`amdrocm-hipfile-dev<line>`) is
installed by the ROCm play and is a prerequisite the role checks for, not
something it installs.

**Two records.** `/etc/fio-hipfile.json` has the repository, the ref, the
commit built and the commit required, the prefix, the binary, the ROCm
tree, the libhipfile the binary loads, what `--version` prints, the
configure line and where it was built. And
`/opt/fio-hipfile/share/fio-commit.txt` holds the commit alone: it is the
file `fio-hipfile-bench.sh` has always compared with its `FIO_COMMIT` to
decide whether to build. Both are written only after the installed binary
has passed the role's check. A rerun that finds the stamp describing the
build it was asked for, the binary in place and the commit file agreeing
compiles nothing; a prefix the benchmark script built another commit into
is rebuilt.

**The pin is `fio_source_pin` in `vm-rocm-golden.yml`**, an anchor on the
fio play beside `fio_source_repo` and `fio_source_ref`, and the stamp play
reads it by alias and writes `fio_source_pin`, `fio_hipfile` and
`fio_hipfile_stamp` to `/etc/rocm-golden-guest.json`. A tag can be moved,
so `files/fio-fetch.sh` compares what the fetch brought with the pin and a
moved tag **fails the bake**, naming both commits, before a line is
compiled. That script is `perftest-fetch.sh` under another name, held
equal to it by a test. A move to another release is:

- `fio_source_ref` and `fio_source_pin`, with the comment that ends the
  pin's line naming the tag. The commit is the `^{}` line of
  `git ls-remote https://github.com/axboe/fio.git 'refs/tags/<tag>*'`;
  the line before it is the tag object and is not the pin.
- the role's two defaults, `FIO_COMMIT` in
  `scripts/vm-report/fio-hipfile-bench.sh`, and the README's "Golden fio"
  badge. `tests/test_fio_hipfile_setup.py` holds all of them to the
  playbook's values and names whichever was missed.
- `fio_source_pin` is in the compiler-cache key; see "The bake's compiler
  cache".

For a release tag the role also requires `--version` to begin with the tag
(`fio-3.43` prints `fio-3.43`). fio's `FIO-VERSION-GEN` uses
`git describe` and falls back to the version the release commit writes
into it, and the depth-1 fetch brings no tag, so the fallback is what a
build gets. Seen on the dev-host build below: `fio --version` printed
exactly `fio-3.43`.

**`batesste-ci-images` wants the same move.** Its
`ubuntu-cuda-rocm-fio/Dockerfile` pins `FIO_COMMIT` to the master commit
this repository built until now, `6bc57a9`, which `fio-3.43` is six
commits ahead of. That is the owner's other repository and was not
touched. Until it moves, the fio in that container image and the one in the
golden guest are different commits of the same engine.

**No device is needed: read from the source, and seen in one build on the
dev host, not in a bake.** The configure probe compiles and links a program that calls `hipMalloc`
and `hipFileBufRegister` and never runs it. The engine is linked into the
binary and registers itself from a constructor that calls
`register_ioengine()` and nothing of HIP or hipFile; the hipFile driver is
opened in the engine's `init`, which a job reaches and `--enghelp` does
not. The role runs `--version` and `--enghelp` and nothing else.

A reviewer built the pinned commit on the dev host on 2026-11-18, with the
role's configure arguments (`--prefix`, `--disable-native`,
`--enable-libhipfile`), `ROCM_PATH` at ROCm 10.1's packaged libraries
(`libhipfile.so.0.5.0`, `libamdhip64.so.7.16`) and no `/dev/kfd`:

| What | Seen |
|---|---|
| configure | `libhipfile yes`, `Build march=native no`, `cuda no`, `libcufile no`; `CONFIG_LIBHIPFILE=y` and `CC=gcc` in `config-host.mak` |
| the build | 137 objects compiled (no `libnuma-dev` on that host, so a guest's count may differ by a file or two) |
| `fio --version` | `fio-3.43`, exit 0, nothing on stderr |
| `fio --enghelp` | exit 0, `libhipfile` listed, nothing on stderr |
| the binary | `RUNPATH` is `<ROCM_PATH>/lib`, so `sudo fio` needs no `LD_LIBRARY_PATH`; no instruction on `ymm` or `zmm` registers |
| the role's read-back and verify scripts, run against it | both exit 0 |

What that was not: `hipfile.h` came from a hipFile source tree, because
`amdrocm-hipfile-dev` is not installed on the dev host, so the guest's own
header is still first met in a bake; the CPU was the host's, not the
bake's `qemu64`, so `libhipfile.so` loading on that model is unproven
(`libamdhip64` was seen loading there by the perftest build); and the role
did not run, only its two scripts. If the load fails in a bake, it fails at
"Check the installed fio" with what the binary printed.

**The guest check** is the `# begin: fio hipfile` block of
`qemu/checks/rocm-golden.sh`, after the perftest block. It spells no pin:
it compares `/etc/fio-hipfile.json` with the `fio_source_pin` the bake
wrote to `/etc/rocm-golden-guest.json`, and refuses a build made with the
commit check off. Then: the binary is there and prints the recorded
version; `--enghelp` lists `libhipfile`; the commit file holds the commit;
every library resolves and the libhipfile it loads is the one recorded,
under the recorded ROCm tree; the build tree and the benchmark script's
`/tmp/fio-build` are gone; `/usr/bin/fio` is still there and is what a
bare `fio` resolves to in the three shells. `tests/test_fio_hipfile_setup.py`
runs the block against stand-ins (`FIO_HIPFILE_CHECK_ROOT`), a golden guest
and each thing a bad image gets wrong.

**The guest check now refuses an image baked before this**, as it did when
the perftest block went in: its first assertion is that
`/etc/fio-hipfile.json` exists, and neither `20261117.g481c892` nor an
image published from main before this change has one. Only the lanes that
bake run the check here. batesste-ci-images runs the same file against the
*published* image and has to move to an image baked from a commit that has
this before it takes this version of the check.

**What reaches fleet guests, and when.** `20261119.g2aea67d`, which the
fleet files pull since 2026-11-19, is the first published image with
`/opt/fio-hipfile`. On a guest of an older image:

- `fio-hipfile-bench.sh` builds fio in the guest as before, now at the
  `fio-3.43` commit, which GitHub serves by id; and
- `quick-start test --hipfile-test` reports `hipfile fio: not in this
  image` and passes on the bench alone.

On a guest of the new one the daily lane's fio step finds the stamp and
skips the build, and the hipFile test runs both reads. The lane has not
run since the move.

**The compiler cache covers it.** fio's configure picks `gcc`, resolved
through PATH, which is ccache when the bake put one there, so its about
140 C files (137 counted in the dev-host build above) are cached like the
modules'. How many ccache calls it adds to a bake's 2053 has not been
counted: configure's probes compile and link in one command, which ccache
counts as uncacheable.

**The role in tests.** `RoleRun` in `tests/test_fio_hipfile_setup.py` runs
the role through `ansible-playbook` on the test host against a local git
repository that stands in for fio's (a `configure` that understands the
three arguments and reads `ROCM_PATH`, and a Makefile whose `fio` is a
script) and a directory that stands in for the ROCm tree: a build, a rerun
that compiles nothing, a commit file another build wrote, a pin the tag is
not at, a guest with no SDK, a configure that dropped the engine while
exiting 0, a release tag that builds another version, and a prefix that
would shadow the archive's fio. No compiler runs in it and fio's own
configure and Makefile are not exercised. `ansible-lint` 26.1.1 was run
on the role at the production profile, with `/usr/bin` ahead of
`~/.local/bin` on PATH (as first found it does not start on the dev host:
the CLI and the module are different versions). It found
`risky-shell-pipe` on the read-back task, whose grep patterns hold a `|`;
the task now sets `pipefail` under bash, a test holds that, and the rerun
reports only `schema[meta]` for `noble`, which that host's bundled schema
says of every role here and CI's does not.

## AppArmor and the snapd leftover

**`apparmor.service` is failed at every boot of `20261117.g80c17f8`, and of
any image baked before this fix; `20261117.g481c892`, which the fleet files
pull, was baked after it.** On the older image `systemctl
is-system-running` says `degraded`, and the journal has one line:

```
AppArmor parser error for /etc/apparmor.d in profile
/etc/apparmor.d/usr.lib.snapd.snap-confine.real at line 13: Could not open
'/var/lib/snapd/apparmor/snap-confine'
```

The cause is in `sbates130272.batesste.user_setup`, which `vm-basic.yml`
runs for every bake. With `user_setup_disable_snap` at its default it
removes the `snapd` package with `state: absent` and no purge
(`tasks/main.yml:186`), masks the units, and deletes `/snap`, `/var/snap`
and `/var/lib/snapd` (line 208). dpkg keeps a removed package's conffiles,
so snapd stays in state `rc` with `usr.lib.snapd.snap-confine.real` still in
`/etc/apparmor.d`, and line 13 of that profile is
`#include "/var/lib/snapd/apparmor/snap-confine"`: quoted, absolute, and not
`include if exists`. The unit's start is `apparmor.systemd reload`, which
parses every profile and fails on the first that does not load.

Reproduced without a guest. The dev host is the same release with the same
leftover (resolute, apparmor 5.0.2, snapd `rc`): `apparmor_parser
--skip-kernel-load --skip-read-cache --skip-cache /etc/apparmor.d` prints
that line word for word and exits 1, and a copy of the directory without
that one file parses clean, 161 entries, exit 0.

**The fix is in `vm-basic.yml`, as `post_tasks` of the play that runs the
role**: purge snapd, under the role's own two conditions, then restart
`apparmor.service`, which is what a boot does and fails the bake on a
profile that does not load. The purge removes the conffile and, through the
package's `postrm`, the profile's cache under `/var/cache/apparmor`. That
restart runs on the kernel the guest is on at that point, which in the
golden bake is still the cloud image's release kernel: the pinned one is
installed by the next play. So in the bake it proves the leftover is gone
and the profiles parse, and what proves they load on the pinned kernel is
the guest check on the two qualifying boots. Three choices in that:

- **Not in the collection.** `purge: true` on the role's task is the right
  fix and is the collection's to make; this is the purge it does not do.
  Ansible's `apt` module purges a package in state `rc` (it asks whether the
  package still owns files), so the task does something on a guest the role
  has already been through.
- **Not in `image_slim`.** `vm-rocm-golden.yml` imports `vm-basic.yml` with
  `image_slim_enable: false` and slims once at the end; a fix inside the
  slim pass would depend on a switch whose job is to turn that pass off.
  `post_tasks` of the base play reach both bakes, because the golden image
  is baked on that play.
- **After the roles, not before.** A purge ahead of the role's remove would
  leave the role to strand the conffiles again.

`vm-basic.yml` images have the same fault by construction: it is the same
play. None was booted to see it.

**`qemu/checks/rocm-golden.sh` asserts it on the booted guest**, between its
`apparmor` markers: `apparmor.service` is not failed, and the snap-confine
profile is not present with its include target gone, which is what the next
boot would trip over. It then prints `systemctl --failed`. It does **not**
assert that no unit failed. That check also runs on a boot with no device,
where `rocm-ernic-netcfg.service` waits 30 s for a NIC that is not there
and exits 1 (the script's last lines before it addresses anything), so a
blanket assertion fails a correct image; which other units fail without a
device has not been established. The assertion is an `if`, not
`! systemctl is-failed ...`: bash never applies `set -e` to a command
inverted with `!`.

`tests/test_bake_faults.py` pins where the purge sits, runs the check's own
lines against a stub `systemctl` and scratch files, and, where
`apparmor_parser` is installed, shows the parser stopping on an include of
a path that is not there.

**Seen in one bake, on that bake's boot, and on pulled guests.**
In the publish run of `20261117.g481c892` the purge reported changed, the
restart after it passed, and the guest check on the boot with no device
printed `apparmor: apparmor.service is not failed`, on the pinned kernel,
before the push. That the purge leaves nothing behind had been read from a
`snapd.postrm` on the dev host, which is snapd `2.76.3+ubuntu24.04` and not
the cloud image's package; the check's second assertion, that the leftover
profile is gone, passing in that run is what bears it out. `<backing-ref>`
now names that image in all three fleet files, so a fleet's guests no longer
boot degraded for this reason. `20261117.g80c17f8` is unchanged and its
guests still do. On two guests pulled from the registry with their devices
attached, by hand on the dev host, `systemctl --failed` was empty and
`systemctl is-system-running` said `running`, before `quick-start test` and
after it; `apparmor.service` was active, snapd was `un` to dpkg, and neither
the snap-confine profile nor `/var/lib/snapd` was there.

## A kernel of the caller's

**A fleet file can name the kernel its guests boot**, since 2026-12-01, by
the owner's request: to inject kernels into the guests, from a fleet file
and from qemu-tool-action. Four flat sparse elements in the "Bake and
publish" section, each with a `gen-vm` flag that wins:

| Element | Flag | |
|---|---|---|
| `<bake-kernel-url>` | `--kernel-url` | a tar file of `linux-image` and `linux-headers` packages, downloaded in the guest |
| `<bake-kernel-sha256>` | `--kernel-sha256` | its sha256, required with the URL |
| `<bake-kernel-debs>` | `--kernel-debs` | in place of the two: a directory of those packages on the controller |
| `<bake-kernel-ref>` | `--kernel-ref` | in place of either, since 2026-12-04: an OCI artifact of those packages by digest, pulled with oras on the controller. See "Two images" |
| `<bake-kernel-release>` | `--kernel-release` | the `uname -r` they boot as; always required |

No shipped fleet file sets one, and `tests/test_bake_kernel.py` fails one
that does: the published image's kernel is the playbook's pin.

- **`config.kernel_problem()` is the one check**, for the flags, the
  elements and `quick-start`: one source, a checksum with a URL and none
  with a directory, a release always. `gen_vm.kernel_debs_problem()` checks
  the directory holds a `linux-image` package, and the CLI asks it before a
  bake starts: the playbook reaches the directory half an hour of a guest
  later. A flag that names one source replaces a layer's other one.
- **`gen-vm` hands the playbook four extra vars** (`_kernel_extra_vars`),
  as JSON, ahead of `ANSIBLE_EXTRA_ARGS`: `bake_kernel_release`,
  `bake_kernel_url`, `bake_kernel_sha256` and `bake_kernel_debs_dir`. The
  source that was not named is passed empty, not left out. Nothing without
  a kernel, so a bake given none is the bake it was.
- **`vm-rocm-golden.yml` turns them into facts under the pin's names.** Its
  first play, "Take the kernel a bake was given in place of the pinned one",
  is tagged `always` and sets `golden_kernel_release`, `golden_kernel_url`,
  `golden_kernel_sha256` and `rocm_ernic_setup_kernel_debs_dir` when
  `bake_kernel_release` is set. A fact outranks a play var, which is what
  the pin is in every play that names it, so the install, the stamp and
  the slim pass's purge all follow the given kernel and no line that reads
  the pin changed. The pins themselves are untouched, and the tests that
  hold them still pass as written.
- **The release has to be of the pinned kernel version.** The ionic series
  is fetched at `ionic_kernel_pin` and the amdgpu patches match that
  kernel's source by exact string. `rocm_ernic_setup`'s `kernel.yml` fails,
  before anything is fetched, a release whose major.minor is not the
  ref's.
- **The packages have to be the kernel tree's own** (`make bindeb-pkg`,
  which is what kernel-tools publishes): a `linux-image` that carries its
  modules, and a `linux-headers`. `kernel.yml` takes only those two from a
  tar file or a directory, so Ubuntu's mainline builds, whose modules are a
  third package, do not install this way.

**A kernel-only run: `gen-vm --bake --ansible-only --ansible-tags kernel`.**
`--ansible-tags` is `ansible-playbook --tags` (`VMConfig.ansible_tags`). The
plays that carry `kernel`:

| Play | Tags |
|---|---|
| Install the kernel a bake was given into a baked image | `kernel`, `never` |
| Rebuild amdgpu for the kernel a bake was given | `kernel`, `never` |
| Build SRQ + P4 ionic stack into the guest | `install`, `kernel` |
| Install SDXI driver and CLI into guest image | `install`, `kernel` |
| Save the compiler cache and take ccache out of the guest | `install`, `kernel` |
| Record what was baked | `install`, `kernel` |
| Slim the baked image | `install`, `kernel` |

- The two `never` plays are the halves of a bake play a kernel-only run
  needs and nothing more: `rocm_ernic_setup`'s `kernel` tasks (after the
  compiler cache is restored, since installing a kernel package runs DKMS
  autoinstall, which builds amdgpu inside that transaction), and
  `rocjitsu_setup`'s `amdgpu` tasks. ROCm, perftest, fio, the base roles
  and the rdma-core purge are not run.
- `tests/test_playbook_pins.py` (`PlayTags`) allows exactly these shapes:
  `install` with or without `kernel`, the one `always` play by name,
  `kernel` with `never`, and the live plays.
- The ansible-setup-test workflow lists the tasks of a kernel-only run and
  fails when it loses the kernel install or a driver build, or gains ROCm,
  perftest, fio or the base roles. No lane that runs on a pull request or
  a push executes one.
- **`qemu-minimal-kernel-inject-test.yml` executes one, by dispatch
  only.** One guest of `rocm-golden.xml` through `quick-start up` with an
  overlay naming a kernel, `--repo-root` the checkout, then the guest is
  asked: `uname -r` is the release, one kernel image is installed, amdgpu,
  `ionic-ernic` and `ernic-p4` are installed under DKMS for it, every
  module (`sdxi_char` too) resolves for it, and the NIC is `PORT_ACTIVE`
  with `max_srq` above 0. The kernel is the workflow's three inputs, or
  with none the playbook's pin, which `scripts/kernel-inject-overlay.py`
  reads out of `vm-rocm-golden.yml` so the pin has no second copy.
  **With no input it is the weak form**: the published image already runs
  the pinned kernel, so the install finds nothing to do and the run shows
  the pull, the derived image, the driver plays, the slim pass and the
  boot. The step summary says which form a run was.
  `tests/test_kernel_inject_lane.py` holds the script to the pin and the
  lane to dispatch only. It builds with no compiler cache. **Its first
  run, on 2026-12-04 with `7.2.6-dmabuf2`, failed** (run 47232932236),
  49 tasks in, at the first task delegated to localhost ("Fetch into the
  rocm-ernic clone"): `Failed to create temporary directory`, under
  `~batesste/.ansible/tmp`. The job's image exports `USERNAME=batesste`,
  the step runs `qemu-tool` under `setpriv`, which sets neither `USER`
  nor `LOGNAME`, and Ansible runs a localhost task as whoever
  `getpass.getuser()` names, which reads those variables before it asks
  the system. `gen_vm._controller_user_env` now puts `LOGNAME`, the user
  the process runs as, into the playbook's environment when it names
  none. **With that it passed**, dispatched on the fix's branch with the
  same kernel (run 47360724708): the kernel-only run ok=283 failed=0, and
  the guest's kernel, one installed image, the DKMS drivers and the NIC
  all as asked. It has not run with no input.

**Three faults the first runs found, each fixed and with a test:**

- **`sdxi_setup` skipped its build for a new kernel.** It decided on the
  source-ref stamp alone, which names no kernel, so a guest given another
  kernel was "already installed" and had no `sdxi_char`. It now also asks
  `modinfo -k <kernel> -n sdxi_char`.
- **The slim pass failed on a stock mainline kernel**, at "Assert the
  running kernel is installed as a package". The dma-buf kernel change made
  it ask `dpkg-query -S /lib/modules/<kernel>/kernel`; the kernel tree's
  packaging ships that path and Ubuntu's mainline builds ship
  `/usr/lib/modules`. It asks under both now, and so does
  `kernel-leftovers.sh`, which listed an installed mainline kernel's tree
  for removal for the same reason. A bake that takes its kernel from the
  mirror hit this; the pinned kernel does not.
- **The purge could not tell two builds of one version apart.** Kernel
  packages were sorted on the running version without its flavour,
  searched for anywhere in the name. For `7.2.6-dmabuf` that is `7.2.6`,
  which is in the name of every package of the mainline `7.2.6-070206`, so
  nothing was purged and the image ended with two kernels in `/boot`. The
  version now has to end the package name, give or take a flavour, in the
  sort and in `kernel-purge-guard.sh`. A full bake never met it: the kernel
  it replaces is 7.0.

**A fourth, found on 2026-12-02 by the first kernel that is not the
pinned one**, kernel-tools' `7.2.6-dmabuf2` (the URL of its release
`linux-7.2.6-dmabuf2-b1`), through `quick-start up` on
`20261202.gfa32148`: the run got through the kernel install and into the
driver plays (ok=108) and failed, exit status 141, at "Confirm the overlay
provider is what libibverbs resolves" in the SRQ + P4 play. That task ran
`ldconfig -p | grep -q ...` under `pipefail`: `grep -q` leaves at its
first match and `ldconfig`, which prints more than a pipe holds, can then
die of SIGPIPE. It is a race in every bake and not the kernel's doing; the
task now reads the whole output (`grep ... >/dev/null`). The artifact itself
pulls by digest with `oras` and holds the two packages its manifest says.

**Two more, from the reruns of that kernel on 2026-12-03**, both faults of
a kernel-only run that the pinned kernel could not show:

- **The record play held perftest and fio to this file's pins.** A
  kernel-only run builds neither: they are what the image's own bake built,
  maybe at other pins. `perftest_source_pin` had moved the day before, the
  image had the old commit, and the run failed at "Check perftest was built
  at the pinned commit". `golden_kernel_only` (`kernel` among
  `ansible_run_tags`, and neither `install` nor `all`) now skips the two
  checks, and the stamp records the commits the image has, read from
  `/etc/perftest-rocm.json` and `/etc/fio-hipfile.json`. A bake holds both,
  as before.
- **The purge took `7.2.6-dmabuf` for a flavour of `7.2.6`.** The running
  kernel was matched by its release without the flavour, `7.2.6-dmabuf2`
  less `-dmabuf2`, at the end of a package name. That is `7.2.6`, and
  `linux-image-7.2.6-dmabuf`'s name ends in `7.2.6` plus a flavour, so the
  image's old kernel was kept as "the running one" and the slim pass failed
  at "Check what the kernel purge left". A package is the running kernel's
  now when its name ends in the whole release, or in the release without
  its flavour and nothing after. `kernel-purge-guard.sh` takes the whole
  release and applies the same rule.

**With the three fixed the `dmabuf2` run passed**, the same day, on the dev
host: `quick-start up` on `20261202.gfa32148` with the kernel named by URL
and checksum, one guest, exit 0 in 12 m 17 s, the kernel-only run ok=283
failed=0. The guest: `uname -r` is `7.2.6-dmabuf2`, the only kernel in
`/boot` and `/lib/modules`; amdgpu, `ernic-p4` and `ionic-ernic` installed
for it under DKMS; `iov_iter_dmabuf_cur` in `/proc/kallsyms`; `max_srq`
256, `PORT_ACTIVE`, `amdgpu-probe --status` `loaded`, `is-system-running`
`running`; the stamp names `7.2.6-dmabuf2` and the perftest commit the
image has (`e68c74e`). `quick-start test --sdxi-test --hipfile-test` exit
0, ok=107 failed=0: the SDXI copy verified, hipFile read 455.2 MB/s
verified, hipFile fio 489.8 MB/s. One run. Not run: the guest check on that
guest, the directory form (`<bake-kernel-debs>`) with the packages `oras`
pulled, the `dmabuf1` artifact (the pinned kernel's packages under another
name), the dma-buf I/O itself, and the lane.

**`quick-start` gives a fleet's guests the kernel it names.**
`quick_start.derive_kernel_image()`, called from `make_overlays()`:

- `up` pulls the published image as always, then makes
  `<images>/<prefix>-kernel-<digest>-backing.qcow2`, a copy-on-write image
  on top of it, and runs the kernel-only run in it through `gen_vm_run`
  (`ansible_only`, `ansible_tags=("kernel",)`, no compaction, the pulled
  image's key and account, port `auto`). The guests are overlays of that
  file.
- The digest is of the backing ref and the kernel (`_kernel_identity`: the
  URL and checksum, or each package's name, size and time), so another
  kernel is another file and the same one is found again. A
  `.kernel.json` beside it is written only when the playbook finished; a
  run that failed removes the image and leaves no record.
- `_check_kernel` runs on `up` and `all` before anything is pulled: the
  settings, a checkout (the playbook is not in an installed qemu-tool), and
  `qemu-system-x86_64`, `ansible-playbook`, `ansible-galaxy` and `qemu-img`
  on the host, since this one boot is on the host and not in a container.
- A guest disk whose backing file is not the image this run's guests go on
  stops the run with `--clean-overlays` named (`_backing_of`).
- `quick-start --ca-cert FILE` goes to that boot. `gen-vm --ansible-only
  --ca-cert` now installs the certificate over SSH before the playbook
  (`gen_vm._install_ca_cert`): there is no first boot for cloud-init to
  write it in, and a published image has none. This file used to say such
  a run could not be done behind the proxy; the owner corrected that.
- The derived image is large: 5.6 GiB on top of the 8.0 GiB pulled image,
  for one kernel.

**Run on the dev host, 2026-12-01**, by hand, behind the proxy, each with a
collections directory of its own:

| Run | Result |
|---|---|
| a bake from this tree on the stock mainline 7.2.6 (the pin overridden to the mirror) | failed at the slim pass's package assert: the second fault above. The slim pass rerun after the fix: ok=29 failed=0 |
| `gen-vm --bake --ansible-only --ansible-tags kernel --kernel-url <the published dma-buf tar> ...` on a copy-on-write image of that | first run ok=294 failed=1, the third fault; after the fix ok=301 failed=0 in 14 minutes |
| that image booted with `run-vm`, no device | `7.2.6-dmabuf`, the only kernel; amdgpu, `ionic-ernic` and `ernic-p4` installed for it under DKMS, `sdxi_char` under `updates/`; the whole guest check exits 0; the stamp names the given kernel |
| `quick-start up --xml rocm-golden.xml --xml <overlay naming the kernel> --ca-cert <file>`, one guest, a fresh images directory | exit 0 in 15 m 35 s: the published `20261119.g2aea67d` pulled, the certificate installed, the kernel-only run ok=301 failed=0 against that image, which was baked from an older tree and the 3.4.0 collection, the stack up |
| `quick-start test --sdxi-test` on it | exit 0, ok=84 failed=0: `vector_add` on the emulated GPU, `ib_send_bw` 2852.57 MiB/s to the guest's own address, NVMe 100.0/94.0 MiB/s, the SDXI copy verified |
| that guest | `7.2.6-dmabuf`; amdgpu, ionic, `ionic_rdma`, `ernic_p4` and `sdxi_char` loaded; `amdgpu-probe --status` `loaded`; `PORT_ACTIVE`, `max_srq` 256; `is-system-running` `running` |

An earlier `quick-start` run failed at the guest's start for a reason of
the test's own: the "pulled" image had been stood in for by a
copy-on-write file whose base was outside the images directory, which the
stack's containers do not mount.

**Not run**: a full bake given a kernel by the elements (the override was
exercised by the kernel-only runs and by extra vars, and the URL install by
the pinned kernel's bake); `<bake-kernel-debs>` through a bake (unit tests
and the earlier `rocm_ernic_setup_kernel_debs_dir` bakes only); a second
`up` reusing the derived image on a real stack; more than one guest; a
kernel other than `7.2.6-dmabuf`; the dma-buf I/O itself on a guest made
this way; the optional tests other than SDXI; any CI lane, the new
workflow step included; and `ansible-lint` on the changed roles.

**qemu-tool-action** has `kernel-url`, `kernel-sha256`, `kernel-debs` and
`kernel-release` inputs on its `feat/kernel-inputs` branch. They become
these elements; the action finds a qemu-minimal checkout for the playbook
(the one `qemu-tool-ref` fetched, the tree of `qemu-tool-source`, else the
tag of the installed release), passes it as `--repo-root`, installs
`qemu-system-x86` with `setup-host`, and fails the step unless every guest
reports the release from `uname -r`. Its unit tests pass; it has run
against no runner. It needs a qemu-tool release that has the elements.

## The published guest image

**Two images since 2026-12-04**: this section is `rocm-golden`'s, which
now boots the mainline kernel; the same workflow then publishes
`rocm-golden-dma-buf` from that bake. "Two images: rocm-golden and
rocm-golden-dma-buf" has the second one.

**This repo bakes, qualifies and publishes the rocm-golden qcow2**, to
`docker.io/sbates130272/qemu-tool-rocm-golden` with the
`DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` repository secrets;
batesste-ci-images pulls it and no longer builds guests. The workflow is
`qemu-minimal-publish-qcow-rocm-golden.yml`, the pusher is `qemu-tool
publish-qcow`, and the artifact format is in `qemu/qemu-tool/vm_artifact.py`,
which `gen_vm.py` (the puller) reads too — keep it the only place those
media types are spelled.

**The image's settings are in `qemu/stacks/rocm-golden.xml`, not in the workflow.**
Its `<bake-*>` elements (name, release, size, vCPUs, package manifest,
playbook, account) and `<publish-ref>`/`<publish-flavour>` are read by exactly
two commands:

```bash
qemu-tool gen-vm --bake --xml qemu/stacks/rocm-golden.xml
qemu-tool publish-qcow --xml qemu/stacks/rocm-golden.xml --tag <stamp>
```

**Three tags per publish, one manifest, the dated one first.** The workflow
passes `--tag <YYYYMMDD>.g<sha7> --tag latest --tag qm.<sha7>`. Consumers pin
the dated tag; `latest` rolls; `qm.<sha7>` is the qemu-minimal commit alone
and rolls only when one commit is published again. The order matters: the
keypair referrer attaches to the first tag and `--digest-file` reports it.

**Retention is `qemu-tool publish-qcow-prune`, run by the workflow after a
push and never on a dry run.** The policy the owner approved: keep the 10
newest dated tags and any dated tag pushed within 30 days; always keep
`latest` and every `qm.*`; delete the other dated tags. Those numbers are
the command's defaults (`--keep`, `--days`), stated nowhere else.

- **Only a tag matching `[0-9]{8}\.g[0-9a-f]{7}` exactly is ever deleted.**
  `latest`, `qm.*`, a `-dirty` build and anything pushed by hand are not of
  that form.
- **It is a dry run unless given `--yes`**, and `--dry-run` beats `--yes`.
  The subparser sets `allow_abbrev=False`, so `--y` is an error rather than
  a deletion.
- **Docker Hub only.** The tag delete is the Hub's own API, so the ref must
  read `docker.io/<namespace>/<repository>`; anything else is refused before
  a request is made. The registry is never guessed from a bare `me/repo`.
- **Credentials are `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` from the
  environment**, the same secrets the push uses, never a flag and never
  printed. This is not a setting driven by the environment: a credential is
  not a setting. **The token now needs delete access**, not only read and
  write.
- **A listing it cannot complete deletes nothing.** Every page must answer
  200, the pages must add up to the `count` the API reports, the count must
  not move between pages, and no tag may appear twice. Page URLs are built
  by the command; the `next` link in a response is never followed, and the
  transport refuses every redirect — `urllib` would otherwise follow a 30x
  on a GET and send the `Authorization` header to the host it names — so
  the token goes nowhere a response names.
- **A push time before 2013 is no push time.** Go services write
  `0001-01-01T00:00:00Z` for a time never set; read as a date it would make
  the tag the oldest and the first deleted. It is treated like a missing
  one: the tag is kept and takes none of the `--keep` slots.
- **A prune failure warns; it does not fail the publish run.** The image is
  out by then, and "re-run failed jobs" on a red publish bakes and pushes it
  again. The step prints a `::warning::` and writes the step summary.

**It removes tag names, and nothing else.** `vm-info.json` and the keypair
are a referrer of the image manifest. Docker Hub serves the OCI referrers
API — checked anonymously: `GET /v2/<repo>/referrers/<digest>` answers 200
with an index, and there is no `sha256-<hex>` tag in the listing — so oras
never creates the fallback tag there, and an earlier version's handling of
that tag matched nothing on the only registry this command supports. It is
removed. A deleted dated tag's manifest, its referrer and its blobs all
stay, and `qm.<sha7>`, on every published manifest and never deleted, keeps
the image reachable as well. So **this does not reclaim storage, and a
retired image's published keypair stays fetchable.** Changing either needs
a manifest delete by digest and a policy that lets old `qm.*` tags go, which
are decisions for the owner and not something this command does on its own.

The API, checked against Docker's published OpenAPI description and the live
listing of a public repository: `POST /v2/auth/token` with
`{identifier, secret}` gives a ten-minute bearer (`/v2/users/login` is
deprecated); `GET /v2/namespaces/<ns>/repositories/<repo>/tags?page_size=100`
returns `{count, next, previous, results[]}` with `name`, `tag_last_pushed`
and `digest` per result, and timestamps with anywhere from zero to nine
fractional digits. **`DELETE /v2/repositories/<ns>/<repo>/tags/<tag>/` is
not in that description** — it documents only GET and HEAD for a tag — and
is the request the Hub's own web interface sends. It has not been sent from
here: no test and no run of this branch has deleted a tag or logged in. So
three things are unproven until the first real run: that `/v2/auth/token`
takes the repository's PAT, that the DELETE works, and that
`DOCKERHUB_TOKEN` has delete scope. With fewer than 11 dated tags no DELETE
is sent at all. Before relying on it, run the command once by hand with the
two variables set and **no** `--yes`: that exercises the login and the
authenticated listing and deletes nothing.

- **`gen-vm --bake`** builds from the cloud image instead of pulling
  `<backing-ref>`. It takes the fleet's per-VM defaults minus `<backing-ref>`,
  `<vm-username>`, `<vm-password>` and `<vm-extra-hostfwd>`, then the
  `<bake-*>` elements; flags still win. The forwards go because a bake runs
  QEMU on the host, not in a per-VM netns, and QEMU will not start on a
  forward whose port is taken (node_exporter on 9100). It refuses `--backing-image`, `--backing-file` and
  `--restore-image`. Without `--bake`, nothing reads a `<bake-*>` element —
  a plain `gen-vm --xml rocm-golden.xml` pulls the published image.
- **`publish-qcow --xml`** takes its defaults from the same file: the ref from
  `<publish-ref>`, the name from `<bake-name>`, the image from
  `<vm-images-dir>/<bake-name>-backing.qcow2`. It reads only layers named
  with `--xml`, never the search path. It refuses an image with an
  `.image-ref` marker beside it — one `gen-vm` pulled, which a plain
  `gen-vm --xml rocm-golden.xml --vm-name rocm-golden` writes to exactly that
  name — and a bake removes a stale marker.
- **The baked account is `<bake-username>`/`<bake-password>`, never
  `<vm-username>`/`<vm-password>`**, and there is no fallback between them.
  The baked account is written to `vm-info.json` and pushed to a registry; a
  fleet's own login must not be able to reach one by default.
- **`rocm-golden.xml` names no key, on purpose, and no command defaults to
  a personal one.** `gen-vm --bake` generates a keypair for the image and
  records `ssh_key_generated: true` in `<images>/<vm-name>.json`;
  `publish-qcow` with no `--key` publishes that pair, prints which, and does
  so **only** when the record says `gen-vm` generated it. An image baked
  with a named key, or one with no record or an older record, stops and asks
  for `--key`. The record is trusted for that claim and for nothing else.
  It is found from the image file (`gen_vm.image_sidecars`), never from
  `--vm-name`, which only names the artifact; the key is looked for at
  `gen_vm.generated_key_path()` and the recorded path has to be that one;
  neither half, nor `keys/`, may be a symlink; and the public half has to
  carry the recorded `ssh_key_fingerprint`. Each of those was a way to get a
  key nobody named published: a hand-edited or copied sidecar, a pair
  swapped after the bake, or another image's name. The key is never taken
  from `<vm-ssh-key-file>` — a fleet's own login key, usually somebody's
  `~/.ssh` one — and never from `~/.ssh`.
  There is no fleet element naming a key to publish, on purpose: a key
  named in a file would be published on the strength of file contents
  nobody typed.
- **An explicit `--key` still has to be the key the image authorises.**
  `publish-qcow` compares `<key>.pub` with the fingerprint recorded in the
  sidecar (with what is at the recorded path, for a record that has none)
  and refuses a mismatch. On either path the private key must be the public
  key's other half, checked with `ssh-keygen -y`; a passphrase fails that
  check, which is right, since a published key nobody can use is no key.
  The publish workflow passes no `--key` and no `--ssh-key-file`.
- **`rocm-golden.xml` bakes on `<bake-ssh-port>auto</bake-ssh-port>`**, the
  bake's `--ssh-port`. Only the bake's second boot forwards a host port (the
  cloud-init boot has no hostfwd), and on the WSL2 dev host Windows held
  2222-2225, so QEMU died on `Could not set up host forwarding rule`. `auto`
  binds to find a free port from 2222 up (`ports.port_bindable`, which
  `quick_start._port_free` also calls: wildcard and loopback, SO_REUSEADDR,
  bind and listen, matching what QEMU's hostfwd does) immediately before the
  start, and `gen-vm` restarts on the next port if QEMU still loses it. The
  watcher matches the refused rule, `'tcp::<port>-:22'`, not just QEMU's
  message: a held extra hostfwd prints the same words and no SSH port cures
  it. `<bake-ssh-port>` is the bake's alone, so a `run-vm` of the baked
  image still asks for 2222 unless given `--ssh-port auto`.
  `run-vm --ssh-port auto` probes too but cannot retry: it execs QEMU. The
  management MAC is derived from 2222 in auto mode, not from the chosen port,
  so it is the same on every boot; the QGA and QMP socket paths, the data tap
  name and the data and mcast NIC MACs follow the chosen port, since each
  must be unique per running QEMU. `list`, `inspect` and `ssh` read the port
  off the QEMU command line, so they need no telling. The publish workflow's
  later steps boot with `run-vm` on a plain 2222 and never read the bake's
  port. **Do not make `<ssh-port-base>` accept `auto`**: those ports are in
  the generated compose YAML that `gen-compose --check` compares byte for
  byte, and `quick-start` already remaps them at run time.
- `<bake-packages>` and `<bake-playbook>` are resolved against the current
  directory, so a bake runs from the checkout root; a missing one says so and
  names the cwd, and a missing manifest stops the bake before the cloud image
  download. Only the playbook does not ship in the wheel — the manifest does,
  as `packages_d/rocm-golden.txt`, but is named by its checkout path — so
  baking is a from-a-checkout operation.
- The two bake lanes call `qemu-tool gen-vm --bake` in a run step, not through
  `qemu-tool-action`: the action always passes `--release`, which outranks
  `<bake-release>`. `setup-vm-job`'s `release` input only keys the cloud-image
  cache and has to be kept equal to `<bake-release>` by hand.
- **The publish bake goes through the compiler cache**, as the lane's does:
  both wrap their bake step in `.github/actions/bake-ccache-restore` and
  `bake-ccache-save` and pass `--cache-dir`. A published module may
  therefore be linked from objects an earlier run on main compiled; "The
  bake's compiler cache" has the terms. Nothing else about the publish bake
  changed: it still compacts, and still names no key. A dry run bakes, so it
  restores and saves like any other run. It first did on main at `481c892`:
  an 18m25s bake step against 25m08s without the cache that morning.
- `<backing-ref>` (what the fleet's guests pull) is a dated tag of
  `<publish-ref>` (where this repo pushes), since 2026-11-17. It does not
  follow a publish by itself: a publish pushes a new tag and moves `latest`,
  and the fleet files go on naming the tag they name until someone moves
  them. See "The stacks" for the rule a backing ref is held to and for the
  test that compares that guest's pins with the servers.

Three things about it are deliberate. **It never runs from a pull request**:
it writes to a registry. **What is published is the bake, not the disk that
was tested**: both qualifying boots run on overlays of it — the device-less
boot on the one `gen-vm` creates, the with-device boot on a fresh one as the
single guest of a rendered default stack (`rocm-golden.xml` plus an inline
`<vm-count>1` overlay) — and the workflow fails if the base underneath
changed. And **the keypair in the
referrer is generated for the image** — by the job in CI, which names it to
both commands, and by `gen-vm` itself in a bake by hand — because it is
published; never hand `publish-qcow --key` a personal key.

The release order between the repos is fixed, because a guest must never be
ahead of the servers it talks to: batesste-ci-images releases the container
images, this repo moves its image refs and guest pins to that release and
publishes, then consumers move their qcow2 pin. `tests/test_playbook_pins.py`
is the first step of the publish job for that reason. This repo is one of
those consumers: its own fleet files move `<backing-ref>` last, in a change
after the publish, and between the pin change and that one they carry
`<image-allow-guest-lag>`.

The published name is outside `batesste-ci-images`, so it drops out of the
Image Tag Consistency stamp counts. Read from the code, not assumed: the
workflow's `REF_RE` and the test's `TAG_RE` both begin `batesste-ci-images`,
so a `qemu-tool-rocm-golden` ref matches neither. That is correct — the
qcow2 no longer shares a build stamp with the containers — but it left the
guest ref checked by nothing, so both now have a guest section of their own:
one ref across the four fleet files, in `<publish-ref>`'s repository, by a
dated tag, and no batesste-ci-images qcow2 named anywhere they search.

## The published site

<https://sbates130272.github.io/qemu-minimal/> is served from the `gh-pages`
branch (Settings > Pages > Source = "Deploy from a branch", `gh-pages` /
(root)), not from a Pages artifact. `.github/workflows/qemu-minimal-publish-pages.yml`
is the only workflow that writes that branch.

**The site carries documentation, performance trends and, since
2026-11-27, the report lanes' reports.** It is built with MkDocs from
`docs/`, plus a `perf/` page that `scripts/render-site-perf.py` writes from
the numbers the benchmark workflows upload and a `reports/` section that
`scripts/render-site-reports.py` writes from the markdown the report lanes
upload. Reports had been taken off the site; the owner asked for them back.

**The user guide is the man page, built into pages when the site is
built.** `.mkdocs/man_guide.py` is a MkDocs hook (`hooks:` in `.mkdocs.yml`):
its `on_files` converts `qemu/qemu-tool/man/qemu-tool.1` and adds one page
under `guide/` for each `.SH` section. Nothing it writes is committed, and
the guide cannot say what the man page does not. It replaced the
"Documentation" page, which described the site and not the tool; what that
page said about the tracked numbers is on the Publishing page.

- **The site's navigation is tabs**, since the same day
  (`navigation.tabs`): Home, User Guide, XML Schema, Python API,
  Performance and Reports across the top, and the sidebar shows only the
  open tab's pages. XML Schema is the fleet XML reference page; "How This
  Site is Built" is the second page of the Performance tab. Before, every section's pages were listed in one sidebar,
  and the guide's 23 crowded it. In the sidebar a section's name is a small
  upper-case label and its pages are set in from it (`extra.css`), so the
  two are not mistaken for each other. The owner asked for both.
- **The guide's pages are grouped by `NAV` in the hook**: **Commands**
  (one page for each `qemu-tool` command, with that command's own flags),
  **Flags**, **Examples** and **Environment and Files**. A test holds
  Commands to the commands the man page's SYNOPSIS names.
- **The man page's SETTINGS FILE section has no guide page.** The site has
  one page about the settings file, the generated fleet XML reference, and
  the owner chose not to have a second. `ELSEWHERE` in the hook maps the
  section to `fleet-xml.md`, and its name in bold links there from any
  guide page. What that section says that the reference does not (how
  `--xml` layers merge, the search path, which settings are per guest) is
  therefore in the man page and the README and not on the site.
- **Flags lists the flags in the sidebar.** It is the SHARED OPTIONS
  section, the flags `run-vm` and `gen-vm` share: one page with all of
  them (`guide/flags/index.md`) and, after it, a page for each
  (`flags()` in the hook: a `.TP` outside any `.RS`, named for its first
  flag without the dashes, so `--kvm | --no-kvm` is `flags/kvm`). The nav
  lists them by hand, since MkDocs' nav cannot be generated from a hook
  without replacing it; the test builds the expected list from the man
  page and names a flag the nav lacks. A flag specific to one command is on
  that command's page.
- **Headings use Capitals as the First Letter**, where possible: the
  owner's rule for the site. `title_case()` in the hook and in
  `render-site-reports.py` applies it to the man page's `.SS` titles and to
  the headings of an uploaded report; hand-written and generated pages are
  written that way (`fleet_schema.py`'s headings among them, so
  `docs/fleet-xml.md` was regenerated). A command name, a product name
  (`hipFile`, `rocjitsu`), a word with a capital or digit in it, and code
  stay as written. Small words are lower case unless they open the
  heading, and "is" is one of them by the owner's rule: "What is Running",
  "Where the XSD is Looser".
- **The landing page is a plain page**: what the project is, a quick
  start, a table of the site's sections, the badges in a table. The hero,
  the pill buttons and the cards are gone, and with them the styles only
  they used.
- **`SECTIONS` in the hook is the list of pages**: `.SH` title to page name
  and title, in the order of the navigation. NAME and SYNOPSIS are folded
  into the first page; AUTHOR and SEE ALSO are left out. A section of the
  man page that is in none of those **fails the build**, and so does a page
  whose section is gone, so a new section means a row there and its line in
  the nav. `tests/test_man_guide.py` holds the nav to the table.
- **A macro the converter does not know is an error**, not text dropped in
  silence. It handles the ones the page uses: `.SH .SS .PP .TP .IP .RS .RE
  .EX .EE .nf .fi`, the font macros and `\fB \fI \fR`.
- **How it reads the page.** A `.TP` is a definition (the `def_list`
  extension): the tag is the term. `.IP` with no tag continues the
  definition, `.PP` ends it, `.RS` nests inside it. `.EX` and `.nf` are
  code blocks, unescaped. Bold is code (an option, a command, a value)
  unless it reads as prose: a capitalised word or phrase stays bold, and a
  bold SECTION NAME becomes a link to that section's page. Text is escaped
  so that `<vm-count>`, `*`, `[` and a backtick show as written.
- **The tests** run the converter on small pieces of man source, and on
  the real page: every section a page, every option (a `.TP` tag starting
  `--`) present in the guide as code, no roff left outside code blocks, and
  no accidental `][`, which mkdocs-autorefs would warn about under
  `--strict`.
- publish-pages now also runs on a push that changes
  `qemu/qemu-tool/man/**`.
- **Built by hand on 2026-11-27**: `mkdocs build --strict` with the hook
  exits 0 and writes 23 guide pages. **Not seen in a browser by me**; the
  definition lists and nested lists were checked in the built HTML only as
  far as counting `<dt>` elements.

**The Reports section.** Four pages and an index, one page a report:

| Page | Artifact | Uploaded by | Holds |
|---|---|---|---|
| `reports/storage` | `report-storage` | Report for storage | the test table, and what each client's tests printed |
| `reports/rocm-golden` | `report-rocm-golden` | Report for vm-rocm-golden | what quick-start's tests said of each guest (`<stack>/artifacts/*.md`), and the guest report each of the four benchmark steps wrote |
| `reports/vm-basic` | `vm-report-1vm` | Report for vm-basic | its one guest report |
| `reports/xio` | `report-xio` | Test xio | what the rocm-xio tests said in the xio guest (`xio.md`); added 2026-12-15 |

- **The names are in one table**, `REPORTS` in the script: the slug (page
  and input directory), the artifact, the lane's workflow `name:` and the
  order and tab label of the files. `tests/test_render_site_reports.py`
  (`Wiring`) holds it to the workflow's `fetch_report` lines, to an upload
  step of the named lane, to the `workflow_run` triggers and to the nav.
- **`fetch_report` in publish-pages** asks the artifact API for the newest
  unexpired artifact of that name, unpacks its `*.md` files flat, and
  writes a `meta.json` beside them with the run id, the commit and the
  time, which is where a page's "from run ..., commit ..." line comes from.
- **A page shows the latest run only, and outlives its artifact.** The
  files are published again as `reports/data/<slug>.json`, and the next
  publish reads the site's own copy (`--previous gh-pages/reports/data`)
  when a lane has no unexpired artifact. The site is rebuilt from nothing
  at each publish, so without that a report would vanish when its artifact
  expired.
- **The pages committed under `docs/reports/` are placeholders**, exactly
  what the script writes when given nothing, held equal by a test. They
  exist because the nav names them and `Gen Compose Check` builds the site
  with no artifacts. Do not commit a run's report there.
- **What a lane uploads is handled as input.** Front matter goes; a
  heading moves one level down; a link or image whose target is not
  absolute is reduced to its text, because the build is strict and one
  unresolvable link would fail the publish and the performance page with
  it; a `<details>` block becomes a collapsed admonition, since
  Python-Markdown does not render markdown inside raw HTML; code fences are
  left byte for byte. The run details are used only when they have the
  form of a run id, a commit and a time.
- **A report with several files is a tab a file.**
- **Run by hand on 2026-11-27**: the script on the real `report-storage`
  and `vm-report-1vm` artifacts, and on a stand-in for the golden one
  (those two files under the golden file names), then `mkdocs build
  --strict` of the whole site with that content, which exits 0. The
  workflow's artifact query and its `unzip -j '*.md'` were run against the
  real artifacts. **Not run**: the publish workflow, the golden lane's new
  upload steps, so no `report-rocm-golden` artifact exists yet and that
  page reads "No report has been published yet" until the lane next runs;
  and nobody has looked at the pages in a browser.

**The performance page was redrawn the same day**, because ten charts in
one column and a twelve-column table had become long. It is now: one
summary table grouped by `GROUPS` (GPU and hipFile; NIC and SDXI; Storage)
with a sparkline, the latest reading, its baseline and the verdict for
each metric; then a tab a group holding that group's charts side by side
(`.perf-grid` in `extra.css`) and a table of the last ten publishes at
which one of its metrics changed; then the notes. How the verdict is
worked out, and the badges, are in a collapsed block.

- **A chart's axis starts at zero.** These are rates, and an axis from the
  smallest reading drew two storage readings, 87.8 and 58.1 MB/s, as a
  fall to nothing.
- **A chart plots distinct readings by date** (`readings()`, the same
  collapsing as `distinct_values()`), not one point a publish by position.
  It carries three rules with their values, the baseline as a dashed line,
  a dotted vertical rule at each `NOTES` date that applies to the metric,
  the first and last date and the count of readings.
- **The charts are images**, so they cannot follow the site's palette:
  they use a mid grey for text and rules and no background, which was
  looked at on white and on a dark background (rendered with cairosvg).
- `chart-<key>.svg` keeps its name; `spark-<key>.svg` is new. A metric
  with no reading has neither, and the page links neither.
- **The five storage metrics read "watch" or "regressed" after two runs.**
  That is two small transfers apart, which is what was predicted when the
  lane was added, not a regression in anything.

**The publish step writes `.nojekyll`; `mkdocs build` does not.** GitHub
Pages runs Jekyll over a branch it serves unless the branch has a
`.nojekyll` at its root, and Jekyll leaves out every path that starts with
an underscore. The build writes one such file, `assets/_mkdocstrings.css`,
the stylesheet of the API pages. Only `mkdocs gh-deploy` adds `.nojekyll`,
and nothing here runs it: the workflow's comment and this file both said
MkDocs added it, and `gh-pages` had none (`git ls-tree --name-only
origin/gh-pages` on 2026-11-20), which cost nothing while no built path
started with an underscore. The workflow's `publish()` now runs `touch
.nojekyll` in the clone of the branch, after the `rsync --delete` that
would remove it and before `git add -A`, on every attempt.
`tests/test_api_docs.py` holds the line and its place. Gen Compose Check
builds the site and publishes nothing, so it has no `.nojekyll` to assert.

**The Python API pages are built with the site and committed nowhere.**
`docs/api/` holds nine short Markdown files: an index, and eight pages that
are an introduction and one `::: qemu_tool.<module>` line per module.
mkdocstrings turns each line into the module's docstring and its public
classes, functions and constants, with signatures and folded source, when
`mkdocs build` runs. qemu-tool is a command and not a library; the index
page says so, and that these pages promise nothing about the code's
interfaces.

- **How the package is found: `.mkdocs/qemu_tool` is a symlink to
  `../qemu/qemu-tool`**, and `.mkdocs.yml` gives mkdocstrings
  `paths: [.mkdocs]`. griffe, which mkdocstrings reads Python with, parses
  source files and finds a package by its directory's name, and the
  directory is `qemu-tool`. Nothing is imported and qemu-tool is not
  installed for the build. Two other ways were built and both work:
  `pip install ./qemu` in the build environment, and `pip install -e
  ./qemu`. (Built again on 2026-11-20 in a scratch copy with the symlink
  and the `paths` line removed, one venv for each: both exit 0 under
  `--strict` with no warning; the first prints "Source code in
  `qemu_tool/cli.py`" and the second `qemu/qemu-tool/cli.py`.) They were
  not chosen because an install is a second copy of the
  truth: a non-editable one is stale after the next edit and names every
  file `qemu_tool/<module>.py`, a path the repository does not have, and an
  editable one documents whichever checkout it was made in, which on a host
  with worktrees is not always the one being built. The symlink reads the
  tree the build runs in. Do not replace it with a copy.
- **`.mkdocs/griffe_qemu_tool.py` is a griffe extension, and it does two
  things to the build.** It rewrites `<` as `&lt;` in every docstring as
  griffe loads it, outside code spans, fenced blocks and indented code
  blocks: the docstrings name fleet XML elements as they are written,
  mkdocstrings renders a docstring as Markdown, and Markdown hands
  `<vm-count>` to the page as a tag, which a browser drops. And it
  resolves each module's path through the symlink, so "Source code in"
  reads `qemu/qemu-tool/<module>.py`. The second sets griffe's private
  `Module._filepath`, there being no public setter; if griffe renames it
  the pages print the symlink's path and nothing else changes. No source
  file is rewritten for either. The file also has `references()`, which
  the build does not call: the unit test uses it, below.
- **The options** (`.mkdocs.yml`): `docstring_style: null`, because the
  docstrings are prose in no docstring style and griffe's default would
  read a line ending in a colon as the start of a Google-style section;
  private names off (`filters: ["!^_"]`); members in source order;
  signatures separate, with annotations; source on.
  `show_if_no_docstring: true`, so a public function with no docstring is
  listed with its signature and source: 48 of the 162 public top-level
  functions and classes have none, and `caps`, `cli`, `list_vms`, `qcow`
  and `shutdown` would otherwise show no member at all. Module constants and
  dataclass fields are listed for the same reason, which is what makes
  `FleetConfig` 86 entries long. `tests/test_api_docs.py` holds those
  three numbers, and the count of pages, to the tree.
- **Nothing is silenced.** The build is `--strict` and logs no warning;
  no griffe or mkdocs message is filtered.
- **`tests/test_api_docs.py`** needs neither mkdocs nor griffe. It fails
  when a module under `qemu/qemu-tool/` is on no page or on two, unless it
  is in the test's `EXCLUDED` and in "Modules left out" on the index page
  with its reason (`__init__` and `__main__` today, which have no docstring
  and define no public class, function or constant; the test fails when
  either gains one, and does not count the names they import, which a page
  does not list); when a `:::` line names something that is not a module;
  when the index page's table, the nav, the symlink, `edit_uri`, the
  workflow's install line (the three packages, `ruff` included), its path
  filters or its build command drift; when one of eight options is not in
  `.mkdocs.yml` as written (`show_if_no_docstring: true` is one; the
  other display options, such as `heading_level`, are not held); and it
  runs `escape()` over fixed cases and over every docstring in the
  package. A module is counted on a page in every form mkdocstrings
  renders, `:::name` and `## ::: name` as well as the plain one, and any
  line that might be a directive (`SUSPECT` in the test: `:::` after
  nothing but heading, blockquote and list marks, or `:::` and
  `qemu_tool` anywhere in the line) has to be the plain form. The first
  version matched the plain form only, and `## ::: qemu_tool.ports` added
  to a second page was rendered there with the test green; the second
  missed `> ::: qemu_tool.ports` and `- ::: qemu_tool.ports`, which
  Python-Markdown also hands to mkdocstrings and which a reviewer saw
  rendered by a strict build with no warning. The pages counted are the
  files directly under `docs/api/`, so the test also fails on such a line
  in any other page under `docs/` (which therefore cannot quote a
  directive in its prose)
  and on a directory under `docs/api/`: mkdocs renders every page there,
  in the nav or not, and `::: qemu_tool.ports` appended to
  a page under `docs/`, or put in a new `docs/api/more/x.md`, used to
  leave the test green with the module on two pages. A page is a file
  with any suffix mkdocs renders, `.markdown`, `.mdown`, `.mkdn` and
  `.mkd` as well as `.md` (`MARKDOWN` in the test, from mkdocs 1.6.1):
  the test first globbed `*.md` and did not see a directive in
  `docs/more.markdown`. **A new module is
  one `:::` line on a page and its name in that page's row of the index
  table.**
- **The workflow** installs `mkdocs-material 'mkdocstrings[python]' ruff`,
  unpinned as `mkdocs-material` already was, and its `push` filter now
  includes `qemu/qemu-tool/**.py` and `.mkdocs/**`: a docstring changed on
  main is a changed page. `ruff` is there to wrap long signatures; without
  it mkdocstrings logs an INFO line, prints each signature on one line and
  the build still passes.
- **A docstring is now page text, and one can fail the site build.**
  Write it as Markdown that also reads as plain text: backticks for code,
  a blank line and four spaces before a block that must keep its columns.
  Two docstrings were changed for that, the flag table in `qcow.py` and
  the endpoint table in `publish_prune.py`, which were indented by two
  spaces and ran together into a paragraph.
  **Two bracket pairs in a row outside backticks, `x[i][j]` or
  `[text][name]`, are a cross-reference to mkdocs-autorefs**, which warns
  that the target does not exist, and the build is strict. Seen in a
  scratch copy: one such sentence in the module docstring of `ports.py`
  gave `Could not find cross-reference target 'j'` and `Aborted with 3
  warnings in strict mode!`. Two things stop it before main.
  `tests/test_api_docs.py` (`References`) fails on any docstring of the
  package that has one, and names it. And **Gen Compose Check builds the
  site on every pull request**: the publish workflow's own install line
  and `mkdocs build --strict`, into `$RUNNER_TEMP`, publishing nothing.
  That step catches what no pattern does, any other warning a docstring
  or a page can cause; the test holds the two workflows to one package
  list and one command. The publish workflow runs on main only, so
  without these a bad docstring passed every pull request lane and then
  failed the job that also publishes the performance page, the daily one
  included. The step has not run on a runner. It uses the runner's
  `python3`, where the publish workflow sets up 3.12.
- **Every module on a page has a module docstring.** Eight had none
  (`caps`, `cli`, `compose`, `config`, `identity`, `inspect`, `list_vms`,
  `run_vm`) and their sections opened with a bare heading; each now has a
  short one saying what the module is for. Nothing requires one of a new
  module. `FleetConfig`, `FleetXml` and `VMConfig` have a class docstring
  for the same reason; `QemuCaps` and `LibvirtXml` have none and render
  as a heading over their members.
- **There is no "edit this page" link**, since 2026-11-27: `edit_uri: ""`
  and no `content.action.edit` feature. Most pages are written at build
  (the user guide, the API pages, the performance and report pages), so
  the link opened a placeholder or nothing. The empty value is what turns
  it off: with none set, MkDocs derives `edit/master/docs/` from a GitHub
  `repo_url`, a branch this repository does not have. A test holds it.
- **The pages are large, because the source is on them, and the search
  index is not.** Two builds, rounded, because a page's size moves with
  every docstring and an exact byte count is out of date at the next
  edit. On 2026-11-20, with the three removed elements gone:
  `api/settings` about 535 kB (51 kB gzipped), `api/guests` 484 kB and
  `api/stacks` 460 kB, where the largest page before was `fleet-xml` at
  99 kB; `site/api` 2.3 MB. On 2026-11-21, with the two settings added
  since: 543 kB (52 kB gzipped), 527 kB and 463 kB, `fleet-xml` 101 kB,
  `site/api` still 2.3 MB. Nothing fails on it. If it ever matters, the
  lever is `show_source`.
- **The folded source is kept out of the site search**, by two templates
  under `.mkdocs/templates/python/material/` (`function.html.jinja`,
  `class.html.jinja`) that `custom_templates` in `.mkdocs.yml` names. Each
  extends mkdocstrings' own template and puts its `source` block, through
  `super()`, inside `<section data-search-exclude>`, which the search
  plugin of Material skips. The source is still on the page.
  - Without them `search_index.json` was about 509 kB (128 kB gzipped)
    and the text of its `api/` entries about 382 kB of that: the largest
    entry was the source of `render_compose`, about 43 kB, and a search
    for `subprocess` or `return` found function source ahead of the
    documentation pages. With them it was about 198 kB (50 kB gzipped),
    the `api/` entries about 84 kB, the largest 3.4 kB, and no entry held
    "Source code in". Both built from one tree on 2026-11-20, the first
    with the `custom_templates` line taken out of a copy of the config.
    The build of 2026-11-21, with them: about 205 kB (53 kB gzipped), the
    `api/` entries 87 kB, the largest still 3.4 kB, and no entry holding
    "Source code in". It was not built without them again. That build's
    two gzipped figures are `gzip -9`: 52.5 kB here and 51.7 kB for
    `api/settings`; at the default level they are 52.6 and 53.3 kB.
  - **Those figures are for a build with the committed placeholder
    `docs/perf/index.md`**, which is what a local build has. The publish
    workflow writes the real page over it before it builds, so the
    published index is larger by that page's text: a reviewer who ran
    `render-site-perf.py` first measured about 3.6 kB more in each build.
    That figure moves with the perf history and was not rebuilt for this
    note.
  - **The wrapper is a `<section>` and must not become a `<div>`.** The
    plugin compares elements by tag name alone (`Element.__eq__` in
    `material/plugins/search/plugin.py`, 9.8.2), so the first `<div>` that
    closes inside the block, the line-number column, ends the exclusion.
    Built that way first, on an earlier tree: the index went from about
    506 kB to 498 kB and the source of `render_compose` was still in it.
    Nothing inside a source block is a `<section>`.
  - The templates name `_base/function.html.jinja`, `_base/class.html.jinja`
    and the block `source`, which are mkdocstrings-python's (2.0.11). If
    it renames one, the build fails on the missing template, or the block
    is silently no longer the source and the index grows back. The test
    holds the two files and the config line, not the index size, which
    only a build has.

To build the site locally, from the checkout root (the system `mkdocs` has
no mkdocstrings and stops at "The "mkdocstrings" plugin is not installed"):

```bash
uv venv --clear /tmp/site-venv
uv pip install -p /tmp/site-venv/bin/python mkdocs-material 'mkdocstrings[python]' ruff
/tmp/site-venv/bin/mkdocs build --strict --config-file .mkdocs.yml -d /tmp/site
```

`--clear` is for the second run: without it `uv venv` exits 2 on a
directory that is already there. The three lines were run twice in a row
on 2026-11-20, with the two `/tmp` paths changed and nothing else, and
both runs exit 0.

Built that way on the dev host on 2026-11-20 (mkdocs 1.6.1, mkdocs-material
9.8.2, mkdocstrings 1.0.8, mkdocstrings-python 2.0.11, griffe 2.4.1, Python
3.12), and again after the changes above: no warning, and the built pages
were read for element names intact, members listed and no private name
among them. A docstring can still name one in its prose; the one that
did, in `FleetConfig`, was reworded.
The publish step's `rsync` and `touch` lines, taken from the workflow
file, were then run by hand against a copy of what `gh-pages` holds, twice:
`.nojekyll` and `assets/_mkdocstrings.css` were in the tree after each run
and a stale file was gone.
**Not run**: either workflow, on a runner or as a Pages deploy, so that
GitHub Pages serves the stylesheet once `.nojekyll` is there is its
documented behaviour and not something seen. Nobody has looked at the
pages in a browser, so the site search itself has not been tried: what
was read is `search_index.json`.

There are ten tracked metrics and five artifacts. `perf-storage` carries
the five storage rates and is uploaded by the storage report lane (see "The
storage stack"); the other four artifacts, with five metrics, are uploaded
by `report-for-vm-rocm-golden`:

| Artifact | Metric |
|---|---|
| `perf-rocjitsu` | rocjitsu GEMM, rocjitsu hipFile |
| `perf-hipfile-fio` | hipFile fio |
| `perf-ernic` | Ernic P4 FP8 bandwidth |
| `perf-helios` | SDXI copy bandwidth |

**The two hipFile metrics measure the direct path with the NVMe mapped
onto the GPU's BAR, since 2026-11-18.** `rocm-golden.xml` sets
`<vm-nvme-vram>`, the lane runs that file unmodified, and so both read
hundreds of MB/s where they read 12 to 13 on the dev host and 36 to 46 in
the lane's one recorded run: by hand, 831 MB/s for the GEMM bench's read
and 959 MB/s for fio, about seventy times the dev host's earlier figures
(known issue 15). **That step is the setting, not a change in the code
under test**, and the badges' verdict against their rolling baseline will
call the first runs after it an improvement. The lane itself has not run
with it.

- **The perf page says so.** `scripts/render-site-perf.py` has `NOTES`, a
  tuple of `(date, metrics, change)` newest first, rendered as the table
  "Changes to what is measured" between the charts and "Recent runs". A
  change to what a metric measures is one tuple there;
  `tests/test_render_site_perf.py` holds the table to the tuple. The move
  to the fork QEMU and fio's move to the 3.43 release are the other notes
  it has.
- **Both hipFile benches refuse a target that is not on an NVMe
  namespace**, with a message and exit 1, because a direct read aimed at a
  virtio disk has hung a guest for good; issue 15 has the check and what
  was seen.
- **The benches used to leave `/mnt/nvme` mounted, and `quick-start test`
  after them failed until it was unmounted.** The NVMe test writes
  `/dev/nvme0n1` raw; with the filesystem mounted it measured a write
  rate of 0 and the play failed at "Assert non-zero NVMe bandwidth", on
  both guests, exit 1. After `umount /mnt/nvme` on both the same test
  passed (ok=75 and ok=71; 169.0/163.0 and 162.0/163.0 MiB/s). Seen
  2026-11-18. The daily lane runs `test` before the benches and did not
  meet it; a person running the report script by hand and then `test`
  did. **Both benches now unmount what they mounted**, from an `EXIT`
  trap set straight after their own `mount`, so on any exit; a mount that
  was already there when a bench started is left as it was. The lines are
  between `# begin: hipfile mount` and `# end: hipfile mount` in the
  `run_rocjitsu_hipfile` heredoc of `scripts/generate-vm-report.sh` and in
  `scripts/vm-report/fio-hipfile-bench.sh`, held equal and run against
  stand-ins by `HipfileMountTest` in `tests/test_vm_report_bench.py`.
  Not run on a guest. A guest where an older checkout's bench already
  left `/mnt/nvme` mounted still needs the one `umount` by hand.
- **The fio metric is fio 3.43 from the first run after this change**,
  where it was a master commit between 3.42 and 3.43. Until fleet guests
  come from an image that has the baked fio, the lane's fio step still
  builds it in the guest, at the new commit; after that it runs
  `/opt/fio-hipfile/bin/fio` as baked and builds nothing. The perf page's
  notes carry the move. The GEMM bench's source moved to
  `ansible/playbooks/roles/rocjitsu_setup/files/gemm-hipfile-bench.hip`,
  where the hipFile play of `vm-quickstart.yml` finds it beside the
  playbook; the report script reads that file, and
  `rocm-gemm-benchmark-compile` compiles it from there.

**The P4 number is the rate of the fp8 reduction, on one guest, with no
peer.** The reduction is compute inside the NIC: an RDMA WRITE on an RC queue
pair whose gather list names two equal-length operand regions is turned, by a
table entry of `fp8_policy.json`, into an elementwise fp8 add written to the
region the write named as its destination. The device checks all three keys
against its *own* memory-region table (`ionic_datapath_fp8_map`), so the
destination is local and nothing crosses the mesh — there is no "guest 1 to
guest 2" in it, and `ib_write_bw` between two guests measures something else
entirely: a perftest write has one gather entry, which the engine passes
through as an ordinary transfer.

Two programs do it, both installed by the golden bake and both run as the
ordinary guest user. `p4_fp8_client` is rocm-ernic's own
`tests/p4_fp8_client.c`, built from `ernic_source_pin`, so the ioctl and RPC
layout it speaks is the pinned device's and is copied nowhere in this repo;
it loads the program (LOAD_BEGIN, chunked LOAD_CHUNK, LOAD_COMMIT), installs
the `Ing.policy` → `Ing.reduce_with` entry and checks one 4096-element
reduction. It opens `/dev/ernic-p4` and no other node, so on a guest with
more than one NIC it programs the first, whatever `RDMA_DEVICE` says; see
the dated finding under `--p4-test`. `p4_fp8_bench`
([source](ansible/playbooks/roles/rocm_ernic_setup/files/p4_fp8_bench.c)) is
this repo's: plain verbs, no P4 ABI, 2000 writes of 262144 elements
(`IONIC_FP8_MAP_MAX`, the most one operation moves), alternating operands and
checking every result so a device with no entry fails with a remote access
error instead of timing a plain write. The badge is **result bytes per
second in MB/s** — one byte an element; the device reads twice that in
operands. Measured on this host against the 2026-11-16 local bake: about
210 MB/s at 262144 elements, 134 MB/s at 65536 and 19 MB/s at 4096, so the
figure is dominated by per-operation cost below the cap and is not comparable
across element counts.

**`/dev/ernic-p4` is group-accessible in the golden image, and upstream keeps
it root-only.** `ernic_p4` registers the node mode 0600 with the comment that
it "is not something to leave open to a group by default", because whoever
opens it can replace the P4 program. This image is for testing and the
benchmark should not need sudo, so `rocm_ernic_setup`'s `p4_access` tasks
install `99-ernic-p4.rules` (`SUBSYSTEM=="misc", KERNEL=="ernic-p4*",
GROUP="ernic-p4", MODE="0660"` — the driver names its nodes `ernic-p4` and
`ernic-p4.N`), create the `ernic-p4` group and add the baked account. Never
widen it to world access. What a member can do is capped by the server's
`--p4-guest-scope`, which is `<p4-guest-scope>` in the fleet file: `load`
there is the widest and covers table writes (`write`) as well, which is what
the benchmark needs — LOAD_* requires `load`, ENTRY_UPDATE requires `write`,
and the scopes are ordered. Group membership applies to login sessions opened
after the user was added; an SSH session to a booted image has it.

A guest without the client, the program, the node or group access fails the
step with a message naming which, and so does an SDXI run with no `/dev/sdxi0`
or no figure above zero: an `n/a` badge is a green run that measured nothing.
The SDXI node is tested inside the guest, so a guest ssh cannot reach reports
ssh's own error rather than a missing device, and its copies are timed for two
seconds: twenty of them is about 40 ms and swung 30% between runs.
The program and entry the P4 step loads stay in the device until its server
restarts. Ordinary transfers are untouched by them; a two-equal-operand RDMA
WRITE on that NIC is a reduction from then on.

**A reduction moves no RDMA byte counter**, in the server's statistics or
the guest's, so nothing in Prometheus shows one running. `quick-start test
--p4-test` records the bench's figure in the guest instead, and the home
dashboard's P4 row reads it; see "Test results on the home dashboard".

Each artifact holds nothing but `badge-*.json`. `publish-pages` fetches each
*by name* from the most recent run that produced it, into a scratch `perf-in/`
that is never published, so a benchmark that failed today keeps its last good
number. The renderer appends to `perf/history.jsonl` on the branch and writes
the endpoint JSON the README's shields read.

`publish-pages` runs on any non-skipped conclusion of the benchmark workflow,
not only on success. That is deliberate: each benchmark step is
`continue-on-error` with its own upload, and the job then fails on purpose if
any of them failed, so a red run routinely carries good numbers.

Adding a benchmark is five edits: upload its `badge-*.json` under a stable
`perf-<name>` artifact, add a `fetch` line in `publish-pages`, add the
workflow's `name:` to `on.workflow_run.workflows` if it is a new workflow, add
the metric to `METRICS` in `render-site-perf.py`, and add the endpoint badge to
the README. Miss the trigger and the number publishes only when some other
workflow finishes, which looks like a stale site rather than a missing trigger.

**`report-for-vm-rocm-golden` runs the stack the way a person would.** It
drives `qemu/stacks/rocm-golden.xml` through `qemu-tool quick-start up` and
`quick-start test`, then runs the four benchmark steps with
`scripts/generate-vm-report.sh`. The markdown report that script writes is
left on the runner. No settings live in the workflow's `env:` and it writes
no overlay: the fleet file runs unmodified, Loki and Alloy included, under
the layers `quick-start` writes for itself.

The same lane is the daily run of the documented quickstart command. It
checks that Prometheus, Grafana, Loki and Alloy are running, that Prometheus
answers a query, that every guest exporter the fleet file forwards a port
for is up (`scripts/check-guest-exporters.py`; see "Guest exporters") and
that Loki is healthy, and it runs `scripts/check-vm-devices.sh` against both live guests,
because every field `qemu-tool list` and `inspect` report degrades to a
plausible placeholder rather than to an error. It replaced a separate
`report-for-quickstart` lane. The daily run is the documented quickstart file
again, now that `rocm-golden.xml` is it.

`report-for-vm-basic` still exists as a post-merge test. Its report
artifact, `vm-report-1vm`, is what the site's vm-basic report page shows.

**Since 2026-12-17 this lane drives its stack through
`sbates130272/qemu-tool-action@v2.5.0`**, as the xio and storage lanes do (see
"The xio tests and the test-xio lane"): `up` with `qemu-tool-source: ./qemu`,
`flavor: default` (rocm-golden.xml unmodified), `stack-name: rocm-golden`,
`key-dir` the lane's `KEY_DIR`, `run-as: 1000`, `gpu: false` and
`metrics: true`, then `operation: test`. `key-dir` keeps the keypair and
`vm-info.json` where the benchmark steps read them, and `stack-name` the
stack directory and the container names (`rocm-golden-qemu-1-1`,
`rocm-golden-prometheus-1`) they use. The action's post step takes the stack
down; the lane's own `down` and its log dump are gone, since the action
prints each container's last 200 lines. Read from the action's source and
not run until the first dispatch of this form.

**`quickstart-boot` is the PR-time half.** The daily lane finds a broken
quickstart the morning after the merge; `Gen Compose Check` renders
`qemu/stacks/rocm-golden.xml` on every PR but starts nothing. This one boots
**one** guest from `rocm-golden.xml` and asserts the emulated NIC is there by
its full `1dd8:1002` + `1dd8:5400` tuple and that `ibv_devinfo` reports
`PORT_ACTIVE`, then stops. It publishes nothing.

Its last guest assertion is `scripts/check-guest-cpu.sh`: the guest's
`vendor_id` is `AuthenticAMD` and its family 23 whatever the runner's CPU
is, with the runner's vendor printed as a notice. The daily lane runs the
same script on both guests after its benchmarks. See "The guest is an AMD
machine"; a run on an Intel runner is the only verification of that path,
and on an AMD runner the step passes and says, in its summary, that it
showed nothing about the stated vendor.

Three choices in it are load-bearing. **One guest, not two**: the 4 vCPU floor
is real and two guests on a 4-core runner is 2x oversubscribed against the
mesh manager's untunable 20 s heartbeat — tolerable once a day, not on a check
that gates merges. At `<vm-count>1` the mesh is just the manager and
`gen_compose` omits the worker branch entirely. **Its settings are an
overlay** the workflow writes inline (`<vm-count>1`, `<ernic-tap>false`), so
`qemu/stacks/rocm-golden.xml` stays the file a reader diffs and the file the
daily lane runs. The SDXI server stays in: the guest waits on it being
healthy, so a server that cannot start fails the lane. `<ernic-tap>false` is safe there and nowhere
else: one guest has no peer to reach. **The IB device name is resolved from
`ibv_devinfo -l`**, never hardcoded: the image's bake installs udev rules
and `rocm-rdma-ernic0` is expected, but a guest whose rename did not fire is
still a working device, and the lane warns about the name instead of failing
on it.

A badge for a workflow that does NOT run on every push to main wants no
`?branch=main`: shields pins that query to main's latest run, and a weekly or
dispatch-only workflow can have none for days, which renders as "no status"
rather than as its real result.
