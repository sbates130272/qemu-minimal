#!/usr/bin/env python3
"""Write the fleet overlay of the kernel inject lane.

    kernel-inject-overlay.py PLAYBOOK OVERLAY

The kernel is KERNEL_URL, KERNEL_SHA256 and KERNEL_RELEASE from the
environment, which are the workflow's inputs: all three or none. With none
it is the kernel PLAYBOOK pins, read from its golden_kernel_* lines, so the
pin has no second copy in a workflow.

Prints WANT_RELEASE=... and WEAK_FORM=... for $GITHUB_ENV. WEAK_FORM is
"yes" when the kernel is the pinned one, which the published image already
runs: the install then finds nothing to do.
"""

from __future__ import annotations

import os
import re
import sys
from xml.sax.saxutils import escape

PINS = ("release", "url", "sha256")


def pinned(playbook: str) -> dict[str, str]:
    found = {}
    for name in PINS:
        match = re.search(
            rf"^\s+golden_kernel_{name}: &golden_kernel_{name} "
            r"\"?([^\"\s#]+)\"?", playbook, re.M)
        if match is None:
            sys.exit(f"error: the playbook pins no golden_kernel_{name}")
        found[name] = match.group(1)
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        sys.exit(__doc__)
    with open(argv[1], encoding="utf-8") as handle:
        pin = pinned(handle.read())
    given = {name: os.environ.get(f"KERNEL_{name.upper()}", "").strip()
             for name in PINS}
    if not any(given.values()):
        kernel = pin
    elif all(given.values()):
        kernel = given
    else:
        missing = ", ".join(f"kernel-{n}" for n in PINS if not given[n])
        sys.exit("error: name the kernel with all three inputs or with "
                 f"none; missing: {missing}")
    if not re.fullmatch(r"[0-9a-f]{64}", kernel["sha256"]):
        sys.exit("error: kernel-sha256 is not 64 lower-case hex digits")
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z.+~_-]*", kernel["release"]):
        sys.exit("error: kernel-release does not look like a `uname -r`")
    if not kernel["url"].startswith("https://"):
        sys.exit("error: kernel-url is not an https URL")

    with open(argv[2], "w", encoding="utf-8") as handle:
        handle.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            "<!-- Written by qemu-minimal-kernel-inject-test.yml. Not a "
            "settings file anyone runs by hand. -->\n"
            '<fleet xmlns="http://qemu-tool/fleet/1.0">\n'
            "  <vm-count>1</vm-count>\n"
            "  <vm-name-prefix>kinject</vm-name-prefix>\n"
            "  <ernic-tap>false</ernic-tap>\n"
            f"  <bake-kernel-url>{escape(kernel['url'])}</bake-kernel-url>\n"
            f"  <bake-kernel-sha256>{kernel['sha256']}</bake-kernel-sha256>\n"
            f"  <bake-kernel-release>{kernel['release']}"
            "</bake-kernel-release>\n"
            "</fleet>\n")
    print(f"WANT_RELEASE={kernel['release']}")
    print(f"WEAK_FORM={'yes' if kernel == pin else 'no'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
