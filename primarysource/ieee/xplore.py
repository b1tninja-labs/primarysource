"""The IEEE Xplore client SDK: one signed-in session for the owner's own GET Program account.

The boundary, drawn in docs/ieee.md section 9e: the browser is still the only place a person signs in, accepts
IEEE's terms and is challenged by the bot manager. What is automated here is the step around those gates: the
owner's account, from `.env` (`IEEE_EMAIL` and `IEEE_PASSWORD`, the same convention as `ISO_EMAIL` and
`IEC_EMAIL`), signs in once over the account form (`/servlet/LoginModalController`, the same POST the browser's
sign-in modal sends), and then one document at a time fetches its GET PDF (`/stampPDF/getPDF.jsp`, the URL the
stamp page links to), which is the download the browser performs. The terms gate applies first: a client is built
only after `PRIMARYSOURCE_IEEE802_ACCEPT_TERMS` says yes, because fetching is obtaining the files the assertion
covers.

The rules the probes of 2026-12-14 measured, and the code keeps:

- Xplore answered the GET listing page with HTTP 200 and the PDF endpoint with the whole document (2,596,944
  bytes of `8021X-2020.pdf`, matching the browser's copy in its size within bytes) — but the account's login was
  once refused with errorCode -211, "institution or membership concurrency limit", so a login is never retried
  in a loop: one attempt, and the reply is reported, because a retry can cost the person a session elsewhere.
- A refused or challenged session is a stop, not an evasion: no CAPTCHA is solved, no bot manager is retried
  through, the document is left to the person's browser (`fetch` still opens the page), and the same LibError
  shape the IEC webstore client uses names the remedy.
- One request per document, a polite gap between documents, and nothing at all beyond the two endpoints: no
  listing replay, no search, no session probing. `catalog` and `sweep-har` still read the person's own capture.
"""

from __future__ import annotations

import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any

from primarysource.errors import LibError
from primarysource.terms import require_accepted

HOST = "ieeexplore.ieee.org"
BASE = f"https://{HOST}"
UA = "primarysource-ieee802 (GET Program client; the owner's own account)"
TIMEOUT = 120
PDF_LIMIT = 300_000_000  # the importer's own ceiling
GAP_SECONDS = 1.0
"""A pause between two documents in a family run: a burst of downloads is what flags an account."""
LOGIN_TRIES = 2
"""A transient login failure (a non-200 reply) may be tried once more; a stated refusal never is."""


def credentials_from_env(environ: dict[str, str] | None = None) -> tuple[str, str]:
    """`(IEEE_EMAIL, IEEE_PASSWORD)` from the environment (the CLI's `load_env` has read the checkout's `.env`)."""
    env = os.environ if environ is None else environ
    return (env.get("IEEE_EMAIL") or "").strip(), (env.get("IEEE_PASSWORD") or "").strip()


class Xplore:
    """One cookie jar and one login. Build it with `login()`; then `pdf()` fetches one document."""

    def __init__(self, email: str, password: str) -> None:
        if not email or not password:
            raise LibError(
                "IEEE Xplore credentials are not set",
                "",
                "set IEEE_EMAIL and IEEE_PASSWORD in .env (the ISO_ and IEC_ accounts use the same convention)",
            )
        self.email = email
        self.password = password
        self.jar = CookieJar()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar),
            urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        )
        self._signed_in = False

    def request(
        self,
        url: str,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        max_bytes: int = 8_000_000,
    ) -> tuple[int, dict[str, str], bytes]:
        hdrs = {"User-Agent": UA, "Accept": "*/*"}
        hdrs.update(headers or {})
        req = urllib.request.Request(url, data=data, headers=hdrs)  # noqa: S310 - only https names are given
        try:
            with self._opener.open(req, timeout=TIMEOUT) as resp:
                return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read(max_bytes)
        except urllib.error.HTTPError as exc:
            return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read(2_000_000)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LibError(f"{url}: {exc}", "check the network and retry") from exc

    def login(self) -> None:
        """Sign in through the account form the browser's sign-in modal posts to. One attempt, then a retry after
        a transient failure only: a stated refusal (`errorReason` in the reply, such as the membership
        concurrency limit) is reported, never looped over, because a retry can cost the person a session."""
        if self._signed_in:
            return
        fields = {
            "username": self.email,
            "password": self.password,
            "src2": "primarysource",
            "src3": "primarysource",
        }
        last: str = "no reply"
        for attempt in range(1, LOGIN_TRIES + 1):
            status, _, body = self.request(
                f"{BASE}/servlet/LoginModalController",
                data=urllib.parse.urlencode(fields).encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": BASE, "Referer": f"{BASE}/"},
            )
            if status != 200:
                last = f"HTTP {status}"
                if attempt < LOGIN_TRIES:
                    time.sleep(GAP_SECONDS * 2)
                continue
            try:
                reply: Any = json.loads(body)
            except ValueError:
                last = "the login page was not the account form"
                break
            if isinstance(reply, dict) and reply.get("errorCode") is not None:
                last = str(reply.get("errorReason") or f"errorCode {reply['errorCode']}")
                break  # a stated refusal is reported, never looped over: a retry can cost a session elsewhere
            self._signed_in = True
            return
        raise LibError(
            f"IEEE Xplore login: {last}",
            "close another Xplore session or tab, or sign in once in the browser; the concurrency limit frees "
            "when the other session ends",
        )

    def pdf(self, number: str, dest: Path, *, referer: str | None = None) -> tuple[str, int]:
        """Fetch one document's GET PDF into `dest`, through the session. Returns `(file name, bytes)`. The file
        name is the one the response names (`content-disposition`), else `<number>.pdf`. A reply that is not a
        whole PDF is refused, and the person's browser is the fallback the error names."""
        self.login()
        url = f"{BASE}/stampPDF/getPDF.jsp?tp=&arnumber={urllib.parse.quote(number)}"
        headers = {"Referer": referer or f"{BASE}/stamp/stamp.jsp?tp=&arnumber={urllib.parse.quote(number)}"}
        status, resp_headers, body = self.request(url, headers=headers, max_bytes=PDF_LIMIT)
        ctype = resp_headers.get("content-type") or ""
        if status != 200 or not body.startswith(b"%PDF-") or "pdf" not in ctype.lower():
            raise LibError(
                f"document {number}: HTTP {status} and not a PDF ({ctype or 'no content-type'})",
                "the session may have expired or a challenge intervened; download it in the browser instead "
                "(primarysource ieee802 fetch) and the library imports it",
            )
        name = _file_name(resp_headers.get("content-disposition", "")) or f"{number}.pdf"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        return name, len(body)


def _file_name(disposition: str) -> str | None:
    match = re.search(r'filename\*?="?([^";]+)"?', disposition, re.IGNORECASE)
    if match is None:
        return None
    name = match.group(1).strip()
    return name if Path(name).suffix.casefold() == ".pdf" else None


def fetch_one(
    number: str,
    name: str,
    dest: Path,
    *,
    client: Xplore | None = None,
    say: Any = None,
) -> Path:
    """Fetch one document by Xplore number into `dest/<name>`, import it, and name what happened. `client` is a
    session the caller holds (a family run reuses one login); a single fetch builds its own."""
    from primarysource.ieee import getprogram, ieee802_index, importer

    say = say or (lambda text: print(text, flush=True))
    listed = next((item for item in getprogram.load() if item.number == number), None)
    designation = listed.designation if listed else name[: -len(".pdf")]
    session = client or Xplore(*credentials_from_env())
    if client is None:
        session.login()
    got, size = session.pdf(number, dest / name, referer=listed.url if listed else None)
    say(f"fetched {got} ({size:,} bytes) into {dest}")
    report = importer.import_pdf(dest / got, designation)
    say(f"imported {report.edition}: {report.pages} pages")
    say(f"indexed {ieee802_index.build()} clause(s) into {ieee802_index.index_path()}")
    return dest / got


def fetch_family(
    family: str,
    *,
    folder: Path | None = None,
    superseded: bool = False,
    limit: int = 0,
    client: Xplore | None = None,
    say: Any = None,
    sleep: Any = time.sleep,
) -> tuple[int, int]:
    """Fetch and import the family's GET documents one at a time, one login for the whole run. Returns
    `(fetched, failed)`. What is already imported is skipped without a request; a document that fails does not
    end the run; the terms gate applies to the whole run, checked once here."""
    from primarysource.ieee import getprogram, ieee802, importer

    say = say or (lambda text: print(text, flush=True))
    folder = folder or Path.home() / "Downloads"
    require_accepted(importer.TERMS, importer.collection_home("ieee802"), f"fetching the GET documents of {family}")
    rows = getprogram.listing(family, superseded=superseded)
    have = {name.casefold() for name in ieee802.installed_designations()}
    wanted = [row for row in rows if row.importable and row.designation.casefold() not in have]
    if limit > 0:
        wanted = wanted[:limit]
    if not wanted:
        say(f"every importable document of {family} is already imported")
        return 0, 0
    session = client or Xplore(*credentials_from_env())
    session.login()
    say(f"{len(wanted)} document(s) of {family} to fetch, one at a time")
    fetched = failed = 0
    for done, row in enumerate(wanted, start=1):
        try:
            fetch_one(row.number, row.pdf_name, folder, client=session, say=say)
            fetched += 1
        except LibError as error:
            say(f"{row.designation}: {error.as_text()}")
            failed += 1
        except Exception as error:  # one unreadable document must not end the family
            say(f"{row.designation}: {type(error).__name__}: {error}")
            failed += 1
        if done < len(wanted):
            sleep(GAP_SECONDS)
    say(f"{fetched} fetched and imported, {failed} not, of {len(wanted)}")
    return fetched, failed
