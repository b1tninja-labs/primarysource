"""The `openssh` collection: the OpenSSH protocol documents and the man pages sshkit, sigwire, keyproof and cryptokit
cite, two pinned trees of `openssh/openssh-portable`.

The repository is the OpenSSH project's GitHub mirror of its portable tree (the OpenBSD sources are upstream of it).
Every tree is a full commit read from a release tag, and every file is listed by path, size and git blob sha1; the
lists were read from the GitHub git-tree API on 2026-12-19 (`gh api repos/openssh/openssh-portable/git/trees/<commit>`
and `git/ref/tags/<tag>`), and the blob shas were re-checked by hashing the read bytes. What is fetched is checked
against the list before anything is parsed (`fetcher.py`).

- `openssh`: tag `V_10_6_P2`, the current release. The `PROTOCOL`, `PROTOCOL.agent`, `.key`, `.krl`, `.mux`, `.sshsig`
  and `.u2f` files, the `sshd.8` and `ssh_config.5` man pages, and the top-level `LICENCE`.
- `openssh-10.0`: tag `V_10_0_P2`, the last release that still has `PROTOCOL.certkeys` and
  `PROTOCOL.chacha20poly1305`. Both files were removed from the tree before 10.1 (certificates are now
  `draft-ietf-sshm-cert`), so they are pinned at the release that had them. The `LICENCE` there is the same blob.

Placement is `volume`, and every tree is gated behind `PRIMARYSOURCE_OPENSSH_ACCEPT_TERMS` (`primarysource/terms.py`):
the nine `PROTOCOL*` files carry no copyright or licence notice (searched for `copyright`, `licen[sc]e` and
`redistribut`: no match), and the repository's `LICENCE` speaks of "components of this software", not of the
documents, so nothing clearly permits a local copy. The man pages do carry a BSD notice, which allows redistribution
with the notice kept; they are gated with the rest because one variable per collection is what the gate has. The
notice travels in section `0` of each man page, which holds its header comment verbatim.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping

from primarysource.errors import LibError
from primarysource.openssh.readers import read_mdoc, read_protocol
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, pin_files
from primarysource.supplychain.catalogue import FileEntry, TreeInfo, TreeLicence

NAME = "openssh"
RAW_HOST = "raw.githubusercontent.com"
REPO = "openssh/openssh-portable"
PUBLISHER = "the OpenSSH project (the OpenBSD authors of the PROTOCOL files and man pages)"

_NOTICE = (
    "the PROTOCOL files state no licence or copyright; LICENCE (all components under a BSD licence or a freer "
    "one) is about the software's components; the man pages carry a BSD notice. No clear grant for the PROTOCOL "
    "files, so the owner's terms variable gates the import"
)

_CURRENT = (
    ("LICENCE", 21140, "aeb3017e76c6ca6a53337dfb4af2f434e1628568"),
    ("PROTOCOL", 25246, "06081f82a9c99e0b3e419cb5af1d4ee695ee9bd0"),
    ("PROTOCOL.agent", 4061, "6dc75c05e47b135a2857e2dfc637f730e6789c1c"),
    ("PROTOCOL.key", 1618, "feda2529b9008fb60afdcad2b8e6525d94963649"),
    ("PROTOCOL.krl", 7037, "1b59c76be17eb3400ac8e567f147d9024c15886b"),
    ("PROTOCOL.mux", 8997, "fef2e13d436f9d3323cd560ec75d2e9b2dda0872"),
    ("PROTOCOL.sshsig", 3425, "78457ddfc653519c056e36c79525712dafba4e6e"),
    ("PROTOCOL.u2f", 11080, "f8ca56b11c8cfc76adcedf813205e7d00171f913"),
    ("ssh_config.5", 72339, "e65bc12529f1593de55d33a2818d41ca70714e8d"),
    ("sshd.8", 32970, "92842e3455539fca4a81ed9de0adfc1eb97f0442"),
)
_RETIRED = (
    ("PROTOCOL.certkeys", 13352, "0a212c635c5dc3d9e427cd3ccb9259c7b3433ea9"),
    ("PROTOCOL.chacha20poly1305", 4631, "0bfff28d70ef4ed06b6a70923f4564c4612ecc63"),
)

_LICENCE = TreeLicence(
    "LicenseRef-OpenSSH-unstated",
    f"LICENCE at the commit; {_NOTICE}",
    True,
    "this is information, not legal advice; the owner reads the terms and sets the variable",
)


def _tree(
    name: str, title: str, material: str, label: str, commit: str, date: str, files: tuple[tuple[str, int, str], ...]
) -> TreeInfo:
    return TreeInfo(
        name,
        title,
        material,
        "the OpenSSH project",
        REPO,
        commit,
        label,
        date,
        "raw",
        tuple(FileEntry(*f) for f in files),
        _LICENCE,
    )


TREES: dict[str, TreeInfo] = {
    "openssh": _tree(
        "openssh",
        "OpenSSH 10.6p2: PROTOCOL files, sshd(8), ssh_config(5), LICENCE",
        "OpenSSH 10.6p2 protocol documents and man pages",
        "V_10_6_P2",
        "d449e662b6b8b8cb20e852d8084c269af1c5e8f1",
        "2026-11-04",
        _CURRENT,
    ),
    "openssh-10.0": _tree(
        "openssh-10.0",
        "OpenSSH 10.0p2: PROTOCOL.certkeys and PROTOCOL.chacha20poly1305 (removed after this release)",
        "OpenSSH 10.0p2 protocol documents",
        "V_10_0_P2",
        "2593769fb291fe6c542173927698c69e9f9a08b9",
        "2025-04-09",
        _RETIRED,
    ),
}

LICENCE = Licence(
    spdx="LicenseRef-OpenSSH-unstated",
    redistribute="volume",
    attribution="the OpenSSH project; each citation names the repository, tag and commit",
    evidence="LICENCE and the file headers at the pinned commits (docs/openssh.md section 3)",
)


def doc_id(path: str) -> str:
    """The path in the repository: `PROTOCOL.certkeys`, `sshd.8`. File names are unique across the two trees."""
    return path


def _read(path: str, data: bytes) -> Doc:
    ident = doc_id(path)
    if path.endswith((".5", ".8")):
        return read_mdoc(data, ident)
    return read_protocol(data, ident)


def make_build(info: TreeInfo) -> Callable[[Mapping[str, bytes], Pin], Build]:
    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        docs: list[Doc] = []
        skipped: Counter[str] = Counter()
        for entry in info.files:
            if entry.path not in files:
                raise LibError(f"{entry.path} is not in the fetched files", "the import verifies this; report it")
            try:
                doc = _read(entry.path, files[entry.path])
            except LibError:
                skipped["not UTF-8 text"] += 1
                continue
            docs.append(
                doc.with_meta(
                    path=entry.path,
                    tree=info.name,
                    licence=info.licence.spdx,
                    credit=info.credit(),
                    blob=entry.blob,
                )
            )
        return Build(tuple(docs), {}, skipped)

    return build


def tree_spec(info: TreeInfo) -> TreeSpec:
    pin = Pin(info.commit, info.label, info.date, None, (Source(info.base_url(), strip=1, hosts=()),))
    return TreeSpec(
        name=info.name,
        title=f"{info.repo}: {info.title}",
        pins=(pin,),
        include=pin_files(*sorted(info.paths)),
        build=make_build(info),
    )


INSTRUCTIONS = (
    "The OpenSSH protocol documents and man pages, from the owner's imported copy: PROTOCOL (the OpenSSH "
    "extensions to the transport, connection, authentication and SFTP protocols), PROTOCOL.agent, PROTOCOL.key "
    "(openssh-key-v1), PROTOCOL.krl, PROTOCOL.mux, PROTOCOL.sshsig and PROTOCOL.u2f at 10.6p2, sshd.8 and "
    "ssh_config.5 (unrendered mdoc text, sections by .Sh), LICENCE, and PROTOCOL.certkeys and "
    "PROTOCOL.chacha20poly1305 at 10.0p2 (later releases dropped them). Loop: openssh_search('<words>') or "
    "openssh_docs() -> openssh_outline('<doc>') -> openssh_read('<ref>'). A document id is the file name; a "
    "section is its printed number where the file numbers its headings, else its ordinal, or its title. Every "
    "result names the tag and commit read. The import needs the owner's PRIMARYSOURCE_OPENSSH_ACCEPT_TERMS; "
    "the error says what to do."
)

EXAMPLE_REFS = (
    "openssh:PROTOCOL.certkeys§3",
    "openssh:PROTOCOL§1.9",
    "openssh:sshd.8§AUTHORIZED_KEYS FILE FORMAT",
    "openssh:PROTOCOL.sshsig§1",
)


def build_spec(infos: Mapping[str, TreeInfo]) -> Spec:
    """The `Spec` over `infos`; tests pass invented trees, the collection passes `TREES`."""
    return Spec(
        name=NAME,
        title="OpenSSH protocol documents",
        licence=LICENCE,
        trees=tuple(tree_spec(i) for i in infos.values()),
        instructions=INSTRUCTIONS,
        example_refs=EXAMPLE_REFS,
        gated_trees=frozenset(infos),
        publisher=PUBLISHER,
    )


SPEC = build_spec(TREES)
__all__ = ["NAME", "SPEC", "TREES"]
