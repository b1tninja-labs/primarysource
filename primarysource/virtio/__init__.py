"""`virtio`: the OASIS Virtual I/O Device (VIRTIO) specification, every published version, and the documents that go
with it (QEMU's vhost-user protocols, virtio balloon statistics and PCI IDs, the virtio-fs design), fetched by the
user.

`primarysource virtio fetch` downloads the HTML edition of each document named from `docs.oasis-open.org`,
`www.qemu.org` and `virtio-fs.gitlab.io` (a pinned address per document, in `catalogue.py`), records its sha256,
converts it and indexes it. The pages stay in the collection's home (`$PRIMARYSOURCE_VIRTIO_HOME`): no text is in
this repository or an image. OASIS's notice allows copying and distributing the specification whole, with the
notice, and forbids modifying it; the QEMU documents are GPL-2.0 and the virtio-fs pages CC BY-SA 4.0.
`docs/virtio.md` is the description, with the terms as read.

Standard library only, so the `[virtio]` extra is empty: it names the collection.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.virtio.refs import GRAMMAR

COLLECTION = Collection(
    name="virtio",
    title="OASIS VIRTIO specification (1.0 to 1.4), vhost-user and virtio-fs design documents, fetched on first use",
    prefix="virtio_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.virtio.server:server",
    cli="primarysource.virtio.cli:main",
)
"""Refs: `virtio:virtio-1.4§2.7` (split virtqueues), `virtio:virtio§5.2` (the newest approved version imported),
`virtio:vhost-user#message-specification`, `virtio:virtio-1.4§2.7¶2` (its 2nd block), `virtio:virtio-1.4#<label>`
and `virtio:virtio-1.4#x1-350007` (the target of an in-text link)."""

__all__ = ["COLLECTION"]
