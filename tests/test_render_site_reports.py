"""Tests for scripts/render-site-reports.py and the wiring around it.

The script turns the markdown the report lanes upload into the site's
Reports pages. What it is given is a workflow artifact, so the tests are
mostly about what it does with input it should not trust to be tidy, and
about the names that have to agree across the lanes, the publish workflow,
the script and the site's navigation: an artifact fetched under a name
nobody uploads is a report page that stays empty with every lane green.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).parent.parent
SCRIPT = REPO / "scripts" / "render-site-reports.py"
WORKFLOWS = REPO / ".github" / "workflows"
PAGES = WORKFLOWS / "qemu-minimal-publish-pages.yml"

_spec = importlib.util.spec_from_file_location("render_site_reports", SCRIPT)
rsr = importlib.util.module_from_spec(_spec)
sys.modules["render_site_reports"] = rsr
_spec.loader.exec_module(rsr)

META = {"sha": "48a746590640f0cd532d87cff031e950064d7b21", "run_id": 46050938642,
        "created_at": "2026-11-27T19:05:54Z", "artifact": "report-storage"}


class Clean(unittest.TestCase):
    """One uploaded file made safe to put on a page."""

    def test_front_matter_and_the_title_go(self):
        got = rsr.clean("---\ntitle: VM Report\n---\n\n# VM Report\n\n## Hardware\n\ntext\n")
        self.assertNotIn("title:", got)
        self.assertNotIn("# VM Report", got)
        self.assertIn("### Hardware", got)

    def test_headings_move_one_level_down(self):
        got = rsr.clean("## A\n\n### B\n\n###### F\n")
        self.assertIn("### A", got)
        self.assertIn("#### B", got)
        self.assertIn("###### F", got)  # already the deepest there is

    def test_a_code_fence_is_left_exactly_as_it_was(self):
        fence = "```\n# not a heading\n[x](relative.md)\n<details>\n## nor this\n```"
        got = rsr.clean(f"## Out\n\n{fence}\n")
        self.assertIn(fence, got)

    def test_a_blank_line_before_a_fence_survives(self):
        # Without it the fence is part of the heading's paragraph.
        self.assertIn("### Kernel\n\n```\n7.2.6\n```", rsr.clean("## Kernel\n\n```\n7.2.6\n```\n"))

    def test_a_relative_link_or_image_is_reduced_to_its_text(self):
        # The site build is strict: a link it cannot resolve fails the
        # publish, and with it the performance page.
        got = rsr.clean("See [the log](logs/run.txt) and ![a chart](chart.svg) "
                        "and [here](https://example.org/x) and [top](#top).\n")
        self.assertIn("See the log and a chart", got)
        self.assertNotIn("logs/run.txt", got)
        self.assertNotIn("chart.svg", got)
        self.assertIn("[here](https://example.org/x)", got)
        self.assertIn("[top](#top)", got)

    def test_details_becomes_a_collapsed_admonition_with_its_fence(self):
        got = rsr.clean("<details><summary>Full \"version\" string</summary>\n\n"
                        "```\nLinux version 7.2.6\n```\n\n</details>\n")
        self.assertIn("??? note \"Full 'version' string\"", got)
        self.assertIn("    ```\n    Linux version 7.2.6\n    ```", got)
        self.assertNotIn("<details>", got)

    def test_windows_line_ends_and_no_trailing_newline(self):
        self.assertEqual(rsr.clean("## A\r\n\r\ntext"), "### A\n\ntext\n")


class Bundles(unittest.TestCase):
    """Where a report's files come from: the artifact, else the last published."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.inputs = self.root / "reports-in"
        self.site = self.root / "docs"
        self.previous = self.root / "gh-pages" / "reports" / "data"

    def put(self, slug, files, meta=META):
        d = self.inputs / slug
        d.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (d / name).write_text(text)
        if meta is not None:
            (d / "meta.json").write_text(json.dumps(meta))

    def run_main(self, *extra):
        old = sys.argv
        sys.argv = ["render-site-reports.py", "--input-dir", str(self.inputs),
                    "--site-dir", str(self.site), *extra]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                rsr.main()
        finally:
            sys.argv = old
        return self.site / "reports"

    def test_every_page_is_written_whatever_was_uploaded(self):
        out = self.run_main()
        for report in rsr.REPORTS:
            page = (out / f"{report['slug']}.md").read_text()
            self.assertIn("No report has been published yet", page)
            self.assertIn(report["artifact"], page)
        self.assertIn("not published", (out / "index.md").read_text())
        self.assertEqual(list((out / "data").iterdir()), [])

    def test_a_report_with_one_file_is_a_plain_page(self):
        self.put("vm-basic", {"index.md": "# VM Report\n\nStatus: **pass**\n\n## Hardware\n\nx\n"})
        page = (self.run_main() / "vm-basic.md").read_text()
        self.assertNotIn('=== "', page)
        self.assertIn("### Hardware", page)
        self.assertIn("/actions/runs/46050938642", page)
        self.assertIn("/commit/48a746590640f0cd532d87cff031e950064d7b21", page)
        self.assertIn("2026-11-27 19:05 UTC", page)

    def test_a_report_with_several_files_is_a_tab_a_file_in_the_set_order(self):
        self.put("storage", {
            "storage-storage-client-1.md": "## Storage tests\n\n```\nstorage local-nvme: ok\n```\n",
            "storage-report.md": "# Storage tests\n\n| a | b |\n|---|---|\n\n13 of 13 tests passed.\n"})
        out = self.run_main()
        page = (out / "storage.md").read_text()
        self.assertLess(page.index('=== "Summary"'), page.index('=== "storage-client-1"'))
        self.assertIn("    ```\n    storage local-nvme: ok\n    ```", page)
        self.assertIn("13 of 13 tests passed", (out / "index.md").read_text())

    def test_an_expired_artifact_keeps_the_last_published_report(self):
        self.put("storage", {"storage-report.md": "13 of 13 tests passed.\n"})
        first = self.run_main()
        self.previous.mkdir(parents=True)
        (self.previous / "storage.json").write_text((first / "data" / "storage.json").read_text())
        (self.inputs / "storage" / "storage-report.md").unlink()
        (self.inputs / "storage" / "meta.json").unlink()
        out = self.run_main("--previous", str(self.previous))
        page = (out / "storage.md").read_text()
        self.assertIn("13 of 13 tests passed", page)
        self.assertIn("/actions/runs/46050938642", page)
        # And it is carried again, for the publish after this one.
        self.assertTrue((out / "data" / "storage.json").is_file())

    def test_a_fresh_artifact_outranks_the_last_published_one(self):
        self.previous.mkdir(parents=True)
        (self.previous / "storage.json").write_text(json.dumps(
            {"meta": {}, "files": {"storage-report.md": "1 of 13 tests passed.\n"}}))
        self.put("storage", {"storage-report.md": "13 of 13 tests passed.\n"})
        page = (self.run_main("--previous", str(self.previous)) / "storage.md").read_text()
        self.assertIn("13 of 13", page)
        self.assertNotIn("1 of 13 tests", page)

    def test_a_previous_copy_that_is_not_a_bundle_is_no_report(self):
        self.previous.mkdir(parents=True)
        for text in ("not json", "[]", '{"files": {}}', '{"files": "x"}'):
            (self.previous / "storage.json").write_text(text)
            page = (self.run_main("--previous", str(self.previous)) / "storage.md").read_text()
            self.assertIn("No report has been published yet", page, text)

    def test_details_of_the_run_that_are_not_what_they_should_be_are_left_out(self):
        self.put("vm-basic", {"index.md": "x\n"},
                 meta={"sha": "](javascript:x)", "run_id": "1/../../evil",
                       "created_at": "<script>"})
        page = (self.run_main() / "vm-basic.md").read_text()
        self.assertNotIn("javascript", page)
        self.assertNotIn("evil", page)
        self.assertNotIn("<script>", page)
        self.assertIn("From the `qemu-minimal - Report for vm-basic` lane.", page)

    def test_a_meta_file_that_is_not_json_is_no_details(self):
        self.put("vm-basic", {"index.md": "x\n"}, meta=None)
        (self.inputs / "vm-basic" / "meta.json").write_text("{")
        self.assertIn("lane.", (self.run_main() / "vm-basic.md").read_text())

    def test_the_index_reads_a_report_that_did_not_pass_as_what_it_says(self):
        self.put("vm-basic", {"index.md": "Status: **fail**\n"})
        self.put("storage", {"storage-report.md": "11 of 13 tests passed.\n"})
        index = (self.run_main() / "index.md").read_text()
        self.assertIn("| fail |", index)
        self.assertIn("11 of 13 tests passed", index)


class Wiring(unittest.TestCase):
    """The names the lanes, the publish workflow, the script and the nav share."""

    @classmethod
    def setUpClass(cls):
        cls.pages = PAGES.read_text()
        cls.flow = yaml.safe_load(cls.pages)
        cls.nav = yaml.safe_load(
            re.sub(r"!!python/name:\S+", "x", (REPO / ".mkdocs.yml").read_text()))["nav"]

    def test_the_publish_workflow_fetches_each_report_by_its_artifact_and_slug(self):
        fetched = re.findall(r"^\s+fetch_report (\S+) (\S+)$", self.pages, re.M)
        self.assertEqual(sorted(fetched),
                         sorted((r["artifact"], r["slug"]) for r in rsr.REPORTS))

    def test_each_artifact_is_one_a_lane_uploads(self):
        uploaded = {}
        for path in WORKFLOWS.glob("*.yml"):
            for job in (yaml.safe_load(path.read_text()).get("jobs") or {}).values():
                for step in job.get("steps") or []:
                    if "upload-artifact" in str(step.get("uses", "")):
                        uploaded[step["with"]["name"]] = yaml.safe_load(path.read_text())["name"]
        for report in rsr.REPORTS:
            self.assertEqual(uploaded.get(report["artifact"]), report["lane"], report["slug"])

    def test_the_site_is_rebuilt_when_any_report_lane_finishes(self):
        triggers = self.flow[True]["workflow_run"]["workflows"]
        for report in rsr.REPORTS:
            self.assertIn(report["lane"], triggers)

    def test_a_change_to_the_script_republishes(self):
        self.assertIn("scripts/render-site-reports.py", self.flow[True]["push"]["paths"])
        self.assertIn("--previous gh-pages/reports/data", self.pages)

    def test_the_nav_lists_every_report_and_nothing_else_under_reports(self):
        section = next(item["Reports"] for item in self.nav
                       if isinstance(item, dict) and "Reports" in item)
        paths = [item if isinstance(item, str) else next(iter(item.values()))
                 for item in section]
        self.assertEqual(paths, ["reports/index.md"]
                         + [f"reports/{r['slug']}.md" for r in rsr.REPORTS])

    def test_the_committed_pages_are_the_placeholders_the_script_writes(self):
        # Gen Compose Check builds the site with no artifacts; the nav names
        # these files, so they have to exist, and they should not carry a
        # run's report into the repository.
        with tempfile.TemporaryDirectory() as tmp:
            old = sys.argv
            sys.argv = ["x", "--input-dir", f"{tmp}/none", "--site-dir", tmp]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    rsr.main()
            finally:
                sys.argv = old
            for name in ["index.md"] + [f"{r['slug']}.md" for r in rsr.REPORTS]:
                self.assertEqual((REPO / "docs" / "reports" / name).read_text(),
                                 (Path(tmp) / "reports" / name).read_text(), name)
        self.assertFalse((REPO / "docs" / "reports" / "data").exists())

    def test_the_golden_lane_uploads_the_files_the_page_is_ordered_by(self):
        text = (WORKFLOWS / "qemu-minimal-report-for-vm-rocm-golden.yml").read_text()
        golden = next(r for r in rsr.REPORTS if r["slug"] == "rocm-golden")
        benches = re.search(r"for bench in ([a-z0-9 -]+); do", text).group(1).split()
        self.assertEqual(sorted(f"bench-{b}.md" for b in benches),
                         sorted(n for n, _ in golden["files"] if n.startswith("bench-")))
        self.assertIn('"report-out/quick-start-$(basename "${md}")"', text)
        for name, _ in golden["files"]:
            if name.startswith("quick-start-"):
                self.assertRegex(name, r"^quick-start-rocm-golden-[12]\.md$")

    def test_the_storage_lane_uploads_the_summary_the_page_opens_with(self):
        text = (WORKFLOWS / "qemu-minimal-report-for-storage.yml").read_text()
        self.assertIn("storage-report.md", text)
        storage = next(r for r in rsr.REPORTS if r["slug"] == "storage")
        self.assertEqual(storage["files"][0][0], "storage-report.md")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
