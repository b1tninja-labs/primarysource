"""nicsrc: the C splitter, the shipped source list and a whole import, all on invented text.

Nothing here touches the network; no kernel text is in this file, only code made up to have the same shapes.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from primarysource import refdocs, registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.nicsrc import paths as nic_paths
from primarysource.nicsrc.spec import SPEC
from primarysource.pdfcorpus import corpus as pdfcorpus_corpus
from primarysource.pdfcorpus import tools
from primarysource.readers.csource import c_to_text, spdx_tag

INVENTED_C = """\
/* SPDX-License-Identifier: GPL-2.0-only */
/* An invented header. */
#include <invented.h>
#define WOMBAT_ONE 1
/* two of them */
#define WOMBAT_TWO(x) \\
\t((x) + 2)

/* a descriptor { with a brace in a comment */
struct wombat_desc {
\tint a;
\tstruct { int b; } inner; /* } */
};
typedef struct {
\tint q;
} __packed quokka_t;
enum bandicoot { BAND_A, BAND_B };
static int
wombat_send(struct wombat_desc *d,
\t    int y)
{
\tif (y) { return 1; }
\treturn 0; /* "} */
}
typedef void (*wombat_cb)(int);
static const int table[] = { 1, 2 };
static int wombat_send(void)
{
\treturn "}" [0];
}
"""


def _sections(text: str) -> dict[str, tuple[str, int, int]]:
    _lines, sections = c_to_text(text)
    return {s.id: (s.heading, s.start_line, s.end_line) for s in sections}


def test_the_c_splitter_cuts_at_each_declaration_and_keeps_the_comment_above_it() -> None:
    found = _sections(INVENTED_C)
    assert found["preamble"] == ("file header and includes", 1, 3)
    assert found["WOMBAT_ONE"] == ("#define WOMBAT_ONE", 4, 4)
    assert found["WOMBAT_TWO"][1:] == (5, 8)  # the comment above, and the backslash continuation
    assert found["wombat_desc"] == ("struct wombat_desc", 9, 13)  # braces in a comment and an inner struct
    assert found["quokka_t"][0].startswith("typedef") and found["quokka_t"][1:] == (14, 16)
    assert found["bandicoot"] == ("enum bandicoot", 17, 17)
    assert found["wombat_send"] == ("function wombat_send", 18, 24)  # a header over three lines, braces in a string
    assert found["wombat_cb"][1:] == (25, 25)
    assert found["table"] == ("variable table", 26, 26)


def test_a_repeated_name_gets_a_suffix_and_every_line_is_in_one_section() -> None:
    lines, sections = c_to_text(INVENTED_C)
    assert "wombat_send-2" in {s.id for s in sections}
    covered = [n for s in sections for n in range(s.start_line, s.end_line + 1)]
    assert covered == list(range(1, len(lines) + 1))


def test_an_anonymous_enum_is_named_by_its_first_enumerator_and_a_leading_underscore_gets_a_u() -> None:
    found = _sections("enum {\n\tQUOKKA_FIRST = 1,\n\tQUOKKA_NEXT,\n};\nstatic void __hidden(void)\n{\n}\n")
    assert found["QUOKKA_FIRST"] == ("enum QUOKKA_FIRST", 1, 2)
    assert found["u__hidden"] == ("function __hidden", 5, 7)


def test_every_enumerator_of_an_anonymous_enum_is_a_section_of_its_own() -> None:
    text = (
        "/* regs */\nenum {\n\tREG_A = 1,\n\t/* the next one */\n\tREG_B = FUNC(1, 2), REG_C,\n"
        "#ifdef BIG\n\tREG_D,\n#endif\n\tREG_E\n};\n"
        "typedef enum {\n\tTY_A,\n\tTY_B,\n} ty_t;\n"
        "enum tagged { TAG_A,\n\tTAG_B };\n"
        "enum { ONE_LINE_A, ONE_LINE_B };\n"
    )
    lines, sections = c_to_text(text)
    found = {s.id: (s.heading, s.start_line, s.end_line) for s in sections}
    assert found["REG_A"] == ("enum REG_A", 1, 3)
    assert found["REG_B"] == ("enumerator REG_B", 4, 6)  # the comment above belongs to it; REG_C shares its line
    assert "REG_C" not in found
    assert found["REG_D"] == ("enumerator REG_D", 7, 8)
    assert found["REG_E"] == ("enumerator REG_E", 9, 10)
    assert found["ty_t"][0].startswith("typedef") and found["TY_B"] == ("enumerator TY_B", 13, 14)
    assert "TAG_B" not in found  # a tagged enum is one section named by its tag
    assert found["ONE_LINE_A"][0] == "enum ONE_LINE_A" and "ONE_LINE_B" not in found
    assert [n for s in sections for n in range(s.start_line, s.end_line + 1)] == list(range(1, len(lines) + 1))


def test_closing_guard_lines_and_later_includes_are_sections_of_their_own() -> None:
    text = (
        "#ifndef WOMBAT_H\n#define WOMBAT_H\n#include <a.h>\n#include <b.h>\n\n"
        "struct wombat {\n\tint a;\n};\n"
        "static int run(void)\n{\n#ifdef X\n\treturn 1;\n#endif\n\treturn 0;\n}\n\n"
        "#endif /* WOMBAT_H */\n"
    )
    lines, sections = c_to_text(text)
    found = {s.id: (s.heading, s.start_line, s.end_line) for s in sections}
    assert found["WOMBAT_H"][1:] == (2, 2)
    assert found["includes"] == ("includes after the first declaration", 3, 5)
    assert found["wombat"][1:] == (6, 8)
    assert found["run"][1:] == (9, 16)  # an #endif inside a body is not the trailer
    assert found["trailer"] == ("closing preprocessor lines", 17, 17)
    assert [n for s in sections for n in range(s.start_line, s.end_line + 1)] == list(range(1, len(lines) + 1))
    assert "trailer" not in _sections("#ifdef X\nstruct a { int b; };\n#endif\nstruct c { int d; };\n")


def test_an_include_run_ends_at_the_first_line_that_is_not_an_include() -> None:
    text = (
        "#ifndef KOALA_H\n#define KOALA_H\n\n#include <a.h>\n#include <b.h>\n\n"
        '#ifdef CONFIG_X\n#include <x.h>\n#endif\n\n#include "c.h"\n\n'
        '#ifdef DEBUG\n# define KOALA_TAG "a"\n#else\n# define KOALA_TAG "b"\n#endif\n\n'
        "#define KOALA_MAX 3\n"
    )
    lines, sections = c_to_text(text)
    found = {s.id: (s.heading, s.start_line, s.end_line) for s in sections}
    assert found["includes"][1:] == (4, 12)  # a conditional that holds only includes stays in the run
    assert found["preprocessor"] == ("preprocessor lines after the includes", 13, 13)
    assert found["KOALA_TAG"][1] == 14
    assert found["KOALA_MAX"][1:] == (19, 19)
    assert [n for s in sections for n in range(s.start_line, s.end_line + 1)] == list(range(1, len(lines) + 1))


def test_a_definition_gets_the_bare_id_and_the_forward_declaration_or_prototype_gets_a_suffix() -> None:
    text = (
        "struct wombat;\n"
        "static int wombat_run(struct wombat *w);\n"
        "struct wombat {\n\tint a;\n};\n"
        "static int wombat_run(struct wombat *w)\n{\n\treturn w->a;\n}\n"
        "int only_declared(void);\n"
    )
    found = _sections(text)
    assert found["wombat"] == ("struct wombat", 3, 5)
    assert found["wombat-2"] == ("forward struct wombat", 1, 1)
    assert found["wombat_run"] == ("function wombat_run", 6, 9)
    assert found["wombat_run-2"] == ("prototype wombat_run", 2, 2)
    assert found["only_declared"] == ("prototype only_declared", 10, 10)  # alone, so it keeps the bare id


def test_shapes_from_driver_headers_are_cut_whole() -> None:
    text = (
        "/* ring */\nenum {\n\tRING_A = 0, /* first } */\n\tRING_B,\t/* second */\n};\n"
        "static inline\nint ring_next(int i)\n{\n\treturn i + 1;\n}\n"
        "struct pkt_hdr {\n\tint kind;\n#ifdef BIG\n\tint a;\n#else\n\tint b;\n#endif\n"
        "\tunion {\n\t\tint x;\n\t\tstruct __packed { int y; } p;\n\t};\n} __attribute__((packed));\n"
        "struct { int z; } anon_var;\n"
        "#if 1\n#define ARMED 1\n#else\n#define ARMED 0\n#endif\n"
        "static int _x;\nstatic int u_x;\n"
    )
    lines, sections = c_to_text(text)
    found = {s.id: (s.heading, s.start_line, s.end_line) for s in sections}
    assert found["RING_A"] == ("enum RING_A", 1, 3)
    assert found["RING_B"] == ("enumerator RING_B", 4, 5)
    assert found["ring_next"] == ("function ring_next", 6, 10)
    assert found["pkt_hdr"] == ("struct pkt_hdr", 11, 22)  # #if arms, an anonymous union and a trailing attribute
    assert found["anon_var"][0] == "variable anon_var"
    assert found["ARMED"][0] == "#define ARMED" and found["ARMED-2"][0] == "#define ARMED"
    assert found["u_x"][0] == "variable _x" and found["u_x-2"][0] == "variable u_x"
    assert [n for s in sections for n in range(s.start_line, s.end_line + 1)] == list(range(1, len(lines) + 1))


def test_a_file_with_no_declaration_is_one_preamble_and_an_empty_one_has_none() -> None:
    assert list(_sections("/* only a comment */\n")) == ["preamble"]
    assert c_to_text("")[1] == []


def test_the_spdx_tag_is_read_from_the_first_lines_only() -> None:
    assert spdx_tag(INVENTED_C) == "GPL-2.0-only"
    assert spdx_tag("// SPDX-License-Identifier: GPL-2.0+\n") == "GPL-2.0+"
    assert spdx_tag("\n" * 30 + "/* SPDX-License-Identifier: MIT */") == ""


# ---- the shipped list -------------------------------------------------------------------------------------------


def test_the_shipped_list_names_six_c_files_at_one_commit_and_two_guides_and_never_git_kernel_org() -> None:
    listed = refdocs.load_sources(nic_paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert set(by_id) == {
        "vmxnet3-defs",
        "vmxnet3-int",
        "hyperv-net",
        "rndis-filter",
        "netvsc",
        "rndis",
        "e1000",
        "e1000e",
    }
    assert set(listed.hosts) == {"raw.githubusercontent.com", "docs.kernel.org"}
    commits = set()
    for source in listed.sources:
        assert "git.kernel.org" not in source.urls[0]
        assert "GPL-2.0" in source.licence and not source.restricted
        if source.format == "c":
            parts = urlsplit(source.urls[0]).path.split("/")
            assert parts[1:3] == ["torvalds", "linux"]
            commits.add(parts[3])
            assert len(parts[3]) == 40
        else:
            assert urlsplit(source.urls[0]).hostname == "docs.kernel.org"
    assert len(commits) == 1
    assert listed.interval >= 1


def test_the_collection_is_registered_with_its_prefix() -> None:
    collection = registry.load("nicsrc")
    assert (collection.prefix, collection.server, collection.cli) == (
        "nicsrc_",
        "primarysource.nicsrc.server:mcp",
        "primarysource.nicsrc.cli:main",
    )


# ---- a whole import ---------------------------------------------------------------------------------------------

PAGE = """<html><body><h1>1. Invented driver guide</h1><p>The quokka adapter is configured with a module option.</p>
<h2>1.1 Options</h2><p>Set the wombat parameter to a small number.</p></body></html>"""


def _import(tmp_path: Path) -> pdfcorpus_corpus.Corpus:
    base = "https://example.test/"
    toml = f"""interval = 1
hosts = ["example.test"]
[[source]]
doc_id = "drv"
number = "drivers/invented/drv.c"
title = "An invented driver"
version = "v0"
date = "2026-10"
status = "final"
format = "c"
publisher = "nobody"
licence = "GPL-2.0-only"
urls = ["{base}drv.c"]
[[source]]
doc_id = "guide"
number = "guide.rst"
title = "An invented guide"
version = "v0"
date = "2026-10"
status = "final"
format = "html"
publisher = "nobody"
licence = "GPL-2.0-only"
urls = ["{base}guide.html"]
"""
    listed = refdocs.parse_sources(toml)
    files = {base + "drv.c": INVENTED_C.encode(), base + "guide.html": PAGE.encode()}

    def host(url: str, max_bytes: int) -> bytes:
        if url.endswith("/robots.txt"):
            return b"User-agent: *\nAllow: /\n"
        return files[url]

    fetcher = Fetcher(["example.test"], host, robots=True, sleep=lambda _s: None)
    report = refdocs.fetch_sources(SPEC, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")
    assert [o.status for o in report.outcomes] == ["imported", "imported"], report.outcomes
    return pdfcorpus_corpus.load_corpus(SPEC, tmp_path / "corpus")


def test_an_import_cuts_a_c_file_by_name_records_its_licence_and_serves_it(tmp_path: Path) -> None:
    loaded = _import(tmp_path)
    assert "wombat_send" in tools.search(loaded, "wombat_send")
    body = tools.read(loaded, "drv§wombat_desc")
    assert "struct wombat_desc" in body and "quokka_t" not in body
    assert "wombat_desc  struct wombat_desc  (lines 9-13)" in tools.outline(loaded, "drv")
    record = json.loads((tmp_path / "corpus" / "install.json").read_text(encoding="utf-8"))
    assert record["documents"]["drv"]["extractor"].endswith("SPDX GPL-2.0-only")
    assert record["documents"]["drv"]["licence"] == "GPL-2.0-only"
    pins = json.loads((tmp_path / "pins.json").read_text(encoding="utf-8"))
    assert pins["drv"]["files"]["https://example.test/drv.c"]["bytes"] == len(INVENTED_C.encode())
    assert "quokka adapter" in tools.read(loaded, "guide§1")
    assert refdocs.verify(refdocs.parse_sources(_LISTED).sources, tmp_path, tmp_path / "corpus") == []


_LISTED = """hosts = ["example.test"]
[[source]]
doc_id = "drv"
number = "n"
title = "t"
version = "v"
date = "2026-10"
status = "final"
format = "c"
publisher = "p"
licence = "l"
urls = ["https://example.test/drv.c"]
"""


def test_a_c_source_has_exactly_one_url() -> None:
    with pytest.raises(LibError):
        refdocs.parse_sources(
            _LISTED.replace(
                'urls = ["https://example.test/drv.c"]', 'urls = ["https://a.test/x", "https://a.test/y"]'
            )
        )
