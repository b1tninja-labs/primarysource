"""The symbol store, symbol server and symbol path pages on Microsoft Learn, and the public symbol server terms.

Asked for by symkit (a caching symbol-server proxy): its protocol notes tagged every symbol-store statement as
unconfirmed because no document of the store layout was held. The addresses answered 200 with `Accept: text/markdown`
on 2026-12-20 (`docs/msdocs.md`). The ids are the address tails, so `msdocs:symbol-store-folder-tree` is
`windows-hardware/drivers/debugger/symbol-store-folder-tree`.
"""

from __future__ import annotations

DEBUGGER = "windows-hardware/drivers/debugger/"

# (id and address tail, title)
PAGES: tuple[tuple[str, str], ...] = (
    ("microsoft-public-symbols", "Microsoft Public Symbol Server for Windows Debuggers"),
    ("symbol-stores-and-symbol-servers", "Symbol Stores and Symbol Servers"),
    ("symbol-store-folder-tree", "Symbol Store Folder Tree"),
    ("symbol-storage-format", "Symbol Storage Format"),
    ("symstore", "SymStore"),
    ("symstore-transactions", "SymStore Transactions"),
    ("symstore-command-line-options", "SymStore Command-Line Options"),
    ("file-system-references-and-symbol-files", "File System References and Symbol Files"),
    ("handling-file-pointers", "Handling File Pointers"),
    ("symproxy", "SymProxy"),
    ("installing-symproxy", "Installing SymProxy"),
    ("configuring-iis-for-symproxy", "Configuring IIS for SymProxy"),
    ("symbol-path", "Symbol path for Windows debuggers"),
    ("http-symbol-stores", "HTTP Symbol Stores"),
    ("file-share--smb--symbol-server", "File Share (SMB) Symbol Server"),
    ("firewalls-and-proxy-servers", "Firewalls and Proxy Servers"),
    ("advanced-symsrv-use", "Advanced SymSrv Use"),
    ("using-a-symbol-server", "Using a Symbol Server"),
    ("other-symbol-stores", "Other Symbol Stores"),
    ("other-symbol-servers", "Other Symbol Servers"),
    ("matching-symbol-names", "Matching Symbol Names"),
    ("caching-acquired-symbol-files", "Caching Acquired Symbol Files"),
    ("dealing-with-unavailable-symbol-stores", "Dealing with Unavailable Symbol Stores"),
    ("setting-up-exclusion-lists", "Setting Up Exclusion Lists"),
    ("choosing-network-security-credentials", "Choosing Network Security Credentials"),
    ("configuring-the-registry", "Configuring the Registry (SymProxy)"),
    ("agestore", "AgeStore"),
    ("using-agestore", "Using AgeStore"),
    ("agestore-command-line-options", "AgeStore Command-Line Options"),
    ("symbols-windows-update", "Offline Symbols for Windows Update"),
    ("symbols", "Symbols for Windows Debugging"),
    ("symbols-portable-pdb", "Portable PDB Symbols"),
    ("installing-windows-symbol-files", "Installing Windows Symbol Files"),
    ("verifying-symbols", "Verifying Symbols"),
    ("symchk", "SymChk"),
    ("environment-variables", "Environment Variables (_NT_SYMBOL_PATH)"),
)

LICENCE = (
    "microsoft-symbol-server-license-terms",
    "Microsoft Public Symbol Server - License Terms",
    "legal/windows-sdk/microsoft-symbol-server-license-terms",
)
"""The terms the public symbol server page links to; not under the debugger folder."""
