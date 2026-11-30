"""Tests for .mkdocs/man_guide.py: the site's user guide, built from the man page.

The guide is not committed: a MkDocs hook converts
qemu/qemu-tool/man/qemu-tool.1 when the site is built. These tests run the
converter on small pieces of man(7) source, where what comes out can be
read, and on the real page, where the question is whether anything was
lost: every section a page, every page in the navigation, no macro the
converter does not know.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).parent.parent
HOOK = REPO / ".mkdocs" / "man_guide.py"

_spec = importlib.util.spec_from_file_location("man_guide", HOOK)
mg = importlib.util.module_from_spec(_spec)
sys.modules["man_guide"] = mg
_spec.loader.exec_module(mg)


def md(source: str) -> str:
    return "\n".join(mg.convert(source.splitlines()))


class Inline(unittest.TestCase):
    def test_an_option_and_its_argument(self):
        self.assertEqual(md('.BI \\-\\-xml " FILE"'), "`--xml` *FILE*")

    def test_alternating_fonts_join_without_a_space(self):
        self.assertEqual(md(".BR gen\\-vm ."), "`gen-vm`.")
        self.assertEqual(md("(default:\n.IR qemu-minimal ).\nNext."),
                         "(default: *qemu-minimal*). Next.")

    def test_bold_that_is_prose_stays_bold_and_a_literal_is_code(self):
        self.assertEqual(md(".B Repeatable:"), "**Repeatable:**")
        self.assertEqual(md(".B SETTINGS FILE"), "**SETTINGS FILE**")
        self.assertEqual(md(".B docker compose"), "`docker compose`")
        self.assertEqual(md(".B CONTAINER_USER"), "`CONTAINER_USER`")

    def test_roff_escapes(self):
        self.assertEqual(md("a \\(em b \\(dqc\\(dq \\-\\-x"), 'a — b "c" --x')

    def test_markup_in_the_text_is_shown_and_not_interpreted(self):
        got = md("Set <vm-count> to 2*3 [see] a_b `x`")
        self.assertIn("&lt;vm-count&gt;", got)
        self.assertIn("2\\*3", got)
        self.assertIn("\\[see\\]", got)
        self.assertIn("\\`x\\`", got)
        # An element name in bold is code, where it needs no escaping.
        self.assertEqual(md(".B <vm\\-count>"), "`<vm-count>`")

    def test_a_font_change_inside_an_argument(self):
        self.assertEqual(md(".BI qm. <sha7>\\fR,"), "`qm.`*&lt;sha7&gt;*,")

    def test_a_line_that_would_start_a_list_or_heading_does_not(self):
        self.assertTrue(md("- not a list").startswith("\\- "))
        self.assertTrue(md("# not a heading").startswith("\\# "))


class Headings(unittest.TestCase):
    """Capitals as the First Letter, where that is possible."""

    def test_title_case(self):
        for given, want in [
                ("Start here", "Start Here"),
                ("A stack of guests", "A Stack of Guests"),
                ("What is not a fleet XML setting", "What is Not a Fleet XML Setting"),
                ("Per-guest settings", "Per-guest Settings"),
                ("Bake and publish settings", "Bake and Publish Settings"),
                ("the first word is capitalised", "The First Word is Capitalised"),
                ("run-vm and gen-vm options", "run-vm and gen-vm Options"),
                ("hipFile fio on NVMe", "hipFile fio on NVMe"),
                ("storage-client-1 to storage-server-1", "storage-client-1 to storage-server-1"),
                ("/opt/rocm/bin", "/opt/rocm/bin"),
                ("Journal errors (this boot)", "Journal Errors (This Boot)")]:
            self.assertEqual(mg.title_case(given), want)

    def test_a_subsection_heading_is_title_cased(self):
        self.assertEqual(md(".SS What is running\nText."), "## What is Running\n\nText.")


class Blocks(unittest.TestCase):
    def test_a_tagged_paragraph_is_a_definition(self):
        got = md(".TP\n.BI \\-\\-vcpus \" N\"\nNumber of virtual CPUs\n(default: 2).")
        self.assertEqual(got, "`--vcpus` *N*\n\n:   Number of virtual CPUs (default: 2).")

    def test_an_indented_paragraph_continues_the_definition(self):
        got = md(".TP\n.B \\-\\-a\nFirst.\n.IP\nSecond.")
        self.assertEqual(got, "`--a`\n\n:   First.\n\n    Second.")

    def test_a_paragraph_break_ends_the_definition(self):
        got = md(".TP\n.B \\-\\-a\nBody.\n.PP\nAfter.")
        self.assertEqual(got, "`--a`\n\n:   Body.\n\nAfter.")

    def test_a_nested_list_sits_inside_its_definition(self):
        got = md(".TP\n.B \\-\\-flavor\nWhich.\n.RS\n.TP\n.B default\nTwo guests.\n"
                 ".RE\n.TP\n.B \\-\\-next\nNext.")
        self.assertEqual(got, "`--flavor`\n\n:   Which.\n\n    `default`\n\n"
                              "    :   Two guests.\n\n`--next`\n\n:   Next.")

    def test_an_example_is_a_code_block_with_nothing_escaped(self):
        got = md("Run:\n.PP\n.RS\n.EX\nqemu\\-tool run\\-vm \\-\\-nvme 2 <x> *\n.EE\n.RE")
        self.assertEqual(got, "Run:\n\n```\nqemu-tool run-vm --nvme 2 <x> *\n```")

    def test_an_example_inside_a_definition_is_indented_with_it(self):
        got = md(".TP\n.B \\-\\-a\nSee:\n.RS\n.nf\none\n two\n.fi\n.RE")
        self.assertIn("    ```\n    one\n     two\n    ```", got)

    def test_a_subsection_is_a_heading(self):
        self.assertEqual(md(".SS Start here\nText."), "## Start Here\n\nText.")

    def test_a_macro_the_converter_does_not_know_is_an_error(self):
        with self.assertRaises(mg.ManError):
            md(".TS\ntable\n.TE")

    def test_an_example_that_is_never_closed_is_an_error(self):
        with self.assertRaises(mg.ManError):
            md(".EX\nnever closed")


class TheManPage(unittest.TestCase):
    """The real page: nothing lost between it and the guide."""

    @classmethod
    def setUpClass(cls):
        cls.text = mg.MAN_PAGE.read_text(encoding="utf-8")
        cls.pages = mg.pages(cls.text)

    def test_every_section_is_a_page_or_is_named_as_left_out(self):
        titles = [t for t, _ in mg.sections(self.text)]
        self.assertEqual(sorted(titles),
                         sorted(list(mg.SECTIONS) + list(mg.PREAMBLE) + list(mg.DROPPED)
                                + list(mg.ELSEWHERE)))
        self.assertEqual(sorted(s for s in self.pages if not s.startswith("flags/")
                                or s == "flags/index"),
                         sorted(s for s, _ in mg.SECTIONS.values()))

    def test_a_new_section_fails_the_build_until_it_has_a_page(self):
        with self.assertRaises(mg.ManError) as caught:
            mg.pages(self.text + "\n.SH NEW THING\nText.\n")
        self.assertIn("NEW THING", str(caught.exception))

    def test_the_navigation_is_the_pages_in_their_groups(self):
        nav = yaml.safe_load((REPO / ".mkdocs.yml").read_text())["nav"]
        guide = next(item["User Guide"] for item in nav
                     if isinstance(item, dict) and "User Guide" in item)
        titles = {slug: title for slug, title in mg.SECTIONS.values()}

        def entry(slug):
            return {titles[slug]: f"guide/{slug}.md"}

        shared = dict(mg.sections(self.text))["SHARED OPTIONS"]
        want = ["guide/index.md"]
        for item in mg.NAV:
            if isinstance(item, str):
                want.append(entry(item))
            elif item[0] == "Flags":
                # The page with every shared flag, then a page a flag.
                want.append({"Flags": ["guide/flags/index.md"] + [
                    {flag: f"guide/flags/{name}.md"}
                    for name, flag, _ in mg.flags(shared)]})
            else:
                # A group's own first page is listed by its path alone.
                want.append({item[0]: [f"guide/{slug}.md" if slug.endswith("/index")
                                       else entry(slug) for slug in item[1]]})
        self.assertEqual(guide, want)

    def test_each_shared_flag_has_a_page_with_its_whole_entry(self):
        shared = dict(mg.sections(self.text))["SHARED OPTIONS"]
        found = mg.flags(shared)
        self.assertGreater(len(found), 8)
        self.assertEqual(len({name for name, _, _ in found}), len(found))
        whole = self.pages["flags/index"]
        for name, flag, _ in found:
            page = self.pages[f"flags/{name}"]
            with self.subTest(flag=flag):
                self.assertIn(f"# `{flag}`", page)
                self.assertIn("[Flags](index.md)", page)
                # The entry on its own page is the entry on the shared page.
                entry_text = page.split("has them all.\n\n", 1)[1].strip()
                self.assertIn(entry_text.replace("](../", "]("), whole.replace("](../", "]("))

    def test_a_flag_inside_a_nested_list_is_not_a_page(self):
        body = [".TP", ".B \\-\\-flavor", "Which.", ".RS", ".TP", ".B \\-\\-inner",
                "Nested.", ".RE", ".TP", ".BI \\-\\-next \" N\"", "Next."]
        self.assertEqual([(n, f) for n, f, _ in mg.flags(body)],
                         [("flavor", "--flavor"), ("next", "--next")])
        self.assertIn(".B \\-\\-inner", mg.flags(body)[0][2])

    def test_a_tag_that_is_not_a_flag_cannot_be_a_flags_page(self):
        with self.assertRaises(mg.ManError):
            mg.flags([".TP", ".B default", "Not a flag."])

    def test_every_page_is_in_the_navigation_once_in_the_tables_order(self):
        flat = [slug for item in mg.NAV
                for slug in ([item] if isinstance(item, str) else item[1])]
        self.assertEqual(["index"] + flat, [slug for slug, _ in mg.SECTIONS.values()])

    def test_commands_is_one_page_a_command_of_the_synopsis(self):
        commands = dict(item for item in mg.NAV if not isinstance(item, str))["Commands"]
        synopsis = dict(mg.sections(self.text))["SYNOPSIS"]
        named = [re.sub(r"[ ,.]", "", line.split(" ", 1)[1]).replace("\\-", "-")
                 for line in synopsis if re.match(r"\.BR? [a-z]", line)]
        self.assertEqual(sorted(commands), sorted(n for n in named if n != "qemu-tool"))

    def test_the_hook_is_loaded_and_definition_lists_are_on(self):
        config = yaml.safe_load((REPO / ".mkdocs.yml").read_text())
        self.assertIn(".mkdocs/man_guide.py", config["hooks"])
        self.assertIn("def_list", config["markdown_extensions"])

    def test_every_option_of_the_man_page_is_in_the_guide(self):
        # An option is a .TP tag that starts with two dashes.
        lines = self.text.splitlines()
        options = {re.sub(r'[" ].*', "", line.split(" ", 1)[1]).replace("\\-", "-")
                   for prev, line in zip(lines, lines[1:])
                   if prev == ".TP" and re.match(r"\.BI? \\-\\-", line)}
        self.assertGreater(len(options), 100)
        everything = "\n".join(self.pages.values())
        missing = sorted(o for o in options if f"`{o}`" not in everything)
        self.assertEqual(missing, [])

    def test_no_roff_is_left_in_a_page(self):
        for slug, text in self.pages.items():
            prose = re.sub(r"```.*?```", "", text, flags=re.S)
            with self.subTest(page=slug):
                self.assertIsNone(re.search(r"^\s*\.[A-Z]{2}\b", prose, re.M))
                self.assertNotIn("\\f", prose)
                self.assertNotIn("\\(", prose)

    def test_a_section_named_in_bold_links_to_its_page(self):
        self.assertIn("[Guest Identification](vm-identification.md)", self.pages["index"])
        # From a page one directory down, the link goes up first.
        self.assertEqual(mg._linker("flags/xml")("See **RUN-VM OPTIONS**."),
                         "See [run-vm](../run-vm.md).")
        self.assertEqual(mg._linker("flags/xml")("See **EXAMPLES**."),
                         "See [Examples](../examples/index.md).")
        self.assertEqual(mg._linker("run-vm")("See **EXAMPLES**."),
                         "See [Examples](examples/index.md).")
        # A page does not link to itself, and a name that is no section is
        # left as it was.
        self.assertEqual(mg._linker("examples/index")("See **EXAMPLES**."),
                         "See **EXAMPLES**.")
        self.assertEqual(mg._linker("run-vm")("The **STACK** column."),
                         "The **STACK** column.")

    def test_the_settings_file_has_no_guide_page_and_links_to_the_reference(self):
        # The site has one page about the settings file: the generated
        # fleet XML reference. The man page's SETTINGS FILE section is not
        # a second one; its name links there, from every depth.
        self.assertNotIn("settings-file", self.pages)
        self.assertTrue((REPO / "docs" / "fleet-xml.md").is_file())
        self.assertIn("[Fleet XML Reference](../../fleet-xml.md)", self.pages["flags/index"])
        self.assertIn("[Fleet XML Reference](../../fleet-xml.md)", self.pages["flags/xml"])
        self.assertIn("[Fleet XML Reference](../fleet-xml.md)", self.pages["index"])
        self.assertNotIn("**SETTINGS FILE**", "".join(self.pages.values()))

    def test_a_page_has_no_reference_style_link_by_accident(self):
        # [a][b] outside code is a cross-reference to mkdocs-autorefs, which
        # warns, and the build is strict.
        for slug, text in self.pages.items():
            prose = re.sub(r"```.*?```|`[^`\n]*`", "", text, flags=re.S)
            with self.subTest(page=slug):
                self.assertIsNone(re.search(r"(?<!\\)\]\[", prose))

    def test_the_site_is_republished_when_the_man_page_changes(self):
        flow = yaml.safe_load((REPO / ".github/workflows/"
                               "qemu-minimal-publish-pages.yml").read_text())
        self.assertIn("qemu/qemu-tool/man/**", flow[True]["push"]["paths"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
