"""The core readers (PLAN.md §4). Each takes bytes or text and never unpacks an archive to disk.

- `chm`: a Compiled HTML Help file's container, metadata and table of contents, with `lzx` for its compressed
  section; written here rather than taken from a library (`cl.reader_chm`).
- `html`: HTML to readable markdown blocks, zimlore's converter plus a `Profile` (`cl.reader_html`).
- `markdown`: a strict Markdown subset into headings and blocks (`cl.reader_markdown`).
- `pdf`: a bookmarked PDF into sections of sentences, `pypdf` imported only when a PDF is read
  (`cl.reader_pdf_pypdf`); `bookmarks` cuts the page texts at the bookmarks (`cl.segment_bookmarks`).
- `text`: plain text with page furniture into numbered sections and blocks (`cl.reader_text`).
- `zipstream`: ZIP members as bytes or chunks, never extracted to disk (`cl.reader_zip_stream`).
- `pdftotext`: poppler's `pdftotext` run, its absence a `LibError` naming the install (`cl.reader_pdf_pdftotext`).
- `rtf`: a Word RTF paper into sections at `\\outlinelevel` headings (`cl.reader_rtf`).
- `xml`: the one hardened XML parser: no DTDs, no entities, no network (`cl.reader_xml_hardened`).

Standard library only, apart from `pypdf`, which is an ingest-time extra (PLAN.md §5.13).
"""
