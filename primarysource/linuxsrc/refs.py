"""The `linuxsrc` ref grammar: repository, refspec, path, then a section or a line range.

    linuxsrc:[<repo>//]<path>[@<refspec>][§<section>][¶<n>]
    linuxsrc:[<repo>//]<path>[@<refspec>]:<first>-<last>

- `<repo>` is an alias (`torvalds`, the default; `stable`, `next`, `hyperv`) or a repository path under
  `/pub/scm/` on git.kernel.org that ends in `.git` (`linux/kernel/git/torvalds/linux.git`). It is followed by `//`,
  which no path contains, so it needs no other mark.
- `<refspec>` is what `git` calls a revision: a tag (`v6.6`), a branch (`linux-6.6.y`, `master`), or a 40-digit
  commit. Left out, it is the pinned default tag and the footer says `defaulted: true`.
- `<section>` is a function, a `struct x` / `enum x` / `union x` / `typedef x`, a `#define` name, a block of them
  (`block_KEY_ESC`) or `head`; `¶n` is the nth line of the section; `:first-last` is a range of file lines.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from primarysource.errors import LibError
from primarysource.refs import Ref

_SEGMENT = r"[A-Za-z0-9_+-][A-Za-z0-9._+-]*|\.[A-Za-z0-9_+-][A-Za-z0-9._+-]*"
PATH = rf"(?:(?:{_SEGMENT})/)*(?:{_SEGMENT})"
REPO = r"(?:[A-Za-z0-9_+-][A-Za-z0-9._+-]*/)*[A-Za-z0-9_+-][A-Za-z0-9._+-]*"
REFSPEC = r"[A-Za-z0-9][A-Za-z0-9._+/-]*"
SECTION = r"[^#¶:@\n][^#¶:\n]*?"
DOC = rf"(?:{REPO}//)?{PATH}(?:@{REFSPEC})?"
"""The spelling of a `Ref.doc` of this collection: repository, path and refspec, all optional but the path."""

_DOC = re.compile(rf"(?:(?P<repo>{REPO})//)?(?P<path>{PATH})(?:@(?P<refspec>{REFSPEC}))?")
_REF = re.compile(
    rf"\s*(?P<doc>{DOC})\s*"
    rf"(?:(?:§|::)\s*(?P<section>{SECTION}))?"
    r"(?:\s*¶\s*(?P<para>\d+))?"
    r"(?::(?P<first>\d+)-(?P<last>\d+))?\s*"
)
_HEX40 = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True, slots=True)
class Target:
    """What a ref names, before any lookup. `repo` and `refspec` are None when the ref left them out."""

    path: str
    repo: str | None = None
    refspec: str | None = None
    section: str | None = None
    para: int | None = None
    lines: tuple[int, int] | None = None


def split_doc(doc: str, scheme: str = "linuxsrc") -> tuple[str | None, str, str | None]:
    """`(repo, path, refspec)` of a ref's document part."""
    match = _DOC.fullmatch(doc)
    if match is None:
        raise LibError(f"not a document of {scheme}: {doc!r}", "expected [<repo>//]<path>[@<refspec>]")
    return match["repo"], match["path"], match["refspec"]


def is_commit(refspec: str) -> bool:
    """True for a full (40 digit, lowercase) commit id."""
    return _HEX40.fullmatch(refspec) is not None


def parse_target(text: str, scheme: str = "linuxsrc") -> Target:
    """The `Target` a ref (a leading `<scheme>:` is optional) names, or a `LibError`. `scheme` is the collection's
    name: `qemusrc` reads the same grammar."""
    cleaned = text.strip()
    if cleaned.lower().startswith(scheme + ":"):
        cleaned = cleaned[len(scheme) + 1 :]
    match = _REF.fullmatch(cleaned)
    if match is None:
        raise LibError(
            f"not a {scheme} ref: {text!r}",
            "expected [<repo>//]<path>[@<refspec>][§<section>][¶n] or <path>[@<refspec>]:<first>-<last>",
        )
    repo, path, refspec = split_doc(match["doc"], scheme)
    para = int(match["para"]) if match["para"] else None
    if para is not None and para < 1:
        raise LibError(f"not a {scheme} ref: {text!r}", "¶ is 1-based")
    section = match["section"].strip() if match["section"] else None
    lines: tuple[int, int] | None = None
    if match["first"]:
        if section is not None or para is not None:
            raise LibError(f"not a {scheme} ref: {text!r}", "a line range cannot be combined with a section")
        lines = (int(match["first"]), int(match["last"]))
        if lines[0] < 1 or lines[1] < lines[0]:
            raise LibError(f"not a line range: {text!r}", "lines are 1-based and first <= last")
    if para is not None and section is None:
        raise LibError(f"not a {scheme} ref: {text!r}", "¶ counts the lines of a section: name one with §")
    return Target(path, repo, refspec, section, para, lines)


def format_target(target: Target) -> str:
    out = f"{target.repo}//" if target.repo else ""
    out += target.path + (f"@{target.refspec}" if target.refspec else "")
    if target.lines is not None:
        return f"{out}:{target.lines[0]}-{target.lines[1]}"
    if target.section is not None:
        out += f"§{target.section}"
    if target.para is not None:
        out += f"¶{target.para}"
    return out


class LinuxsrcRefs:
    """The collection's `RefParser`: `Ref.doc` is `[<repo>//]<path>[@<refspec>]`. `scheme` is the collection's name;
    a subclass (`qemusrc`) sets it and nothing else."""

    scheme = "linuxsrc"

    def parse(self, text: str) -> Ref:
        target = parse_target(text, self.scheme)
        doc = format_target(Target(target.path, target.repo, target.refspec))
        return Ref(doc, target.section, target.para, None, target.lines)

    def format(self, ref: Ref) -> str:
        if ref.anchor is not None:
            raise LibError(
                f"not a {self.scheme} ref: {ref!r}", f"{self.scheme} has sections and line ranges, not anchors"
            )
        if ref.doc is None:
            raise LibError(f"not a {self.scheme} ref: {ref!r}", "a ref names a file")
        repo, path, refspec = split_doc(ref.doc, self.scheme)
        return format_target(Target(path, repo, refspec, ref.section, ref.para, ref.lines))
