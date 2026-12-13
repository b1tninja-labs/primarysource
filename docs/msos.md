# msos: Microsoft Open Specifications

The four families on [MS-OPENSPECLP](https://learn.microsoft.com/en-us/openspecs/main/ms-openspeclp/3589baea-5b22-48f2-9d43-f5bea4960ddb):
protocols, computer languages, standards support, and data portability. Each family page links a zip of the
published PDFs. `sync` reads that link and downloads the zip. `import` indexes each `[MS-...]` PDF.

```
primarysource msos sync
primarysource msos import
primarysource msos search "cabinet"
primarysource msos read "msos:ms-patch§2"
```

A PDF without bookmarks is cut at its numbered headings. When the first heading found is past the middle of the
file (older specifications head chapters `Section 1.`, which the splitter does not read), it is indexed one section
per page instead. Read 2026-12-12: go.microsoft.com's `robots.txt` allows only `/fwlink/p/`, and most family pages
link their zip through `/fwlink/?LinkId=`. `sync`
follows such a link only when `PRIMARYSOURCE_MSOS_ACCEPT_TERMS` is `1`, your assertion that you accept Microsoft's
terms; without it those sets are skipped, unless the catalogue records a direct download address.

The zips stay in `$PRIMARYSOURCE_HOME/msos/zips/`. The package does not contain the documents. Microsoft's
notice on those pages allows copies for implementing the technologies; it does not make the text redistributable.
