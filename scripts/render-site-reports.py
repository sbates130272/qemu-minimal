#!/usr/bin/env python3
"""Write the site's Reports pages from the markdown the report lanes upload.

    render-site-reports.py --input-dir DIR --site-dir docs [--previous DIR]

DIR holds one subdirectory for each report in REPORTS, named by its slug,
with the artifact's `*.md` files and a `meta.json` saying which run they are
from. For each report this writes `reports/<slug>.md`, and for all of them
`reports/index.md`.

A report's files are also kept as `reports/data/<slug>.json`, which is
published with the site. Artifacts expire; when one is gone, `--previous`
(the `reports/data` directory of the site as it is published now) supplies
the last report that was published, so a page does not empty because a lane
has not run for a while.

What the lanes upload is text this repository's own scripts wrote, mostly
command output inside code fences. It is still handled as input: front
matter is dropped, a link or an image that is not absolute is reduced to its
text (the site build is strict and fails on a link it cannot resolve), and a
`<details>` block becomes a collapsed admonition.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List, Optional

REPO_URL = "https://github.com/sbates130272/qemu-minimal"

# slug: the page and the directory under --input-dir. artifact: what the
# lane uploads and the publish workflow fetches by name. files: the order
# and the tab label of the files worth showing first; any other *.md follows
# under its own name.
REPORTS = (
    {
        "slug": "storage",
        "title": "Storage Stack",
        "artifact": "report-storage",
        "lane": "qemu-minimal - Report for storage",
        "about": "`quick-start --flavor storage`: a GPU client and a storage "
                 "server, and a write, read-back and compare over every "
                 "storage path between them.",
        "files": (("storage-report.md", "Summary"),),
    },
    {
        "slug": "xio",
        "title": "xio Stack",
        "artifact": "report-xio",
        "lane": "qemu-minimal - Test xio",
        "about": "`quick-start --flavor xio test --xio-test`: rocm-xio built "
                 "in a guest with two emulated GPUs, and its tests driving "
                 "the test endpoint, NVMe, NVMe Key Value and SDMA from GPU "
                 "kernels.",
        "files": (("xio.md", "Tests"),),
    },
    {
        "slug": "rocm-golden",
        "title": "rocm-golden Stack",
        "artifact": "report-rocm-golden",
        "lane": "qemu-minimal - Report for vm-rocm-golden",
        "about": "`quick-start` on the default stack: two guests from the "
                 "published rocm-golden image, the GPU, RDMA and NVMe tests, "
                 "and the guest each benchmark ran on.",
        "files": (
            ("quick-start-rocm-golden-1.md", "Tests, Guest 1"),
            ("quick-start-rocm-golden-2.md", "Tests, Guest 2"),
            ("bench-rocjitsu.md", "GEMM and hipFile"),
            ("bench-hipfile-fio.md", "hipFile fio"),
            ("bench-ernic.md", "P4 FP8"),
            ("bench-helios.md", "SDXI Copy"),
        ),
    },
    {
        "slug": "vm-basic",
        "title": "vm-basic Guest",
        "artifact": "vm-report-1vm",
        "lane": "qemu-minimal - Report for vm-basic",
        "about": "One guest baked with `vm-basic.yml` and booted with "
                 "`run-vm`: what the guest reports about itself.",
        "files": (("index.md", "Guest"),),
    },
)

# Words a heading keeps in lower case, unless it starts with one.
SMALL_WORDS = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "in",
               "is", "nor", "of", "on", "or", "per", "the", "to", "via", "vs", "with"}
# Names that are written one way wherever they appear.
AS_WRITTEN = {"qemu-tool", "qemu-minimal", "quick-start", "run-vm", "gen-vm",
              "gen-compose", "publish-qcow", "publish-qcow-prune", "ernic-stats",
              "fleet-schema", "rocm-golden", "vm-basic", "rocm-ernic", "rocjitsu",
              "ernic", "fio", "libvirt", "nvme-cli", "hipFile", "compose", "check",
              "down", "list", "inspect", "ssh", "qcow", "man"}


def title_case(text: str) -> str:
    """A heading with Capitals as the First Letter, where that is possible.

    Left as written: a name in AS_WRITTEN, a word with a capital or a digit
    already in it (NVMe, SDXI, storage-client-1), and anything that is code
    or a path. A small word is lower case unless it opens the heading.
    """
    words = text.split(" ")
    out = []
    for i, word in enumerate(words):
        bare = word.strip("(),.:;")
        if (not bare or bare in AS_WRITTEN or re.search(r"[A-Z0-9`<>/_=$]", bare)
                or not bare[0].isalpha()):
            out.append(word)
        elif i > 0 and bare.lower() in SMALL_WORDS:
            out.append(word)
        else:
            at = word.index(bare[0])
            out.append(word[:at] + word[at].upper() + word[at + 1:])
    return " ".join(out)


FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
# [text](target) and ![alt](target) whose target is not absolute.
RELATIVE_IMAGE = re.compile(r"!\[([^\]]*)\]\((?!https?://|mailto:)[^)]*\)")
RELATIVE_LINK = re.compile(r"(?<!!)\[([^\]]*)\]\((?!https?://|mailto:|#)[^)]*\)")
DETAILS = re.compile(
    r"<details>\s*<summary>(.*?)</summary>(.*?)</details>", re.S | re.I)
FENCE = re.compile(r"^(```|~~~)")


def indent(text: str, by: str = "    ") -> str:
    return "\n".join((by + line) if line.strip() else "" for line in text.splitlines())


def _outside_fences(text: str, change) -> str:
    """Apply `change` to the lines that are not inside a code fence."""
    out, held, fenced = [], [], False

    def flush():
        if held:
            out.append(change("\n".join(held)))
            held.clear()

    for line in text.splitlines():
        if FENCE.match(line.strip()):
            if not fenced:
                flush()
            out.append(line)
            fenced = not fenced
        elif fenced:
            out.append(line)
        else:
            held.append(line)
    flush()
    return "\n".join(out)


def _details(match: re.Match) -> str:
    title = " ".join(match.group(1).split()).replace('"', "'") or "Details"
    return f'\n??? note "{title}"\n\n{indent(match.group(2).strip())}\n'


def clean(text: str) -> str:
    """One uploaded file as markdown that is safe to put on a page."""
    text = FRONT_MATTER.sub("", text.replace("\r\n", "\n"), count=1)
    # Before the fence-aware pass: a <details> block holds its own fences.
    text = DETAILS.sub(_details, text)

    def prose(chunk: str) -> str:
        chunk = RELATIVE_IMAGE.sub(lambda m: m.group(1), chunk)
        chunk = RELATIVE_LINK.sub(lambda m: m.group(1), chunk)
        lines = []
        for line in chunk.split("\n"):
            if line.startswith("# "):
                continue  # the page or the tab names it
            heading = re.match(r"(#{2,6}) (.*)", line)
            if heading:
                # One level down, under the page's heading.
                marks = heading.group(1) + ("#" if len(heading.group(1)) < 6 else "")
                line = f"{marks} {title_case(heading.group(2))}"
            lines.append(line)
        return "\n".join(lines)

    return _outside_fences(text, prose).strip() + "\n"


def load_bundle(input_dir: Path, previous: Optional[Path], report: Dict) -> Optional[Dict]:
    """The report's files and where they came from: fresh, else the last published."""
    fresh = input_dir / report["slug"]
    files = {p.name: p.read_text(errors="replace")
             for p in sorted(fresh.glob("*.md"))} if fresh.is_dir() else {}
    if files:
        meta = {}
        if (fresh / "meta.json").is_file():
            try:
                meta = json.loads((fresh / "meta.json").read_text())
            except ValueError:
                meta = {}
        return {"meta": meta if isinstance(meta, dict) else {}, "files": files}
    if previous is not None:
        kept = previous / f"{report['slug']}.json"
        if kept.is_file():
            try:
                bundle = json.loads(kept.read_text())
            except ValueError:
                return None
            if isinstance(bundle, dict) and isinstance(bundle.get("files"), dict) \
                    and bundle["files"]:
                bundle.setdefault("meta", {})
                return bundle
    return None


def provenance(report: Dict, meta: Dict) -> str:
    sha = str(meta.get("sha", ""))
    run_id = str(meta.get("run_id", ""))
    when = str(meta.get("created_at", "")).replace("T", " ").replace("Z", " UTC")
    parts = [f"From the `{report['lane']}` lane"]
    if re.fullmatch(r"[0-9]+", run_id):
        parts.append(f"[run {run_id}]({REPO_URL}/actions/runs/{run_id})")
    if re.fullmatch(r"[0-9a-f]{7,40}", sha):
        parts.append(f"commit [`{sha[:7]}`]({REPO_URL}/commit/{sha})")
    if re.fullmatch(r"[0-9: UTC-]+", when) and when:
        parts.append(when[:16].strip() + " UTC")
    return ", ".join(parts) + "."


def ordered(report: Dict, files: Dict[str, str]) -> List[tuple]:
    named = [(label, files[name]) for name, label in report["files"] if name in files]
    known = {name for name, _ in report["files"]}
    # storage-storage-client-1.md is the storage report's "storage-client-1".
    rest = [(name[:-3].removeprefix(report["slug"] + "-"), text)
            for name, text in sorted(files.items()) if name not in known]
    return named + rest


def render_report(report: Dict, bundle: Optional[Dict]) -> str:
    head = f"---\ntitle: {report['title']} Report\n---\n\n{report['about']}\n\n"
    if bundle is None:
        return head + (
            "No report has been published yet: the "
            f"`{report['lane']}` lane has not uploaded a `{report['artifact']}` "
            "artifact, or it has expired.\n")
    head += provenance(report, bundle["meta"]) + "\n\n"
    sections = ordered(report, bundle["files"])
    if len(sections) == 1:
        return head + clean(sections[0][1])
    tabs = [f'=== "{label}"\n\n{indent(clean(text))}' for label, text in sections]
    return head + "\n\n".join(tabs) + "\n"


def status_of(bundle: Optional[Dict]) -> str:
    """What the report says of itself, as far as a line of it says so."""
    if bundle is None:
        return "not published"
    text = "\n".join(bundle["files"].values())
    count = re.search(r"\b([0-9]+) of ([0-9]+) tests passed", text)
    if count:
        return f"{count.group(1)} of {count.group(2)} tests passed"
    states = set(re.findall(r"Status: \*\*([a-z]+)\*\*", text))
    if states:
        return "pass" if states == {"pass"} else ", ".join(sorted(states))
    return "published"


def render_index(bundles: Dict[str, Optional[Dict]]) -> str:
    lines = [
        "---", "title: Reports", "---", "",
        "What the report lanes said on their latest run. Each page is the",
        "markdown the lane wrote, as it wrote it, with the run and the commit",
        "it came from. The numbers the lanes track over time are on the",
        "[performance page](../perf/index.md).", "",
        "| Report | What It Covers | Latest Run | Result |",
        "| --- | --- | --- | --- |",
    ]
    for report in REPORTS:
        bundle = bundles[report["slug"]]
        meta = bundle["meta"] if bundle else {}
        when = str(meta.get("created_at", ""))[:10] or "-"
        sha = str(meta.get("sha", ""))
        if re.fullmatch(r"[0-9a-f]{7,40}", sha):
            when += f" at `{sha[:7]}`"
        lines.append(f"| [{report['title']}]({report['slug']}.md) | {report['about']} | "
                     f"{when} | {status_of(bundle)} |")
    lines += ["", "A page keeps the last report that was published when its lane's",
              "artifact has expired, so a date here can be older than the site.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--site-dir", required=True, type=Path)
    parser.add_argument("--previous", type=Path,
                        help="reports/data of the site as published now")
    args = parser.parse_args()

    out = args.site_dir / "reports"
    (out / "data").mkdir(parents=True, exist_ok=True)
    bundles: Dict[str, Optional[Dict]] = {}
    for report in REPORTS:
        bundle = load_bundle(args.input_dir, args.previous, report)
        bundles[report["slug"]] = bundle
        (out / f"{report['slug']}.md").write_text(render_report(report, bundle))
        if bundle is not None:
            (out / "data" / f"{report['slug']}.json").write_text(
                json.dumps(bundle, indent=1, sort_keys=True) + "\n")
        print(f"{report['slug']}: {status_of(bundle)}")
    (out / "index.md").write_text(render_index(bundles))


if __name__ == "__main__":
    main()
