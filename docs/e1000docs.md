# e1000docs: the Intel e1000 family manuals

Recorded 2026-12-21. For writing or checking an emulated e1000 or e1000e device: two PDFs on the shared fetch-and-index
path (`primarysource/refdocs.py`), pinned and indexed in the owner's home. **No document text is in this repository.**
The 8254x manual is also in `nicdocs`; this collection repeats it so the family is complete in one place, and the two
share no files.

```
primarysource e1000docs list
primarysource e1000docs fetch --accept-terms     # 2 PDFs, about 7 MB; or set PRIMARYSOURCE_E1000DOCS_ACCEPT_TERMS=1
primarysource e1000docs fetch intel-8254x-sdm --accept-terms --file intel-8254x-sdm=PATH   # a copy you already have
primarysource mcp --collection e1000docs
```

| doc_id | what | hardware | host |
|---|---|---|---|
| `intel-8254x-sdm` | PCI/PCI-X Family of Gigabit Ethernet Controllers SDM, Rev 4.0 (317453) | 82540EP/EM, 82541xx, 82544GC/EI, 82545GM/EM, 82546GB/EB, 82547xx: the `e1000` driver, QEMU's `e1000` | MIT 6.828 course copy (not Intel) |
| `intel-8257x-osdm` | PCIe GbE Controllers Open Source SDM, Rev 1.8 (316080-009) | 82571EB/82572EI, 82573, 631xESB/632xESB, 82563EB/82564EB: the `e1000e` driver's older hardware | Intel's e1000 project on SourceForge |

- The 8257x entry has no `bytes`: SourceForge's listing gives only "4.4 MB". Its sha256 is the one SourceForge reports for
  the file; a fetch of other bytes is refused. Its title, revision and date came from search listings and must be
  checked against the title page after the first fetch.
- SourceForge answers a download with a redirect to a mirror. A host the redirect reaches that the list does not name is
  refused; add it to `hosts` once seen.
- The 82574L (QEMU's `e1000e`) has its own datasheet (Intel 257697), which is not in this collection: Intel's own
  download answered 403, and the copy on Intel's forum has not been tried.
- Both documents are behind the terms gate. Neither licence text was read.
