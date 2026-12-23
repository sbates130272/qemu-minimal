"""The published qcow2 artifact's format, shared by the puller and the pusher.

gen_vm pulls it (--backing-image) and publish_qcow pushes it. Both read the
names from here so that neither can drift from the other.

The main artifact is one zstd layer holding a standalone qcow2. A referrer
attached to it carries vm-info.json and the guest keypair, so a consumer can
fetch credentials without pulling the disk.
"""

from __future__ import annotations

import re

# The tags an image is published under. The dated one, <YYYYMMDD>.g<sha7>, is
# the day of the publish and the qemu-minimal commit the guest was baked from;
# it is the one a fleet pins. "latest" and qm.<sha7> are moved onto each new
# publish. publish-qcow-prune deletes only the dated shape, and gen-compose
# accepts only that shape from a published <backing-ref>, so both read it
# from here. [0-9], not \d, which also matches other scripts' digits.
#
# One repository may hold several images, so each of the three may carry the
# image's name in front: rocm-golden-20261210.gabc1234, rocm-golden-latest,
# rocm-golden-dma-buf-qm.abc1234. A tag with no name is the form of a
# repository that holds one image, which is what qemu-tool-rocm-golden was.
VM_IMAGE_NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_NAMED = rf"(?:(?P<image>{VM_IMAGE_NAME})-)?"
VM_DATED_TAG = re.compile(_NAMED + r"[0-9]{8}\.g(?P<sha>[0-9a-f]{7})")
VM_COMMIT_TAG = re.compile(_NAMED + r"qm\.[0-9a-f]{7}")
VM_LATEST_TAG = re.compile(_NAMED + r"latest")


def tag_image(tag: str) -> str | None:
    """The image a published tag names: "" for a tag with no name in front.

    None for a tag that is none of the three published shapes.
    """
    for shape in (VM_DATED_TAG, VM_COMMIT_TAG, VM_LATEST_TAG):
        found = shape.fullmatch(tag)
        if found:
            return found.group("image") or ""
    return None


def image_tags(image: str, date: str, sha7: str) -> list[str]:
    """The three tags of one publish of *image*, the dated one first.

    The order matters to publish-qcow: the keypair referrer attaches to the
    first tag. An empty *image* gives the tags with no name in front.
    """
    front = f"{image}-" if image else ""
    tags = [f"{front}{date}.g{sha7}", f"{front}latest", f"{front}qm.{sha7}"]
    for tag, shape in zip(tags, (VM_DATED_TAG, VM_LATEST_TAG, VM_COMMIT_TAG)):
        if not shape.fullmatch(tag):
            raise ValueError(f"{tag!r} is not a tag publish-qcow pushes: the "
                             "image name is lower-case letters, digits and "
                             "single hyphens, the date eight digits and the "
                             "commit seven hex digits")
    return tags

VM_ARTIFACT_TYPE = "application/vnd.batesste.vm-image.v1"
VM_LAYER_MEDIA_TYPE = "application/vnd.batesste.vm-image.layer.v1+zstd"
VM_INFO_ARTIFACT_TYPE = "application/vnd.batesste.vm-info.v1"
VM_SSH_KEY_MEDIA_TYPE = "application/vnd.batesste.vm-ssh-key.v1"

# What consumers of vm-info.json branch on. Keys are only ever added.
VM_INFO_SCHEMA_VERSION = 9

# The referrer holds exactly these three files. gen_vm takes the private key
# as the first file that is not .pub, not .json and not empty, so a fourth
# file could be mistaken for it.
VM_INFO_NAME = "vm-info.json"
VM_KEY_NAME = "id_rsa"
VM_PUB_NAME = "id_rsa.pub"
