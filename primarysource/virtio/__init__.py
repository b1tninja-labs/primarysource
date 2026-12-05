"""`virtio`: the OASIS Virtual I/O Device (VIRTIO) specification, every published version, and the QEMU vhost-user
protocol documents that go with it, fetched by the user.

`primarysource virtio fetch` downloads the HTML edition of each document named from `docs.oasis-open.org` and
`www.qemu.org` (a pinned address per document, in `catalogue.py`), records its sha256, converts it and indexes it.
The pages stay in the collection's home (`$PRIMARYSOURCE_VIRTIO_HOME`): no text is in this repository or an image.
OASIS's notice allows copying and distributing the specification whole, with the notice, and forbids modifying it;
the QEMU documents are GPL-2.0. `docs/virtio.md` is the description, with the terms as read.

Standard library only, so the `[virtio]` extra is empty: it names the collection.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.virtio.refs import GRAMMAR

COLLECTION = Collection(
    name="virtio",
    title="OASIS VIRTIO specification (1.0 to 1.4) and QEMU vhost-user protocol documents, fetched by the user",
    prefix="virtio_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.virtio.server:server",
    cli="primarysource.virtio.cli:main",
)
"""Refs: `virtio:virtio-1.3§2.7` (split virtqueues), `virtio:virtio§5.2` (the newest approved version imported),
`virtio:vhost-user#message-specification`, `virtio:virtio-1.4§2.7¶2` (its 2nd block)."""

__all__ = ["COLLECTION"]
