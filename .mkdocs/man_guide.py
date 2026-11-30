"""The site's user guide, built from the man page when the site is built.

`qemu/qemu-tool/man/qemu-tool.1` is the one complete description of the
command: every subcommand, every option, the settings file, the environment.
This MkDocs hook turns it into the pages under `guide/`, one for each `.SH`
section, so the guide cannot say something the man page does not. Nothing it
writes is committed, as with the Python API pages.

It converts the man(7) macros that page uses and no others: a macro it does
not know is an error, so a new one is noticed at the next build and not
dropped from the guide in silence. `convert()` and `pages()` are plain
functions with no MkDocs in them; `tests/test_man_guide.py` runs them.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import Path

MAN_PAGE = Path(__file__).resolve().parent.parent / "qemu" / "qemu-tool" / "man" / "qemu-tool.1"

# .SH title -> (page under guide/, the page's title). The order here, with
# NAV below, is the guide's navigation in .mkdocs.yml; a test holds them
# equal.
# A section of the man page that is not here fails the build.
SECTIONS = {
    "DESCRIPTION": ("index", "User Guide"),
    "QUICK-START OPTIONS": ("quick-start", "quick-start"),
    "CHECK OPTIONS": ("check", "check"),
    "GEN-VM OPTIONS": ("gen-vm", "gen-vm"),
    "RUN-VM OPTIONS": ("run-vm", "run-vm"),
    "GEN-COMPOSE OPTIONS": ("gen-compose", "gen-compose"),
    "COMPOSE OPTIONS": ("compose", "compose"),
    "DOWN OPTIONS": ("down", "down"),
    "LIST OPTIONS": ("list", "list"),
    "INSPECT OPTIONS": ("inspect", "inspect"),
    "SSH OPTIONS": ("ssh", "ssh"),
    "QCOW OPTIONS": ("qcow", "qcow"),
    "PUBLISH-QCOW OPTIONS": ("publish-qcow", "publish-qcow"),
    "PUBLISH-QCOW-PRUNE OPTIONS": ("publish-qcow-prune", "publish-qcow-prune"),
    "ERNIC-STATS OPTIONS": ("ernic-stats", "ernic-stats"),
    "FLEET-SCHEMA OPTIONS": ("fleet-schema", "fleet-schema"),
    "MAN OPTIONS": ("man", "man"),
    "SHARED OPTIONS": ("flags/index", "Flags"),
    "EXAMPLES": ("examples/index", "Examples"),
    "ENVIRONMENT": ("environment", "Environment Variables"),
    "FILES": ("files", "Files"),
    "VM IDENTIFICATION": ("vm-identification", "Guest Identification"),
}
# The guide's navigation after its first page, in SECTIONS' order: a page
# on its own, or a named group of pages. Commands holds one page for each
# qemu-tool command, with that command's own flags; Flags holds the flags
# more than one command takes: the SHARED OPTIONS section as one page, and
# after it a page for each of its flags (flags() below), so the sidebar
# lists them. Every page but the first is here once.
NAV = (
    ("Commands", ("quick-start", "check", "gen-vm", "run-vm", "gen-compose",
                  "compose", "down", "list", "inspect", "ssh", "qcow",
                  "publish-qcow", "publish-qcow-prune", "ernic-stats",
                  "fleet-schema", "man")),
    ("Flags", ("flags/index",)),
    # A group of one, its own first page, so that the sidebar shows
    # Examples as it shows Commands and Flags and not as a page among them.
    ("Examples", ("examples/index",)),
    ("Environment and Files", ("environment", "files", "vm-identification")),
)
# Folded into the first page, ahead of DESCRIPTION, or left out.
PREAMBLE = ("NAME", "SYNOPSIS")
DROPPED = ("AUTHOR", "SEE ALSO")
# A section with no guide page because the site has a page of its own for
# the subject: its name in bold links there. The path is from docs/.
ELSEWHERE = {
    "SETTINGS FILE": ("fleet-xml.md", "Fleet XML Reference"),
}

FONT_MACROS = {"B": "B", "I": "I", "BR": "BR", "BI": "BI", "IR": "IR",
               "IB": "IB", "RB": "RB", "RI": "RI"}
ESCAPES = (("\\-", "-"), ("\\(em", "—"), ("\\(dq", '"'), ("\\(aq", "'"),
           ("\\(bu", "•"), ("\\&", ""), ("\\ ", " "), ("\\e", "\\"),
           ("\\\\", "\\"))


# Bold text that is prose and not something to type: "Repeatable:", "Not
# representable", or a section name in capitals such as "SETTINGS FILE".
PROSE = re.compile(r"[A-Z][a-z]|[A-Z][A-Z -]*$")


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


class ManError(ValueError):
    pass


def unescape(text: str) -> str:
    for roff, plain in ESCAPES:
        text = text.replace(roff, plain)
    return text


def md_escape(text: str) -> str:
    """Plain text that Markdown and the page will show as written."""
    text = text.replace("\\", "\\\\")
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([*_`\[\]])", r"\\\1", text)


def split_args(rest: str) -> list:
    """A macro's arguments: words, with "double quotes" keeping spaces."""
    args, i, n = [], 0, len(rest)
    while i < n:
        if rest[i].isspace():
            i += 1
        elif rest[i] == '"':
            j = rest.find('"', i + 1)
            j = n if j < 0 else j
            args.append(rest[i + 1:j])
            i = j + 1
        else:
            j = i
            while j < n and not rest[j].isspace():
                j += 1
            args.append(rest[i:j])
            i = j
    return args


def styled(text: str, font: str) -> str:
    """One run of text in bold, italic or roman, as Markdown.

    Bold in a man page is mostly something typed as written (an option, a
    command, a value), and is shown as code. Bold that reads as prose stays
    bold: a capitalised word or phrase ("Repeatable:"), and a SECTION NAME,
    which pages() turns into a link. The spaces at the ends of a run go
    outside the markers, where Markdown needs them.
    """
    plain = unescape(text)
    core = plain.strip()
    if not core or font == "R":
        return md_escape(plain)
    lead = plain[:len(plain) - len(plain.lstrip())]
    tail = plain[len(plain.rstrip()):]
    if font == "B":
        if PROSE.match(core) or "`" in core:
            body = f"**{md_escape(core)}**"
        else:
            body = f"`{core}`"
    else:
        body = f"*{md_escape(core)}*"
    return lead + body + tail


def inline(text: str) -> str:
    """A text line: its \\fB, \\fI and \\fR font changes, then the escapes."""
    out, font = [], "R"
    for piece in re.split(r"(\\f[BIRP])", text):
        if re.fullmatch(r"\\f[BIRP]", piece):
            font = {"B": "B", "I": "I"}.get(piece[2], "R")
        elif piece:
            out.append(styled(piece, font))
    return "".join(out)


def font_macro(name: str, rest: str) -> str:
    fonts = FONT_MACROS[name]
    args = split_args(rest)
    if len(fonts) == 1:
        return styled(" ".join(args), fonts)
    out = []
    for i, arg in enumerate(args):
        # An argument can itself end in a font change: `<sha7>\fR,`.
        font = fonts[i % 2]
        pieces = re.split(r"(\\f[BIRP])", arg)
        for piece in pieces:
            if re.fullmatch(r"\\f[BIRP]", piece):
                font = {"B": "B", "I": "I"}.get(piece[2], "R")
            elif piece:
                out.append(styled(piece, font))
    return "".join(out)


def _join(parts: list) -> str:
    """The words of a filled paragraph, with one space between lines."""
    text = " ".join(p.strip() for p in parts if p.strip())
    # A line that would start a list, a heading or a quote does not.
    return re.sub(r"^([-+#>]|\d+\.)(\s)", r"\\\1\2", text)


class _Level:
    def __init__(self, indent: str):
        self.indent = indent
        self.in_def = False      # inside the body of a .TP
        self.first = False       # the body's first paragraph is still to come


def convert(lines: list, link=None) -> list:
    """man(7) source lines of one section's body -> Markdown lines."""
    out: list = []
    levels = [_Level("")]
    para: list = []
    code = None            # the lines of an open .EX or .nf block
    want_term = False      # the next line is a .TP's tag

    def here() -> _Level:
        return levels[-1]

    def body_indent() -> str:
        return here().indent + ("    " if here().in_def else "")

    def emit(text_lines: list) -> None:
        level = here()
        if level.in_def and level.first:
            head = level.indent + ":   "
            level.first = False
        else:
            head = body_indent()
        rest = body_indent()
        if out and out[-1] != "":
            out.append("")
        for i, line in enumerate(text_lines):
            out.append(((head if i == 0 else rest) + line).rstrip())
        out.append("")

    def flush() -> None:
        if para:
            text = _join(para)
            para.clear()
            if text:
                emit([link(text) if link else text])

    def term(text: str) -> None:
        level = here()
        if out and out[-1] != "":
            out.append("")
        out.append(level.indent + (link(text) if link else text))
        level.in_def, level.first = True, True

    for raw in lines:
        line = raw.rstrip("\n")
        if code is not None:
            if line.split(" ")[0] in (".EE", ".fi"):
                emit(["```"] + code + ["```"])
                code = None
            elif not line.startswith(".") or line.startswith(".."):
                code.append(unescape(line))
            continue
        if want_term:
            want_term = False
            if line.startswith(".") and line[1:].split(" ")[0] in FONT_MACROS:
                name, _, rest = line[1:].partition(" ")
                term(font_macro(name, rest))
            else:
                term(inline(line))
            continue
        if not line.startswith("."):
            if line.strip():
                para.append(inline(line))
            else:
                flush()
            continue
        name, _, rest = line[1:].partition(" ")
        if name in FONT_MACROS:
            para.append(font_macro(name, rest))
        elif name == "PP":
            flush()
            here().in_def = False
        elif name == "TP":
            flush()
            want_term = True
        elif name == "IP":
            flush()
            tag = split_args(rest)[:1]
            if tag and unescape(tag[0]).strip():
                term(inline(tag[0]))
        elif name == "RS":
            flush()
            levels.append(_Level(body_indent()))
        elif name == "RE":
            flush()
            if len(levels) > 1:
                levels.pop()
        elif name in ("EX", "nf"):
            flush()
            code = []
        elif name in ("EE", "fi"):
            pass
        elif name == "SS":
            flush()
            del levels[1:]
            here().in_def = False
            title = unescape(" ".join(split_args(rest)))
            if out and out[-1] != "":
                out.append("")
            out.extend([f"## {md_escape(title_case(title))}", ""])
        elif name in ("\\\"", "\\\"."):
            pass
        else:
            raise ManError(f"man macro .{name} is not one the guide converts: {line!r}")
    flush()
    if code is not None:
        raise ManError("an example block (.EX or .nf) is never closed")
    while out and out[-1] == "":
        out.pop()
    return out


def sections(text: str) -> list:
    """[(title, body lines)] for each .SH of the man page, in its order."""
    found, title, body = [], None, []
    for line in text.splitlines():
        if line.startswith(".SH"):
            if title is not None:
                found.append((title, body))
            title = unescape(" ".join(split_args(line[3:]))).strip()
            body = []
        elif line.startswith(".TH") or title is None:
            continue
        else:
            body.append(line)
    if title is not None:
        found.append((title, body))
    return found


def flags(body: list) -> list:
    """[(page name, flag, source lines)] for each flag of a section's body.

    A flag is a `.TP` that is not inside an `.RS`. The flag is the first
    word of its tag (`--kvm` of `--kvm | --no-kvm`), and the page is named
    for it without its dashes.
    """
    found, depth, i = [], 0, 0
    while i < len(body):
        line = body[i]
        if line.startswith(".RS"):
            depth += 1
        elif line.startswith(".RE"):
            depth = max(depth - 1, 0)
        elif line.startswith(".TP") and depth == 0 and i + 1 < len(body):
            tag = body[i + 1]
            words = split_args(tag.split(" ", 1)[1]) if tag.startswith(".") else [tag]
            flag = unescape(words[0]).strip() if words else ""
            if not re.fullmatch(r"--?[a-z0-9][a-z0-9-]*", flag):
                raise ManError(f"cannot name a page for the flag {tag!r}")
            found.append((flag.lstrip("-"), flag, [line]))
            i += 1
            continue
        if found:
            found[-1][2].append(line)
        i += 1
    return found


def _linker(current: str):
    """Turn a bold SECTION NAME into a link to the page that covers it.

    `current` is the page being written, as its path under guide/ without
    the suffix (`run-vm`, `flags/xml`). A section's own page is not linked
    to itself.
    """
    here = posixpath.dirname(f"guide/{current}.md")

    def link(text: str) -> str:
        def swap(match: re.Match) -> str:
            name = match.group(1)
            if name in ELSEWHERE:
                path, title = ELSEWHERE[name]
            elif name in SECTIONS and SECTIONS[name][0] != current:
                path, title = f"guide/{SECTIONS[name][0]}.md", SECTIONS[name][1]
            else:
                return match.group(0)
            return f"[{title}]({posixpath.relpath(path, here)})"
        return re.sub(r"\*\*([A-Z][A-Z -]+)\*\*", swap, text)
    return link


def pages(text: str) -> dict:
    """{page name: Markdown} for the whole guide, from the man page's text."""
    by_title = dict(sections(text))
    unknown = [t for t in by_title
               if t not in SECTIONS and t not in PREAMBLE + DROPPED + tuple(ELSEWHERE)]
    if unknown:
        raise ManError(f"man page sections with no guide page: {unknown}; "
                       "add them to SECTIONS in .mkdocs/man_guide.py and to the nav")
    missing = [t for t in SECTIONS if t not in by_title]
    if missing:
        raise ManError(f"guide pages whose man page section is gone: {missing}")
    version = re.search(r'^\.TH \S+ \d+ "[^"]*" "([^"]*)"', text, re.M)
    out = {}
    for title, (slug, heading) in SECTIONS.items():
        md = ["---", f"title: {heading}", "---", ""]
        if slug == "index":
            md += ["# User Guide", ""]
            name = " ".join(inline(l) for l in by_title.get("NAME", []) if l.strip())
            if name:
                md += [name.replace(" - ", ": ", 1) + ".", ""]
            md += ["This guide is the man page, `qemu-tool man`, a section a page"
                   + (f" ({version.group(1)})." if version else "."),
                   "For a first run, start with the README's",
                   "[quick start](https://github.com/sbates130272/qemu-minimal#quick-start);",
                   "the settings file has a reference of its own, the",
                   "[fleet XML reference](../fleet-xml.md).", "",
                   "## Synopsis", ""]
            md += convert(by_title.get("SYNOPSIS", []), _linker(slug))
            md += ["", "## Description", ""]
        else:
            md += [f"# {heading}", ""]
        md += convert(by_title[title], _linker(slug))
        out[slug] = "\n".join(md) + "\n"
    # A page for each shared flag, beside the page that has them all.
    for name, flag, lines in flags(by_title["SHARED OPTIONS"]):
        body = convert(lines, _linker(f"flags/{name}"))
        out[f"flags/{name}"] = "\n".join(
            ["---", f"title: \"{flag}\"", "---", "", f"# `{flag}`", "",
             "One of the flags `run-vm` and `gen-vm` share; [Flags](index.md) has them all.",
             "", *body]) + "\n"
    return out


# ---------------------------------------------------------------- MkDocs

def on_files(files, config):
    """Add the guide's pages to the build. Nothing is written to docs/."""
    from mkdocs.structure.files import File
    for slug, text in pages(MAN_PAGE.read_text(encoding="utf-8")).items():
        files.append(File.generated(config, f"guide/{slug}.md", content=text))
    return files
