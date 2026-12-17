"""ecma: ECMA-335's partition clauses and its XML library description, over invented text."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from pdffixture import standard

from primarysource.c2sp._fetch import sha256
from primarysource.ecma import cliapi, clilib, library, partitions
from primarysource.ecma.catalogue import Catalogue, Companion, Edition, Terms
from primarysource.ecma.catalogue import catalogue as packaged_catalogue
from primarysource.ecma.cli import main
from primarysource.ecma.importer import import_edition, read_record
from primarysource.errors import LibError

pytest.importorskip("pypdf")

PAGES = [
    "Table of Contents\nI.1  Widgets    1\nII.1  Gadgets    2\n",
    "Partition I:\nInvented Concepts\nI.1 Widgets\nA widget turns. See\nII.1 for gadgets.\n"
    "I.1.1  Small widgets\n\uf0b7 A small widget turns quickly.\nI.Annex A Spares\nNothing to say.\n",
    "Partition II:\nInvented Details\nII.1 Gadgets\nA gadget hums.\n",
    "Partition III:\nInvented Instructions\nIII.3.1  zap - zap a value of a\nvariable type\nFormat Assembly\n"
    "It zaps.\nIII.3.2  zop - zop     Description\nZops.\nFormat Assembly\n",
    "Partition IV:\nInvented Libraries\nPartition V:\nInvented Binary\nPartition VI:\nInvented Annexes\n"
    "VI.Annex BSample programs\nA sample.\nIndex\nwidget 1\n",
]

XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE Libraries SYSTEM "CLILibraryTypes.dtd">
<Libraries><Types Library="BCL">
<Type Name="Widget&lt;T&gt;" FullName="Invented.Widget&lt;T&gt;" FullNameSP="Invented_Widget">
 <TypeSignature Language="ILAsm" Value=".class public Invented.Widget`1" />
 <TypeSignature Language="C#" Value="public class Widget&lt;T&gt;" />
 <AssemblyInfo><AssemblyName>invented</AssemblyName></AssemblyInfo>
 <Base><BaseTypeName>System.Object</BaseTypeName></Base>
 <Interfaces><Interface><InterfaceName>Invented.ITurns</InterfaceName></Interface></Interfaces>
 <Docs><summary><para>Turns a <see cref="T:Invented.Cog" />.</para></summary>
  <remarks><block subset="none" type="note"><para>Invented.</para></block></remarks></Docs>
 <Members>
  <Member MemberName="Turn">
   <MemberSignature Language="C#" Value="public int Turn(int times);" />
   <MemberType>Method</MemberType>
   <ReturnValue><ReturnType>System.Int32</ReturnType></ReturnValue>
   <Parameters><Parameter Name="times" Type="System.Int32" /></Parameters>
   <Docs><summary>Turns <paramref name="times" /> times.</summary><param name="times">How often.</param>
    <returns>The count.</returns><exception cref="T:Invented.Stuck">It is stuck.</exception></Docs>
  </Member>
  <Member MemberName="Turn">
   <MemberSignature Language="C#" Value="public int Turn();" />
   <MemberType>Method</MemberType><ReturnValue /><Parameters /><Docs />
  </Member>
 </Members>
</Type>
</Types></Libraries>
"""


def zipped(data: bytes = XML, name: str = clilib.MEMBER) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(name, data)
    return out.getvalue()


PDF, _ = standard()
ZIP = zipped()
PDF_URL = "https://ecma-international.org/wp-content/uploads/invented.pdf"
ZIP_URL = "https://ecma-international.org/wp-content/uploads/invented.zip"


def cat() -> Catalogue:
    extra = Companion("cli-xml", "Invented XML", ZIP_URL, len(ZIP), sha256(ZIP))
    edition = Edition(
        "335",
        6,
        "ECMA-335",
        "Invented infrastructure",
        "6th edition",
        "https://example.invalid/335",
        PDF_URL,
        len(PDF),
        sha256(PDF),
        "partitions",
        (extra,),
    )
    return Catalogue(Terms("l", "volume", "u", "d", "s"), (edition,))


def fetch(url: str, max_bytes: int) -> bytes:
    return ZIP if url.endswith(".zip") else PDF


@pytest.fixture(autouse=True)
def _invented_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(partitions, "pdftotext_pages", lambda *_a, **_k: PAGES)
    monkeypatch.setattr("primarysource.fetch.time.sleep", lambda _s: None)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    import_edition(tmp_path / "ecma", "335", cat=cat(), transport=fetch)
    return tmp_path / "ecma"


def test_the_packaged_catalogue_pins_ecma_335_and_its_xml() -> None:
    edition = packaged_catalogue().edition("335")
    assert (edition.edition, edition.layout, edition.size) == (6, "partitions", 4982145)
    assert edition.sha256 == "8c1decf6d482f020776a12dd601537e024d5d5f30df130a3ea3bbf3c51adb1d6"
    (xml,) = edition.companions
    assert (xml.key, xml.size) == ("cli-xml", 851681)
    assert xml.source_url.startswith("https://ecma-international.org/")


def test_partition_clauses_are_cut_where_numbers_move_forward() -> None:
    sections, found = partitions.cut_partitions(PAGES)
    by_id = {s["id"]: s for s in sections}
    assert [s["id"] for s in sections[:5]] == ["I", "I.1", "I.1.1", "I.A", "II"]
    assert "II.1 for gadgets." in by_id["I.1"]["text"]  # a wrapped cross-reference is text, not a heading
    assert by_id["I.1.1"]["text"].startswith("• A small widget")
    assert by_id["I.A"]["title"] == "Spares"
    assert by_id["III.3.1"]["title"] == "zap - zap a value of a variable type"
    assert by_id["III.3.2"]["title"] == "zop - zop"
    assert by_id["III.3.2"]["text"].startswith("Description Zops.")
    assert by_id["VI.B"]["title"] == "Sample programs"
    assert "widget 1" not in by_id["VI.B"]["text"]  # the index is not part of the last annex
    assert found == 7


def test_text_without_partitions_is_refused() -> None:
    with pytest.raises(LibError, match="no partition headings"):
        partitions.cut_partitions(["1 Scope\nPlain numbered text.\n"])


def test_the_xml_gives_types_members_and_documentation() -> None:
    lib = clilib.parse(XML)
    widget = lib.type("invented.widget")
    assert widget is lib.type("Widget")
    assert (widget.library, widget.assembly, widget.base) == ("BCL", "invented", "System.Object")
    assert widget.interfaces == ("Invented.ITurns",)
    assert widget.summary == "Turns a Invented.Cog."
    assert widget.remarks == "[note] Invented."
    turn = widget.members[0]
    assert turn.signature("ILAsm") == "public int Turn(int times);"
    assert turn.parameters == (("times", "System.Int32"),)
    assert turn.summary == "Turns times times."
    assert turn.exceptions == (("Invented.Stuck", "It is stuck."),)
    with pytest.raises(LibError, match="no CLI type"):
        lib.type("Sprocket")
    assert 'FullName="Invented.Widget&lt;T&gt;"' in clilib.xml_of(XML, widget.full_name)


@pytest.mark.parametrize("data", [b"<Other/>", b"not xml"])
def test_other_documents_are_refused(data: bytes) -> None:
    with pytest.raises(LibError):
        clilib.parse(data)


def test_a_zip_without_the_xml_is_refused() -> None:
    with pytest.raises(LibError, match="XML zip"):
        clilib.read_member(zipped(name="other.xml"))


def test_import_stores_the_xml_and_the_clauses(home: Path) -> None:
    entry = read_record(home)["editions"]["335-6"]
    assert entry["companions"] == {"cli-xml": sha256(ZIP)}
    assert (home / "335-6.cli-xml.zip").read_bytes() == ZIP
    assert clilib.xml_data(home) == XML
    assert "A gadget hums." in library.read("335§II.1", home=home)


def test_a_wrong_companion_writes_nothing(tmp_path: Path) -> None:
    with pytest.raises(LibError, match="sha256|digest"):
        import_edition(tmp_path / "ecma", "335", cat=cat(), transport=lambda _u, _m: PDF)
    assert not (tmp_path / "ecma" / "335-6.pdf").exists()


def test_a_supplied_pdf_fetches_nothing_and_says_what_is_missing(tmp_path: Path) -> None:
    supplied = tmp_path / "own.pdf"
    supplied.write_bytes(PDF)
    result = import_edition(tmp_path / "ecma", "335", cat=cat(), file=supplied)
    assert (result.requests, result.companions, result.missing) == (0, (), ("cli-xml",))
    with pytest.raises(LibError, match="not imported"):
        clilib.xml_data(tmp_path / "ecma")
    archive = tmp_path / "own.zip"
    archive.write_bytes(ZIP)
    result = import_edition(tmp_path / "ecma", "335", cat=cat(), file=supplied, companion_files={"cli-xml": archive})
    assert result.companions == ("cli-xml",)


def test_a_changed_zip_is_refused(home: Path) -> None:
    (home / "335-6.cli-xml.zip").write_bytes(zipped(XML + b" "))
    with pytest.raises(LibError, match="does not match"):
        clilib.load(home)


def test_the_cli_views_page_and_cite(home: Path) -> None:
    assert "Invented.Widget<T>  [BCL]" in cliapi.types(home=home)
    assert cliapi.types("widget turn", home=home).count("Turn") == 1  # overloads give one line
    assert cliapi.types("sprocket", home=home).startswith("no matches")
    with pytest.raises(LibError, match="no library"):
        cliapi.types(library="Nope", home=home)
    shown = cliapi.show("Widget", home=home)
    assert "public class Widget<T>" in shown
    assert "members (2):" in shown
    assert "cite: Ecma International, ECMA-335" in shown
    first = cliapi.show("Widget", "turn", max_tokens=5, home=home)
    assert "throws Invented.Stuck: It is stuck." in first
    assert "next: start=1" in first
    assert "public int Turn();" in cliapi.show("Widget", "Turn", start=1, home=home)
    with pytest.raises(LibError, match="no member"):
        cliapi.show("Widget", "Spin", home=home)
    for dotted in ("Invented.Widget<T>.Turn", "Invented.Widget.Turn", "widget.turn"):
        assert "throws Invented.Stuck: It is stuck." in cliapi.show(dotted, home=home)
    with pytest.raises(LibError, match="no CLI type"):
        cliapi.show("Widget.Spin", home=home)
    with pytest.raises(LibError, match="no signatures in"):
        cliapi.show("Widget", language="Java", home=home)
    assert "<TypeSignature" in cliapi.xml("Widget", home=home)


def test_the_command_line_writes_the_whole_xml(
    home: Path, monkeypatch: pytest.MonkeyPatch, capfdbinary: pytest.CaptureFixture[bytes]
) -> None:
    monkeypatch.setattr(library, "default_home", lambda: home)
    assert main(["cli", "xml"]) == 0
    assert capfdbinary.readouterr().out == XML
