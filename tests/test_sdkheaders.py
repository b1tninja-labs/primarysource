"""sdkheaders: the header reader, the constant evaluator, the gated import and the refs.

Every header here is invented. No text of any SDK or WDK is used, and the terms variable is set only with
`monkeypatch`, over those invented files.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from primarysource import cli, registry, status
from primarysource.errors import LibError
from primarysource.sdkheaders import COLLECTION, library, store, values
from primarysource.sdkheaders.parse import parse

VAR = "PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS"

CODES = """\
/* invented codes */
#ifndef _WIDGETCODES_
#define _WIDGETCODES_

#define WIDGET_CODE( Device, Function, Method, Access ) (                 \\
    ((Device) << 16) | ((Access) << 14) | ((Function) << 2) | (Method) \\
)
#define METHOD_WIDGET  3
#define ANY_WIDGET     0

#define WIDGET_STATUS_LOST ((NTSTATUS)0xC0DE0001L)
#define WIDGET_SHARED 7

#endif
"""

WIDGET = """\
#ifndef __WIDGET_H__
#define __WIDGET_H__

extern "C" {

#define FILE_DEVICE_WIDGET 0x22
#define WIDGET_RESET 1   // a trailing remark

// Reset the widget.
#define IOCTL_WIDGET_RESET  \\
    WIDGET_CODE(FILE_DEVICE_WIDGET,  \\
    WIDGET_RESET, \\
    METHOD_WIDGET,  \\
    ANY_WIDGET)

#define WIDGET_SHARED 7

typedef struct _WIDGET_TIMEOUTS {
    ULONG ReadGap;     /* ticks */
    ULONG WriteGap;
    union {
        ULONG Both;
    } u;
} WIDGET_TIMEOUTS, *PWIDGET_TIMEOUTS;

typedef enum _WIDGET_KIND {
    WidgetNone,
    WidgetSmall = 4,
    WidgetMedium,
    WidgetLarge = WidgetSmall + 8,
    WidgetHuge
} WIDGET_KIND;

#ifdef WIDGET_NEW
#define WIDGET_LIMIT 64
#else
#define WIDGET_LIMIT 32
#endif

#if (WIDGET_VER >= 2)
typedef struct _WIDGET_V2 {
    ULONG Size;
#else
typedef struct _WIDGET_V1 {
    USHORT Size;
#endif
} WIDGET_V;

DEFINE_GUID(GUID_DEVINTERFACE_WIDGET, 0x1, 0x2, 0x3, 0x4, 0x5, 0x6, 0x7, 0x8, 0x9, 0xa, 0xb);

DECLARE_HANDLE(HWIDGET)

WINBASEAPI
HWIDGET
WINAPI
OpenWidget(
    _In_reads_(count) const WCHAR *name,
    _In_ ULONG count
    );

FORCEINLINE
ULONG
WidgetInline(ULONG x)
{
    if (x) {
        return x;
    }
    return 0;
}

typedef VOID (*PWIDGET_DONE)(HWIDGET widget);

}
#endif
"""


def decls(text: str) -> dict[str, object]:
    return {d.name: d for d in parse(text)}


# --- the reader --------------------------------------------------------------------------------------------------


def test_every_kind_of_declaration_is_named() -> None:
    found = {d.name: d.kind for d in parse(WIDGET)}
    assert found == {
        "FILE_DEVICE_WIDGET": "macro",
        "WIDGET_RESET": "macro",
        "IOCTL_WIDGET_RESET": "macro",
        "WIDGET_SHARED": "macro",
        "WIDGET_TIMEOUTS": "struct",
        "WIDGET_KIND": "enum",
        "WIDGET_LIMIT": "macro",
        "WIDGET_V": "struct",
        "GUID_DEVINTERFACE_WIDGET": "guid",
        "HWIDGET": "typedef",
        "OpenWidget": "function",
        "WidgetInline": "function",
        "PWIDGET_DONE": "typedef",
    }


def test_aliases_members_lines_and_leading_comments() -> None:
    timeouts = next(d for d in parse(WIDGET) if d.name == "WIDGET_TIMEOUTS")
    assert timeouts.aliases == ("_WIDGET_TIMEOUTS", "PWIDGET_TIMEOUTS")
    kind = next(d for d in parse(WIDGET) if d.name == "WIDGET_KIND")
    names = [m.name for m in kind.members]
    assert names == ["WidgetNone", "WidgetSmall", "WidgetMedium", "WidgetLarge", "WidgetHuge"]
    lines = WIDGET.splitlines()
    ioctl = next(d for d in parse(WIDGET) if d.name == "IOCTL_WIDGET_RESET")
    assert lines[ioctl.first - 1] == "// Reset the widget."
    assert lines[ioctl.last - 1].strip() == "ANY_WIDGET)"


def test_conditions_are_recorded_and_the_include_guard_is_not_one() -> None:
    limits = [d for d in parse(WIDGET) if d.name == "WIDGET_LIMIT"]
    assert [d.conditions for d in limits] == [("#ifdef WIDGET_NEW",), ("#ifdef WIDGET_NEW -> #else",)]
    assert next(d for d in parse(WIDGET) if d.name == "FILE_DEVICE_WIDGET").conditions == ()


def test_braces_split_between_branches_do_not_swallow_the_rest() -> None:
    assert "OpenWidget" in decls(WIDGET)


def test_braces_in_comments_and_strings_are_not_braces() -> None:
    text = '#define OPEN "{"\n// }{ \ntypedef struct _A {\n  int x; /* { */\n} A;\nint after(void);\n'
    assert [d.name for d in parse(text)] == ["OPEN", "A", "after"]


def test_a_statement_that_never_closes_is_dropped_and_reading_goes_on() -> None:
    assert [d.name for d in parse("typedef struct _X {\n#define LATER 1\n")] == ["LATER"]


# --- the evaluator -----------------------------------------------------------------------------------------------


def lookup_of(**macros: str) -> values.Lookup:
    return lambda name: (values.Macro(macros[name]),) if name in macros else ()


@pytest.mark.parametrize(
    ("expression", "value"),
    [
        ("0x10UL", 16),
        ("010", 8),
        ("1i64 << 40", 1 << 40),
        ("(1 + 2) * 3 - 4 / 2", 7),
        ("~0 & 0xFF", 255),
        ("((ULONG)-1)", 0xFFFFFFFF),
        ("((NTSTATUS)0xC0000001L)", 0xC0000001),
        ("A | B << 4", 0x21),
        ("-7 / 2", -3),
    ],
)
def test_constant_expressions(expression: str, value: int) -> None:
    assert values.evaluate(expression, lookup_of(A="1", B="2")) == value


@pytest.mark.parametrize("expression", ["UNKNOWN", "sizeof(int)", "1 / 0", "A", "1 2", "1 << 500", '"text"', ""])
def test_what_cannot_be_settled_is_none(expression: str) -> None:
    assert values.evaluate(expression, lookup_of(A="A + 1")) is None


def test_a_name_defined_two_ways_is_not_guessed() -> None:
    lookup: values.Lookup = lambda name: (values.Macro("1"), values.Macro("2"))  # noqa: E731
    assert values.evaluate("N", lookup) is None


# --- the collection ----------------------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _no_acceptance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VAR, raising=False)


def write_sdk(root: Path, version: str = "10.0.1.0") -> Path:
    include = root / "Include" / version
    for folder, name, text in (
        ("shared", "widget.h", WIDGET),
        ("um", "widgetcodes.h", CODES),
        ("winrt", "projection.h", "#define PROJECTION 1\n"),
    ):
        path = include / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return include


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(VAR, "1")
    home = tmp_path / "home"
    monkeypatch.setenv("PRIMARYSOURCE_SDKHEADERS_HOME", str(home))
    store.import_folder(home, write_sdk(tmp_path))
    return home


def test_import_and_reads_are_refused_without_the_variable(tmp_path: Path) -> None:
    home = tmp_path / "home"
    with pytest.raises(LibError, match=VAR):
        store.import_folder(home, write_sdk(tmp_path))
    assert not home.exists()
    with pytest.raises(LibError, match=VAR):
        library.read("sdkheaders:widget.h§HWIDGET", home=home)


def test_the_version_comes_from_the_path_and_winrt_is_left_out(home: Path) -> None:
    listed = library.docs(home)
    assert "10.0.1.0  2 headers" in listed
    with pytest.raises(LibError):
        library.read("PROJECTION", home=home)


def test_a_folder_with_no_version_needs_a_label(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VAR, "1")
    (tmp_path / "plain").mkdir()
    (tmp_path / "plain" / "a.h").write_text("#define A 1\n", encoding="utf-8")
    with pytest.raises(LibError, match="version number"):
        store.import_folder(tmp_path / "home", tmp_path / "plain")
    assert store.import_folder(tmp_path / "home", tmp_path / "plain", version="wdk-test").files == 1


def test_read_gives_the_header_text_and_a_computed_value_marked_as_computed(home: Path) -> None:
    text = library.read("sdkheaders:widget.h§IOCTL_WIDGET_RESET", home=home)
    assert "// Reset the widget." in text
    # (0x22 << 16) | (0 << 14) | (1 << 2) | 3, through the macro in the other header
    assert "computed: IOCTL_WIDGET_RESET = 0x00220007 (2228231)" in text
    assert "confidence: the computed value is primarysource's evaluation" in text
    assert "cite: widget.h, header of version 10.0.1.0, lines 9-14 (IOCTL_WIDGET_RESET)" in text


def test_the_span_covers_the_header_text_only(home: Path) -> None:
    read = library.read("widget.h§IOCTL_WIDGET_RESET", home=home)
    cited = library.cite("widget.h§IOCTL_WIDGET_RESET", home=home)
    span = next(line for line in cited.splitlines() if line.startswith("span: "))
    assert span in read


def test_a_bare_name_an_alias_and_an_enumerator_find_their_declaration(home: Path) -> None:
    assert "typedef struct _WIDGET_TIMEOUTS" in library.read("PWIDGET_TIMEOUTS", home=home)
    huge = library.read("sdkheaders:WidgetHuge", home=home)
    assert "computed: WidgetHuge = 0x0D (13)" in huge
    assert "computed: WidgetMedium = 0x05 (5)" in library.read("WidgetMedium", home=home)


def test_conditional_definitions_are_shown_with_their_condition_and_a_warning(home: Path) -> None:
    text = library.read("widget.h§WIDGET_LIMIT", home=home)
    assert "under: #ifdef WIDGET_NEW" in text and "computed: WIDGET_LIMIT = 0x40 (64)" in text
    assert "warning: WIDGET_LIMIT is also declared at sdkheaders:widget.h§WIDGET_LIMIT~2" in text
    assert "0x20 (32)" in library.read("widget.h§WIDGET_LIMIT~2", home=home)


def test_a_name_declared_alike_in_two_headers_is_read_and_one_declared_differently_is_refused(
    home: Path, tmp_path: Path
) -> None:
    assert "also declared at sdkheaders:widgetcodes.h§WIDGET_SHARED" in library.read("WIDGET_SHARED", home=home)
    include = write_sdk(tmp_path / "other", "10.0.2.0")
    (include / "um" / "widgetcodes.h").write_text(CODES.replace("SHARED 7", "SHARED 8"), encoding="utf-8")
    store.import_folder(home, include)
    with pytest.raises(LibError, match="more than one place"):
        library.read("WIDGET_SHARED", home=home)


def test_versions_are_kept_side_by_side_and_the_newest_is_the_default(home: Path, tmp_path: Path) -> None:
    include = write_sdk(tmp_path / "newer", "10.0.2.0")
    store.import_folder(home, include)
    text = library.read("widget.h§FILE_DEVICE_WIDGET", home=home)
    assert "header of version 10.0.2.0" in text and "defaulted: true" in text
    old = library.read("widget.h@10.0.1.0§FILE_DEVICE_WIDGET", home=home)
    assert "header of version 10.0.1.0" in old and "defaulted" not in old


def test_importing_a_version_again_replaces_it(home: Path, tmp_path: Path) -> None:
    include = tmp_path / "Include" / "10.0.1.0"
    (include / "shared" / "widget.h").write_text("#define ONLY_THIS 1\n", encoding="utf-8")
    store.import_folder(home, include)
    with pytest.raises(LibError, match="not declared"):
        library.read("widget.h§HWIDGET", home=home)
    assert "ONLY_THIS" in library.read("ONLY_THIS", home=home)


def test_line_ranges_paging_outline_and_search(home: Path) -> None:
    assert "#define __WIDGET_H__" in library.read("widget.h:1-2", home=home)
    assert "next: sdkheaders:widget.h@10.0.1.0¶2" in library.read("widget.h", max_tokens=1, home=home)
    outline = library.outline("widget.h", home=home, limit=3)
    assert "sdkheaders:widget.h§FILE_DEVICE_WIDGET" in outline and "next: start=3" in outline
    hits = library.search("IOCTL_WIDGET_RESET", home=home)
    assert hits.startswith("sdkheaders:widget.h§IOCTL_WIDGET_RESET  macro IOCTL_WIDGET_RESET (declares it)")
    assert "sdkheaders:widget.h§WIDGET_TIMEOUTS" in library.search("ticks", home=home)
    assert library.search("nothinglikethis", home=home).startswith("no matches")


@pytest.mark.parametrize("start", ["widget.h", "widget.h:1-90", "widget.h§WIDGET_KIND"])
def test_following_next_reads_every_block_once(home: Path, start: str) -> None:
    ref: str | None = start
    seen: list[str] = []
    for _ in range(50):
        if ref is None:
            break
        text = library.read(ref, max_tokens=1, home=home)
        seen.append(text.split("\n\ncite: ")[0])
        ref = next((line.removeprefix("next: ") for line in text.splitlines() if line.startswith("next: ")), None)
    assert ref is None
    whole = library.read(start, max_tokens=100_000, home=home)
    assert "next: " not in whole
    assert seen[0].splitlines()[0] == whole.splitlines()[0]
    assert len(seen) == len(set(seen))


def test_errors_name_the_remedy(home: Path) -> None:
    with pytest.raises(LibError, match="not among the imported headers"):
        library.read("absent.h§X", home=home)
    with pytest.raises(LibError, match="is not declared"):
        library.read("widget.h§Absent", home=home)


def test_a_missing_import_says_what_to_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VAR, "1")
    with pytest.raises(LibError) as raised:
        library.search("x", home=tmp_path)
    assert "primarysource sdkheaders import" in raised.value.as_text()


def test_the_collection_is_registered_and_serves_the_six_prefixed_tools(home: Path) -> None:
    pytest.importorskip("mcp")
    assert registry.load("sdkheaders") is COLLECTION
    from primarysource.sdkheaders.server import server

    names = sorted(tool.name for tool in asyncio.run(server.list_tools()))
    assert names == [f"sdkheaders_{n}" for n in ("cite", "docs", "outline", "read", "search", "xref")]


def test_the_command_line(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["sdkheaders", "read", "sdkheaders:widget.h§HWIDGET"]) == 0
    assert "DECLARE_HANDLE(HWIDGET)" in capsys.readouterr().out
    assert cli.main(["sdkheaders", "index"]) == 0
    assert cli.main(["sdkheaders", "read", "widget.h§Absent"]) == 1


def test_status_names_the_variable_for_a_stale_index(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (home / "index.sqlite").write_bytes(b"not a database")
    monkeypatch.delenv(VAR)
    files = status.check(["sdkheaders"])[0].files
    assert VAR in next(f for f in files if f.path.name == "index.sqlite").action
