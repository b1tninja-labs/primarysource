"""`fido`: the FIDO Alliance's specifications (CTAP, UAF, U2F, metadata, registries), fetched by the user.

`primarysource fido catalogue` reads the Alliance's download page; `primarysource fido fetch` downloads the HTML
edition of each document named (paced at the site's `Crawl-delay: 10`), pins it by sha256, converts it with
`primarysource.readers.html` and indexes it. The pages stay in the collection's home
(`$PRIMARYSOURCE_FIDO_HOME`): the Alliance permits downloading and copying its specifications for non-commercial
use, not redistribution, so no text is in this repository or an image. The one PDF-only document needs `pypdf`,
which is the `[fido]` extra; everything else is standard library. `docs/fido.md` is the description, with the terms
as read.
"""

from __future__ import annotations

from primarysource.fido.refs import GRAMMAR
from primarysource.model import Unit
from primarysource.registry import Collection

COLLECTION = Collection(
    name="fido",
    title="FIDO Alliance specifications (CTAP, UAF, U2F, metadata, registries), fetched by the user",
    prefix="fido_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.fido.server:server",
    cli="primarysource.fido.cli:main",
)
"""Refs: `fido:ctap-2.2§6.2`, `fido:ctap-2.2#authenticatorMakeCredential`, `fido:ctap§6.2¶3`."""

__all__ = ["COLLECTION"]
