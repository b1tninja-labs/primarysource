"""What a pkgdocs collection does: import a pinned edition, then docs, outline, read, search, cite, status.

A collection is a `Spec`: its trees (each a pinned source repository, with the files to take from it and a
`build` that turns them into documents), its licence and placement, and the spelling of its document ids. This
module holds the behaviour every one of them shares, so a collection directory is data plus a `build`.

Refs: `[<collection>:]<doc>[@<commit>][§<section>][#<anchor>][¶<n>]`. `§` takes a section id (`5.6.1`), an anchor
(`s-f-Source`), a heading, or a unique part of one; `@<commit>` (four or more hex digits, or a pin's label) picks
an imported edition other than the newest; `¶n` is the nth block of the section.

A read of `§s¶n` starts at block n and runs on through the subsections of `s`, so a count past the section's own
blocks goes on into them, one unit per subsection heading and per block, in reading order. That is what makes a
read's `next:` footer a ref: `§s¶<n>` where the next page starts. Lists (`docs`, `outline`, `search`) take a
0-based `start` and print `next: start=<n>`.
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from primarysource import cursor, settings, terms
from primarysource.budget import page
from primarysource.errors import LibError
from primarysource.fsutil import bulk_lock
from primarysource.home import collection_home
from primarysource.model import Unit, span_hash
from primarysource.pkgdocs import fetch, index, store
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.refs import Ref, RefGrammar
from primarysource.registry import Collection
from primarysource.render import next_start, render

COMMIT_SUFFIX = r"(?:@[0-9A-Za-z][0-9A-Za-z._-]{1,39})?"
DOC_PATTERN = r"[A-Za-z0-9][A-Za-z0-9._/+-]*" + COMMIT_SUFFIX
SECTION_PATTERN = r"[^#¶\n]+?"
_HASH_ESCAPE = "%23"
_BARE = re.compile(r"(?P<section>\d+(?:\.\d+)+)(?:@(?P<commit>[0-9A-Za-z][\w.-]{1,39}))?(?P<para>¶\d+)?")


@dataclass(frozen=True, slots=True)
class Licence:
    """The licence of a collection's text and where it may be placed. `redistribute` is `layer` (may be baked
    into an image), `volume` (user-supplied, never in an image) or `none`. `evidence` names the file in the
    source repository the licence was read from. `attribution` is the credit shown by `status`; `credit` is the
    shorter form a licence that requires attribution (CC-BY-SA) needs in every citation."""

    spdx: str
    redistribute: str
    attribution: str = ""
    evidence: str = ""
    credit: str = ""


@dataclass(frozen=True, slots=True)
class Pin:
    """One edition of a tree: a full commit, a human label (a tag), its date, the `fetch.manifest_digest` of the
    files taken from it, and where to fetch it (the sources are mirrors of each other and must give that digest)."""

    commit: str
    label: str
    date: str
    files_sha256: str | None
    sources: tuple[fetch.Source, ...]
    kind: str = "commit"
    """What `commit` is: `commit` (a git commit) or `sha256` (the sha256 of a release tarball, which is the only
    identifier a source tarball has; the import checks it against the bytes it read)."""
    refspec: str = ""
    """What a reader named to get this edition (`v9.2.0`, `master`); with `ref_kind` (`tag`, `branch`, `commit`) and
    `repository` (the name the source is cited by) it is recorded in the edition and shown in every result, so a
    citation says what it was read from. A branch is resolved to `commit` when it is imported and never re-read."""
    ref_kind: str = ""
    repository: str = ""


@dataclass(frozen=True, slots=True)
class Build:
    """What a tree's `build` returns: the documents, chapter aliases (`5` -> `ch-controlfields`) and counts of the
    files it left out, by reason."""

    docs: tuple[Doc, ...]
    aliases: Mapping[str, str] = field(default_factory=dict)
    skipped: Mapping[str, int] = field(default_factory=dict)
    skipped_files: Mapping[str, Sequence[str]] = field(default_factory=dict)
    """The source paths behind `skipped`, by the same reasons, for a build that can name them. It is recorded in the
    edition (`edition.json`) so `skipped` can list them later without an import."""


@dataclass(frozen=True, slots=True)
class TreeSpec:
    """One pinned repository (or one subtree of it). `pins[0]` is the current edition."""

    name: str
    title: str
    pins: tuple[Pin, ...]
    include: Callable[[str], bool]
    build: Callable[[Mapping[str, bytes], Pin], Build]
    limits: fetch.Limits | None = None
    """Ceilings for a source that is larger than `fetch.Limits()` allows (a compiler's release tarball)."""
    fetch_tar: Callable[[fetch.Opener | None, fetch.Throttle | None], bytes] | None = None
    """For a tree that is not one downloadable archive: fetches its files and returns them packed (`fetch.pack`).
    A pin's `sources` then only says where the files are (and how many leading path components to strip)."""


FetchPin = Callable[
    ["Pin", Callable[[str], bool], "str | None", "fetch.Limits | None", "fetch.Throttle | None"],
    "tuple[fetch.Fetched, dict[str, Any]]",
]


@dataclass(frozen=True, slots=True)
class Spec:
    """Everything that is particular to one collection."""

    name: str
    title: str
    licence: Licence
    trees: tuple[TreeSpec, ...]
    instructions: str
    example_refs: tuple[str, ...] = ()
    resolve_pin: Callable[[str], Pin] | None = None
    """A pin for a version label the catalogue does not list (a git tag), built from the remote and trusted on its
    first import: no digest is known ahead, so the import records the manifest digest and a later import of the same
    commit must match it. A label it cannot resolve is a `LibError`."""
    list_versions: Callable[[], Sequence[tuple[str, str]]] | None = None
    """The `(label, commit)` pairs the source offers, newest first; what `versions` lists beside what is pinned."""
    auto_import: bool = False
    """Import the pinned edition on first use when nothing is installed and the network settings allow it. For a
    collection whose licence asks nothing of the owner (`linuxhv`); the others are imported by `<name> import`."""
    doc_pattern: str = DOC_PATTERN
    """The spelling of a document id in a ref, for a collection whose ids hold more than `DOC_PATTERN` allows
    (`elf(5)`). It must end before the optional `@<commit>`, which this module adds."""
    gated_trees: frozenset[str] = frozenset()
    """Trees whose text carries no licence, or one that needs accepting. Fetching one needs the owner's
    `PRIMARYSOURCE_<NAME>_ACCEPT_TERMS` (`primarysource/terms.py`); the others are fetched without it."""
    publisher: str = ""
    """Whose terms the gated trees' owner accepts, for the error that names the variable."""

    @property
    def terms(self) -> terms.Terms:
        return terms.Terms(self.name, self.publisher or self.title)

    fetch_pin: FetchPin | None = None
    """Fetches a pin's files some other way than a tar archive over HTTPS (`gitfetch.GitSubtree`): called with the
    pin, the tree's `include`, the digest to expect, the limits and a throttle; returns the files and what to add
    to the edition's record (`commit_date`, `fetched_from`, `evidence`). `--archive` still reads a downloaded
    archive."""

    @property
    def prefix(self) -> str:
        return f"{self.name}_"

    @property
    def grammar(self) -> RefGrammar:
        if self.doc_pattern == DOC_PATTERN:
            return RefGrammar(DOC_PATTERN, SECTION_PATTERN)
        return RefGrammar(self.doc_pattern + COMMIT_SUFFIX, SECTION_PATTERN)


@dataclass(frozen=True, slots=True)
class Report:
    """What one tree's import did."""

    tree: str
    commit: str
    label: str
    path: Path
    docs: int
    sections: int
    units: int
    files_sha256: str
    pinned: bool
    skipped: dict[str, int]
    warnings: int
    skipped_files: dict[str, list[str]] = field(default_factory=dict)


def _norm(text: str) -> str:
    return " ".join(text.casefold().split()).rstrip(":.;,")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Library:
    """A collection's installed editions, read through a `Spec`. `home` replaces `$PRIMARYSOURCE_HOME` (tests)."""

    def __init__(
        self,
        spec: Spec,
        home: Path | None = None,
        *,
        opener: fetch.Opener | None = None,
        throttle: fetch.Throttle | None = None,
    ) -> None:
        self.spec = spec
        self._home = home
        self._opener = opener
        """The transport the first-use fetch goes through (a test's fake; None is the real network)."""
        self._throttle = throttle
        self.declined: list[str] = []
        """The gated trees the last `import_edition` left out because the owner's variable was not set."""

    def withheld(self, tree: str | None) -> list[str]:
        """The gated trees among those `tree` selects (all, for None) while the owner's variable is not set."""
        if not self.spec.gated_trees or terms.accepted(self.spec.terms):
            return []
        return [t.name for t in self.spec.trees if tree in (None, t.name) and t.name in self.spec.gated_trees]

    def require_terms(self, tree: str | None) -> None:
        """Refuse before any request when `tree` names a gated tree and the variable is not set; with no tree, the
        gated ones are left for `import_edition` to skip."""
        if tree is not None and self.withheld(tree):
            raise terms.refusal(self.spec.terms, self.base(tree), f"fetching {self.spec.name} {tree}")

    # -- locations -------------------------------------------------------------------------------------------

    def base(self, tree: str) -> Path:
        root = self._home / self.spec.name if self._home is not None else collection_home(self.spec.name)
        return root / tree

    def _import(self) -> str:
        return f"primarysource {self.spec.name} import"

    def _installed(self) -> list[tuple[TreeSpec, store.Edition]]:
        found: list[tuple[TreeSpec, store.Edition]] = []
        for tree in self.spec.trees:
            editions = store.installed(self.base(tree.name))
            default = [e for e in editions if tree.pins and e.commit == tree.pins[0].commit]
            if editions:  # a bare ref reads the default edition when it is imported, else the newest import
                found.append((tree, (default or editions)[0]))
        return found

    def _any_installed(self) -> bool:
        return any(store.installed(self.base(t.name)) for t in self.spec.trees)

    def _first_use(self, token: str | None = None) -> None:
        """Fetch the pinned edition when nothing is installed and the network setting allows it, so that asking for
        something is enough to read it. `token` is the `@commit` of a ref: one no pin covers fetches nothing, since
        the pinned edition would not answer it. Offline or read-only, an unpinned digest, a failed or refused fetch
        and a lost race all leave the "not imported" error to the caller. A gated tree is not fetched until its
        terms variable is set; when only gated trees exist, that refusal is the error."""
        if self._any_installed():
            return
        if not all(tree.pins for tree in self.spec.trees):
            return  # a tree with no pin is fetched by its own import (cfr), which this does not know how to run
        try:
            settings.settings(self.spec.name).require_network(f"the {self.spec.name} source")
        except settings.NetworkDisabled:
            return
        if token is not None:
            want = token.lower()
            if not any(p.commit.startswith(want) or p.label.lower() == want for t in self.spec.trees for p in t.pins):
                return
        withheld = self.withheld(None)
        if len(withheld) == len(self.spec.trees):
            raise terms.refusal(self.spec.terms, self.base(withheld[0]), f"fetching {self.spec.name} {withheld[0]}")
        try:
            with bulk_lock(self.base(""), "import"):
                if not self._any_installed():  # another process may have fetched while the lock was held
                    self.import_edition(opener=self._opener, throttle=self._throttle)
        except LibError:
            return

    def _editions(self) -> list[tuple[TreeSpec, store.Edition]]:
        """The newest installed edition of each tree that has one."""
        found = self._installed()
        if not found:
            if self.spec.auto_import:
                self._import_version(None)
            else:
                self._first_use()
            found = self._installed()
        if not found:
            raise LibError(
                f"{self.spec.title} is not imported (nothing under {self.base('')})",
                f"{self.spec.prefix}status says what is pinned",
                self._import(),
            )
        return found

    def _import_version(self, version: str | None = None) -> bool:
        """Import an edition now: the default (the first use of an `auto_import` collection) or `version`, a label
        the source offers (a ref that names a version not imported yet). False when the network settings forbid it
        or the label is not one the source resolves, so the "not imported" error comes back; a failed fetch is that
        import's own error."""
        config = settings.settings(self.spec.name)
        if config.read_only or config.network == "offline":
            return False
        if version is None:
            with bulk_lock(self.base(""), "import"):
                if not self._any_installed():  # another process may have fetched while the lock was held
                    self.import_edition(opener=self._opener, throttle=self._throttle)
            return True
        try:
            self.import_edition(commit=version, opener=self._opener, throttle=self._throttle)
        except LibError as exc:
            if "is not one pinned edition" in exc.message or "is not a version" in exc.message:
                return False
            raise
        return True

    def _by_commit(self, token: str) -> list[tuple[TreeSpec, store.Edition]]:
        matches = self._matching(token)
        if not matches:
            if self.spec.auto_import and self.spec.resolve_pin is not None:
                fetched = self._import_version(token)
            else:
                self._first_use(token)  # does nothing unless no edition at all is installed
                fetched = True
            if fetched:
                matches = self._matching(token)
        return matches

    def _matching(self, token: str) -> list[tuple[TreeSpec, store.Edition]]:
        want = token.lower()
        matches: list[tuple[TreeSpec, store.Edition]] = []
        for tree in self.spec.trees:
            labels = {p.label.lower(): p.commit for p in tree.pins}
            for edition in store.installed(self.base(tree.name)):
                label = str(edition.record.get("label", "")).lower()
                if edition.commit.startswith(want) or labels.get(want) == edition.commit or label == want:
                    matches.append((tree, edition))
        return matches

    # -- import ----------------------------------------------------------------------------------------------

    def import_edition(
        self,
        tree: str | None = None,
        commit: str | None = None,
        archive: str | None = None,
        *,
        opener: fetch.Opener | None = None,
        throttle: fetch.Throttle | None = None,
        limits: fetch.Limits | None = None,
        allow_unpinned: bool = False,
    ) -> list[Report]:
        """Fetch (or read `archive`, a downloaded copy of) each selected tree at its pinned commit and install it."""
        chosen = [t for t in self.spec.trees if tree in (None, t.name)]
        if not chosen:
            names = ", ".join(t.name for t in self.spec.trees)
            raise LibError(f"no tree named {tree!r} in {self.spec.name} (trees: {names})", "")
        self.require_terms(tree)
        self.declined = self.withheld(tree)
        chosen = [t for t in chosen if t.name not in self.declined]
        if archive is not None and len(chosen) != 1:
            names = ", ".join(t.name for t in self.spec.trees)
            raise LibError("--archive needs --tree, because each tree has its own archive", f"trees: {names}")
        return [self._import_tree(t, commit, archive, opener, throttle, limits, allow_unpinned) for t in chosen]

    def _import_tree(
        self,
        tree: TreeSpec,
        commit: str | None,
        archive: str | None,
        opener: fetch.Opener | None,
        throttle: fetch.Throttle | None,
        limits: fetch.Limits | None,
        allow_unpinned: bool,
    ) -> Report:
        pin = tree.pins[0]
        extra: dict[str, Any] = {}
        dynamic = False
        if commit is not None:
            matches = [p for p in tree.pins if p.commit.startswith(commit.lower()) or p.label == commit]
            if not matches and self.spec.resolve_pin is not None:
                pin = self.spec.resolve_pin(commit)
                dynamic = True
            elif len(matches) != 1:
                have = ", ".join(f"{p.label} ({p.commit[:12]})" for p in tree.pins)
                raise LibError(f"{commit!r} is not one pinned edition of {tree.name} (pinned: {have})", "")
            else:
                pin = matches[0]
        if archive is None:  # a saved archive needs no network; a fetch obeys the settings
            settings.require_network(f"the {self.spec.name} source", self.spec.name)
        expect = pin.files_sha256
        if dynamic:
            # trust on first use: a later import of the same commit must match the digest recorded the first time
            earlier = [e for e in store.installed(self.base(tree.name)) if e.commit == pin.commit]
            expect = (
                str(earlier[0].record["files_sha256"]) if earlier and earlier[0].record.get("files_sha256") else None
            )
        elif expect is None and not allow_unpinned:
            raise LibError(
                f"{tree.name} {pin.label} has no recorded digest",
                "record the digest in the catalogue, or pass --allow-unpinned to trust this one fetch",
            )
        if allow_unpinned:
            expect = None
        if archive is not None:
            first = pin.sources[0]
            source = fetch.Source(archive, first.strip, subdir=first.subdir)
            fetched = fetch.read_local(
                archive, source, include=tree.include, expect=expect, limits=limits or tree.limits
            )
        elif tree.fetch_tar is not None:
            fetched = fetch.read_tree(
                io.BytesIO(tree.fetch_tar(opener, throttle)),
                pin.sources[0],
                include=tree.include,
                expect=expect,
                limits=limits or tree.limits,
            )
        elif self.spec.fetch_pin is not None:
            fetched, extra = self.spec.fetch_pin(pin, tree.include, expect, limits or tree.limits, throttle)
        else:
            fetched = fetch.fetch_tree(
                pin.sources,
                include=tree.include,
                expect=expect,
                limits=limits or tree.limits,
                opener=opener,
                throttle=throttle,
            )
        if pin.kind == "sha256" and expect is not None and fetched.gz_sha256 != pin.commit:
            raise fetch.Refused(
                f"the archive has sha256 {fetched.gz_sha256}, not the {pin.commit} pinned for "
                f"{tree.name} {pin.label}",
                "download the release again from the pinned URL, or check the pin in the catalogue",
            )
        built = tree.build(fetched.files, pin)
        ids = [d.id for d in built.docs]
        if not ids:
            raise LibError(f"nothing in the {tree.name} archive was selected", "the source layout may have changed")
        if len(set(ids)) != len(ids):
            repeated = sorted({i for i in ids if ids.count(i) > 1})[:5]
            raise LibError(
                f"the build produced duplicate document ids: {', '.join(repeated)}", "report the collection"
            )
        skipped_files = {reason: sorted(paths) for reason, paths in built.skipped_files.items() if paths}
        record = {
            "collection": self.spec.name,
            "tree": tree.name,
            "label": pin.label,
            "id_kind": pin.kind,
            "date": pin.date or str(extra.get("commit_date", ""))[:10],
            "url": fetched.url,
            "files_sha256": fetched.files_sha256,
            "tar_sha256": fetched.tar_sha256,
            "gz_sha256": fetched.gz_sha256,
            "pinned": fetched.pinned,
            "archive_members": fetched.members,
            "selected_files": len(fetched.files),
            "selected_bytes": fetched.kept_bytes,
            "skipped": {**fetched.skipped, **dict(built.skipped)},
            "skipped_files": skipped_files,
            "licence": {
                "spdx": self.spec.licence.spdx,
                "redistribute": self.spec.licence.redistribute,
                "attribution": self.spec.licence.attribution,
                "evidence": self.spec.licence.evidence,
            },
            "imported": _now(),
        }
        if pin.repository:
            record.update(
                {
                    "repository": pin.repository,
                    "refspec": pin.refspec,
                    "ref_kind": pin.ref_kind,
                    "resolved": pin.commit,
                }
            )
        record.update(extra)
        path = store.write_edition(self.base(tree.name), pin.commit, record, built.docs, built.aliases)
        sections = sum(len(d.sections) for d in built.docs)
        return Report(
            tree.name,
            pin.commit,
            pin.label,
            path,
            len(built.docs),
            sections,
            sum(len(s.units) for d in built.docs for s in d.sections),
            fetched.files_sha256,
            fetched.pinned,
            {**fetched.skipped, **dict(built.skipped)},
            sum(len(d.warnings) for d in built.docs),
            skipped_files,
        )

    def reindex(self) -> list[str]:
        """Rebuild each imported edition's index from its stored documents, with no request; one line per edition."""
        lines: list[str] = []
        for tree in self.spec.trees:
            for edition in store.installed(self.base(tree.name)):
                docs = [edition.load(doc_id) for doc_id in edition.entries]
                sections = index.build(edition.index_path, docs)
                name = edition.label or edition.commit[:12]
                lines.append(f"{name} {edition.commit[:12]}: {len(docs)} documents, {sections} sections")
        if not lines:
            raise LibError(f"nothing is imported (nothing under {self.base('')})", "", self._import())
        return lines

    # -- ref resolution --------------------------------------------------------------------------------------

    def _parse(self, text: str) -> tuple[Ref, str | None]:
        """(parsed ref, commit token or None). A leading `<collection>:` is accepted and ignored."""
        cleaned = text.strip()
        head = f"{self.spec.name}:"
        if cleaned.lower().startswith(head):
            cleaned = cleaned[len(head) :]
        bare = _BARE.fullmatch(cleaned)
        if bare:  # `5.6.1`, `5.6.1@aceb1daf`, `5.6.1¶2`: a section number with no document
            ref = self.spec.grammar.parse(f"§{bare['section']}{bare['para'] or ''}")
            return ref, bare["commit"]
        ref = self.spec.grammar.parse(cleaned)
        doc, commit = ref.doc, None
        if doc is not None and "@" in doc:
            doc, _, commit = doc.partition("@")
        section = ref.section.replace(_HASH_ESCAPE, "#") if ref.section else ref.section
        return Ref(doc or None, section, ref.para, ref.anchor, ref.lines), commit

    def _find_doc(self, token: str, commit: str | None) -> tuple[TreeSpec, store.Edition, str]:
        pool = self._by_commit(commit) if commit else self._editions()
        if commit and not pool:
            raise LibError(f"no imported edition matches {commit!r}", f"{self.spec.prefix}status lists them")
        for tree, edition in pool:
            if token in edition.entries:
                return tree, edition, token
            if token in edition.aliases:
                return tree, edition, edition.aliases[token]
        lowered = {k.lower(): k for _, e in pool for k in e.entries}
        if token.lower() in lowered:
            for tree, edition in pool:
                if lowered[token.lower()] in edition.entries:
                    return tree, edition, lowered[token.lower()]
        known = sorted({k for _, e in pool for k in e.entries})
        close = get_close_matches(token, known, n=5, cutoff=0.6)
        hint = f"did you mean: {', '.join(close)}" if close else f"{self.spec.prefix}docs lists them"
        raise LibError(f"no document {token!r} in {self.spec.title}", hint)

    def _section(self, doc: Doc, token: str | None, anchor: str | None) -> tuple[Sec, str]:
        """The section a ref names and a warning for the footer (empty when there is none)."""
        if token is None and anchor is None:
            if not doc.sections:
                raise LibError(f"{doc.id} has no sections", "")
            return doc.sections[0], ""
        for key in (token, anchor):
            if not key:
                continue
            found = [s for s in doc.sections if s.id == key] or [s for s in doc.sections if s.anchor == key]
            if not found:
                found = [s for s in doc.sections if s.anchor.lower() == key.lower()]
            if found:
                return found[0], ""
        want = _norm(token or anchor or "")
        exact = [s for s in doc.sections if _norm(s.title) == want]
        if exact:
            return exact[0], (
                f"{len(exact)} sections are titled {token!r}; the first was read" if len(exact) > 1 else ""
            )
        partial = [s for s in doc.sections if want and want in _norm(s.title)]
        if len(partial) > 1:
            starts = [s for s in partial if _norm(s.title).startswith(want)]
            partial = starts if len(starts) == 1 else partial
        if len(partial) == 1:
            return partial[0], ""
        if partial:
            listing = "; ".join(f"{s.id} {s.title}" for s in partial[:8])
            raise LibError(f"{token!r} matches {len(partial)} sections of {doc.id}", f"name one by id: {listing}")
        titles = [s.title for s in doc.sections]
        close = get_close_matches(token or "", titles, n=3, cutoff=0.5)
        hint = f"did you mean: {'; '.join(close)}" if close else f"{self.spec.prefix}outline('{doc.id}') lists them"
        raise LibError(f"no section {token or anchor!r} in {doc.id}", hint)

    def _target(self, text: str, *, subtree: bool = False) -> tuple[store.Edition, Doc, Sec, str, int | None]:
        """The edition, document, section, warning and `¶n` a ref names. `subtree` lets `¶n` count on past the
        section's own blocks into its subsections, as a read does."""
        ref, commit = self._parse(text)
        if ref.lines is not None:
            raise LibError("a line range is not a ref in this collection", "name a section: <doc>§<section>")
        doc_token, section = ref.doc, ref.section
        if doc_token is None:
            if section is None:
                raise LibError(f"not a ref: {text!r}", "expected <doc>§<section>[¶n]")
            # a bare section number: its first component names a chapter alias, as in `5.6.1`
            doc_token = section.split(".")[0]
        elif section is None and ref.anchor is None and doc_token not in self._known_ids(commit) and "." in doc_token:
            doc_token, section = doc_token.split(".")[0], doc_token
        _, edition, doc_id = self._find_doc(doc_token, commit)
        doc = edition.load(doc_id)
        sec, warning = self._section(doc, section, ref.anchor)
        count = len(self._ordered(doc, sec)) - 1 if subtree else len(sec.units)
        if ref.para is not None and not 1 <= ref.para <= count:
            what = "blocks" if count == len(sec.units) else "blocks and headings with its subsections"
            raise LibError(
                f"{doc.id}§{sec.id} has {count} {what}; there is no ¶{ref.para}",
                f"{self.spec.prefix}read('{self._ref(edition, doc, sec)}')",
            )
        return edition, doc, sec, warning, ref.para

    def _known_ids(self, commit: str | None) -> set[str]:
        pool = self._by_commit(commit) if commit else self._editions()
        return {k for _, e in pool for k in (*e.entries, *e.aliases)}

    def _ref(self, edition: store.Edition, doc: Doc, sec: Sec, para: int | None = None) -> str:
        text = f"{self.spec.name}:{doc.id}@{edition.commit[:12]}§{sec.id}"
        return text + (f"¶{para}" if para else "")

    @staticmethod
    def _provenance(edition: store.Edition) -> str:
        """Which repository, ref and full commit an edition was read at; empty for a collection that records none.
        A branch says it moved: the commit is what it was when it was imported."""
        record = edition.record
        repository = str(record.get("repository", ""))
        if not repository:
            return ""
        kind, name = str(record.get("ref_kind", "")), str(record.get("refspec", ""))
        commit = str(record.get("resolved") or edition.commit)
        if kind in ("", "commit"):
            return f"{repository} commit {commit}"
        text = f"{repository} {kind} {name} = {commit}"
        if kind == "branch":
            text += f" (a moving ref, resolved when imported {str(record.get('imported', ''))[:10]})"
        return text

    def _citation(self, edition: store.Edition, doc: Doc, sec: Sec, para: int | None) -> str:
        source = doc.meta.get("path", "")
        label = f" {edition.label}" if edition.label else ""
        tree = str(edition.record.get("tree", ""))
        lic = self.spec.licence
        parts = [
            f'{doc.title}, "{sec.title}" §{sec.id}' + (f" ¶{para}" if para else ""),
            f"{self.spec.title} ({tree}{label}, {edition.record.get('id_kind', 'commit')} {edition.commit[:12]})",
        ]
        if source:
            parts.append(source)
        parts.append(f"licence {doc.meta.get('licence') or lic.spdx}" + (f" ({lic.credit})" if lic.credit else ""))
        if self._provenance(edition):
            parts.append(self._provenance(edition))
        return self._ref(edition, doc, sec, para) + " -- " + "; ".join(parts)

    # -- the tools -------------------------------------------------------------------------------------------

    @staticmethod
    def _ordered(doc: Doc, sec: Sec) -> list[str]:
        """The units a read of `sec` pages through: its heading, its blocks, then each subsection's heading and
        blocks. `¶n` is `ordered[n]`, so the section's own `¶n` keeps its meaning."""
        ordered: list[str] = []
        inside = False
        for candidate in doc.sections:
            if candidate is sec:
                inside = True
            elif inside and candidate.depth <= sec.depth:
                break
            if inside:
                ordered.append("#" * min(candidate.depth, 6) + f" {candidate.id} {candidate.title}")
                ordered.extend(candidate.units)
        return ordered

    def _editions_provenance(self) -> str:
        """`_provenance` of the edition(s) a list reads, `; `-joined, for the `status:` line of docs and search."""
        seen: list[str] = []
        for _, edition in self._editions():
            text = self._provenance(edition)
            if text and text not in seen:
                seen.append(text)
        return "; ".join(seen)

    def docs(self, prefix: str = "", limit: int = 200, start: int = 0) -> str:
        """One line per document: `<id>  <title>`, optionally those whose id starts with `prefix`."""
        rows: list[str] = []
        for _, edition in self._editions():
            rows.extend(f"{e.id}  {e.title}" for e in edition.entries.values() if e.id.startswith(prefix))
        if not rows:
            return f"no documents with an id starting {prefix!r}\n" if prefix else "no documents\n"
        chosen, nxt = cursor.window(rows, start, limit)
        return render(
            "\n".join(chosen), {"status": self._editions_provenance(), "unit": f"{len(rows)} documents", "next": nxt}
        )

    def outline(self, ref: str, start: int = 0, max_tokens: int = 4000) -> str:
        """A document's sections, each with the ref that reads it. `ref` names a document (`gitformat-pack`)."""
        parsed, commit = self._parse(ref)
        token = parsed.doc or (parsed.section or "").split(".")[0]
        if not token:
            raise LibError(f"not a document: {ref!r}", f"primarysource {self.spec.name} docs")
        _, edition, doc_id = self._find_doc(token, commit)
        doc = edition.load(doc_id)
        lines = [
            f"{'  ' * (s.depth - 1)}{s.id}  {s.title}  [{len(s.units)}]  {self._ref(edition, doc, s)}"
            for s in doc.sections
        ]
        if start < 0:
            raise LibError(f"start is a 0-based offset, not {start}", "pass the start= value of the last next: line")
        taken = page(lines, start + 1, max_tokens)
        footer: dict[str, str] = {"cite": self._citation(edition, doc, doc.sections[0], None)} if doc.sections else {}
        footer["status"] = self._provenance(edition)
        footer["unit"] = "block (the [n] after a title counts them)"
        footer["next"] = next_start(None if taken.next_start is None else taken.next_start - 1)
        if doc.warnings:
            footer["warning"] = "; ".join(doc.warnings)
        return render(f"{doc.title}\n" + "\n".join(taken.units), footer)

    def read(self, ref: str, max_tokens: int = 2000) -> str:
        """The text of a section, its subsections included, cut at block boundaries: from its heading, or from block
        n with `¶n`. The `next:` footer is the ref that reads the next page."""
        edition, doc, sec, warning, para = self._target(ref, subtree=True)
        if max_tokens < 1:
            raise LibError("max_tokens must be positive", "")
        taken = page(self._ordered(doc, sec), (para or 0) + 1, max_tokens)
        body = "\n\n".join(taken.units)
        one = para if para is not None and len(taken.units) == 1 and para <= len(sec.units) else None
        footer = {
            "cite": self._citation(edition, doc, sec, one),
            "status": self._provenance(edition),
            "unit": "block (¶n counts the blocks of one section, then on through its subsections)",
            "span": span_hash(body),
            "next": "" if taken.next_start is None else self._ref(edition, doc, sec, taken.next_start - 1),
        }
        notes = [w for w in (warning, *doc.warnings) if w]
        if notes:
            footer["warning"] = "; ".join(notes)
        return render(body, footer)

    def cite(self, ref: str) -> str:
        """The citation for a ref, with the hash of the exact text cited, and nothing else."""
        edition, doc, sec, _, para = self._target(ref)
        text = sec.units[para - 1] if para else "\n\n".join(sec.units)
        return render(
            self._citation(edition, doc, sec, para),
            {"status": self._provenance(edition), "span": span_hash(text)},
        )

    def search(self, query: str, limit: int = 10, start: int = 0, doc_prefix: str = "") -> str:
        """Sections matching the words of `query`, best first, one line each with the ref that reads it."""
        if start < 0 or limit < 1:
            raise LibError(f"start is a 0-based offset and limit positive (got {start}, {limit})", "")
        # Each edition has its own index, and scores from two indexes do not compare: the editions take turns, each
        # in its own order. As within one index, partial matches count only when no edition has every word.
        ranked: list[tuple[bool, int, float, str]] = []
        for _, edition in self._editions():
            hits, was_relaxed = index.search(
                edition.index_path, query, limit=start + limit + 1, doc_prefix=doc_prefix
            )
            for rank, hit in enumerate(hits):
                doc = edition.entries[hit.doc]
                ref = f"{self.spec.name}:{hit.doc}@{edition.commit[:12]}§{hit.section}"
                ranked.append((was_relaxed, rank, -hit.score, f"{ref}: {doc.title} / {hit.title} -- {hit.snippet}"))
        relaxed = all(row[0] for row in ranked)
        lines = [row[3] for row in sorted(ranked, key=lambda row: row[:3]) if row[0] == relaxed]
        window, nxt = cursor.window(lines, start, limit)
        if not window:
            return render("no sections matched", {})
        footer: dict[str, str] = {"status": self._editions_provenance(), "next": nxt}
        if relaxed:
            footer["relaxed"] = "no section had every word; these have some of them"
        return render("\n".join(window), footer)

    @staticmethod
    def _accounting(edition: store.Edition) -> str:
        """`4,026 documents from 4,518 selected files; 492 skipped (reason: n, ...)`, from the edition's record."""
        record = edition.record
        files: dict[str, list[str]] = record.get("skipped_files") or {}
        count = sum(len(paths) for paths in files.values())
        text = f"{record.get('docs', '?')} documents from {record.get('selected_files', '?')} selected files"
        if not files:
            return text + "; none skipped" if "skipped_files" in record else text + "; skips were not recorded"
        reasons = ", ".join(f"{reason}: {len(paths)}" for reason, paths in sorted(files.items()))
        return f"{text}; {count} skipped ({reasons})"

    def skipped(self, reason: str = "", limit: int = 200, start: int = 0, commit: str | None = None) -> str:
        """The selected files an import left out: one line `<path>  <reason>` each, from the edition's record (no
        import, no network). `reason` keeps those whose reason contains it; `commit` names an edition (a label or a
        commit prefix), else the default or newest."""
        pool = self._by_commit(commit) if commit else self._editions()
        if commit and not pool:
            raise LibError(f"no imported edition matches {commit!r}", f"{self.spec.prefix}status lists them")
        rows: list[str] = []
        summary: list[str] = []
        for tree, edition in pool:
            summary.append(f"{tree.name} {edition.label or edition.commit[:12]}: {self._accounting(edition)}")
            files: dict[str, list[str]] = edition.record.get("skipped_files") or {}
            for why, paths in sorted(files.items()):
                if reason.lower() in why.lower():
                    rows.extend(f"{path}  {why}" for path in paths)
        if not rows:
            body = "\n".join(summary)
            return render(body + ("\nno skipped file matched that reason" if reason else "\nno skipped files"), {})
        chosen, nxt = cursor.window(rows, start, limit)
        return render("\n".join([*summary, *chosen]), {"unit": f"{len(rows)} skipped files", "next": nxt})

    def versions(self, prefix: str = "", limit: int = 40) -> str:
        """The versions of this collection: those the catalogue pins, those imported on request (a tag the source
        offers), and, where the source can list them, the newest the source offers. `prefix` narrows by label."""
        lines = [self.spec.title]
        for tree in self.spec.trees:
            have = {e.commit: e for e in store.installed(self.base(tree.name))}
            lines.append(f"tree {tree.name}: default {tree.pins[0].label}" if tree.pins else f"tree {tree.name}")
            shown: set[str] = set()
            for position, pin in enumerate(tree.pins):
                got = have.get(pin.commit)
                shown.add(pin.commit)
                state = f"imported {got.record.get('imported', '')}" if got else "not imported"
                digest = "digest pinned" if pin.files_sha256 else "digest recorded on first import"
                lines.append(
                    f"  {pin.label} {pin.commit[:12]} {pin.date}: {state}; {digest}"
                    + (" [default]" if position == 0 else "")
                )
                if got:
                    lines.append(f"    {self._accounting(got)}")
            for commit, edition in have.items():
                if commit not in shown:
                    shown.add(commit)
                    label = edition.record.get("label", "")
                    lines.append(
                        f"  {label} {commit[:12]}: imported {edition.record.get('imported', '')}; digest recorded"
                    )
                    lines.append(f"    {self._accounting(edition)}")
            if self.spec.list_versions is not None:
                try:
                    offered = [(label, c) for label, c in self.spec.list_versions() if label.startswith(prefix)]
                except LibError as exc:
                    lines.append(f"  the source's version list is unavailable: {exc.message}")
                    offered = []
                if offered:
                    cut = f", first {limit}" if len(offered) > limit else ""
                    lines.append(f"  offered by the source ({len(offered)}{cut}):")
                    for label, commit in offered[:limit]:
                        mark = "imported" if commit in have else "not imported"
                        lines.append(f"    {label} {commit[:12]}: {mark}")
                    lines.append(
                        f"  read `{self.spec.name}:<doc>@<label>§...` or `import --commit <label>` to import one"
                    )
        return "\n".join(lines) + "\n"

    def status(self) -> str:
        """What is pinned, what is imported, and the licence."""
        lic = self.spec.licence
        lines = [
            f"{self.spec.title}",
            f"licence: {lic.spdx} ({lic.redistribute}){'; ' + lic.attribution if lic.attribution else ''}",
        ]
        for tree in self.spec.trees:
            have = {e.commit: e for e in store.installed(self.base(tree.name))}
            lines.append(f"tree {tree.name}: {tree.title}")
            for pin in tree.pins:
                got = have.get(pin.commit)
                state = (
                    f"imported {got.record.get('imported', '')} ({got.record.get('docs', '?')} documents)"
                    if got
                    else "not imported"
                )
                lines.append(f"  {pin.label} {pin.commit[:12]} {pin.date}: {state}")
                if got:
                    lines.append(f"    {self._accounting(got)}")
            others = [c[:12] for c in have if c not in {p.commit for p in tree.pins}]
            if others:
                lines.append(f"  other imported commits: {', '.join(others)}")
        return "\n".join(lines) + "\n"


def pin_files(*names: str) -> Callable[[str], bool]:
    """An `include` that accepts exactly these paths."""
    wanted = frozenset(names)
    return lambda path: path in wanted


def matching(pattern: str) -> Callable[[str], bool]:
    """An `include` that accepts paths matching the regular expression `pattern` (fully)."""
    compiled = re.compile(pattern)
    return lambda path: compiled.fullmatch(path) is not None


def parse_docs(
    files: Mapping[str, bytes], reader: Callable[[bytes, str], Doc], ids: Sequence[tuple[str, str]]
) -> list[Doc]:
    """Read `(path, doc id)` pairs with `reader`, recording the source path in each document's meta."""
    return [reader(files[path], doc_id).with_meta(path=path) for path, doc_id in ids if path in files]


def make_collection(spec: Spec, package: str) -> Collection:
    """The registry entry for `spec`, whose `server` and `cli` targets live in `package` (`server.py`, `cli.py`)."""
    return Collection(
        name=spec.name,
        title=spec.title,
        prefix=spec.prefix,
        unit=Unit.BLOCK,
        grammar=spec.grammar,
        server=f"{package}.server:server",
        cli=f"{package}.cli:main",
    )
