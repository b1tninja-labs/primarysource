"""The corpus lives on the user's machine, and this repository never carries it.

What decides the design is the notice printed on page iii of the recommendation itself: ITU reserves all
rights and permits no part of the publication to be reproduced by any means without its prior written
permission. That is quoted here in paraphrase rather than verbatim for the same reason the text is not
vendored, and `tests/test_license.py` fails if a clause sentence ever appears in this tree.

So `fetch` is a command the user runs, the download lands outside the checkout by default, and a clone of this
repository contains code, clause arithmetic and pinned digests - never spec text. The tripwire exists because
the tempting way to make a search test pass is to commit the PDF, and that is the one move a git history
cannot walk back.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from primarysource.errors import LibError

from .sources import Amendment, Edition

Document = Edition | Amendment

# itulib's own default, kept so an existing library is found after the move into primarysource.
DEFAULT_HOME = pathlib.Path.home() / ".itulib"

# The most one download may write. The largest recommendation PDF measured is a few tens of MiB; 256 MiB leaves
# room for a bigger one and still stops a server that never ends from filling the disk.
MAX_FETCH_BYTES = 256 * 1024 * 1024
_CHUNK = 64 * 1024
_ITU_HOST = "www.itu.int"
_STDLIB_URLOPEN = urllib.request.urlopen


def home() -> pathlib.Path:
    """`$ITULIB_HOME`, else an existing `~/.itulib`, else `primarysource.home.collection_home("itu")`
    (`$PRIMARYSOURCE_HOME/itu` or the per-user `primarysource/itu`)."""
    override = os.environ.get("ITULIB_HOME")
    if override:
        return pathlib.Path(override)
    if DEFAULT_HOME.is_dir() and not os.environ.get("PRIMARYSOURCE_HOME"):
        return DEFAULT_HOME
    from primarysource.home import collection_home

    return collection_home("itu")


def pdf_path(edition: Document) -> pathlib.Path:
    return home() / "corpus" / f"{edition.key.replace('#', '-').replace('!', '-')}.pdf"


def manifest_path() -> pathlib.Path:
    return home() / "manifest.json"


def recorded() -> dict[str, dict[str, object]]:
    """What the manifest says arrived: key -> sha256, octets, time and source. It is also the pin store for
    editions admitted by series policy (`admit.py`), which carry no digest in the source.

    A manifest that cannot be read is an error and never an empty answer: `{}` would silently drop every pin, and
    `has` would then accept any bytes."""
    path = manifest_path()
    if not path.is_file():
        return {}
    problem = ""
    try:
        loaded: Any = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as error:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        loaded, problem = None, str(error)
    if not isinstance(loaded, dict):
        raise LibError(
            f"{path} cannot be read as the manifest of fetched editions ({problem or 'it is not a JSON object'})",
            "restore manifest.json from a backup: the pins it holds are what detect a changed PDF",
            f"restore {path} from a backup, or delete it and run `primarysource itu fetch <edition>` for each "
            "edition (deleting it drops every pin, so the next fetch trusts whatever bytes ITU serves)",
        )
    return loaded


def has(edition: Document) -> bool:
    """Present and, if a digest is registered, byte-identical to it."""
    path = pdf_path(edition)
    if not path.is_file():
        return False
    if not edition.sha256:
        return True
    return _sha256_of(path) == edition.sha256


def _sha256_of(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def require(edition: Document) -> pathlib.Path:
    """The local PDF, or an error naming the command that produces it."""
    path = pdf_path(edition)
    if not has(edition):
        raise CorpusMissing(
            f"{edition.key} is not in {home()}. The file is copyright ITU and is fetched to your machine rather "
            "than shipped with this package, so there is no way to obtain it from the repository.",
            "itu_info shows which editions are fetched",
            f"primarysource itu fetch {edition.key}",
        )
    return path


class CorpusMissing(LibError, RuntimeError):
    """The corpus has not been fetched. The remedy is a command (`action`), never a committed file."""


class FetchRefused(LibError, RuntimeError):
    """A download, or a file already on disk, that was refused. Nothing was pinned and no file was replaced."""


def _refuse_code_pinned(edition: Document) -> None:
    """A digest written in code changes in a reviewed commit, not on a flag."""
    from .sources import AMENDMENTS, IN_FORCE, SUPERSEDED

    if edition in (*IN_FORCE, *SUPERSEDED, *AMENDMENTS) or edition.key in {e.key for e in (*IN_FORCE, *SUPERSEDED)}:
        raise FetchRefused(
            f"{edition.key}: its digest is registered in code and cannot be re-pinned from the command line",
            "a code-pinned digest changes in a reviewed commit to primarysource/itu/sources.py",
        )


def _write_manifest(records: dict[str, dict[str, object]]) -> None:
    """Temp file in the same directory, then `os.replace`: a crash leaves the old manifest, never half of one."""
    path = manifest_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(json.dumps(records, indent=2), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _record(edition: Document, digest: str, octets: int, source: str) -> None:
    records = recorded()
    records[edition.key] = {
        "sha256": digest,
        "octets": octets,
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": source,
    }
    _write_manifest(records)


class _ItuOnly(urllib.request.HTTPRedirectHandler):
    """A redirect is followed only to https on www.itu.int: the PDF is pinned from whatever arrives, so where it
    comes from is checked before any of its bytes are read."""

    def redirect_request(self, req: Any, fp: Any, code: Any, msg: Any, headers: Any, newurl: Any) -> Any:
        target = urllib.parse.urljoin(req.full_url, newurl)
        _require_itu(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


def _require_itu(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    try:
        port = parsed.port
    except ValueError:
        port = -1
    if parsed.scheme != "https" or parsed.hostname != _ITU_HOST or port not in (None, 443):
        raise FetchRefused(
            f"refusing {url}: a download may only come from https://{_ITU_HOST}",
            "ITU may have moved the file; check the address on itu.int",
        )


def _open(request: urllib.request.Request) -> Any:
    """`urlopen` with the redirect allow-list. When `urllib.request.urlopen` has been replaced (tests fake it) the
    replacement is called as it is, and the final-address check in `_download` is what applies."""
    urlopen: Callable[..., Any] = urllib.request.urlopen
    if urlopen is _STDLIB_URLOPEN:
        urlopen = urllib.request.build_opener(_ItuOnly).open
    return urlopen(request, timeout=300)


def _download(edition: Document, url: str, part: pathlib.Path) -> tuple[str, int]:
    """Stream `url` into `part`, capped at `MAX_FETCH_BYTES`; return the sha256 and the octet count. The first
    bytes must be `%PDF` and the last KiB must hold `%%EOF`, or the body is a login page or was cut short."""
    _require_itu(url)
    request = urllib.request.Request(url, headers={"User-Agent": "itulib-fetch"})  # noqa: S310
    digest = hashlib.sha256()
    total = 0
    with _open(request) as response, part.open("wb") as out:
        _require_itu(getattr(response, "geturl", lambda: url)())
        while chunk := response.read(_CHUNK):
            if total == 0 and not chunk.startswith(b"%PDF"):
                raise FetchRefused(
                    f"{edition.key}: server returned bytes that are not a PDF",
                    "a login page or an error page was served; retry later or check the id",
                    f"primarysource itu fetch {edition.key}",
                )
            total += len(chunk)
            if total > MAX_FETCH_BYTES:
                raise FetchRefused(
                    f"{edition.key}: the download passed the {MAX_FETCH_BYTES:,}-byte cap and was stopped",
                    "the server may be sending something other than the PDF",
                )
            digest.update(chunk)
            out.write(chunk)
    if total == 0:
        raise FetchRefused(f"{edition.key}: server returned no bytes", "retry later")
    with part.open("rb") as written:
        written.seek(max(0, total - 1024))
        tail = written.read()
    if b"%%EOF" not in tail:
        raise FetchRefused(
            f"{edition.key}: {total} bytes arrived but the PDF has no %%EOF in its last KiB, so it was cut short",
            "the partial file was discarded; retry the fetch",
            f"primarysource itu fetch {edition.key}",
        )
    return digest.hexdigest(), total


def _check_listed_size(edition: Document, size: int) -> None:
    if edition.octets and size != edition.octets:
        # Nothing pins this edition yet, so the size ITU's own page listed is the only check there is. Pinning
        # bytes that disagree with it would make a truncated or substituted file the reference.
        raise FetchRefused(
            f"{edition.key}: {size} octets arrived but ITU's page lists {edition.octets}, and no digest is "
            "pinned to settle it. Refusing to pin it; retry, or re-sync the catalogue if ITU re-published it.",
            "primarysource itu catalog sync re-reads ITU's listing",
            f"primarysource itu fetch {edition.key}",
        )


def fetch(edition: Document, *, refresh: bool = False, repin: bool = False) -> pathlib.Path:
    """Download one edition, verify it against the registered digest, and record what arrived.

    Trust on first use applies to bytes already on disk too: a file that is present for an edition with no pin is
    hashed, checked against the listed octets when ITU's page gave them, and pinned, instead of being trusted
    unhashed for ever.

    `repin` accepts different bytes for an edition pinned in the manifest: it skips the digest comparison and
    nothing else. The old pin stays in the manifest until the new bytes have passed every other check and been
    renamed into place, so a failed or refused download leaves the old pin intact. A digest written in code is
    refused. The body streams into a `.part` beside the PDF, capped at `MAX_FETCH_BYTES`, and is renamed into
    place only when complete."""
    if repin:
        _refuse_code_pinned(edition)
    path = pdf_path(edition)
    if has(edition) and not (refresh or repin):
        if not edition.sha256:
            _pin_existing(edition, path)
        return path
    url = edition.pdf_url
    if url is None:
        raise FetchRefused(
            f"{edition.key}: no download id is registered, so there is nothing to fetch",
            "itu_info lists the editions that can be fetched",
        )
    recorded()  # a manifest that cannot be read raises here, before anything is downloaded or replaced
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    try:
        digest, size = _download(edition, url, part)
        if edition.sha256 and not repin and digest != edition.sha256:
            raise FetchRefused(
                f"{edition.key}: digest {digest} does not match the registered {edition.sha256}. "
                f"ITU may have re-published the edition; re-verify before trusting any citation from it. "
                f"To accept the new bytes on purpose: primarysource itu fetch {edition.key} --repin",
                "the file already on disk was left as it was",
                f"primarysource itu fetch {edition.key} --repin",
            )
        if not edition.sha256 or repin:
            _check_listed_size(edition, size)
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)
    _record(edition, digest, size, url)
    return path


def _pin_existing(edition: Document, path: pathlib.Path) -> None:
    size = path.stat().st_size
    _check_listed_size(edition, size)
    digest = _sha256_of(path)
    if recorded().get(edition.key, {}).get("sha256") != digest:
        _record(edition, digest, size, str(path))
