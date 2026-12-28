"""Declarations the parser once misread. All invented."""

from __future__ import annotations

import pytest

from primarysource.sdkheaders.library import _default
from primarysource.sdkheaders.parse import parse
from primarysource.sdkheaders.structure import Description, describe
from primarysource.sdkheaders.values import Macro, evaluate


def read(text: str, name: str) -> Description:
    found = {d.name: d for d in parse(text)}[name]
    return describe(found.kind, found.name, text.splitlines()[found.first - 1 : found.last])


def names(text: str) -> dict[str, str]:
    return {d.name: d.kind for d in parse(text)}


def test_types_that_look_like_annotations_stay_in_the_type() -> None:
    got = read(
        "struct S { unsigned __int64 Big; __int32 Small; struct _GADGET_NODE *Next; _GADGET_KIND Kind; };", "S"
    )
    assert [(f.type, f.name) for f in got.fields] == [
        ("unsigned __int64", "Big"),
        ("__int32", "Small"),
        ("struct _GADGET_NODE *", "Next"),
        ("_GADGET_KIND", "Kind"),
    ]


def test_legacy_annotations_are_not_types_or_names() -> None:
    got = read("int Feed(IN int n, OUT int *p, void *q OPTIONAL);", "Feed")
    assert [(p.type, p.name) for p in got.parameters] == [("int", "n"), ("int *", "p"), ("void *", "q")]


@pytest.mark.parametrize(
    ("text", "returns"),
    [
        ("ZOOAPI BOOL ZOOCALL Feed(int n);", "BOOL"),
        ("STDAPI Feed(int n);", "HRESULT"),
        ("STDAPI_(DWORD) Feed(void);", "DWORD"),
        ("typedef int (ZOOCALL *Feed)(int n);", "int"),
        ("int Feed(int n) noexcept;", "int"),
    ],
)
def test_the_return_type_is_the_type(text: str, returns: str) -> None:
    assert read(text, "Feed").returns == returns


def test_vtable_markers_and_shared_declarators() -> None:
    table = "typedef struct IZooVtbl {\n BEGIN_INTERFACE\n HRESULT ( *Feed )(int n);\n END_INTERFACE\n} IZooVtbl;"
    assert [f.name for f in read(table, "IZooVtbl").fields] == ["Feed"]
    got = read("struct S { LONG left, top; int *p, q; };", "S")
    assert [(f.type, f.name) for f in got.fields] == [("LONG", "left"), ("LONG", "top"), ("int *", "p"), ("int", "q")]


def test_a_nested_union_under_a_parenthesised_condition_is_flattened() -> None:
    got = read("struct S {\n#if (GVER >= 2)\n union { DWORD a; DWORD b; } u;\n#endif\n};", "S")
    assert [f.name for f in got.fields] == ["u.a", "u.b"]
    assert got.fields[0].conditions == ("#if (GVER >= 2)",)


@pytest.mark.parametrize(
    "opening",
    ['extern "C" { // linkage', "EXTERN_C_START"],
)
def test_linkage_openings_do_not_swallow_what_follows(opening: str) -> None:
    text = f"{opening}\ntypedef struct _A {{ int x; }} A, *PA;\nint one(void);\n"
    assert set(names(text)) >= {"A", "one"}


@pytest.mark.parametrize(
    "body",
    [
        "inline int f(void) { union { int i; char c[4]; } u; return u.i; }",
        "inline int f(void) { struct _INFO info = {0}; return 0; }",
        "inline int f(void) noexcept { return 0; }",
    ],
)
def test_an_inline_function_is_a_function(body: str) -> None:
    assert names(body + "\nint next_one(void);") == {"f": "function", "next_one": "function"}


def test_declspec_forward_declarations_and_macro_calls() -> None:
    assert names("typedef union __declspec(align(16)) _G { int a; } G;") == {"G": "union"}
    text = 'class DECLSPEC_UUID("0") Zebra;\nC_ASSERT(sizeof(int) == 4);\nEXTERN_GUID(IID_Zoo, 1, 2);\n'
    assert names(text) == {"IID_Zoo": "guid"}
    assert names("void Watch(int (*cb)(void *), void *ctx);") == {"Watch": "function"}


def test_declare_interface_names_the_interface_and_its_methods() -> None:
    text = (
        "DECLARE_INTERFACE_(IZoo, IUnknown)\n{\n STDMETHOD(Feed)(THIS_ int n) PURE;\n"
        " STDMETHOD_(ULONG, Count)(THIS) PURE;\n};"
    )
    assert names(text) == {"IZoo": "interface"}
    assert [(m.type, m.name) for m in read(text, "IZoo").methods] == [
        ("HRESULT", "Feed(int n)"),
        ("ULONG", "Count()"),
    ]


def test_an_implicit_enum_value_after_a_condition_is_not_computed() -> None:
    (found,) = parse("enum E {\n E0,\n#ifdef NEW\n E1,\n#endif\n E2,\n E3 = 9,\n E4,\n};")
    assert [(m.name, m.expression) for m in found.members] == [
        ("E0", ""),
        ("E1", "?"),
        ("E2", "?"),
        ("E3", "9"),
        ("E4", ""),
    ]


@pytest.mark.parametrize(
    ("expression", "value"),
    [
        ("A*3", 7),
        ("ADD(1,2)*3", 7),
        ("((LONG)-1)", -1),
        ("((SHORT)0xFFFF)", -1),
        ("((DWORD)-1)", 0xFFFFFFFF),
        ("~0U", None),
        ("0xFFFFFFFFUL + 1", None),
    ],
)
def test_values_follow_the_preprocessor_and_the_cast(expression: str, value: int | None) -> None:
    macros = {"A": (Macro("1+2"),), "ADD": (Macro("a+b", ("a", "b")),)}
    assert evaluate(expression, lambda name: macros.get(name, ())) == value


def test_a_revision_never_outranks_an_sdk_version() -> None:
    versions = {
        "10.0.26100.0": {"imported": "2026-01-01"},
        "g-999999999999": {"imported": "2026-02-01", "revision": "9" * 40},
        "g-a1bbbbbbbbbb": {"imported": "2026-03-01", "revision": "a" * 40},
    }
    assert _default(versions) == "10.0.26100.0"
    del versions["10.0.26100.0"]
    assert _default(versions) == "g-a1bbbbbbbbbb"


def test_a_const_function_pointer_member_and_names_after_a_nested_aggregate() -> None:
    got = read("struct S { LPVOID (WINAPI * const Alloc)(SIZE_T n); };", "S")
    assert [f.name for f in got.fields] == ["Alloc"]
    got = read("struct S { struct { int z; } Items[3], *pItem; };", "S")
    assert [(f.type, f.name) for f in got.fields] == [("int", "Items.z"), ("struct *", "pItem")]
