"""The DocBook refentry reader, lifted with its tests from `tests/test_bootdocs.py` (commit ae1ea9e, branch
`cursor/library-subjects`) for the `truststore` collection. Invented text only."""

from __future__ import annotations

import pytest

from primarysource.errors import LibError
from primarysource.pkgdocs.readers.docbook import read_docbook

REFENTRY = """<?xml version='1.0'?>
<!DOCTYPE refentry PUBLIC "-//OASIS//DTD DocBook XML V4.5//EN" "http://example.invalid/docbookx.dtd" [
<!ENTITY secret "EXPANDED">
]>
<refentry id="thing" xmlns:xi="http://www.w3.org/2001/XInclude">
  <refentryinfo><title>thing</title></refentryinfo>
  <refmeta><refentrytitle>thing</refentrytitle><manvolnum>7</manvolnum></refmeta>
  <refnamediv><refname>thing</refname><refname>th</refname><refpurpose>A made-up thing</refpurpose></refnamediv>
  <refsynopsisdiv><para><simplelist><member><filename>/x/thing.efi</filename></member></simplelist></para></refsynopsisdiv>
  <refsect1 id="desc">
    <title>Description</title>
    <para><command>thing</command> uses &secret; and &shared; with
      <citerefentry><refentrytitle>other</refentrytitle><manvolnum>1</manvolnum></citerefentry>.</para>
    <variablelist>
      <varlistentry><term><option>--one</option></term><term><option>-1</option></term>
        <listitem><para>Does one.</para></listitem></varlistentry>
    </variablelist>
    <refsect2><title>Sub</title><programlisting>a = 1
b = 2</programlisting>
      <table><title>Codes</title><tgroup><tbody>
        <row><entry>01</entry><entry>first</entry></row><row><entry>02</entry><entry>second</entry></row>
      </tbody></tgroup></table>
      <xi:include href="other.xml"/>
    </refsect2>
  </refsect1>
</refentry>
"""


def test_docbook_reads_a_refentry_into_sections_blocks_and_a_man_page_title() -> None:
    doc = read_docbook(REFENTRY.encode(), "thing")
    assert doc.title == "thing(7) - A made-up thing"
    assert [(s.id, s.title, s.anchor) for s in doc.sections] == [
        ("1", "NAME", "name"),
        ("2", "SYNOPSIS", "synopsis"),
        ("3", "Description", "desc"),
        ("3.1", "Sub", "sub"),
    ]
    assert doc.sections[0].units == ("thing, th - A made-up thing",)
    assert doc.sections[1].units == ("/x/thing.efi",)
    description = doc.sections[2].units
    assert "other(1)" in description[0]
    assert description[1] == "--one, -1: Does one."
    sub = doc.sections[3].units
    assert sub[0] == "a = 1\nb = 2" and sub[1:] == ("Codes", "01 | first", "02 | second", "[include] other.xml")


def test_docbook_never_expands_an_entity_and_reports_the_ones_it_could_not_resolve() -> None:
    doc = read_docbook(REFENTRY.encode(), "thing")
    text = " ".join(u for s in doc.sections for u in s.units)
    assert "EXPANDED" not in text and "[secret]" in text and "[shared]" in text
    assert doc.warnings and "secret" in doc.warnings[0] and "shared" in doc.warnings[0]


def test_docbook_refuses_another_root_a_broken_file_and_a_nul() -> None:
    with pytest.raises(LibError, match="not <refentry>"):
        read_docbook(b"<book/>", "b")
    with pytest.raises(LibError, match="does not parse"):
        read_docbook(b"<refentry><para></refentry>", "b")
    with pytest.raises(LibError, match="NUL"):
        read_docbook(b"<refentry>\x00</refentry>", "b")
