"""`pdftotext` as a text backend, found and run with its absence reported as an error (`cl.reader_pdf_pdftotext`).

nistlib's and usblib's `ingest/extract.py` ran `pdftotext -layout` and raised their own error when it was not on
PATH. This is that call in the core: `find()` says where the program is or raises a `LibError` whose `action:` names
the install, `version()` reports what it is (an index hashes it, PLAN.md §4), and `pages()` returns one string per
page, split at the form feeds `pdftotext` writes between them. `readers.pdf` keeps its own optional use of the
program, where absence means falling back to `pypdf`; here absence is the caller's error, because the caller asked
for this backend.

PDF bytes are given to the program through a temporary file that is removed before returning: `pdftotext` reads a
path. It is the PDF that touches disk, never an archive's members as a tree.
"""

from __future__ import annotations

import codecs
import os
import re
import shutil
import subprocess  # noqa: S404 - runs the user's own pdftotext on a PDF, with a fixed argv and no shell
import tempfile
import unicodedata
from collections.abc import Callable
from pathlib import Path

from primarysource.errors import LibError

INSTALL_ACTION = "install poppler-utils (Windows MSYS2: pacman -S mingw-w64-x86_64-poppler) and put pdftotext on PATH"
INSTALL_HINT = "readers.pdf reads bookmarked PDFs with pypdf and needs no system program"
TIMEOUT = 300.0

_SURROGATE = re.compile("[" + chr(0xD800) + "-" + chr(0xDFFF) + "]")
_LIGATURE = re.compile("[" + chr(0xFB00) + "-" + chr(0xFB06) + "]")
_VERSION = re.compile(rb"pdftotext\s+version\s+(\S+)", re.IGNORECASE)


def _surrogates_or_replace(exc: UnicodeError) -> tuple[str, int]:
    """Error handler: a UTF-8 encoded surrogate is kept (for `decode` to rejoin), any other bad byte is U+FFFD."""
    try:
        kept, end = codecs.lookup_error("surrogatepass")(exc)
        return str(kept), end
    except UnicodeError:
        replaced, end = codecs.replace_errors(exc)
        return str(replaced), end


codecs.register_error("primarysource.surrogates_or_replace", _surrogates_or_replace)


def argv_for(exe: str, path: str, layout: bool, raw: bool = False) -> list[str]:
    """The fixed command line. `-eol unix` keeps a lone CR in the PDF from becoming a line break on Windows, and
    `-enc UTF-8` is the only encoding `decode` understands. `raw` is `-raw` (the content stream's order, which keeps
    a table cell with its row); it wins over `layout`."""
    mode = ["-raw"] if raw else ["-layout"] if layout else []
    return [exe, *mode, "-enc", "UTF-8", "-eol", "unix", "-q", path, "-"]


def decode(raw: bytes) -> str:
    """`pdftotext`'s UTF-8 as text. xpdf 4.00 writes a character outside the BMP as two UTF-8 encoded surrogates;
    `surrogatepass` reads them and a UTF-16 round trip rejoins each pair into one character. A lone surrogate or
    any other invalid byte becomes U+FFFD, as before. Ligature presentation forms (U+FB00 to U+FB06) are folded to
    their letters; no other character is normalised."""
    text = raw.decode("utf-8", errors="primarysource.surrogates_or_replace")
    if _SURROGATE.search(text):
        text = text.encode("utf-16-le", errors="surrogatepass").decode("utf-16-le", errors="replace")
    return _LIGATURE.sub(lambda m: unicodedata.normalize("NFKC", m.group()), text)


def find() -> str:
    """The path of `pdftotext`, or a `LibError` saying how to get it."""
    found = shutil.which("pdftotext")
    if found is None:
        raise LibError("pdftotext was not found on PATH", INSTALL_HINT, INSTALL_ACTION)
    return found


def available() -> bool:
    return shutil.which("pdftotext") is not None


def version() -> str:
    """The version `pdftotext -v` reports, or `unknown` when it does not say. Absent is a `LibError`."""
    exe = find()
    try:
        done = subprocess.run([exe, "-v"], capture_output=True, timeout=30, check=False)  # noqa: S603
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    found = _VERSION.search(done.stderr + b"\n" + done.stdout)
    return found.group(1).decode("ascii", errors="replace") if found else "unknown"


def extractor() -> str:
    """`pdftotext <version>`, the form an index stores as the extraction's `extractor`."""
    return f"pdftotext {version()}"


def text(source: bytes | str | Path, *, layout: bool = True, timeout: float = TIMEOUT) -> str:
    """The whole text of a PDF, pages separated by form feeds. `source` is a path or the PDF's bytes."""
    if isinstance(source, bytes):
        return _with_file(source, lambda path: _run(path, layout, timeout))
    return _run(str(source), layout, timeout)


def pages(source: bytes | str | Path, *, layout: bool = True, timeout: float = TIMEOUT) -> list[str]:
    """One string per page. The empty string after the last form feed is not a page."""
    out = text(source, layout=layout, timeout=timeout).split("\f")
    if out and not out[-1].strip():
        out.pop()
    return out


def _with_file(data: bytes, run: Callable[[str], str]) -> str:
    handle, name = tempfile.mkstemp(suffix=".pdf")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        return run(name)
    finally:
        Path(name).unlink(missing_ok=True)


def _run(path: str, layout: bool, timeout: float) -> str:
    exe = find()
    argv = argv_for(exe, path, layout)
    try:
        done = subprocess.run(argv, capture_output=True, timeout=timeout, check=False)  # noqa: S603
    except subprocess.TimeoutExpired as exc:
        raise LibError(
            f"pdftotext timed out after {timeout:.0f}s", "pass a larger timeout for a very large PDF"
        ) from exc
    except OSError as exc:
        raise LibError(f"pdftotext could not be run: {exc}", INSTALL_HINT, INSTALL_ACTION) from exc
    if done.returncode != 0:
        detail = done.stderr.decode("utf-8", errors="replace").strip()
        raise LibError(
            f"pdftotext failed (exit {done.returncode}): {detail}", "check that the file is a PDF that is not damaged"
        )
    return decode(done.stdout)
