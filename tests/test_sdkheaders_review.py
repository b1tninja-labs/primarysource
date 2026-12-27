"""sdkheaders: misreadings and unbounded work found by review. Every header here is invented."""

from __future__ import annotations

import zipfile
from collections.abc import Mapping
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.sdkheaders import gitmirror, packing, store, structure, values
from primarysource.sdkheaders.parse import Declaration, parse


def _named(text: str) -> dict[str, Declaration]:
    return {d.name: d for d in parse(text)}


def _describe(text: str, name: str) -> structure.Description:
    found = _named(text)[name]
    return structure.describe(found.kind, name, text.splitlines()[found.first - 1 : found.last])


def test_annotated_typedefs_are_read() -> None:
    struct = _named("typedef struct _Struct_size_bytes_(Size) _GIZ_BLOB {int Size;} GIZ_BLOB, *PGIZ_BLOB;")
    assert struct["GIZ_BLOB"].kind == "struct"
    assert "PGIZ_BLOB" in struct["GIZ_BLOB"].aliases
    pointer = _named("typedef _Success_(return != 0) BOOL (WINAPI *PGIZ_TRY)(int a);")
    assert pointer["PGIZ_TRY"].kind == "typedef"


@pytest.mark.parametrize("returned", ["LIST_ENTRY *", "PGIZ_ENTRY *", "const GIZ_ENTRY *", "LIST_ENTRY"])
def test_a_type_shaped_like_a_macro_stays_the_return_type(returned: str) -> None:
    assert _describe(f"{returned} GizWalk(void);", "GizWalk").returns == returned


def test_lines_without_a_semicolon_do_not_swallow_the_next_declaration() -> None:
    text = "__pragma(warning(push))\ntypedef struct _GIZ_E {int n;} GIZ_E, *PGIZ_E;\nDECLARE_GIZ_HANDLE(HGIZ)\n"
    text += "typedef int GIZ_I;\n"
    found = _named(text)
    assert "PGIZ_E" in found["GIZ_E"].aliases
    assert found["GIZ_I"].kind == "typedef"


def test_an_attribute_macro_after_an_enumerator_is_not_its_name() -> None:
    found = _named("enum GIZ { GizOld GIZ_DEPRECATED = 1, GizNew };")
    assert [m.name for m in found["GIZ"].members] == ["GizOld", "GizNew"]


def test_annotated_methods_and_nested_members() -> None:
    interface = "DECLARE_INTERFACE_(IGiz, IUnknown) {\n  virtual _Success_(return == 0) HRESULT Try(int a) = 0;\n};"
    methods = _describe(interface, "IGiz").methods
    assert [(m.type, m.name) for m in methods] == [("HRESULT", "Try(int a)")]
    nested = "typedef struct { _Field_size_(n) struct {int a; int b;} Items[1]; } GIZ_N;"
    assert [f.name for f in _describe(nested, "GIZ_N").fields] == ["Items.a", "Items.b"]


def test_each_side_of_a_conditional_parameter_is_listed_under_it() -> None:
    text = "void GizOpen(int a,\n#ifdef W\n const wchar_t *name\n#else\n const char *name\n#endif\n);"
    parameters = _describe(text, "GizOpen").parameters
    assert [p.name for p in parameters] == ["a", "name", "name"]
    assert parameters[1].conditions == ("#ifdef W",)
    assert parameters[2].conditions == ("#ifdef W -> #else",)


def test_a_pack_label_may_contain_pack() -> None:
    found = packing.pack_at(["#pragma pack(push, gizpack_save, 1)", "int a;"], 2)
    assert found is not None
    assert found.value == "1"


@pytest.mark.parametrize("expression", ["~((ULONG)0)", "(DWORD)0 - 1", "~0x80000000", "0xFFFFFFFF << 8"])
def test_unsigned_arithmetic_that_would_wrap_gives_no_value(expression: str) -> None:
    assert values.evaluate(expression, lambda _: ()) is None


@pytest.mark.parametrize(
    ("expression", "value"), [("(WORD)0 - 1", -1), ("(LONG)0xFFFFFFFF", -1), ("(DWORD)-1", 0xFFFFFFFF)]
)
def test_promoted_and_signed_casts_keep_their_value(expression: str, value: int) -> None:
    assert values.evaluate(expression, lambda _: ()) == value


def test_a_self_define_takes_the_enumerators_value() -> None:
    table = {"Z": (values.Macro("Z"), values.Macro("5"))}
    assert values.evaluate("Z", lambda n: table.get(n, ())) == 5


def test_macros_that_multiply_into_nothing_are_given_up() -> None:
    table = {"E0": (values.Macro(""),)}
    table |= {f"E{n}": (values.Macro(f"E{n - 1} E{n - 1}"),) for n in range(1, 40)}
    assert values.evaluate("E39", lambda n: table.get(n, ())) is None


def test_a_default_constant_is_not_an_include_guard() -> None:
    found = _named("#pragma once\n#ifndef GIZ_LIMIT\n#define GIZ_LIMIT 16\n#endif\nint f(void);\n")
    assert found["GIZ_LIMIT"].conditions == ("#ifndef GIZ_LIMIT",)


@pytest.mark.parametrize("opening", ["#ifndef _GIZ_H_", "#if !defined(_GIZ_H_)"])
def test_a_guard_of_the_whole_file_is_no_condition(opening: str) -> None:
    found = _named(f"{opening}\n#define _GIZ_H_\nint f(void);\n#endif\n")
    assert list(found) == ["f"]
    assert found["f"].conditions == ()


@pytest.mark.parametrize("names", [[".git/config"], ["a/.GIT/hooks/x"], ["git~1/config"], ["a", "A/b"], ["a/b", "a"]])
def test_repository_folders_and_file_folder_clashes_are_refused(names: list[str]) -> None:
    with pytest.raises(LibError):
        gitmirror.check_names(names)


def test_listing_refs_sends_no_token(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: dict[str, object] = {}

    class Fake:
        @staticmethod
        async def ls_remote_or_raise(url: str, auto_resolve_token: bool = True) -> Mapping[str, str]:
            asked["auto"] = auto_resolve_token
            return {}

    monkeypatch.setattr(gitmirror, "_aiogit", lambda: Fake)
    gitmirror.default_resolver("https://example.invalid/x.git")
    assert asked == {"auto": False}


def test_an_archive_member_that_cannot_be_bounded_is_refused(tmp_path: Path) -> None:
    archive = tmp_path / "x.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_BZIP2) as bundle:
        bundle.writestr("a.h", "int a;")
    with pytest.raises(LibError, match="not stored or deflated"):
        store.archive_entries(archive)


@pytest.mark.parametrize("annotation", ["__success(return != 0)", "_Ret_writes_(4)"])
def test_an_annotation_before_a_function_pointer_typedef(annotation: str) -> None:
    assert _named(f"typedef {annotation} int (*PGIZ_F)(int n);")["PGIZ_F"].kind == "typedef"


def test_a_type_that_looks_like_an_annotation_stays_before_a_star() -> None:
    assert _describe("void F(_In_ _MY_TAG_ *p);", "F").parameters[0].type == "_MY_TAG_ *"


def test_shell_and_ole_macros_and_declspec_are_not_types() -> None:
    assert _describe("SHSTDAPI_(BOOL) GizShell(void);", "GizShell").returns == "BOOL"
    assert _describe("WINOLEAPI GizOle(void);", "GizOle").returns == "HRESULT"
    fields = _describe("struct GIZ_A { DECLSPEC_ALIGN(8) ULONG64 a; };", "GIZ_A").fields
    assert fields[0].type == "ULONG64"


def test_several_function_pointers_in_one_member_statement() -> None:
    text = "struct GIZ_P { int (*f)(int, int), (*g)(void); void *(*h)(int), *ctx; };"
    assert [f.name for f in _describe(text, "GIZ_P").fields] == ["f", "g", "h", "ctx"]


@pytest.mark.parametrize("expression", ["(~0U) / 2", "~0UL / 1000", "(0U - 1) / 2"])
def test_unsigned_division_of_a_wrapped_value_gives_no_value(expression: str) -> None:
    assert values.evaluate(expression, lambda _: ()) is None


def test_an_archive_prefix_is_a_folder(tmp_path: Path) -> None:
    archive = tmp_path / "x.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("c/um/a.h", "int a;")
        bundle.writestr("c/umx/b.h", "int b;")
    assert [e.doc for e in store.archive_entries(archive, "c/um")] == ["a.h"]


def test_folders_that_differ_only_in_case_are_refused() -> None:
    with pytest.raises(LibError):
        gitmirror.check_names(["Dir/a.h", "dir/b.h"])


def test_a_cast_is_not_replaced_by_another_headers_typedef_macro() -> None:
    table = {"NTSTATUS": (values.Macro("LONG"),), "S_BAD": (values.Macro("((NTSTATUS)0xC0000001L)"),)}
    assert values.evaluate("S_BAD", lambda n: table.get(n, ())) == 0xC0000001


def test_a_macro_that_is_empty_on_one_side_gives_no_value() -> None:
    table = {"API": (values.Macro(""), values.Macro("1"))}
    assert values.evaluate("API", lambda n: table.get(n, ())) is None


def test_enumerators_stand_for_their_values_however_long_the_chain() -> None:
    table = {"A0": (values.Macro("1", term=True),)}
    table |= {f"A{n}": (values.Macro(f"(A{n - 1} + 1)", term=True),) for n in range(1, 31)}
    table["B"] = (values.Macro("A5 + 1", term=True),)
    assert values.evaluate("A30", lambda n: table.get(n, ())) == 31
    assert values.evaluate("B * 2", lambda n: table.get(n, ())) == 14


@pytest.mark.parametrize(
    "text",
    [
        "typedef _IRQL_requires_max_(1) long (*PGIZ_C)(int a);",
        "_Function_class_(CB) typedef void (*PGIZ_C)(int a);",
    ],
)
def test_annotated_callback_typedefs(text: str) -> None:
    assert _named(text)["PGIZ_C"].kind == "typedef"


def test_the_iid_form_of_an_interface_is_an_interface() -> None:
    text = 'DECLARE_INTERFACE_IID_(IGizB, IUnknown, "0-0")\n{\n  STDMETHOD(Go)(THIS) PURE;\n};\n'
    assert _named(text)["IGizB"].kind == "interface"
