"""The `mcpspec` collection: selection and ids over invented MDX, the pin, and an import by an injected fetcher."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import no_wait, online_without_network

from primarysource.mcpspec import catalogue as mcpspec
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library

MDX = (
    b"---\ntitle: Tools\n---\n\n<Note>An invented note.</Note>\n\nIntro words.\n\n"
    b"## Tool Result\n\nInvented structuredContent words.\n\n## Error Handling\n\nInvented isError words.\n"
)


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def test_only_the_mdx_pages_of_the_read_revisions_are_selected() -> None:
    include = mcpspec.include
    assert include("2025-06-18/server/tools.mdx") and include("2026-07-28/basic/transports/streamable-http.mdx")
    assert not include("draft/server/tools.mdx") and not include("2024-11-05/server/tools.mdx")
    assert not include("2025-06-18/server/slash-command.png") and not include("2025-06-18/tools.mdx.bak")
    assert not include("tools.mdx")


def test_each_page_is_id_d_by_revision_and_path_with_its_licence_recorded() -> None:
    files = {"2025-06-18/server/tools.mdx": MDX, "2025-03-26/server/tools.mdx": MDX, "2025-06-18/bad.mdx": b"\xff"}
    built = mcpspec.build(files, mcpspec.PIN)
    assert [d.id for d in built.docs] == ["2025-03-26/server/tools", "2025-06-18/server/tools"]
    assert built.docs[1].title == "Tools (MCP 2025-06-18)"
    assert built.docs[1].meta["path"] == "docs/specification/2025-06-18/server/tools.mdx"
    assert dict(built.skipped) == {"not UTF-8 text": 1}


def test_the_pin_is_a_release_tag_at_a_full_commit_with_a_digest_and_the_licence_is_recorded() -> None:
    pin = mcpspec.PIN
    assert re.fullmatch(r"[0-9a-f]{40}", pin.commit) and pin.files_sha256 is not None
    assert re.fullmatch(r"[0-9a-f]{64}", pin.files_sha256)
    assert pin.label == pin.refspec == "2026-07-28" and pin.sources[0].url.startswith("https://")
    assert mcpspec.REVISIONS == ("2025-03-26", "2025-06-18", "2025-11-25", "2026-07-28")
    licence = mcpspec.SPEC.licence
    assert licence.spdx == "Apache-2.0 AND MIT" and licence.redistribute == "layer"
    assert "LICENSE" in licence.evidence and "CC-BY-4.0" in licence.evidence


def test_an_import_through_a_fetcher_installs_the_pinned_files_and_reads_a_ref(tmp_path: Path) -> None:
    files = {"2025-06-18/server/tools.mdx": MDX}
    digest = fetch.manifest_digest(files)

    def fake_fetch(pin, include, expect, limits, throttle):  # type: ignore[no-untyped-def]
        assert expect == digest and include("2025-06-18/server/tools.mdx")
        size = sum(len(v) for v in files.values())
        got = fetch.Fetched(dict(files), digest, "t" * 64, None, len(files), size, size)
        return got, {"commit_date": "2026-07-28T09:44:35-07:00", "fetched_from": "https://forge.invalid/x.git"}

    tree = replace(mcpspec.SPEC.trees[0], pins=(replace(mcpspec.PIN, files_sha256=digest),))
    spec = replace(mcpspec.SPEC, trees=(tree,), fetch_pin=fake_fetch)
    library = Library(spec, tmp_path)
    reports = library.import_edition(throttle=no_wait())
    assert [r.tree for r in reports] == ["spec"] and all(r.pinned for r in reports)
    assert "Invented structuredContent words." in library.read("2025-06-18/server/tools§Tool Result")
    assert "2025-06-18/server/tools" in library.search("isError")


def test_the_generated_schema_html_becomes_readable_text_and_fenced_signatures() -> None:
    page = (
        '### `Widget`\n\n<div class="tsd-signature"><span>interface</span> Widget &#x7B;<br/>&nbsp;&nbsp;'
        '<a href="#w-&#x5F;meta">&#x5F;meta</a>?: Map&lt;string&gt;;<br/>}</div>'
        " <div><p>An invented widget.</p></div>\n"
    )
    text = mcpspec.schema_markdown(page)
    assert "```ts\ninterface Widget {\n  _meta?: Map<string>;\n}\n```" in text
    assert "An invented widget." in text and "<span" not in text and "&#x" not in text
