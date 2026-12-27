"""`openssh`: the OpenSSH PROTOCOL files and man pages, pinned and gated, served under `openssh_`.

Stdlib only. `docs/openssh.md` is the description; `catalogue.py` holds the pins and the licence finding,
`readers.py` the text and mdoc readers, `fetcher.py` the verified fetch and `library.py` the gated import.
"""

from __future__ import annotations

from primarysource.openssh.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.openssh")
"""Refs: `openssh:PROTOCOL.certkeys§3`, `openssh:sshd.8§FILES`."""

__all__ = ["COLLECTION", "SPEC"]
