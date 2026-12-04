#!/usr/bin/env python3
"""Write the fleet overlay of the kernel inject lane.

    kernel-inject-overlay.py PINNED OVERLAY

The kernel is KERNEL_URL, KERNEL_SHA256 and KERNEL_RELEASE from the
environment, which are the workflow's inputs: all three or none. With none
it is the kernel PINNED names, the settings file of the rocm-golden-dma-buf
image (qemu/bake/rocm-golden-dma-buf.xml): its <bake-kernel-ref> and
<bake-kernel-release>, so the pin has no second copy in a workflow. That
kernel is an OCI artifact, which quick-start pulls with oras.

Prints WANT_RELEASE=... and WEAK_FORM=... for $GITHUB_ENV. WEAK_FORM is
always "no": the published rocm-golden image boots the mainline build, so
either kernel is one it does not have and the install has work to do.
"""

from __future__ import annotations

import os
import re
import sys
from xml.sax.saxutils import escape

INPUTS = ("release", "url", "sha256")
REF = re.compile(r"[a-z0-9][a-z0-9.:/_-]*@sha256:[0-9a-f]{64}")
RELEASE = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+~_-]*")


def pinned(settings: str) -> dict[str, str]:
    found = {}
    for name in ("ref", "release"):
        match = re.search(
            rf"<bake-kernel-{name}>\s*([^<\s]+)\s*</bake-kernel-{name}>",
            settings)
        if match is None:
            sys.exit(f"error: the settings file names no <bake-kernel-{name}>")
        found[name] = match.group(1)
    if not REF.fullmatch(found["ref"]):
        sys.exit("error: <bake-kernel-ref> is not an artifact named by its "
                 "sha256 digest")
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        sys.exit(__doc__)
    with open(argv[1], encoding="utf-8") as handle:
        pin = pinned(handle.read())
    given = {name: os.environ.get(f"KERNEL_{name.upper()}", "").strip()
             for name in INPUTS}
    if not any(given.values()):
        kernel = pin
        source = f"  <bake-kernel-ref>{escape(pin['ref'])}</bake-kernel-ref>\n"
    elif all(given.values()):
        kernel = given
        if not re.fullmatch(r"[0-9a-f]{64}", kernel["sha256"]):
            sys.exit("error: kernel-sha256 is not 64 lower-case hex digits")
        if not kernel["url"].startswith("https://"):
            sys.exit("error: kernel-url is not an https URL")
        source = (
            f"  <bake-kernel-url>{escape(kernel['url'])}</bake-kernel-url>\n"
            f"  <bake-kernel-sha256>{kernel['sha256']}</bake-kernel-sha256>\n")
    else:
        missing = ", ".join(f"kernel-{n}" for n in INPUTS if not given[n])
        sys.exit("error: name the kernel with all three inputs or with "
                 f"none; missing: {missing}")
    if not RELEASE.fullmatch(kernel["release"]):
        sys.exit("error: kernel-release does not look like a `uname -r`")

    with open(argv[2], "w", encoding="utf-8") as handle:
        handle.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            "<!-- Written by qemu-minimal-kernel-inject-test.yml. Not a "
            "settings file anyone runs by hand. -->\n"
            '<fleet xmlns="http://qemu-tool/fleet/1.0">\n'
            "  <vm-count>1</vm-count>\n"
            "  <vm-name-prefix>kinject</vm-name-prefix>\n"
            "  <ernic-tap>false</ernic-tap>\n"
            + source +
            f"  <bake-kernel-release>{kernel['release']}"
            "</bake-kernel-release>\n"
            "</fleet>\n")
    print(f"WANT_RELEASE={kernel['release']}")
    print("WEAK_FORM=no")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
