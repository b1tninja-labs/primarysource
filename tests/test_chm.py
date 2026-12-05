"""The chm collection (`cl.collection_chm`): import, read, outline, search, cite, the command line and refs."""

from __future__ import annotations

from pathlib import Path

import chmfixture as fx
import pytest

from primarysource import registry
from primarysource.chm import library, store
from primarysource.chm.cli import main
from primarysource.chm.refs import GRAMMAR, section_id
from primarysource.errors import LibError

PAGE = "<html><head><title>{0}</title></head><body><h1>{0}</h1><p>{1}</p><p>Second part.</p></body></html>"


def _page(title: str, text: str) -> bytes:
    return PAGE.format(title, text).encode()


def _write(path: Path, title: str = "Widget Help") -> Path:
    contents = [(1, "Widgets", ""), (2, "Turning", "html/turn widget.htm"), (2, "Gone", "html/gone.htm")]
    path.write_bytes(
        fx.build(
            {
                "#SYSTEM": fx.system(title, contents="toc.hhc"),
                "toc.hhc": fx.hhc(contents),
                "html/turn widget.htm": _page("Turning", "Turn the amber knob."),
                "html/unlisted.htm": _page("Unlisted", "A sprocket nobody indexed."),
            }
        )
    )
    return path


@pytest.fixture
def home(tmp_path: Path) -> Path:
    store.import_file(tmp_path / "home", _write(tmp_path / "Widget Help.chm"))
    return tmp_path / "home"


def test_the_collection_is_registered() -> None:
    collection = registry.load("chm")
    assert collection.prefix == "chm_"
    assert collection.grammar.parse("chm:widget§a.htm¶2").para == 2


def test_refs_encode_what_a_ref_cannot_hold() -> None:
    assert section_id("a b/50%#§¶:.htm") == "a%20b/50%25%23%C2%A7%C2%B6%3A.htm"
    parsed = GRAMMAR.parse(f"chm:doc§{section_id('turn widget.htm')}¶3")
    assert (parsed.doc, parsed.section, parsed.para) == ("doc", "turn%20widget.htm", 3)
    for bad in ("chm:doc#anchor", "chm:doc:1-4", "§a.htm"):
        with pytest.raises(LibError):
            GRAMMAR.parse(bad)


def test_topics_follow_the_contents_then_the_unlisted_files(home: Path) -> None:
    text = library.outline("widget-help", home=home)
    assert text.splitlines()[:4] == [
        "Widget Help  [chm:widget-help, 3 topics]",
        "Widgets  chm:widget-help§book-1",
        "  Turning  chm:widget-help§html/turn%20widget.htm",
        "Unlisted  chm:widget-help§html/unlisted.htm",
    ]
    assert "1 contents entries name a topic that is not in the file" in text


def test_reading_a_book_reads_what_it_holds_and_pages_by_block(home: Path) -> None:
    text = library.read("chm:widget-help§book-1", home=home)
    assert "§html/turn%20widget.htm Turning" in text and "amber knob" in text and "sprocket" not in text
    assert "unit: block" in text and "cite: Widget Help, “Widgets” (book-1) [Widget Help.chm, sha256:" in text
    first = library.read("chm:widget-help§html/turn%20widget.htm", max_tokens=1, home=home)
    assert "next: chm:widget-help§html/turn%20widget.htm¶2" in first
    assert "amber knob" in library.read("chm:widget-help§html/turn%20widget.htm¶2", home=home)


def test_search_cite_and_docs(home: Path) -> None:
    assert library.search("sprocket", home=home).startswith("chm:widget-help§html/unlisted.htm  Unlisted: ")
    assert library.search("nonexistentword", home=home).strip() == "no matches"
    cited = library.cite("chm:widget-help§html/unlisted.htm¶2", home=home)
    assert "cite: Widget Help, “Unlisted” (html/unlisted.htm) ¶2" in cited and "span: sha256:" in cited
    assert "(3 topics; source unchanged)" in library.docs(home=home)


def test_errors_name_the_remedy(home: Path, tmp_path: Path) -> None:
    with pytest.raises(LibError, match="no help files"):
        library.search("x", home=tmp_path / "empty")
    with pytest.raises(LibError, match="not imported"):
        library.read("chm:other", home=home)
    with pytest.raises(LibError, match="no topic"):
        library.read("chm:widget-help§nope.htm", home=home)


def test_two_files_do_not_share_an_id_and_a_failed_import_records_nothing(home: Path, tmp_path: Path) -> None:
    other = tmp_path / "elsewhere"
    other.mkdir()
    clash = _write(other / "Widget Help.chm", title="Another")
    with pytest.raises(LibError, match="other contents") as caught:
        store.import_file(home, clash)
    assert "--as" in caught.value.hint
    assert store.import_file(home, clash, doc="another").doc == "another"
    broken = tmp_path / "broken.chm"
    broken.write_bytes(b"ITSF" + bytes(300))
    done, skipped = store.import_folder(tmp_path / "fresh", tmp_path)
    assert [r.doc for r in done] == ["widget-help"]
    assert [name for name, _ in skipped] == ["broken.chm"]
    assert list(store.read_record(tmp_path / "fresh")["documents"]) == ["widget-help"]


def test_the_command_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_CHM_HOME", str(tmp_path / "home"))
    source = _write(tmp_path / "w.chm")
    assert main(["import", str(source), "--as", "w"]) == 0
    assert "imported chm:w (Widget Help): 3 topics" in capsys.readouterr().out
    assert main(["search", "amber"]) == 0
    assert "chm:w§html/turn%20widget.htm" in capsys.readouterr().out
    assert main(["read", "chm:missing"]) == 1
    assert "error:" in capsys.readouterr().err


def test_chm_vectors_build_and_a_hybrid_search_names_its_engine(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("numpy")
    from ollamafixture import serve

    from primarysource import vectors

    monkeypatch.setattr(library, "default_home", lambda: home)
    monkeypatch.delenv("PRIMARYSOURCE_HYBRID", raising=False)
    plain = library.search("amber knob", home=home)
    assert "engine:" not in plain  # a plain search is unchanged
    with serve() as fake:
        monkeypatch.setenv("PRIMARYSOURCE_OLLAMA_URL", fake.url)
        assert "engine: keyword (hybrid unavailable)" in library.search("amber knob", home=home, hybrid=True)
        assert main(["vectors", "build", "--model", "fake-embed"]) == 0
        assert main(["vectors", "status"]) == 0
        assert "fake-embed" in capsys.readouterr().out
        mixed = library.search("amber knob", home=home, hybrid=True)
        assert "engine: hybrid fake-embed" in mixed
        assert {line.split("  ")[0] for line in mixed.splitlines() if line.startswith("chm:")} >= {
            line.split("  ")[0] for line in plain.splitlines() if line.startswith("chm:")
        }
        monkeypatch.setenv("PRIMARYSOURCE_HYBRID", "1")
        assert "engine: hybrid fake-embed" in library.search("amber knob", home=home)
    assert vectors.sidecar_path(home / "index.sqlite").is_file()
