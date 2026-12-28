"""sdkheaders: words of identifiers, fields and parameters found by search, the symbol cross-reference, and the
`#pragma pack` note, over invented headers (none is any vendor's). The terms variable is set only by `monkeypatch`."""

from __future__ import annotations

import json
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


SHAPES = """\
typedef NODE ALIAS_NODE;
typedef struct _OPS {
    HRESULT (WINAPI *Open)(HWIDGET widget, _In_reads_(count) BYTE *bytes);
    struct _MY_TAG *next;
    PBYTE cbHex;
} OPS;
#define HEXY 0x10UL
#define WIDE L"text" sizeof(HEXY)
MIDL_INTERFACE("0")
IThing : public IUnknown
{
public:
    virtual HRESULT STDMETHODCALLTYPE DoThing(REFTHING thing, IOther **ppOther) = 0;
};
typedef enum _KIND { KindA, KindB } KIND;
void UseKind(KIND k);
extern const NODE g_node;
"""


def _import(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, header: str, version: str = "10.0.1.0") -> Path:
    monkeypatch.setenv(VAR, "1")
    home = tmp_path / "home"
    include = tmp_path / "Include" / version / "um"
    include.mkdir(parents=True)
    (include / "shapes.h").write_text(header, encoding="utf-8")
    store.import_folder(home, include.parent)
    return home


@pytest.mark.parametrize(
    ("name", "user"),
    [
        ("NODE", "ALIAS_NODE (type)"),
        ("NODE", "g_node (type)"),
        ("HWIDGET", "OPS (field)"),
        ("BYTE", "OPS (field)"),
        ("REFTHING", "IThing (method)"),
        ("IOther", "IThing (method)"),
        ("HEXY", "WIDE (macro)"),
    ],
)
def test_xref_lists_every_shape_of_user(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, user: str
) -> None:
    assert user in library.xref(name, home=_import(tmp_path, monkeypatch, SHAPES))


def test_a_method_is_found_by_its_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = _import(tmp_path, monkeypatch, SHAPES)
    assert "method entries named DoThing" in library.xref("DoThing", home=home)


def test_fragments_of_numbers_and_literals_are_not_uses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = _import(tmp_path, monkeypatch, SHAPES)
    for name in ("x10UL", "L", "sizeof", "count"):
        with pytest.raises(LibError, match="not declared or used"):
            library.xref(name, home=home)


def test_xref_of_an_enumerator_does_not_borrow_the_users_of_its_enum(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = library.xref("KindA", home=_import(tmp_path, monkeypatch, SHAPES))
    assert "other names" not in text
    assert "UseKind" not in text


def test_paging_a_member_name_reaches_every_declaration_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    nest = "union { struct { int cbDup; } a; struct { int cbDup; } b; } u;"
    home = _import(tmp_path, monkeypatch, "".join(f"typedef struct _S{n} {{ {nest} }} S{n:02};\n" for n in range(9)))
    seen: list[str] = []
    start = 0
    for _ in range(20):
        text = library.search("cbDup", limit=2, start=start, home=home)
        seen += [line.split()[0] for line in text.splitlines() if line.startswith("sdkheaders:")]
        if "next: start=" not in text:
            break
        start = int(text.split("next: start=")[1].split()[0])
    assert sorted(seen) == [f"sdkheaders:shapes.h§S{n:02}" for n in range(9)]


def test_an_older_import_beside_a_new_one_asks_to_be_imported_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _import(tmp_path, monkeypatch, SHAPES)
    record = store.read_record(home)
    del record["versions"]["10.0.1.0"]["xref"]
    (home / store.INSTALL_RECORD).write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(LibError, match="predates"):
        library.xref("NODE", home=home)


@pytest.mark.parametrize(
    ("source", "value"),
    [
        ('#include "pshpack1.h"', "1"),
        ('#include "pshpack1.h"\n#include "poppack.h"', None),
        ("#pragma pack(push,8)\n#pragma pack(push,1)\n#pragma pack(pop,4)", "4"),
        ("#pragma pack(push,id1,1)\n#pragma pack(push,id2,2)\n#pragma pack(pop,id1)", None),
        ("#pragma pack(push,1)\n#pragma pack(pop,nosuch)", "1"),
        ("#ifdef W\n#include <pshpack8.h>\n#else\n#include <pshpack1.h>\n#endif", "8"),
        ("#ifdef W\n#include <pshpack8.h>\n#else\n#include <pshpack1.h>\n#endif\n#include <poppack.h>", None),
        ("__pragma(pack(push,1))", "1"),
        ("#pragma pack( \\\n push, 1)", "1"),
        ("#pragma pack(push, 0x1)", "1"),
        ("#pragma pack(push,_CRT_PACKING)", "_CRT_PACKING"),
        ("#define PACKED __pragma(pack(push,1))", None),
    ],
)
def test_pack_forms(source: str, value: str | None) -> None:
    lines = [*source.split("\n"), "struct S {"]
    found = packing.pack_at(lines, len(lines))
    assert (found.value if found else None) == value
