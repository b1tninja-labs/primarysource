"""`ieee802 download`: the Xplore client SDK over an invented account and invented PDFs. Nothing goes on the
network; `Xplore.request` is replaced, so the tests pin what the SDK asks for, not what IEEE answers."""

from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

import pytest
from pdffixture import standard

from primarysource import cli
from primarysource.errors import LibError
from primarysource.ieee import getprogram, ieee802, xplore

pytest.importorskip("pypdf")


@pytest.fixture
def account(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("PRIMARYSOURCE_IEEE802_HOME", raising=False)  # it would win over _HOME
    monkeypatch.setenv("PRIMARYSOURCE_IEEE802_ACCEPT_TERMS", "1")
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("IEEE_EMAIL", "inventor@example.com")
    monkeypatch.setenv("IEEE_PASSWORD", "invented")
    monkeypatch.setattr("webbrowser.open", lambda url: pytest.fail(f"opened {url}"))
    folder = tmp_path / "Downloads"
    folder.mkdir()
    return folder


@pytest.fixture
def catalogue(account: Path) -> None:
    """The owner's GET catalogue: the three documents the tests fetch, in the order the runs walk them."""
    items = [
        getprogram.Item("802.3-2022", "Ethernet", "Active", "1001"),
        getprogram.Item("802.3db-2022", "100Gb/s", "Active", "1002"),
        getprogram.Item("802.3zz-2024", "Later", "Active", "1003"),
    ]
    path = getprogram.catalog_path()
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps([asdict(item) for item in items]), encoding="utf-8")


class FakeXplore:
    """Answers the two endpoints from a fixed script; records what was asked of it. A login reply of `{"errorCode":
    -211}` is the concurrency refusal the live probe met; `pdf_replies` answers each `pdf()` in order."""

    def __init__(self, *, refusal: str | None = None) -> None:
        self.refusal = refusal
        self.logins = 0
        self.pdfs: list[str] = []

    def login(self) -> None:
        self.logins += 1
        if self.refusal is not None:
            raise LibError(f"IEEE Xplore login: {self.refusal}", "close another session")

    def pdf(self, number: str, dest: Path, *, referer: str | None = None) -> tuple[str, int]:
        self.pdfs.append(number)
        body = standard()[0]
        name = Path(dest).name  # the folder's name is the one the catalogue gave: the import reads it back
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(body)
        return name, len(body)


def test_one_designation_fetches_and_imports_through_the_session(
    account: Path, catalogue: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = FakeXplore()
    monkeypatch.setattr(xplore, "Xplore", lambda *a: session)
    assert cli.main(["ieee802", "download", "802.3-2022", "--downloads", str(account)]) == 0
    assert session.pdfs == ["1001"] and session.logins == 1
    assert (account / "8023-2022.pdf").read_bytes() == standard()[0]
    assert ieee802.installed_designations() == ["802.3-2022"]
    assert "fetched 8023-2022.pdf" in capsys.readouterr().out


def test_a_family_is_one_login_and_one_pdf_per_document(
    account: Path, catalogue: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = FakeXplore()
    monkeypatch.setattr(xplore, "Xplore", lambda *a: session)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    assert cli.main(["ieee802", "download", "--family", "802.3", "--downloads", str(account)]) == 0
    assert session.pdfs == ["1001", "1002", "1003"]  # one request per document
    assert session.logins == 1  # the family run logs in once and hands the session to every document
    assert ieee802.installed_designations() == ["802.3-2022", "802.3db-2022", "802.3zz-2024"]
    said = capsys.readouterr().out
    assert "3 document(s) of 802.3 to fetch" in said
    assert "3 fetched and imported" in said


def test_what_is_imported_is_not_fetched_again(
    account: Path, catalogue: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = FakeXplore()
    monkeypatch.setattr(xplore, "Xplore", lambda *a: session)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    assert cli.main(["ieee802", "download", "802.3-2022", "--downloads", str(account)]) == 0
    session.pdfs.clear()
    session.logins = 0
    assert cli.main(["ieee802", "download", "--family", "802.3", "--downloads", str(account)]) == 0
    assert session.pdfs == ["1002", "1003"]  # the imported one costs no request
    assert session.logins == 1


def test_a_stated_login_refusal_is_reported_not_looped(
    account: Path, catalogue: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = FakeXplore(refusal="Your institution or membership concurrency limit has been reached.")
    monkeypatch.setattr(xplore, "Xplore", lambda *a: session)
    assert cli.main(["ieee802", "download", "--family", "802.3", "--downloads", str(account)]) == 1
    assert session.logins == 1  # the refusal is reported once, never retried in a loop
    assert "concurrency limit" in capsys.readouterr().err


def test_the_login_form_is_posted_once_and_a_stated_refusal_not_retried(
    account: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real `Xplore.login`: the POST the browser's sign-in modal makes, and a refusal like the live probe's
    errorCode -211 ends the run instead of being retried."""
    asked: list[bytes] = []

    def fake(
        self: xplore.Xplore,
        url: str,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        max_bytes: int = 8_000_000,
    ) -> tuple[int, dict[str, str], bytes]:
        asked.append(data or b"")
        return (
            200,
            {},
            b'{"errorReason": "Your institution or membership '
            b'concurrency limit has been reached.", "errorCode": -211}',
        )

    monkeypatch.setattr(xplore.Xplore, "request", fake)
    with pytest.raises(LibError, match="concurrency limit"):
        xplore.Xplore("inventor@example.com", "invented").login()
    assert len(asked) == 1
    assert b"username=inventor%40example.com" in asked[0]


def test_no_credentials_is_the_envs_remedy(account: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("IEEE_EMAIL")
    monkeypatch.delenv("IEEE_PASSWORD")
    with pytest.raises(LibError) as raised:
        xplore.Xplore(*xplore.credentials_from_env())
    assert "IEEE_EMAIL" in raised.value.as_text()
    assert ".env" in raised.value.as_text()


def test_the_terms_gate_gates_the_download(
    account: Path, catalogue: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_IEEE802_ACCEPT_TERMS", "0")
    session = FakeXplore()
    monkeypatch.setattr(xplore, "Xplore", lambda *a: session)
    assert cli.main(["ieee802", "download", "--family", "802.3", "--downloads", str(account)]) == 1
    assert "PRIMARYSOURCE_IEEE802_ACCEPT_TERMS" in capsys.readouterr().err
    assert session.logins == 0  # no login, no request: the gate is checked before the session is built


def test_the_live_client_posts_the_form_and_writes_the_whole_pdf(
    account: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real `Xplore` against an invented connection: one POST to the account form, then one GET of the PDF,
    written to disk under the name the response carries."""
    pdf = standard()[0]
    replies: list[tuple[str, bytes]] = [
        (
            "https://ieeexplore.ieee.org/servlet/LoginModalController",
            b'{"userInfo": {"emailAddress": "inventor@example.com"}}',
        ),
        (
            "https://ieeexplore.ieee.org/stampPDF/getPDF.jsp",
            pdf,
        ),
    ]
    asked: list[tuple[str, bytes]] = []

    def fake_open(
        self: xplore.Xplore,
        url: str,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        max_bytes: int = 8_000_000,
    ) -> tuple[int, dict[str, str], bytes]:
        asked.append((url, data or b""))
        _, body = next((prefix, r) for prefix, r in replies if url.startswith(prefix.split("?")[0]))
        headers_out = {"content-type": "application/pdf"}
        if url.endswith("LoginModalController"):
            headers_out = {}
        else:
            headers_out["content-disposition"] = 'inline; filename="8023-2022.pdf";'
        return 200, headers_out, body

    monkeypatch.setattr(xplore.Xplore, "request", fake_open)
    session = xplore.Xplore("inventor@example.com", "invented")
    name, size = session.pdf("1001", account / "8023-2022.pdf")
    assert (name, size) == ("8023-2022.pdf", len(pdf))
    assert (account / "8023-2022.pdf").read_bytes() == pdf
    assert asked[0][0].endswith("/servlet/LoginModalController")
    assert b"username=inventor%40example.com" in asked[0][1] or b"username=inventor@example.com" in asked[0][1]
    assert asked[1][0].startswith("https://ieeexplore.ieee.org/stampPDF/getPDF.jsp?tp=&arnumber=1001")
