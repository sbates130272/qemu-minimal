---
title: How This Site is Built
---

## Site Assembly

The published site is built from four sources:

1. Repository-owned Pages content under `docs/`.
2. The docstrings of the `qemu_tool` package under `qemu/qemu-tool/`, which
   mkdocstrings turns into the [Python API](api/index.md) pages during the
   build. `docs/api/` holds only the list of modules for each page.
3. The latest unexpired `perf-*` artifacts uploaded by the benchmark jobs.
4. The latest unexpired report artifacts: the markdown each report lane
   writes about its run.

The `qemu-minimal-publish-pages.yml` workflow fetches each artifact by name
into a scratch directory, regenerates `docs/perf/` and `docs/reports/` from
them, runs `mkdocs build` to produce `site/`, and pushes the built HTML to
the `gh-pages` branch. The artifacts are inputs: what reaches the site is
what the two renderers write from them.

The publish step also writes an empty `.nojekyll` at the root of the branch.
GitHub Pages runs Jekyll over a branch that has none, and Jekyll leaves out
every path that starts with an underscore, such as the stylesheet of the
Python API pages, `assets/_mkdocstrings.css`. `mkdocs build` does not write
the file.

A push to `main` that changes `docs/`, `.mkdocs.yml`, `.mkdocs/` or a Python
source under `qemu/qemu-tool/` runs the workflow as well, since each of
those changes a page.

Nothing is published from a pull request. The `Gen Compose Check` workflow
runs the same `mkdocs build --strict` on every pull request and discards the
result, so a page or a docstring that the build refuses is found before the
merge.

## What is Tracked

Ten numbers, from two lanes. The performance page lists every change to
what one of them measures, with its date.

| Metric | Lane | Measured on | Artifact |
| --- | --- | --- | --- |
| rocjitsu GEMM | Report for vm-rocm-golden | guest 1 of the default stack | `perf-rocjitsu` |
| rocjitsu hipFile | Report for vm-rocm-golden | guest 1 | `perf-rocjitsu` |
| hipFile fio | Report for vm-rocm-golden | guest 2 | `perf-hipfile-fio` |
| ernic P4 FP8 BW | Report for vm-rocm-golden | guest 1 | `perf-ernic` |
| SDXI copy BW | Report for vm-rocm-golden | guest 1 | `perf-helios` |
| NVMe-oF in NIC | Report for storage | the block namespace of the NVMe-oF target inside the client's NIC | `perf-storage` |
| NVMe-oF RDMA | Report for storage | a namespace of the server's NVMe-oF target, across the mesh | `perf-storage` |
| NFS RDMA | Report for storage | a file on the server's NFS export, mounted over RDMA | `perf-storage` |
| hipFile NVMe-oF | Report for storage | a file on a server namespace read into GPU memory through hipFile's direct path | `perf-storage` |
| hipFile NFS RDMA | Report for storage | the same from the NFS mount | `perf-storage` |

The first five come from `qemu/stacks/rocm-golden.xml`, run unmodified: two
guests from the published rocm-golden image. The storage five come from
`qemu/stacks/storage.xml`; each is one small transfer timed once, so they
move more between runs.

## Performance Tracking Flow

Each artifact holds the badge JSON for one benchmark. The publisher reads those
badges, appends a new record when metrics change, and regenerates the
performance page and badge JSON from a history file on `gh-pages`. That keeps
`main` free of CI-written history while retaining trends over time.

## Reports Flow

Each report lane uploads the markdown it wrote: the storage lane its test
table and what each client's tests printed, the rocm-golden lane what
`quick-start`'s tests said of each guest and the guest report each benchmark
step wrote, the vm-basic lane its one guest report. The publisher fetches
each artifact with the run and commit it came from, and
`scripts/render-site-reports.py` writes one page a report under
[Reports](reports/index.md), with a file a tab where a report has several.

A report page shows the latest run only. Its files are also published as
`reports/data/<name>.json`, so when a lane's artifact has expired the next
publish still has the last report to show. The pages committed under
`docs/reports/` are placeholders the publish overwrites.

Adding a report: upload its `*.md` files under a stable artifact name, add
an entry to `REPORTS` in `scripts/render-site-reports.py`, a `fetch_report`
line and (for a new workflow) a `workflow_run` trigger in
`qemu-minimal-publish-pages.yml`, a placeholder page under `docs/reports/`
and its line in the nav.

## Adding Another Benchmark

1. Have the job upload its `badge-*.json` under its own stable `perf-<name>`
   artifact name.
2. Fetch that artifact in `qemu-minimal-publish-pages.yml`.
3. If the job lives in a new workflow, add its `name:` to the `workflow_run`
   trigger list — omit this and the number publishes only when another
   workflow finishes.
4. Add the metric to `METRICS` in `scripts/render-site-perf.py`.
5. Add the endpoint badge to the README.

## Failure Model

- A missing or expired artifact leaves that metric's last recorded value in
  the history; its badge reads `n/a` until a new number arrives.
- A missing or expired report artifact leaves that report's last published
  copy on its page, with the date of the run it came from.
- Retried Pages publishes rebuild from the latest `gh-pages` tip before pushing.
- Performance history is regenerated from the seeded `gh-pages` record, so a
  re-run does not truncate the trend page to one point.
