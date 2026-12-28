"""The `truststore` readers, fetch, builds and registry entry, and the `msdocs` platform pages. Invented text only."""

from __future__ import annotations

import io
import lzma
import tarfile
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import IO

import pytest

from primarysource import registry
from primarysource.errors import LibError
from primarysource.msdocs import catalogue as msdocs
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.readers.cheader import read_cheader
from primarysource.pkgdocs.readers.mdoc import read_mdoc
from primarysource.pkgdocs.runtime import Library
from primarysource.truststore import catalogue, cli, sources
from primarysource.truststore.cli import import_tree

HEADER = b"""/*
 * Copyright (c) 2000 Nobody. Public Source License.
 */

/*!
    @header Widget
    Widgets and their trust.
*/

#ifndef _WIDGET_H_
#define _WIDGET_H_
#include <widget/base.h>

/*
 * A widget is trusted or denied.
 *
 * A second paragraph.
 */

/*
 * The keys.
 */
#define kWidgetPolicy CFSTR("policy")

/*!
    @enum WidgetResult
    @abstract Outcome.
*/
typedef CF_ENUM(uint32_t, WidgetResult) {
     /* inner comment stays with the code */
     kWidgetResultDeny = 3,
};

/*
 * Lists widgets.
 */
OSStatus WidgetCopyCertificates(
     int domain);

#endif
"""

MDOC = b""".\\" comment
.Dd January 1, 2026
.Dt GIZMOCTL 8
.Os
.Sh NAME
.Nm gizmoctl
.Nd "manage gizmos"
.Sh SYNOPSIS
.Nm
.Op Fl lv
.Ic list
.Sh DESCRIPTION
The
.Nm
utility; see
.Xr openssl 1 .
.Bl -tag -width x
.It Ic untrust Ar file
Excludes
.Pa /etc/gizmo .
.El
.Bd -literal
line one
.Ed
.Dl example
.Zz odd words
"""

CHAPTER = b"""<?xml version="1.0"?>
<!DOCTYPE chapter [ <!ENTITY sysdir SYSTEM "sysdir.xml"> ]>
<chapter xml:id="m"><title>Gizmo Module</title>
<para>Intro under &sysdir; here.</para>
<section id="paths"><title>Paths</title><para>A blocklist directory.</para>
<section id="more"><title>More</title><para>Deeper.</para></section></section>
</chapter>
"""


def test_a_header_reads_as_one_section_per_commented_declaration() -> None:
    doc = read_cheader(HEADER, "Widget")
    assert [s.title for s in doc.sections] == ["Overview", "kWidgetPolicy", "WidgetResult", "WidgetCopyCertificates"]
    overview, keys, result, listing = doc.sections
    assert "A widget is trusted or denied." in overview.units and "A second paragraph." in overview.units
    assert not any("Public Source License" in u for s in doc.sections for u in s.units)
    assert keys.units[0] == "The keys."
    assert "inner comment stays with the code" in result.units[-1]
    assert listing.units[-1].startswith("```\nOSStatus WidgetCopyCertificates(") and "#endif" not in listing.units[-1]
    with pytest.raises(LibError, match="no comment"):
        read_cheader(b"int x;\n", "x")


def test_an_mdoc_page_renders_inline_macros_lists_and_displays() -> None:
    doc = read_mdoc(MDOC, "freebsd-gizmoctl")
    assert doc.title == "gizmoctl(8) - manage gizmos"
    by_title = {s.title: s.units for s in doc.sections}
    assert by_title["SYNOPSIS"] == ("gizmoctl [-lv] list",)
    units = by_title["DESCRIPTION"]
    assert units[0] == "The gizmoctl utility; see openssl(1)."
    assert units[1] == "untrust file: Excludes /etc/gizmo."
    assert units[2:4] == ("```\nline one\n```", "```\nexample\n```")
    assert doc.warnings == ("unknown macro .Zz",)
    with pytest.raises(LibError, match=r"no \.Sh"):
        read_mdoc(b"plain words\n", "x")


def test_a_docbook_chapter_becomes_sections_and_keeps_an_undefined_entity_by_name() -> None:
    doc = catalogue._document("p11-kit", "doc/manual/p11-kit-trust.xml", CHAPTER)
    assert (doc.id, doc.title) == ("trust-module", "Gizmo Module")
    assert [(s.title, s.anchor) for s in doc.sections] == [
        ("Overview", "overview"),
        ("Paths", "paths"),
        ("More", "more"),
    ]
    assert doc.sections[0].units == ("Intro under [sysdir] here.",)


def _opener(served: dict[str, bytes], seen: list[str]) -> fetch.Opener:
    def open_url(request: urllib.request.Request) -> IO[bytes]:
        seen.append(request.full_url)
        return io.BytesIO(served[request.full_url])

    return open_url


def _no_wait() -> fetch.Throttle:
    return fetch.Throttle(interval=0, sleep=lambda _: None)


def test_a_tree_is_fetched_file_by_file_at_its_commit_and_packed() -> None:
    seen: list[str] = []
    served = {url: b"data" for url in sources.urls("freebsd")}
    tar = sources.fetch_tar("freebsd", _opener(served, seen), _no_wait())
    assert seen == sources.urls("freebsd") and all(sources.FREEBSD_COMMIT in url for url in seen)
    with tarfile.open(fileobj=io.BytesIO(tar)) as archive:
        assert sorted(archive.getnames()) == sorted(f"files/{p}" for p in sources.FILES["freebsd"][2])


def test_the_debian_tarball_is_unpacked_in_memory_and_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    packed = lzma.compress(fetch.pack({"debian/README.Debian": b"words"}, "ca-certificates"))
    served = {sources.DEBIAN_URL: packed}
    tar = sources.fetch_tar("debian", _opener(served, []), _no_wait())
    with tarfile.open(fileobj=io.BytesIO(tar)) as archive:
        assert archive.getnames() == ["ca-certificates/debian/README.Debian"]
    with pytest.raises(LibError, match="truncated"):
        sources.unpack_debian(packed[:-20])
    with pytest.raises(LibError, match="does not decompress"):
        sources.unpack_debian(b"not xz at all")
    monkeypatch.setattr(sources, "MAX_UNPACKED", 100)
    with pytest.raises(LibError, match="larger"):
        sources.unpack_debian(packed)


def test_a_tree_imports_and_reads_by_ref_and_a_wrong_pin_installs_nothing(tmp_path: Path) -> None:
    files = {path: HEADER for path in sources.FILES["apple"][2]}
    tar = fetch.pack(files, "files")
    with pytest.raises(LibError, match="manifest sha256"):
        import_tree("apple", Library(catalogue.SPEC, home=tmp_path), tar=tar)
    tree = catalogue.SPEC.trees[0]
    pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(files))
    spec = replace(catalogue.SPEC, trees=(replace(tree, pins=(pin,)),))
    library = Library(spec, home=tmp_path)
    (report,) = import_tree("apple", library, tar=tar)
    assert report.pinned and report.docs == len(files)
    text = library.read("truststore:SecTrustSettings§WidgetCopyCertificates")
    assert "Lists widgets." in text and "cite:" in text


def test_every_tree_is_pinned_and_licensed() -> None:
    assert tuple(t.name for t in catalogue.SPEC.trees) == sources.TREES
    for tree in catalogue.SPEC.trees:
        pin = tree.pins[0]
        assert len(pin.commit) == 40 and pin.files_sha256 and len(pin.files_sha256) == 64, tree.name
        assert catalogue._LICENCES[tree.name]
    assert registry.load("truststore").prefix == "truststore_"


def test_the_platform_tls_pages_are_catalogued_from_learn() -> None:
    found = {e.id: e for e in msdocs.ENTRIES if e.family in ("certstore", "cng", "schannel", "trust")}
    for doc in (
        "nf-wincrypt-certopensystemstorew",
        "nf-wincrypt-certopenstore",
        "nf-wincrypt-certenumcertificatesinstore",
        "nf-wincrypt-certfreecertificatecontext",
        "nf-ncrypt-ncryptsignhash",
        "ns-schannel-sch_credentials",
        "acquirecredentialshandle--schannel",
        "initializesecuritycontext--schannel",
        "acceptsecuritycontext--schannel",
        "encryptmessage--schannel",
        "decryptmessage--schannel",
        "manually-validating-schannel-credentials",
        "certificate-trust",
    ):
        assert found[doc].url.startswith(msdocs.LEARN_BASE), doc
    assert len({e.id for e in msdocs.ENTRIES}) == len(msdocs.ENTRIES)


def test_a_group_comment_an_enum_name_and_a_branch_keep_their_meaning() -> None:
    header = b"""/*
 * Overview words.
 */

/*!
    @enum Widget Result Constants
    @abstract Outcome.
*/
enum { kWidgetNo };

/* Legacy functions only */
#if OLD

/*
 * Copies a widget.
 */
#if NEW
#define SUFFIX(x) x
#else
#define SUFFIX(x) x##old
#endif
void WidgetCopy(void);
#endif
"""
    doc = read_cheader(header, "Widget")
    assert [s.title for s in doc.sections] == ["Overview", "Widget Result Constants", "WidgetCopy"]
    overview, _, copy = doc.sections
    assert "Legacy functions only" not in overview.units and copy.units[0] == "Legacy functions only"
    assert "#else" in copy.units[-1] and copy.units[-1].count("#if NEW") == 1


def test_mdoc_keeps_bare_arguments_return_types_name_commas_and_joined_words() -> None:
    page = b""".Dt GIZMO 3
.Os
.Sh NAME
.Nm gizmo_open ,
.Nm gizmo_close
.Nd gizmos
.Sh SYNOPSIS
.In gizmo.h
.Ft int *
.Fo gizmo_open
.Fa "void"
.Fc
.Ft void
.Fn gizmo_close "int g"
.Ft int
.Fn gizmo_size "void"
.Sh DESCRIPTION
.Ic drop Ar
.Pp
See
.Xr vis 3 Ns -encoded
names
.Po
in the log
.Pc .
"""
    by_title = {s.title: s.units for s in read_mdoc(page, "gizmo").sections}
    assert by_title["NAME"] == ("gizmo_open, gizmo_close - gizmos",)
    assert by_title["SYNOPSIS"] == (
        "#include <gizmo.h>",
        "int * gizmo_open(void)",
        "void gizmo_close(int g)",
        "int gizmo_size(void)",
    )
    assert by_title["DESCRIPTION"] == ("drop file ...", "See vis(3)-encoded names (in the log).")


def test_import_help_prints_help_and_fetches_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sources, "fetch_tar", lambda *a, **k: pytest.fail("fetched"))
    with pytest.raises(SystemExit) as stop:
        cli.main(["import", "--help"])
    assert stop.value.code == 0 and "usage" in capsys.readouterr().out


def test_single_page_trees_are_fetched_from_their_own_hosts_and_read() -> None:
    for tree, doc_id in (("arch", "arch-update-ca-trust"), ("fedora", "fedora-shared-system-certificates")):
        seen: list[str] = []
        page = b'.TH "X" "8"\n.SH "NAME"\nname \\- words\n' if tree == "arch" else b"= Title\n\nOne.\n\nTwo.\n"
        tar = sources.fetch_tar(tree, _opener({url: page for url in sources.urls(tree)}, seen), _no_wait())
        assert seen == sources.urls(tree) and len(seen) == 1
        with tarfile.open(fileobj=io.BytesIO(tar)) as archive:
            (name,) = archive.getnames()
        path = name.removeprefix("files/")
        assert path in sources.OTHER[tree]
        doc = catalogue._document(tree, path, page)
        assert doc.id == doc_id and doc.sections
        assert catalogue._include(tree)(path) and not catalogue._include(tree)("other")


def test_an_ellipsis_keeps_its_space_and_a_comment_inside_a_branch_leaves_no_stray_guard() -> None:
    page = b".Dt X 1\n.Os\n.Sh NAME\n.Nm x\n.Sh SYNOPSIS\n.Nm\n.Op Fl a\n.Ar file ...\n.Nm\n.Ic list\n"
    assert dict((s.title, s.units) for s in read_mdoc(page, "x").sections)["SYNOPSIS"] == (
        "x [-a] file ...",
        "x list",
    )
    header = b"""/*
 * Overview.
 */
#if NEW
/*! @function A */
void A(void);
#else
/*! @function B */
void B(void);
#endif
"""
    codes = [s.units[-1] for s in read_cheader(header, "H").sections if s.title in ("A", "B")]
    assert codes == ["```\nvoid A(void);\n```", "```\nvoid B(void);\n```"]


def test_a_page_with_its_own_notice_records_that_licence(tmp_path: Path) -> None:
    files = {path: b".Dt X 3\n.Os\n.Sh NAME\n.Nm x\n" for path in sources.FILES["openbsd"][2]}
    build = catalogue.SPEC.trees[sources.TREES.index("openbsd")].build
    built = build(files, catalogue.SPEC.trees[sources.TREES.index("openbsd")].pins[0])
    licences = {d.meta["path"].rsplit("/", 1)[-1]: d.meta["licence"] for d in built.docs}
    assert licences["SSL_CTX_load_verify_locations.3"] == "OpenSSL" and licences["tls_load_file.3"] == "ISC"


def test_the_strings_mdoc_predefines_are_expanded() -> None:
    page = rb""".Sh DESCRIPTION
alpha \*(Le beta \*(Ge gamma \*(Gt delta \*(Lt \*(Ne \*(Am \*(Ba epsilon
"""
    doc = read_mdoc(page, "freebsd-symbols")
    assert doc.sections[0].units[-1] == "alpha ≤ beta ≥ gamma > delta < ≠ & | epsilon"
    assert doc.warnings == ()


def test_mdoc_keeps_parameter_commas_a_lone_dot_dot_and_a_predefined_bar() -> None:
    page = rb""".Sh SYNOPSIS
.Ft int
.Fo gizmo
.Fa "int a" "int b"
.Fc
.Sh DESCRIPTION
cd
.Pa ..
.Pp
.Op Fl n \*(Ba Fl v
"""
    by_title = {s.title: s.units for s in read_mdoc(page, "freebsd-gizmo").sections}
    assert by_title["SYNOPSIS"] == ("int gizmo(int a, int b)",)
    assert by_title["DESCRIPTION"] == ("cd ..", "[-n | -v]")
