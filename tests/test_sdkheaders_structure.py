"""sdkheaders: a declaration's fields, return type and parameters, over an invented header.

The header is written here and is not any vendor's. The terms variable is set only with `monkeypatch`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.sdkheaders import library, store
from primarysource.sdkheaders.structure import describe, render

VAR = "PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS"

GADGET = """\
#define GADGET_NAME_MAX 32
#define GADGET_API_VERSION_2 2

// Options for a request.
typedef struct _GADGET_OPTIONS {
    // Version of this structure.
    DWORD dwVersion;
    _Field_z_ PCWSTR pwszName;
    BYTE rgbSalt[GADGET_NAME_MAX];
    BYTE rgbPair[2][4];
    DWORD fFlags : 3;
    struct {
        DWORD a;
        DWORD b;
    } Inner;
    VOID (*pfnCallback)(PVOID context, DWORD code);
} GADGET_OPTIONS, *PGADGET_OPTIONS;

// Ask the gadget.
HRESULT
WINAPI
GadgetAsk(
    _In_ HWND hWnd,
    _In_opt_ PCGADGET_OPTIONS pOptions,
    _Outptr_result_maybenull_ PGADGET_RESULT *ppResult,
    ...);

GADGET_API VOID GadgetFree(_In_opt_ PGADGET_RESULT pResult);

BOOL WINAPI GadgetReady(void);
"""


def test_a_structure_gives_its_fields_with_arrays_and_bit_widths() -> None:
    fields = {f.name: f for f in describe("struct", "_GADGET_OPTIONS", GADGET.splitlines()[4:17]).fields}
    assert list(fields) == ["dwVersion", "pwszName", "rgbSalt", "rgbPair", "fFlags", "Inner", "pfnCallback"]
    assert fields["dwVersion"].type == "DWORD"
    assert fields["pwszName"].annotations == ("_Field_z_",)
    assert fields["rgbSalt"].array == ("GADGET_NAME_MAX",)
    assert fields["rgbPair"].array == ("2", "4")
    assert fields["fFlags"].bits == "3"
    assert fields["Inner"].type == "struct { ... }"
    assert fields["pfnCallback"].type.startswith("VOID (*pfnCallback)")


def test_a_macro_array_bound_is_reported_as_not_evaluated() -> None:
    description = describe("struct", "_GADGET_OPTIONS", GADGET.splitlines()[4:17])
    assert description.unresolved == ("GADGET_NAME_MAX",)
    assert "size names not evaluated: GADGET_NAME_MAX" in "\n".join(render(description))


def test_a_function_gives_return_type_and_parameters_with_annotations_set_aside() -> None:
    description = describe("function", "GadgetAsk", GADGET.splitlines()[19:27])
    assert description.returns == "HRESULT"
    assert [p.name for p in description.parameters] == ["hWnd", "pOptions", "ppResult", "..."]
    assert description.parameters[1].annotations == ("_In_opt_",)
    assert description.parameters[2].type == "PGADGET_RESULT *"
    assert "WINAPI" in description.linkage
    assert "not interpreted: _In_" in "\n".join(render(description))


def test_a_void_parameter_list_and_a_linkage_macro() -> None:
    free = describe("function", "GadgetFree", ["GADGET_API VOID GadgetFree(_In_opt_ PGADGET_RESULT pResult);"])
    assert free.returns == "VOID"
    assert free.linkage == ("GADGET_API",)
    ready = describe("function", "GadgetReady", ["BOOL WINAPI GadgetReady(void);"])
    assert ready.parameters == ()
    assert "parameters: none" in "\n".join(render(ready))


def test_a_field_that_cannot_be_split_is_listed_rather_than_dropped() -> None:
    fields = describe("struct", "S", ["struct S { ; ??? ; int ok; };"]).fields
    assert [f.name for f in fields][-1] == "ok"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(VAR, "1")
    home = tmp_path / "home"
    monkeypatch.setenv("PRIMARYSOURCE_SDKHEADERS_HOME", str(home))
    include = tmp_path / "Include" / "10.0.9.0" / "um"
    include.mkdir(parents=True)
    (include / "gadget.h").write_text(GADGET, encoding="utf-8")
    store.import_folder(home, include.parent)
    return home


def test_read_shows_the_notes_under_the_header_text_and_marks_them_as_a_reading(home: Path) -> None:
    text = library.read("sdkheaders:gadget.h§GadgetAsk", home=home)
    assert "_In_opt_ PCGADGET_OPTIONS pOptions," in text
    assert "returns: HRESULT" in text
    assert "parameters (4):" in text
    assert "confidence: fields, returns and parameters are primarysource's reading" in text
    structure = library.read("sdkheaders:gadget.h§_GADGET_OPTIONS", home=home)
    assert "fields (7):" in structure
    assert "rgbSalt[GADGET_NAME_MAX]" in structure


def test_the_span_hash_ignores_the_notes(home: Path) -> None:
    text = library.read("sdkheaders:gadget.h§GadgetReady", home=home)
    assert "returns: BOOL" in text
    assert "span:" in text
