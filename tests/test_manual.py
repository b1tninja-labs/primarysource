"""`primarysource manual`: the owner's own fetch and add (`cl.manual_sources`).

Everything is invented: the hosts are not fetched (a fake transport serves bytes), robots.txt text is made up, and
the "files" are a few bytes that are not any publisher's document.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primarysource import cli, manual
from primarysource.errors import LibError
from primarysource.manual import File, Source

SOURCE = Source(
    "demo",
    "An invented specification",
    "Invented Publisher",
    "https://docs.example.org/spec/",
    (File("https://docs.example.org/files/spec-1.pdf", "spec-1.pdf", 9),),
    "fetch",
    "an invented reason",
)
BODY = b"%PDF-demo"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setitem(manual.SOURCES, "demo", SOURCE)
    monkeypatch.delenv(SOURCE.terms.variable, raising=False)
    return tmp_path / "manual-home"


def fetch_it(home: Path, robots: str | None, accepted: bool = True) -> tuple[list[str], list[str]]:
    seen: list[str] = []

    def transport(url: str, limit: int) -> bytes:
        seen.append(url)
        return BODY

    env = {SOURCE.terms.variable: "1"} if accepted else {}
    lines = manual.fetch_source("demo", environ=env, transport=transport, robots=lambda _url: robots, home=home)
    return lines, seen


def test_nothing_is_fetched_until_the_owner_has_set_the_variable(home: Path) -> None:
    with pytest.raises(LibError) as raised:
        fetch_it(home, None, accepted=False)
    assert SOURCE.terms.variable in raised.value.hint
    assert not home.exists()


def test_a_fetch_stores_the_file_and_records_its_size_and_digest(home: Path) -> None:
    lines, seen = fetch_it(home, None)
    assert seen == ["https://docs.example.org/files/spec-1.pdf"]
    assert (home / "demo" / "spec-1.pdf").read_bytes() == BODY
    files = json.loads((home / "demo" / "manifest.json").read_text())["files"]
    assert files["spec-1.pdf"]["size"] == len(BODY)
    assert files["spec-1.pdf"]["sha256"] in lines[0]
    assert "no collection reads this yet" in lines[-1]


def test_a_changed_file_is_reported_against_the_copy_fetched_before(home: Path) -> None:
    fetch_it(home, None)
    manifest = home / "demo" / "manifest.json"
    data = json.loads(manifest.read_text())
    data["files"]["spec-1.pdf"]["sha256"] = "0" * 64
    manifest.write_text(json.dumps(data))
    lines, _ = fetch_it(home, None)
    assert "differs from the copy fetched before" in lines[0]


@pytest.mark.parametrize(
    ("robots", "allowed"),
    [
        ("User-agent: *\nDisallow: /files/\n", False),
        ("User-agent: *\nDisallow: /files/\nAllow: /files/spec-1.pdf\n", True),
        ("User-agent: *\nDisallow: /*/spec-1.pdf$\n", False),
        ("User-agent: *\nDisallow: /*/archive/\n", True),
        ("User-agent: primarysource-importer\nDisallow: /\n\nUser-agent: *\nAllow: /\n", False),
        ("User-agent: otherbot\nDisallow: /\n", True),
        (None, True),
    ],
)
def test_robots_rules_decide_before_anything_is_requested(home: Path, robots: str | None, allowed: bool) -> None:
    if allowed:
        _, seen = fetch_it(home, robots)
        assert len(seen) == 1
        return
    with pytest.raises(LibError) as raised:
        fetch_it(home, robots)
    assert "robots.txt disallows" in raised.value.message
    assert not (home / "demo" / "spec-1.pdf").exists()


def test_a_crawl_delay_lengthens_the_wait_between_requests() -> None:
    rules = manual.parse_robots("User-agent: *\nCrawl-delay: 10\nDisallow: /private/\n")
    assert rules.crawl_delay == 10
    assert rules.allows("/public/x")
    assert not rules.allows("/private/x")


def test_a_by_hand_source_needs_an_address_from_the_owner_before_it_is_fetched(home: Path) -> None:
    env = {"PRIMARYSOURCE_MANUAL_UPNP_ARCH_ACCEPT_TERMS": "1"}
    with pytest.raises(LibError) as raised:
        manual.fetch_source("upnp_arch", environ=env, home=home)
    assert "--url" in raised.value.hint
    assert "manual add upnp_arch" in raised.value.hint
    assert not home.exists()
    seen: list[str] = []

    def transport(url: str, limit: int) -> bytes:
        seen.append(url)
        return BODY

    url = "https://files.example.org/a/spec.pdf"
    manual.fetch_source("upnp_arch", environ=env, transport=transport, robots=lambda _u: None, home=home, urls=[url])
    assert seen == [url]
    assert (home / "upnp_arch" / "spec.pdf").read_bytes() == BODY


def test_robots_txt_still_binds_a_file_the_owner_names(home: Path) -> None:
    env = {"PRIMARYSOURCE_MANUAL_UPNP_ARCH_ACCEPT_TERMS": "1"}
    with pytest.raises(LibError) as raised:
        manual.fetch_source(
            "upnp_arch",
            environ=env,
            robots=lambda _u: "User-agent: *\nDisallow: /a/\n",
            home=home,
            urls=["https://files.example.org/a/spec.pdf"],
        )
    assert "robots.txt disallows" in raised.value.message
    assert not (home / "upnp_arch").exists()


def test_a_file_saved_by_hand_is_recorded_with_its_digest(home: Path, tmp_path: Path) -> None:
    saved = tmp_path / "Downloaded Name.pdf"
    saved.write_bytes(BODY)
    lines = manual.add("demo", saved, environ={SOURCE.terms.variable: "1"}, home=home)
    assert (home / "demo" / "Downloaded Name.pdf").read_bytes() == BODY
    entry = json.loads((home / "demo" / "manifest.json").read_text())["files"]["Downloaded Name.pdf"]
    assert entry["source"] == "by hand"
    assert entry["sha256"] in lines[0]
    with pytest.raises(LibError):
        manual.add("demo", saved, environ={}, home=home / "other")


def test_an_unknown_source_names_the_ones_there_are(home: Path) -> None:
    with pytest.raises(LibError) as raised:
        manual.add("nope", Path("x"), environ={}, home=home)
    assert "demo" in raised.value.hint
    assert "upnp_arch" in raised.value.hint


def test_every_catalogued_source_says_why_and_by_hand_ones_carry_no_file_urls() -> None:
    for source in manual.SOURCES.values():
        if source.name == "demo":
            continue
        assert source.why
        assert source.page.startswith("https://")
        assert source.mode in ("fetch", "by-hand")
        assert source.mode == "fetch" or not source.files
        assert "_" in source.terms.variable
        assert all(f.url.startswith("https://") for f in source.files)


def test_the_commands_list_and_show_without_the_network(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_MANUAL_HOME", str(home))
    assert cli.main(["manual", "list"]) == 0
    listed = capsys.readouterr().out
    assert "ecma424" in listed
    assert "upnp_arch" in listed
    assert cli.main(["manual", "show", "pcsc"]) == 0
    shown = capsys.readouterr().out
    assert "by hand" in shown
    assert "PRIMARYSOURCE_MANUAL_PCSC_ACCEPT_TERMS=1" in shown
    assert cli.main(["manual", "fetch", "ecma424"]) == 1
    assert "PRIMARYSOURCE_MANUAL_ECMA424_ACCEPT_TERMS" in capsys.readouterr().out
