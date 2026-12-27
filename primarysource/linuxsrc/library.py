"""What the `linuxsrc` collection does: fetch named files, index them, then read, outline, search and cite them.

A file of the kernel is addressed by repository, refspec and path, cut into sections by `csections`:

    linuxsrc:drivers/video/fbdev/hyperv_fb.c@v6.6§synthvid_send_situ
    linuxsrc:stable//drivers/hid/hid-hyperv.c@linux-6.6.y§mousevsc_on_receive¶3
    linuxsrc:drivers/input/serio/i8042.c@<40 hex digits>:100-140

**What is fetched, and when.** Fifty-six paths are pinned in `data/sources.toml`. A ref that names one of
them at a tag imports it on first use (a tag does not move), when the network setting allows. Every other path, and
any branch or commit, is fetched only by `primarysource linuxsrc fetch <path>[@<refspec>]`, run by a person; no
read, search or list ever requests anything else, and nothing is crawled.

**What a citation pins.** A tag or branch is resolved to a commit when it is fetched, and the commit is recorded and
printed in the `status:` and `cite:` lines of every result. A ref a result prints (`next:`, a search hit, a cite)
names the commit, so it reads the same bytes later; `@master` reads whatever commit `master` was when it was last
fetched.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from difflib import get_close_matches
from pathlib import Path

from primarysource import cursor, gitrefs, index, settings
from primarysource.budget import page
from primarysource.errors import LibError
from primarysource.fsutil import sha256
from primarysource.home import collection_home
from primarysource.linuxsrc import gitobjects
from primarysource.linuxsrc.csections import CSection, cut
from primarysource.linuxsrc.manifest import SOURCES, Manifest, Repo, load
from primarysource.linuxsrc.refs import Target, format_target, is_commit, parse_target
from primarysource.linuxsrc.store import Edition, Home, StoredFile, slug
from primarysource.model import Document, Section, Unit, span_hash
from primarysource.pkgdocs import fetch
from primarysource.render import render

NAME = "linuxsrc"
REBUILD = "primarysource linuxsrc index"
RANKING = index.Ranking(doc_title=0.0, title=8.0, body=1.0, snippet_marks=("[", "]", " ... "))
CHUNK_LINES = 40
_SPDX = re.compile(r"SPDX-License-Identifier:\s*([^\n]+)")
_TAIL = re.compile(r"\s*(\*/|-->)\s*$")
_HEXPREFIX = re.compile(r"[0-9a-f]{4,39}")
_TAG = re.compile(r"v\d+\.\d+(?:\.\d+)?(?:-rc\d+)?")
NO_TAG = "none stated in the file head (the kernel's COPYING applies)"


def licence_of(text: str, none: str = NO_TAG) -> str:
    """The SPDX expression the file's head states, else `none`, the words saying it states none."""
    found = _SPDX.search(text[:4000])
    return _TAIL.sub("", found.group(1)).strip() if found else none


_WORDS = re.compile(r"[\s*/#;]+")
_GNU = re.compile(
    r"gnu (?P<kind>lesser |library )?(?:general public license|gpl)\W+(?:as published by the free software "
    r"foundation\W+)?(?:either )?version (?P<version>\d(?:\.\d)?)\b(?P<tail>.{0,100})",
    re.I,
)
_LATER = re.compile(r"\bor (?:\(at your option\) )?(?:any )?later", re.I)
_MIT = re.compile(r"permission is hereby granted, free of charge, to any person obtaining a copy", re.I)
_BSD = re.compile(r"redistribution and use in source and binary forms.*neither the name of", re.I)
HEAD_BYTES = 6000


def licence_wording(text: str) -> str:
    """The licence the wording in a file's head states (`MIT (header wording, no SPDX tag)`), or '' when it states
    none that is recognised. The first notice found decides."""
    head = _WORDS.sub(" ", text[:HEAD_BYTES])
    name = ""
    found = _GNU.search(head)
    if found:
        base = "LGPL" if found["kind"] else "GPL"
        version = found["version"] if "." in found["version"] else found["version"] + ".0"
        name = f"{base}-{version}-{'or-later' if _LATER.search(found['tail']) else 'only'}"
    elif _MIT.search(head):
        name = "MIT"
    elif _BSD.search(head):
        name = "BSD-3-Clause"
    return f"{name} (header wording, no SPDX tag)" if name else ""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True, slots=True)
class Fetched:
    """What one `fetch` did for one path."""

    path: str
    repo: str
    refspec: str
    kind: str
    commit: str
    blob: str
    sha256: str
    size: int
    sections: int
    state: str
    """`fetched` or `already imported`."""
    pin: str
    """`matches the pin`, `recorded as the pin` (first fetch of a catalogue path at the pin), or `no pin`."""
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Where:
    """The edition a ref reads, and how the ref named it."""

    edition: Edition
    alias: str
    refspec: str
    kind: str
    resolved: str
    defaulted: tuple[str, ...]


def _units(lines: Sequence[str]) -> tuple[str, ...]:
    return tuple("\n".join(lines[i : i + CHUNK_LINES]) for i in range(0, len(lines), CHUNK_LINES)) or ("",)


class Library:
    """The collection's installed editions. `home` replaces the collection home (tests); `objects` builds the
    `ObjectStore` a fetch reads a repository through, `environ` is the settings' environment.

    A collection that serves the source files of another repository (`qemusrc`, `edk2src`) subclasses this and
    sets the class attributes below; nothing else is copied.
    """

    NAME = NAME
    TITLE = "Linux kernel source files"
    EMPTY = "kernel source"
    NOUN = "kernel source file"
    """What a person fetches, as an error says it."""
    SOURCES = SOURCES
    """The pre-pinned catalogue (`sources.toml`)."""
    LICENCE_LINE = (
        "licence: per file, as its head says (the SPDX tag, else the licence wording; the kernel's COPYING); "
        "placement: volume"
    )
    NO_LICENCE = NO_TAG
    """What a file with no SPDX tag is recorded as."""
    USER_AGENT = gitobjects.USER_AGENT
    TAG = _TAG
    """What a release tag of the repository looks like: a catalogue path at one is imported on first use."""
    WHERE = "the repository named in each edition"

    def __init__(
        self,
        home: Path | None = None,
        *,
        manifest: Manifest | None = None,
        objects: Callable[[Repo], gitobjects.ObjectStore] | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self.manifest = manifest or load(self.SOURCES)
        self._environ = environ
        self.home = Home(home if home is not None else collection_home(self.NAME, environ=environ), self.NAME)
        self._objects = objects

    def licence_of(self, text: str) -> str:
        """The licence recorded for a file's text: the SPDX tag in its head, else the licence wording there."""
        return licence_of(text, "") or licence_wording(text) or self.NO_LICENCE

    def decode(self, data: bytes) -> str:
        """A file's bytes as the text that is cut, stored and read; the digests are of the bytes, not of this."""
        return data.decode("utf-8")

    @property
    def rebuild(self) -> str:
        return f"primarysource {self.NAME} index"

    # -- naming ----------------------------------------------------------------------------------------------

    def _ref(self, edition: Edition, path: str, section: str | None = None, para: int | None = None) -> str:
        """A ref that names the edition's commit, so it reads the same bytes whenever it is read."""
        repo = self.manifest.by_name(edition.repo_path)
        alias = None if repo.name == self.manifest.default_repo.name else repo.alias
        return self.NAME + ":" + format_target(Target(path, alias, edition.commit, section, para))

    def _locate(self, repo: Repo, refspec: str) -> tuple[str, str, str] | None:
        """(commit, kind, resolved-when) for a refspec that is already known here, or None."""
        if is_commit(refspec):
            return refspec, "commit", ""
        if _HEXPREFIX.fullmatch(refspec):
            matches = sorted({e.commit for e in self.home.editions(repo.name) if e.commit.startswith(refspec)})
            if len(matches) > 1:
                raise LibError(f"{refspec!r} matches more than one imported commit", "give more digits of the commit")
            return (matches[0], "commit", "") if matches else None
        known = self.home.refs(repo.name).get(refspec)
        if known:
            return known["commit"], known["kind"], known.get("resolved", "")
        if repo.name == self.manifest.default_repo.name and refspec == self.manifest.refspec:
            return self.manifest.commit, "tag", ""
        return None

    def _where(self, target: Target, *, auto: bool) -> tuple[_Where, StoredFile]:
        repo = self.manifest.find_repo(target.repo)
        alias = repo.alias
        refspec = target.refspec or self.manifest.refspec
        defaulted = [
            f"{name} {value}"
            for name, given, value in (("repo", target.repo, alias), ("refspec", target.refspec, refspec))
            if given is None
        ]
        located = self._locate(repo, refspec)
        if located is not None:
            commit, kind, resolved = located
            edition = self.home.edition(repo.name, commit)
            if edition is not None and target.path in edition.files:
                return _Where(edition, alias, refspec, kind, resolved, tuple(defaulted)), edition.load(target.path)
        pinned = self.manifest.file(target.path) is not None
        if auto and pinned and (self.TAG.fullmatch(refspec) or not target.refspec and target.repo is None):
            self.fetch([Target(target.path, target.repo, refspec)])
            return self._where(target, auto=False)
        shown = format_target(Target(target.path, target.repo, target.refspec or refspec))
        raise LibError(
            f"{target.path} is not imported at {refspec}" + (" (the default)" if target.refspec is None else ""),
            "a path in the catalogue at a tag is fetched on first use when the network allows; "
            "any other file, branch or commit is fetched by a person",
            f"primarysource {self.NAME} fetch {shown}",
        )

    def _status_line(self, where: _Where) -> str:
        edition = where.edition
        text = (
            f"repo {where.alias} ({edition.repo_path}); refspec {where.refspec} ({where.kind}) "
            f"-> commit {edition.commit}"
        )
        if where.kind == "branch":
            text += f" as resolved {where.resolved}; a branch moves, the commit is what was fetched"
        return text

    def _footer(self, where: _Where, stored: StoredFile, cite: str = "") -> dict[str, str]:
        footer = {"status": self._status_line(where) + f"; licence {stored.licence}"}
        if cite:
            footer["cite"] = cite
        if where.defaulted:
            footer["defaulted"] = ", ".join(where.defaulted)
        return footer

    # -- fetch -----------------------------------------------------------------------------------------------

    def _store(self, repo: Repo) -> gitobjects.ObjectStore:
        if self._objects is not None:
            return self._objects(repo)
        return gitobjects.ObjectStore(
            self.home.root / "git" / slug(repo.name),
            repo.url,
            throttle=fetch.Throttle(self.manifest.interval),
            collection=self.NAME,
            user_agent=self.USER_AGENT,
        )

    def _resolve(self, repo: Repo, refspec: str, store: gitobjects.ObjectStore) -> gitrefs.Resolved:
        if repo.name == self.manifest.default_repo.name and refspec == self.manifest.refspec:
            return gitrefs.Resolved(refspec, "tag", self.manifest.commit, f"refs/tags/{refspec}")
        if _HEXPREFIX.fullmatch(refspec):
            raise LibError(
                f"{refspec!r} is an abbreviated commit id",
                "name the commit with its 40 hex digits (git rev-parse <id> gives them), or a tag or branch",
            )
        if is_commit(refspec):
            return gitrefs.Resolved(refspec, "commit", refspec)
        return gitobjects.resolve(refspec, store.refs(), repo.name)

    def fetch(self, targets: Sequence[Target] = (), *, force: bool = False) -> list[Fetched]:
        """Fetch each named file at its refspec (default: the catalogue at the default tag) with git and add it to
        the edition of the commit. The commit and its trees come in one request, the blobs of the named paths in
        the next ones; a path is requested only because it is named here."""
        settings.settings(self.NAME, environ=self._environ).require_network(f"a {self.NOUN}")
        chosen = list(targets) or [Target(f.path) for f in self.manifest.files]
        groups: dict[tuple[str, str], list[Target]] = {}
        for target in chosen:
            repo = self.manifest.find_repo(target.repo)
            groups.setdefault((repo.alias, target.refspec or self.manifest.refspec), []).append(target)
        results: dict[tuple[str, str, str], Fetched] = {}
        touched: dict[tuple[str, str], Edition] = {}
        for (alias, refspec), members in groups.items():
            repo = self.manifest.find_repo(alias)
            store = self._store(repo)
            found = self._resolve(repo, refspec, store)
            known = self.home.edition(repo.name, found.commit)
            paths = list(dict.fromkeys(m.path for m in members))
            pending = [p for p in paths if force or known is None or p not in known.files]
            for path in paths:
                if path not in pending and known is not None:
                    results[(alias, refspec, path)] = self._same(alias, found, known, path)
            if not pending:
                continue
            for blob in store.read(found.commit, pending):
                digest = sha256(blob.data)
                pin = self._pin(repo, found.commit, blob.path, digest, blob.oid)
                try:
                    text = self.decode(blob.data)
                except UnicodeDecodeError as exc:
                    raise LibError(
                        f"{blob.path} is not UTF-8 text ({exc.reason})", f"{self.NAME} serves text files"
                    ) from exc
                sections = cut(text)
                stored = StoredFile(
                    blob.path, digest, len(blob.data), self.licence_of(text), text, sections.sections,
                    sections.warnings, blob.oid,
                )  # fmt: skip
                edition = self.home.write_file(
                    repo.name,
                    found.commit,
                    {
                        "repo": alias,
                        "refspecs": [found.refspec],
                        "user_agent": self.USER_AGENT,
                        "url": repo.url,
                        "canonical": repo.canonical,
                        "fetched_with": "git (blobless single-commit fetch, then the named blobs)",
                        "commit_date": store.commit_date(found.commit),
                    },
                    stored,
                    _now(),
                )
                if found.kind != "commit":
                    self.home.record_ref(repo.name, found.refspec, found.kind, found.commit, _now())
                touched[(repo.name, found.commit)] = edition
                results[(alias, refspec, blob.path)] = Fetched(
                    blob.path, alias, found.refspec, found.kind, found.commit, blob.oid, digest, len(blob.data),
                    len(sections.sections), "fetched", pin, sections.warnings,
                )  # fmt: skip
        for edition in touched.values():
            self._build_index(edition)
        return [
            results[(self.manifest.find_repo(t.repo).alias, t.refspec or self.manifest.refspec, t.path)]
            for t in chosen
        ]

    def _same(self, alias: str, found: gitrefs.Resolved, edition: Edition, path: str) -> Fetched:
        record = edition.files[path]
        return Fetched(
            path, alias, found.refspec, found.kind, found.commit, str(record.get("blob", "")), str(record["sha256"]),
            int(record["size"]), int(record["sections"]), "already imported", "", (),
        )  # fmt: skip

    def _pin(self, repo: Repo, commit: str, path: str, digest: str, blob: str) -> str:
        """Check the digest and blob id against the pin for a catalogue path at the pinned commit, or record them. A
        mismatch raises and nothing is written."""
        entry = self.manifest.file(path)
        if entry is None or repo.name != self.manifest.default_repo.name or commit != self.manifest.commit:
            return "no pin"
        recorded = self.home.pins().get(commit, {}).get(path, {})
        want_sha, want_blob = entry.sha256 or recorded.get("sha256", ""), entry.blob or recorded.get("blob", "")
        if not want_sha and not want_blob:
            self.home.record_pin(commit, path, digest, blob)
            return "recorded as the pin"
        for what, got, want in (("sha256", digest, want_sha), ("blob id", blob, want_blob)):
            if want and got != want:
                raise LibError(
                    f"{path} at {commit[:12]} has {what} {got}, not the {want} pinned",
                    "the bytes differ from the pin: nothing was written; check the commit and the source",
                )
        return "matches the pin"

    # -- index -----------------------------------------------------------------------------------------------

    def _build_index(self, edition: Edition) -> int:
        edition = Edition(edition.path, self.NAME)
        documents = []
        for path in sorted(edition.files):
            stored = edition.load(path)
            lines = stored.lines
            sections = tuple(
                Section(
                    s.id,
                    f"{s.id}: {s.title}" if s.kind != "head" else "head: " + path,
                    _units(lines[s.first - 1 : s.last]),
                    2 if s.parent else 1,
                )
                for s in stored.sections
            )
            documents.append(Document(path, path, Unit.BLOCK, sections))
        return index.rebuild(edition.index_path, documents, rebuild_command=self.rebuild)

    def reindex(self) -> list[tuple[str, int]]:
        """Cut every imported file again from its stored text and rebuild the search index of every edition; no
        network. This is how files imported by an older scanner get the current section ids."""
        done = []
        for edition in self.home.editions():
            for path in sorted(edition.files):
                stored = edition.load(path)
                found = cut(stored.text)
                if (found.sections, found.warnings) != (stored.sections, stored.warnings):
                    edition.recut(path, found.sections, found.warnings)
            done.append((edition.commit, self._build_index(edition)))
        return done

    # -- sections --------------------------------------------------------------------------------------------

    def _section(self, stored: StoredFile, token: str) -> CSection:
        sections = stored.sections
        wanted = " ".join(token.split())
        exact = [s for s in sections if s.id == wanted] or [
            s for s in sections if s.id.casefold() == wanted.casefold()
        ]
        if exact:
            return exact[0]
        qualified = [s for s in sections if re.sub(r"^(struct|union|enum|typedef) ", "", s.id) == wanted]
        if len(qualified) == 1:
            return qualified[0]
        if qualified:
            names = ", ".join(f"'{s.id}'" for s in qualified)
            raise LibError(f"{wanted!r} names more than one section of {stored.path}", f"say which: {names}")
        close = get_close_matches(wanted, [s.id for s in sections], n=5, cutoff=0.6)
        hint = f"did you mean: {', '.join(close)}" if close else f"{self.NAME}_outline('{stored.path}') lists them"
        raise LibError(f"no section {token!r} in {stored.path}", hint)

    # -- the tools -------------------------------------------------------------------------------------------

    def read(self, ref: str, max_tokens: int = 2000) -> str:
        """The lines of a section (or of a line range, or of the whole file), cut at line boundaries. `¶n` starts at
        the section's nth line. The `next:` footer is the ref that reads the next page."""
        if max_tokens < 1:
            raise LibError("max_tokens must be positive", "")
        target = parse_target(ref, self.NAME)
        where, stored = self._where(target, auto=True)
        lines = stored.lines
        start = 1
        section: CSection | None = None
        if target.lines is not None:
            first, last = target.lines
            if last > len(lines):
                raise LibError(
                    f"{stored.path} has {len(lines)} lines, not {last}", f"read {stored.path}:{first}-{len(lines)}"
                )
        elif target.section is not None:
            section = self._section(stored, target.section)
            first, last = section.first, section.last
            count = last - first + 1
            if target.para is not None:
                if target.para > count:
                    raise LibError(f"§{section.id} has {count} lines; there is no ¶{target.para}", "")
                start = target.para
        else:
            first, last = 1, len(lines)
        taken = page(lines[first - 1 : last], start, max_tokens)
        shown_first = first + start - 1
        shown_last = shown_first + len(taken.units) - 1
        body = "\n".join(taken.units)
        if taken.next_start is None:
            nxt = ""
        elif section is not None:
            nxt = self._ref(where.edition, stored.path, section.id, taken.next_start)
        else:
            nxt = f"{self._ref(where.edition, stored.path)}:{first + taken.next_start - 1}-{last}"
        footer = self._footer(
            where,
            stored,
            cite=self._citation(where, stored, section.id if section else None, shown_first, shown_last),
        )
        footer["unit"] = "line (¶n counts the lines of a section; a range is file lines first-last)"
        footer["span"] = span_hash(body)
        footer["next"] = nxt
        if stored.warnings:
            footer["warning"] = "; ".join(stored.warnings)
        return render(body, footer)

    def _citation(self, where: _Where, stored: StoredFile, section: str | None, first: int, last: int) -> str:
        edition = where.edition
        ref = self._ref(edition, stored.path, section)
        return (
            f"{ref} -- {stored.path} lines {first}-{last}; "
            f"{where.alias} ({self.manifest.by_name(edition.repo_path).canonical}) at {where.refspec} "
            f"= commit {edition.commit}; git blob {stored.blob}; file sha256 {stored.sha256}; "
            f"licence {stored.licence}"
        )

    def cite(self, ref: str) -> str:
        """The citation for a ref: the ref with the commit in it, the lines, the digest of the file and the hash
        of the exact text cited."""
        target = parse_target(ref, self.NAME)
        where, stored = self._where(target, auto=True)
        lines = stored.lines
        if target.lines is not None:
            first, last = target.lines
            name = None
        elif target.section is not None:
            section = self._section(stored, target.section)
            first, last = section.first, section.last
            name = section.id
            if target.para is not None:
                first = last = first + target.para - 1
                if first > section.last:
                    raise LibError(
                        f"§{section.id} has {section.last - section.first + 1} lines; there is no ¶{target.para}", ""
                    )
        else:
            first, last, name = 1, len(lines), None
        text = "\n".join(lines[first - 1 : last])
        return render(self._citation(where, stored, name, first, last), {"span": span_hash(text)})

    def outline(self, ref: str, start: int = 0, max_tokens: int = 4000) -> str:
        """A file's sections, each with its kind, its lines and the ref that reads it."""
        if start < 0:
            raise LibError(f"start is a 0-based offset, not {start}", "pass the start= value of the last next: line")
        target = parse_target(ref, self.NAME)
        where, stored = self._where(Target(target.path, target.repo, target.refspec), auto=True)
        rows = [
            f"{'  ' if s.parent else ''}{s.id}  [{s.kind}]  lines {s.first}-{s.last}  "
            f"{self._ref(where.edition, stored.path, s.id)}"
            for s in stored.sections
        ]
        taken = page(rows, start + 1, max_tokens)
        footer = self._footer(where, stored, cite=self._citation(where, stored, None, 1, len(stored.lines)))
        footer["unit"] = "line"
        footer["next"] = "" if taken.next_start is None else f"start={taken.next_start - 1}"
        if stored.warnings:
            footer["warning"] = "; ".join(stored.warnings)
        return render(f"{stored.path}\n" + "\n".join(taken.units), footer)

    def search(self, query: str, limit: int = 10, start: int = 0, doc_prefix: str = "") -> str:
        """Sections of the imported files that match the words of `query`, best first. Searches only what is
        imported; it never fetches."""
        if start < 0 or limit < 1:
            raise LibError(f"start is a 0-based offset and limit positive (got {start}, {limit})", "")
        if not index.query_terms(query):
            raise LibError(f"nothing to search for in {query!r}", "give at least one word")
        editions = self.home.editions()
        if not editions:
            raise LibError(
                f"no {self.EMPTY} is imported (nothing under {self.home.root})",
                "",
                f"primarysource {self.NAME} fetch",
            )
        scored: list[tuple[float, str]] = []
        relaxed = False
        for edition in editions:
            conn = index.open_read(edition.index_path, rebuild_command=self.rebuild)
            try:
                result = index.search(conn, query, ranking=RANKING, limit=start + limit + 1, doc_prefix=doc_prefix)
            finally:
                conn.close()
            relaxed = relaxed or result.relaxed
            for hit in result.hits:
                ref = self._ref(edition, hit.doc_id, hit.section_id)
                scored.append((hit.score, f"{ref}: {hit.title} -- {' '.join(hit.snippet.split())}"))
        scored.sort(key=lambda row: -row[0])
        window, nxt = cursor.window([line for _, line in scored], start, limit)
        if not window:
            return render("no sections matched", {})
        footer = {"next": nxt}
        if relaxed:
            footer["relaxed"] = "no section had every word; these have some of them"
        return render("\n".join(window), footer)

    def files(self, prefix: str = "", limit: int = 200, start: int = 0) -> str:
        """The catalogue (pre-pinned paths) and every other path that has been fetched, one line each, with where
        it is imported."""
        where: dict[str, list[str]] = {}
        for edition in self.home.editions():
            for path in edition.files:
                names = ",".join(edition.record.get("refspecs", [])) or "-"
                where.setdefault(path, []).append(
                    f"{self.manifest.by_name(edition.repo_path).alias}@{names} = {edition.commit[:12]}"
                )
        rows = []
        for entry in self.manifest.files:
            state = "; ".join(where.pop(entry.path, [])) or "not imported"
            pin = "pinned" if entry.sha256 else "digest recorded at first fetch"
            rows.append(f"{entry.path}  [catalogue, {pin}]  {state}  -- {entry.about}")
        rows.extend(f"{path}  [fetched by name]  {'; '.join(found)}" for path, found in sorted(where.items()))
        rows = [row for row in rows if row.startswith(prefix)]
        if not rows:
            return f"no files with a path starting {prefix!r}\n"
        window, nxt = cursor.window(rows, start, limit)
        return render("\n".join(window), {"unit": f"{len(rows)} files", "next": nxt})

    def toml_pins(self) -> str:
        """`blob` and `sha256` lines for the catalogue paths whose digests have been recorded here, for
        `sources.toml`."""
        recorded = self.home.pins().get(self.manifest.commit, {})
        lines = [
            f'{path}\n  blob = "{recorded[path]["blob"]}"\n  sha256 = "{recorded[path]["sha256"]}"'
            for path in (f.path for f in self.manifest.files)
            if path in recorded
        ]
        return "\n".join(lines) + "\n" if lines else "no digest has been recorded yet: run `fetch` first\n"

    def versions(self) -> str:
        """The imported editions: repository, refspecs, the commit each was fetched at, and what was fetched."""
        lines = [
            f"default: {self.manifest.repo}//…@{self.manifest.refspec} = commit {self.manifest.commit} "
            "(the catalogue's pin)"
        ]
        editions = self.home.editions()
        for edition in editions:
            refs = self.home.refs(edition.repo_path)
            names = [
                f"{name} ({refs[name]['kind']})" if name in refs else f"{name} (commit)"
                for name in edition.record.get("refspecs", [])
            ]
            lines.append(
                f"{self.manifest.by_name(edition.repo_path).alias} {edition.commit}: {', '.join(names)}; "
                f"{len(edition.files)} files; updated {edition.record.get('updated', '')}; "
                f"read with {edition.record.get('fetched_with', 'git')} from {edition.record.get('url', '')}"
            )
        if not editions:
            lines.append("nothing is imported")
        return "\n".join(lines) + "\n"

    def status(self) -> str:
        """What is pinned, what is imported, the network setting and the licence."""
        config = settings.settings(self.NAME, environ=self._environ)
        editions = self.home.editions()
        pins = self.home.pins().get(self.manifest.commit, {})
        known = sum(1 for f in self.manifest.files if f.sha256 or f.path in pins)
        written = sum(1 for f in self.manifest.files if f.sha256)
        lines = [
            f"{self.TITLE} (read over git from {self.WHERE})",
            self.LICENCE_LINE,
            f"default: {self.manifest.repo}//…@{self.manifest.refspec} = commit {self.manifest.commit}",
            f"catalogue: {len(self.manifest.files)} paths, {known} with a digest ({written} in sources.toml)",
            f"network: {config.network}" + (f" ({config.network_variable})" if config.network_variable else ""),
            f"imported: {sum(len(e.files) for e in editions)} files in {len(editions)} editions, "
            f"under {self.home.root}",
        ]
        return "\n".join(lines) + "\n"
