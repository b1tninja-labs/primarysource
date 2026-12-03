"""A whole series admitted by policy, over an invented catalogue: no ITU page, number or text is used here.

The recommendation numbers are made up (T.9xxx, X.9xxx) and the PDFs are four bytes after a `%PDF` marker, so
this runs with no corpus and no network.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from primarysource.errors import LibError
from primarysource.itu import admit, cli, corpus, mcp, sources

BODY = b"%PDF-1.4 invented body\n%%EOF\n"


def _asset(fmt: str = "PDF", access: str = "free", size: int = len(BODY)) -> dict[str, object]:
    return {"fmt": fmt, "lang": "E", "url": "x", "size": size, "posted": "2020-01-01", "access": access}


def _component(
    ident: str, *, section: str = "in force", status: str = "in force", assets: list[dict[str, object]] | None = None
) -> dict[str, object]:
    record: dict[str, object] = {
        "id": ident,
        "label": ident,
        "kind": "edition",
        "status": status,
        "section": section,
    }
    if section == "in force":
        record["assets"] = assets if assets is not None else [_asset()]
    return record


def _entry(rec: str, *components: dict[str, object]) -> dict[str, object]:
    return {"rec": rec, "title": f"Title of {rec}", "status": "active", "components": list(components)}


CATALOGUE_T: dict[str, dict[str, object]] = {
    "T.9001": _entry(
        "T.9001",
        _component("T-REC-T.9001-199802-I", assets=[_asset(size=len(BODY))]),
        _component("T-REC-T.9001-199401-S", section="superseded", status="superseded"),
        _component("T-REC-T.9001-199802-I!Err1", assets=[_asset()]) | {"kind": "erratum"},
    ),
    "T.9002": _entry("T.9002", _component("T-REC-T.9002-202001-I", assets=[_asset(), _asset("MSW", "ties")])),
    "T.9003": _entry("T.9003", _component("T-REC-T.9003-202001-I", assets=[_asset(access="ties")])),
    "T.9004": _entry("T.9004", _component("T-REC-T.9004-202607-P", status="in force (prepublished)")),
    "T.9005": _entry(
        "T.9005",
        _component("T-REC-T.9005-199901-I"),
        _component("T-REC-T.9005-200501-I"),
    ),
    "T.9006": {"rec": "T.9006", "title": "Listed only", "status": "active"},
    "T.9007": _entry("T.9007", _component("T-REC-T.9007-200101-S", section="superseded", status="superseded")),
}
CATALOGUE_X: dict[str, dict[str, object]] = {
    # A hand-registered number: the catalogue disagreeing must not change what resolves.
    "X.690": _entry("X.690", _component("T-REC-X.690-209901-I")),
    "X.506": _entry("X.506", _component("T-REC-X.506-202607-I")),
    "X.9001": _entry("X.9001", _component("T-REC-X.9001-201501-I")),
}


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    # These tests are about series admission with invented T.9xxx numbers; the real hand-pinned T and X.224
    # editions would be listed and synced beside them, so they are taken out of the registry for the test.
    bare = tuple(item for item in sources.IN_FORCE if item.rec not in ("T.125", "X.224"))
    monkeypatch.setattr(sources, "IN_FORCE", bare)
    monkeypatch.setattr(admit, "IN_FORCE", bare)
    (tmp_path / "catalog").mkdir()
    for letter, recs in (("T", CATALOGUE_T), ("X", CATALOGUE_X)):
        (tmp_path / "catalog" / f"series-{letter}.json").write_text(
            json.dumps({"series": letter, "updated": "2026-01-01T00:00:00Z", "recs": recs}), encoding="utf-8"
        )
    return tmp_path


def test_an_in_force_free_edition_resolves_by_number_alone(home: Path) -> None:
    item = sources.resolve("T.9001")
    assert (item.key, item.edition, item.status) == ("T.9001#1998-02", "02/1998", "in force")
    assert item.artifact == "T-REC-T.9001-199802-I!!PDF-E"
    assert item.pdf_url.endswith("id=T-REC-T.9001-199802-I!!PDF-E&type=items")
    assert item.octets == len(BODY) and item.sha256 == "" and item.title == "Title of T.9001"
    assert sources.resolve("T.9001#1998-02") == item
    assert sources.current("T.9001") == item


def test_a_superseded_edition_resolves_only_when_named(home: Path) -> None:
    named = sources.resolve("T.9001#1994-01")
    assert named.status == "superseded" and named.artifact == "T-REC-T.9001-199401-S!!PDF-E"
    assert sources.resolve("T.9001").key == "T.9001#1998-02", "a bare number never lands on a superseded edition"
    with pytest.raises(KeyError, match="in-force edition"):
        sources.current("T.9007")
    assert "name a superseded one as T.9007#yyyy-mm" in admit.explain("T.9007")
    assert sources.resolve("T.9007#2001-01").status == "superseded"


def test_restricted_prepublished_and_unsynced_editions_are_refused_with_the_reason(home: Path) -> None:
    for rec, reason in (
        ("T.9003", "no freely available English PDF"),
        ("T.9004", "restricted, or prepublished"),
        ("T.9006", "details were not synced"),
        ("T.9999", "not listed in the series T catalogue"),
    ):
        with pytest.raises(KeyError, match=reason):
            sources.resolve(rec)


def test_an_unadmitted_series_and_a_not_registered_number_are_refused(home: Path) -> None:
    with pytest.raises(KeyError, match="series 'Z' is not admitted"):
        sources.resolve("Z.9001")
    with pytest.raises(KeyError, match="TIES"):
        sources.resolve("X.506")
    assert "X.506" not in {item.rec for item in admit.editions("X")}


def test_two_in_force_editions_are_an_ambiguity_not_a_guess(home: Path) -> None:
    with pytest.raises(KeyError, match="several in-force editions: T.9005#1999-01, T.9005#2005-01"):
        sources.resolve("T.9005")
    assert sources.resolve("T.9005#2005-01").edition == "01/2005"


def test_the_hand_registered_editions_always_win(home: Path) -> None:
    assert sources.resolve("X.690") is sources.current("X.690")
    assert sources.resolve("X.690").sha256 == "6ac799a2d1ebed36abe39c9eac3586185bfb7db679f801e737189d6fdb1bbd6c"
    assert sources.resolve("X.690#2008-11").status == "superseded"
    assert "X.690#9901" not in {item.key for item in admit.editions("X")}


def test_with_no_catalogue_nothing_is_admitted_and_the_error_names_the_sync(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    with pytest.raises(KeyError, match="catalog sync T --details"):
        sources.resolve("T.9001")
    assert [item.key for item in admit.editions("T")] == ["T.125#1998-02"], "only the hand-pinned edition"
    assert sources.resolve("X.690").rec == "X.690"


def test_editions_lists_every_admitted_in_force_edition_of_a_series(home: Path) -> None:
    keys = [item.key for item in admit.editions("T")]
    assert keys == ["T.9001#1998-02", "T.9002#2020-01", "T.9005#1999-01", "T.9005#2005-01"]
    assert admit.editions("Z") == []


# --- pinning -----------------------------------------------------------------------------------------------------


class _Response(io.BytesIO):
    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


def _serve(monkeypatch: pytest.MonkeyPatch, body: bytes) -> list[str]:
    asked: list[str] = []

    def fake(request: urllib.request.Request, timeout: float = 0) -> _Response:
        asked.append(request.full_url)
        return _Response(body)

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    return asked


def test_the_first_fetch_pins_a_digest_and_later_resolutions_carry_it(home: Path, monkeypatch: Any) -> None:
    asked = _serve(monkeypatch, BODY)
    item = sources.resolve("T.9001")
    path = corpus.fetch(item)
    assert asked == [item.pdf_url] and path.read_bytes() == BODY
    digest = hashlib.sha256(BODY).hexdigest()
    assert corpus.recorded()["T.9001#1998-02"]["sha256"] == digest
    pinned = sources.resolve("T.9001")
    assert pinned.sha256 == digest and corpus.has(pinned)


def test_a_file_changed_after_the_pin_is_no_longer_there(home: Path, monkeypatch: Any) -> None:
    _serve(monkeypatch, BODY)
    corpus.fetch(sources.resolve("T.9001"))
    corpus.pdf_path(sources.resolve("T.9001")).write_bytes(b"%PDF tampered, same idea")
    pinned = sources.resolve("T.9001")
    assert not corpus.has(pinned)


def test_a_refetch_that_returns_other_bytes_is_refused_and_says_how_to_accept_them(
    home: Path, monkeypatch: Any
) -> None:
    _serve(monkeypatch, BODY)
    corpus.fetch(sources.resolve("T.9001"))
    _serve(monkeypatch, BODY + b"!")
    with pytest.raises(RuntimeError, match=r"does not match the registered .*fetch T.9001#1998-02 --repin"):
        corpus.fetch(sources.resolve("T.9001"), refresh=True)
    assert corpus.pdf_path(sources.resolve("T.9001")).read_bytes() == BODY


def test_a_first_fetch_that_disagrees_with_the_listed_size_is_not_pinned(home: Path, monkeypatch: Any) -> None:
    _serve(monkeypatch, BODY + b"!")
    with pytest.raises(RuntimeError, match="ITU's page lists"):
        corpus.fetch(sources.resolve("T.9001"))
    assert "T.9001#1998-02" not in corpus.recorded()


def test_a_superseded_edition_whose_download_is_a_login_page_is_refused(home: Path, monkeypatch: Any) -> None:
    _serve(monkeypatch, b"<html>login</html>")
    with pytest.raises(RuntimeError, match="not a PDF"):
        corpus.fetch(sources.resolve("T.9001#1994-01"))


# --- the surfaces --------------------------------------------------------------------------------------------------


def test_sync_series_fetches_every_admitted_edition_and_only_those(
    home: Path, monkeypatch: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    _serve(monkeypatch, BODY)
    built: list[str] = []

    def build(edition: sources.Edition) -> int:
        built.append(edition.key)
        return 3

    monkeypatch.setattr("primarysource.itu.index.build", build)
    assert cli.main(["sync", "--series", "T"]) == 0
    assert built == ["T.9001#1998-02", "T.9002#2020-01", "T.9005#1999-01", "T.9005#2005-01"]
    assert cli.main(["sync", "--series", "Z"]) == 2
    assert "nothing admitted" in capsys.readouterr().err


def test_info_and_browse_list_the_admitted_series(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["info"]) == 0
    assert "series T: 4 in-force editions admitted by policy, 0 fetched" in capsys.readouterr().out
    assert cli.main(["browse", "T"]) == 0
    assert "T.9002" in capsys.readouterr().out
    assert "T.9002" in mcp.itu_browse("T") and "T.9003" not in mcp.itu_browse("T")
    assert "T.9001#1998-02" in mcp.itu_info("T.9001")


def test_an_unknown_edition_in_an_admitted_series_carries_the_reason_in_its_hint(home: Path) -> None:
    with pytest.raises(LibError) as raised:
        mcp._edition("T.9003")
    assert "no freely available English PDF" in raised.value.as_text()
    with pytest.raises(LibError) as other:
        mcp._edition("Z.999")
    assert other.value.hint == "itu_info lists the registered editions"


def test_repin_accepts_new_bytes_for_an_admitted_edition_and_never_for_a_code_pinned_one(
    home: Path, monkeypatch: Any
) -> None:
    _serve(monkeypatch, BODY)
    corpus.fetch(sources.resolve("T.9001"))
    _serve(monkeypatch, BODY + b"!")
    # the listed size would now disagree, so the catalogue is updated the way a re-sync would
    catalogue = home / "catalog" / "series-T.json"
    text = catalogue.read_text(encoding="utf-8").replace(str(len(BODY)), str(len(BODY) + 1))
    catalogue.write_text(text, encoding="utf-8")
    assert cli.main(["fetch", "T.9001", "--repin"]) == 0
    assert corpus.recorded()["T.9001#1998-02"]["sha256"] == hashlib.sha256(BODY + b"!").hexdigest()
    with pytest.raises(RuntimeError, match="registered in code"):
        corpus.fetch(sources.resolve("X.690"), repin=True)


# --- fetch safety --------------------------------------------------------------------------------------------------


def _pinned_t9001(home: Path, monkeypatch: Any) -> Path:
    _serve(monkeypatch, BODY)
    return corpus.fetch(sources.resolve("T.9001"))


def test_a_failed_repin_leaves_the_old_pin_and_the_file(home: Path, monkeypatch: Any) -> None:
    path = _pinned_t9001(home, monkeypatch)
    pinned = hashlib.sha256(BODY).hexdigest()
    _serve(monkeypatch, b"<html>login</html>")
    assert cli.main(["fetch", "T.9001", "--repin"]) == 3
    assert corpus.recorded()["T.9001#1998-02"]["sha256"] == pinned
    assert path.read_bytes() == BODY and corpus.has(sources.resolve("T.9001"))
    path.write_bytes(b"%PDF tampered\n%%EOF")
    assert not corpus.has(sources.resolve("T.9001"))  # still verified against the old pin


def test_a_repin_whose_size_check_refuses_keeps_the_old_pin(home: Path, monkeypatch: Any) -> None:
    _pinned_t9001(home, monkeypatch)
    _serve(monkeypatch, BODY + b"!")  # the catalogue still lists the old size
    with pytest.raises(LibError, match="ITU's page lists"):
        corpus.fetch(sources.resolve("T.9001"), repin=True)
    assert corpus.recorded()["T.9001#1998-02"]["sha256"] == hashlib.sha256(BODY).hexdigest()


def test_a_repin_of_a_code_pinned_edition_is_refused_before_any_request(home: Path, monkeypatch: Any) -> None:
    asked = _serve(monkeypatch, BODY)
    with pytest.raises(LibError, match="registered in code"):
        corpus.fetch(sources.resolve("X.690"), repin=True)
    assert asked == []


def test_a_download_over_the_cap_is_stopped_and_leaves_nothing(home: Path, monkeypatch: Any) -> None:
    _serve(monkeypatch, BODY)
    monkeypatch.setattr(corpus, "MAX_FETCH_BYTES", 10)
    with pytest.raises(LibError, match="cap"):
        corpus.fetch(sources.resolve("T.9001"))
    assert list((home / "corpus").iterdir()) == [] and "T.9001#1998-02" not in corpus.recorded()


def test_a_body_without_an_eof_marker_is_refused_and_no_part_is_left(home: Path, monkeypatch: Any) -> None:
    _serve(monkeypatch, b"%PDF-1.4 cut short " + b"x" * 20)
    with pytest.raises(LibError, match="cut short"):
        corpus.fetch(sources.resolve("T.9002"))
    assert list((home / "corpus").iterdir()) == []


def test_a_failed_manifest_write_keeps_the_old_manifest_and_leaves_no_temp(home: Path, monkeypatch: Any) -> None:
    _pinned_t9001(home, monkeypatch)
    before = corpus.manifest_path().read_text(encoding="utf-8")
    _serve(monkeypatch, BODY)
    real = os.replace

    def replace(source: Any, target: Any) -> None:
        if Path(target).name == "manifest.json":
            raise OSError("disk full")
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    with pytest.raises(OSError, match="disk full"):
        corpus.fetch(sources.resolve("T.9002"))
    assert corpus.manifest_path().read_text(encoding="utf-8") == before
    assert [p.name for p in home.iterdir() if p.name.startswith("manifest")] == ["manifest.json"]


def test_a_corrupt_manifest_is_an_error_with_the_remedy_and_hand_registered_editions_still_resolve(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    corpus.manifest_path().write_text("{not json", encoding="utf-8")
    with pytest.raises(LibError) as raised:
        corpus.recorded()
    assert "delete" in raised.value.action and "drops every pin" in raised.value.action and raised.value.hint
    assert sources.resolve("X.690").key == "X.690#2021-02" and not corpus.has(sources.resolve("X.690"))
    with pytest.raises(LibError):
        sources.resolve("T.9001")  # admitted: needs the pin store
    with pytest.raises(LibError):
        mcp.itu_info("T.9001")
    assert cli.main(["fetch", "T.9001"]) == 3
    err = capsys.readouterr().err
    assert "error:" in err and "action:" in err and "Traceback" not in err


def test_a_manifest_that_is_not_an_object_is_an_error_too(home: Path) -> None:
    corpus.manifest_path().write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(LibError, match="not a JSON object"):
        corpus.recorded()


def test_a_file_already_on_disk_is_pinned_on_first_use_and_a_wrong_size_is_not(home: Path, monkeypatch: Any) -> None:
    _serve(monkeypatch, b"never asked")
    path = corpus.pdf_path(sources.resolve("T.9001"))
    path.parent.mkdir(parents=True)
    path.write_bytes(BODY + b"!")  # the catalogue lists len(BODY)
    with pytest.raises(LibError, match="ITU's page lists"):
        corpus.fetch(sources.resolve("T.9001"))
    assert "T.9001#1998-02" not in corpus.recorded()
    path.write_bytes(BODY)
    assert corpus.fetch(sources.resolve("T.9001")) == path
    assert corpus.recorded()["T.9001#1998-02"]["sha256"] == hashlib.sha256(BODY).hexdigest()
    path.write_bytes(BODY[:-1] + b"?")
    assert not corpus.has(sources.resolve("T.9001"))  # the pin now bites


def test_a_redirect_leaves_https_itu_only(home: Path) -> None:
    handler = corpus._ItuOnly()
    request = urllib.request.Request("https://www.itu.int/a")
    for bad in ("http://www.itu.int/b", "https://evil.example/b", "https://www.itu.int.evil.example/b"):
        with pytest.raises(LibError, match="may only come from"):
            handler.redirect_request(request, io.BytesIO(), 302, "Found", {}, bad)
    followed = handler.redirect_request(request, io.BytesIO(), 302, "Found", {}, "/c")
    assert followed is not None and followed.full_url == "https://www.itu.int/c"


def test_a_download_that_ended_on_another_host_is_refused_and_nothing_is_kept(home: Path, monkeypatch: Any) -> None:
    class Elsewhere(_Response):
        def geturl(self) -> str:
            return "https://evil.example/x.pdf"

    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=0: Elsewhere(BODY))
    with pytest.raises(LibError, match="may only come from"):
        corpus.fetch(sources.resolve("T.9001"))
    assert list((home / "corpus").iterdir()) == [] and "T.9001#1998-02" not in corpus.recorded()
