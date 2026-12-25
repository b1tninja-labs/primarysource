"""Linux kernel network-driver source and docs: vmxnet3, Hyper-V netvsc and RNDIS, and the Intel e1000/e1000e guides.

`primarysource nicsrc fetch` downloads the files listed in `data/sources.toml` (raw.githubusercontent.com at one
pinned commit of torvalds/linux, and docs.kernel.org), pins each by sha256, cuts the C files into one section per
function, struct, enum, typedef and `#define`, and indexes them into the collection's home
(`$PRIMARYSOURCE_NICSRC_HOME`). No source or document text is in this repository: `primarysource nicsrc list` shows
each file's licence. `docs/nicsrc.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="nicsrc",
    title="Linux kernel NIC and Hyper-V netvsc/RNDIS driver source and docs, fetched by the user",
    prefix="nicsrc_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.nicsrc.server:mcp",
    cli="primarysource.nicsrc.cli:main",
)
"""Refs: `nicsrc:<doc_id>§<name>` (a function, struct, enum, typedef or #define) or `<doc_id>:<first>-<last>`."""

__all__ = ["COLLECTION"]
