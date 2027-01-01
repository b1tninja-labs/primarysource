# `sdkheaders`: the headers of the owner's installed Windows SDK and WDK

Recorded 2026-12-13. Several Microsoft documents name a constant or a structure and leave its value or layout to a C
header. MS-RDPEUSB names USB IO control codes and URB functions without numbers, and MS-RDPESP calls the serial and
parallel buffers opaque (`rdpkit` `ROADMAP.md`); `msdocs` searched for the CHPE and Arm64EC metadata structures and
found only header declarations (`docs/msdocs.md` §4); `docs/cim-sources.md` §1.2 designed a header importer for `mi.h`.
This collection is that importer.

```powershell
$env:PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS = "1"    # your statement, see §2
primarysource sdkheaders import "C:\Program Files (x86)\Windows Kits\10\Include\10.0.26100.0"
primarysource sdkheaders read "sdkheaders:usbioctl.h§IOCTL_INTERNAL_USB_RESET_PORT"
primarysource mcp --collection sdkheaders            # sdkheaders_read, _search, _outline, _cite, _xref, _docs
```

Standard library only (the extra `[sdkheaders]` is empty; `mcp` serves). Home: `$PRIMARYSOURCE_SDKHEADERS_HOME`, else
`$PRIMARYSOURCE_HOME/sdkheaders`. Importing and reading fetch nothing. `mirror` (needs `aiogit` 0.4 or newer,
the extra `[sdkheaders-webauthn]`; PyPI had only 0.2.0 on 2026-12-23, so install it from a checkout) and `fetch` use the network, only with `--yes`.

## 1. Refs and results

| Ref | Reads |
|---|---|
| `usbioctl.h§IOCTL_INTERNAL_USB_RESET_PORT` | that declaration, with the comment above it |
| `usb.h:120-140` | lines of the header |
| `SERIAL_TIMEOUTS` | the declaration of that name, alias or enumerator, in whichever header has it |
| `usb.h@10.0.26100.0§URB` | a named version; without one the highest SDK version number (with only mirrored revisions, the one imported last), marked `defaulted: true` when there are several |
| `winnt.h§NAME~2` | the second declaration of a name in one header (the other side of an `#if`) |

A bare name declared in two headers is read when the texts are identical, with a `warning:`; when they differ it is
refused and the refs are listed.

A read shows the header's own lines. Under them, `under:` names the `#if` conditions the declaration sits in, and
`computed:` is this package's value for a constant or enumerator (`CTL_CODE(...)`, casts, shifts). The computed line
is not header text: it carries a `confidence:` footer and the `span:` hash leaves it out. A value is printed only
when every name in the expression resolves to one value, looking first in the same header; otherwise there is no line.

## 2. Terms

The Windows SDK licence is installed with the SDK
(`C:\Program Files (x86)\Windows Kits\10\Licenses\<version>\sdk_license.rtf`). As read on 2026-12-06
(`docs/cim-sources.md` §1.2): it allows installing and using copies to design, develop and test programs for
Microsoft operating systems, and names no header as redistributable. So the copy stays in the owner's home, no header
text is in this repository, and the collection is behind the terms gate (`docs/terms-gate.md`):
`PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS`. No agent, script or test sets it for the owner's files. A WDK has its own
licence, which was not read (none is installed on this machine).

## 3. What was measured

On Windows SDK 10.0.26100.0, parsing only (nothing stored, 2026-12-13): 1,864 headers outside `cppwinrt` and
`winrt`, about 120 MB of text, 435,400 declarations, 9 seconds. With the two skipped folders: 3,636 headers, 165
seconds. The values computed for the codes `rdpkit` names, from the headers' own expressions:

| Name | Value |
|---|---|
| `IOCTL_INTERNAL_USB_RESET_PORT` | `0x00220007` |
| `IOCTL_INTERNAL_USB_GET_PORT_STATUS` | `0x00220013` |
| `IOCTL_INTERNAL_USB_GET_HUB_COUNT` | `0x0022001B` |
| `IOCTL_INTERNAL_USB_CYCLE_PORT` | `0x0022001F` |
| `IOCTL_INTERNAL_USB_GET_BUS_INFO` | `0x00220420` |
| `IOCTL_INTERNAL_USB_GET_CONTROLLER_NAME` | `0x00220424` |

## 4. Limits

- Not a compiler: nothing is preprocessed, both sides of an `#if` are read, and no structure size or field offset is
  computed.
- A declaration built by a macro this reader does not know is missed or named wrongly; a line-range ref still reads it.
- C++ headers are read only as far as they look like C. `cppwinrt` and `winrt` are skipped without `--all`.
- A full import with its index has not been run on real headers: it needs the owner's variable.

## 5. Added 2026-12-20

Structure notes on a read (`fields:`, `returns:`, `parameters:`, `not interpreted:`), `import-archive` for a `.nupkg` or `.zip`, and a fetcher that previews with a HEAD request and downloads only with `--yes`: see `docs/winheaders.md`, which also records where the Windows WebAuthn header belongs.
