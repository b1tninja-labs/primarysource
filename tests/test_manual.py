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
    monkeypatch.delenv("PRIMARYSOURCE_ACCEPT_TERMS", raising=False)
    monkeypatch.delenv("PRIMARYSOURCE_MANUAL_ECMA424_ACCEPT_TERMS", raising=False)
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


ENV = {"PRIMARYSOURCE_MANUAL_UPNP_ARCH_ACCEPT_TERMS": "1"}


def fetch_urls(home: Path, urls: list[str], robots: str | None = None) -> list[str]:
    return manual.fetch_source(
        "upnp_arch",
        environ=ENV,
        transport=lambda url, limit: BODY,
        robots=lambda _u: robots,
        sleep=lambda _seconds: None,
        home=home,
        urls=urls,
    )


@pytest.mark.parametrize(
    ("robots", "target", "allowed"),
    [
        ("\ufeffUser-agent: *\nDisallow: /\n", "/x", False),
        ("User-agent: primary\nDisallow: /\n", "/x", True),
        ("User-agent: source\nDisallow: /\n", "/x", True),
        ("User-agent: *\nDisallow: /*?\n", "/dl.php?id=3", False),
        ("User-agent: *\nDisallow: /caf\u00e9/\n", "/caf%C3%A9/x", False),
        ("User-agent: *\nDisallow: /a%2fb\n", "/a%2Fb", False),
        ("User-agent: *\nDisallow: /\n", "/", False),
    ],
)
def test_robots_matching_follows_the_rfc_on_the_cases_a_reviewer_found(
    robots: str, target: str, allowed: bool
) -> None:
    assert manual.parse_robots(robots).allows(target) is allowed


def test_an_absurd_crawl_delay_is_capped_and_a_nonsense_one_is_ignored() -> None:
    assert manual.parse_robots("User-agent: *\nCrawl-delay: 99999\n").crawl_delay == manual.MAX_CRAWL_DELAY
    assert manual.parse_robots("User-agent: *\nCrawl-delay: inf\n").crawl_delay == 0
    assert manual.parse_robots("User-agent: *\nCrawl-delay: -3\n").crawl_delay == 0


def test_a_dot_segment_cannot_step_around_a_disallow(home: Path) -> None:
    with pytest.raises(LibError) as raised:
        fetch_urls(home, ["https://files.example.org/ok/../private/x.pdf"], "User-agent: *\nDisallow: /private\n")
    assert "dot segment" in raised.value.message
    assert not (home / "upnp_arch").exists()


def test_the_query_string_and_an_empty_path_are_matched_too(home: Path) -> None:
    with pytest.raises(LibError):
        fetch_urls(home, ["https://files.example.org/dl.pdf?id=3"], "User-agent: *\nDisallow: /*?\n")
    with pytest.raises(LibError):
        fetch_urls(home, ["https://files.example.org"], "User-agent: *\nDisallow: /\n")


def test_a_later_files_robots_refusal_is_found_before_the_first_is_fetched(home: Path) -> None:
    with pytest.raises(LibError):
        fetch_urls(
            home,
            ["https://files.example.org/ok/a.pdf", "https://files.example.org/private/b.pdf"],
            "User-agent: *\nDisallow: /private/\n",
        )
    assert not (home / "upnp_arch").exists()


def test_the_interval_applies_between_files_of_one_host(home: Path) -> None:
    # Time is faked: only a request and a sleep move it, so a loaded machine cannot change the result.
    now = 1000.0
    starts: list[float] = []
    waits: list[float] = []

    def transport(url: str, limit: int) -> bytes:
        nonlocal now
        starts.append(now)
        now += 2.5  # the request takes a while, and that counts toward the interval
        return BODY

    def sleep(seconds: float) -> None:
        nonlocal now
        waits.append(seconds)
        now += seconds

    manual.fetch_source(
        "upnp_arch",
        environ=ENV,
        transport=transport,
        robots=lambda _u: "User-agent: *\nCrawl-delay: 7\n",
        clock=lambda: now,
        sleep=sleep,
        home=home,
        urls=["https://files.example.org/a.pdf", "https://files.example.org/b.pdf"],
    )
    assert starts == [1000.0, 1007.0]
    assert waits == [4.5]


@pytest.mark.parametrize(
    "url",
    [
        "https://files.example.org/a/manifest.json",
        "https://files.example.org/a/..",
        "https://files.example.org/a/NUL.pdf",
        "https://files.example.org/a/x%3Ay.pdf",
        "https://files.example.org/a/.hidden",
        "https://files.example.org/a/x.pdf.part",
    ],
)
def test_a_file_name_that_would_damage_the_folder_is_refused(home: Path, url: str) -> None:
    with pytest.raises(LibError):
        fetch_urls(home, [url])
    assert not (home / "upnp_arch").exists()


def test_two_addresses_with_one_file_name_are_refused(home: Path) -> None:
    with pytest.raises(LibError):
        fetch_urls(home, ["https://files.example.org/a/x.pdf", "https://files.example.org/b/x.pdf"])


def test_a_fetch_source_takes_addresses_on_its_own_hosts_only(home: Path) -> None:
    with pytest.raises(LibError) as raised:
        manual.fetch_source(
            "ecma424",
            environ={"PRIMARYSOURCE_MANUAL_ECMA424_ACCEPT_TERMS": "1"},
            robots=lambda _u: None,
            home=home,
            urls=["https://elsewhere.example.org/a.pdf"],
        )
    assert "is not a host of ecma424" in raised.value.message


def test_a_redirect_is_not_followed() -> None:
    handler = manual._NoRedirect()
    assert handler.redirect_request() is None  # type: ignore[func-returns-value]


def test_adding_a_file_named_for_the_manifest_or_already_stored_is_handled(home: Path, tmp_path: Path) -> None:
    env = {SOURCE.terms.variable: "1"}
    bad = tmp_path / "manifest.json"
    bad.write_text("{}")
    with pytest.raises(LibError):
        manual.add("demo", bad, environ=env, home=home)
    saved = tmp_path / "ok.pdf"
    saved.write_bytes(BODY)
    manual.add("demo", saved, environ=env, home=home)
    manual.add("demo", home / "demo" / "ok.pdf", environ=env, home=home)
    assert (home / "demo" / "ok.pdf").read_bytes() == BODY
