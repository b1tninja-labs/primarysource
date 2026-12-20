"""sdkheaders: words of identifiers, fields and parameters found by search, the symbol cross-reference, and the
`#pragma pack` note, over invented headers (none is any vendor's). The terms variable is set only by `monkeypatch`."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.sdkheaders import library, packing, store

VAR = "PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS"

GIZMO = """\
#define GIZMO_MAX GIZMO_BASE
#define GIZMO_BASE 4

typedef struct _GIZMO_CLIENT_DATA {
    DWORD cbSize;
    PBYTE pbClientDataJSON;
    GIZMO_KIND kind;
} GIZMO_CLIENT_DATA, *PGIZMO_CLIENT_DATA;

#include <pshpack1.h>
typedef struct _GIZMO_WIRE {
    BYTE tag;
    DWORD dwLength;
} GIZMO_WIRE;
#include <poppack.h>

typedef struct _GIZMO_PLAIN {
    BYTE tag;
} GIZMO_PLAIN;

HRESULT GizmoSend(_In_ const PGIZMO_CLIENT_DATA pData, _Out_ GIZMO_WIRE *pWire, DWORD cbSize);
"""

OTHER = """\
typedef struct _THING {
    GIZMO_CLIENT_DATA inner;
    DWORD cbSize;
} THING;
"""


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(VAR, "1")
    home = tmp_path / "home"
    monkeypatch.setenv("PRIMARYSOURCE_SDKHEADERS_HOME", str(home))
    include = tmp_path / "Include" / "10.0.1.0" / "um"
    include.mkdir(parents=True)
    (include / "gizmo.h").write_text(GIZMO, encoding="utf-8")
    (include / "thing.h").write_text(OTHER, encoding="utf-8")
    store.import_folder(home, include.parent)
    return home


@pytest.mark.parametrize(
    ("name", "words"),
    [
        ("pbClientDataJSON", ("client", "data", "json")),
        ("dwVersion", ("version",)),
        ("WEBAUTHN_CLIENT_DATA", ("webauthn", "client", "data")),
        ("pfnCallback", ("callback",)),
        ("hWnd", ("wnd",)),
        ("cbSize", ("size",)),
        ("Pointer", ("pointer",)),
        ("p", ()),
    ],
)
def test_identifier_words(name: str, words: tuple[str, ...]) -> None:
    assert store.identifier_words(name) == words


def test_the_words_of_a_field_find_its_structure(home: Path) -> None:
    text = library.search("client data json", home=home)
    assert "sdkheaders:gizmo.h§GIZMO_CLIENT_DATA" in text.splitlines()[0]


def test_a_field_or_parameter_name_lists_what_carries_it(home: Path) -> None:
    text = library.search("cbSize", home=home)
    assert "sdkheaders:gizmo.h§GIZMO_CLIENT_DATA  field cbSize: DWORD" in text
    assert "sdkheaders:thing.h§THING  field cbSize: DWORD" in text
    assert "sdkheaders:gizmo.h§GizmoSend  param cbSize: DWORD" in text
    assert library.search("pWire", home=home).startswith("sdkheaders:gizmo.h§GizmoSend  param pWire:")


def test_reading_a_field_name_does_not_resolve_to_a_structure(home: Path) -> None:
    with pytest.raises(LibError, match="not declared"):
        library.read("sdkheaders:cbSize", home=home)


def test_xref_gives_declaration_carriers_and_users_by_header(home: Path) -> None:
    text = library.xref("GIZMO_CLIENT_DATA", home=home)
    assert "declared: sdkheaders:gizmo.h§GIZMO_CLIENT_DATA  struct GIZMO_CLIENT_DATA" in text
    assert "used by 2 declaration(s) in 2 header(s):" in text
    assert "gizmo.h [1]: GizmoSend (param)" in text
    assert "thing.h [1]: THING (field)" in text
    assert "other names of the same declaration, also searched for uses: PGIZMO_CLIENT_DATA" in text
    size = library.xref("cbSize", home=home)
    assert "field entries named cbSize in 2 header(s)" in size
    assert "param entries named cbSize in 1 header(s)" in size


def test_xref_of_a_macro_names_the_macros_that_use_it(home: Path) -> None:
    text = library.xref("GIZMO_BASE", home=home)
    assert "used by 1 declaration(s) in 1 header(s):" in text
    assert "GIZMO_MAX (macro)" in text


def test_xref_of_an_unknown_name_names_the_remedy(home: Path) -> None:
    with pytest.raises(LibError) as unknown:
        library.xref("NoSuchSymbol", home=home)
    assert "sdkheaders_search" in unknown.value.as_text()
    with pytest.raises(LibError, match="not a symbol name"):
        library.xref("two words", home=home)


def test_a_structure_under_pshpack_reports_the_directive_and_computes_nothing(home: Path) -> None:
    wire = library.read("sdkheaders:gizmo.h§GIZMO_WIRE", home=home)
    assert "packing: #include <pshpack1.h> (line 10) asks for 1-byte packing" in wire
    assert "not applied" in wire
    assert "sizeof" not in wire
    assert "packing:" not in library.read("sdkheaders:gizmo.h§GIZMO_PLAIN", home=home)
    assert "packing:" not in library.read("sdkheaders:gizmo.h§GIZMO_CLIENT_DATA", home=home)


@pytest.mark.parametrize(
    ("lines", "line", "value"),
    [
        (["#pragma pack(push, 4)", "struct S {"], 2, "4"),
        (["#pragma pack(push, 4)", "#pragma pack(pop)", "struct S {"], 3, None),
        (["#pragma pack(1)", "struct S {"], 2, "1"),
        (["#pragma pack(push, 1)", "#pragma pack(push, 8)", "#pragma pack(pop)", "struct S {"], 4, "1"),
        (["#pragma pack(push, 2)", "#pragma pack()", "struct S {"], 3, None),
        (["// #pragma pack(1)", "struct S {"], 2, None),
        (["/*", "#pragma pack(1)", "*/", "struct S {"], 4, None),
        (["#pragma pack(pop)", "struct S {"], 2, None),
    ],
)
def test_pack_at(lines: list[str], line: int, value: str | None) -> None:
    found = packing.pack_at(lines, line)
    assert (found.value if found else None) == value


def test_an_import_from_before_these_tables_still_reads_and_asks_for_a_new_import(home: Path) -> None:
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(home / store.DATABASE)) as conn, conn:
        conn.execute("DROP TABLE members")
        conn.execute("DROP TABLE uses")
    assert "GIZMO_MAX" in library.read("sdkheaders:GIZMO_MAX", home=home)
    assert "declares it" in library.search("GIZMO_BASE", home=home)
    assert store.rebuild_index(home) > 0
    with pytest.raises(LibError) as raised:
        library.xref("GIZMO_BASE", home=home)
    assert "import the headers again" in raised.value.as_text()
