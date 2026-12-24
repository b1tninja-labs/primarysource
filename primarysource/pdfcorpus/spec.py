"""What a fetched-document collection tells the shared skeleton about itself."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from primarysource import index
from primarysource.pdfcorpus.models import Document
from primarysource.terms import Terms


@dataclass(frozen=True)
class CorpusSpec:
    """One collection's names and hooks.

    `env_var` overrides the corpus directory (the old `NISTLIB_CORPUS`), else `default_dir()` gives it.
    `read_defaults(root)` returns `{publication name: doc_id}` for bare names with no revision, and `alias(key)`
    turns a normalised reference into such a name (NIST: "nist sp 800-53" -> "800-53"). `standing(document,
    defaults)` is the warning line when this document is not the current text of its publication. All three are
    optional. `provenance(document)` names the file a citation quotes; when it gives text, `cite` and a read's
    `cite:` line end with it in parentheses. `flags(document, lines, first)` is a warning about the text a read is
    about to show (`lines`, the first of them numbered `first`); the text itself is served unchanged.

    `fetch_command` and `index_command` are what a human runs when the corpus or its search index is missing or
    stale; they become an error's `action:` line. With no `index_command` the fetch command is named, since a fetch
    also builds the index.
    """

    name: str
    server_name: str
    env_var: str
    fetch_command: str
    default_dir: Callable[[], Path]
    instructions: str
    cite_example: str
    read_defaults: Callable[[Path], Mapping[str, str]] | None = None
    alias: Callable[[str], str] | None = None
    standing: Callable[[Document, Mapping[str, str]], str] | None = None
    index_command: str = ""
    provenance: Callable[[Document], str] | None = None
    autofetch: Callable[[], None] | None = None
    """Called when the corpus index is missing, before the error: a collection whose documents need no acceptance
    fetches them here (`refdocs.autofetch`). It does nothing when the network is off, so the error still comes."""
    ref_prefix: str = ""
    """A prefix a ref may carry and the tools drop (`gm:` in `gm:mode6-can§01-02`); empty for none."""
    blend_search: bool = False
    """Rank a section that holds only some of the query's words by the share it holds, instead of only when no
    section holds them all (`index.Ranking.blend`): for a collection whose questions are several identifiers long."""
    rank_adjust: Callable[[index.Hit, str], float] | None = None
    """A factor for each hit's score given the raw query (`index.RankAdjust`), applied after the shared demotion of
    superseded and back-matter sections: for a collection whose sections are named by something the words of a
    question rarely carry (SMBIOS `Type 0`, which every structure's table repeats in its own number)."""
    also: str = ""
    """Another collection whose hits `search` shows beneath its own on the first page (`primarysource.related`):
    `redfish` for a collection whose questions are often answered by a Redfish schema or registry."""
    superseded_weight: float = 0.6
    """What a section of a superseded document scores, as a share of what it would (a collection holding old
    editions beside the current one sets it lower)."""
    flags: Callable[[Document, Sequence[str], int], str] | None = None
    terms: Terms | None = None
    """The terms-acknowledgement gate (`primarysource.terms`) when the publisher's terms are the owner's to accept:
    an import refuses without the owner's variable and records the acknowledgement in `install.json`, and loading the
    corpus (so every read and the index rebuild) needs the variable and a record for each document."""
    network: bool = False
    """A fetch honours the network settings (`PRIMARYSOURCE_<NAME>_NETWORK`, `..._READONLY`): offline or read-only
    never downloads, whatever the command line says. Off for the collections that predate the setting."""
    pinned_refs: bool = False
    """Whether a ref may pin the PDF, `<doc_id>@<sha256 prefix>§<section>`, and `cite` gives such a ref."""

    def corpus_dir(self) -> Path:
        env = os.environ.get(self.env_var)
        return Path(env) if env else self.default_dir()
