# `cimschema`: the DMTF CIM Schema class definitions

```
primarysource cimschema fetch                          # every class of schema 2.55.0, about 1,650 requests, 1 s apart
primarysource cimschema fetch CIM_ComputerSystem       # named classes only
primarysource cimschema read "cimschema:CIM_ComputerSystem§Name"
primarysource cimschema search "power state"
primarysource mcp --collection cimschema               # cimschema_read, _search, _outline, _cite, _docs
```

Standard library only (`[cimschema]` is an empty extra). Home: `PRIMARYSOURCE_CIMSCHEMA_HOME`, else
`$PRIMARYSOURCE_HOME/cimschema`. The repository holds no DMTF text: the tests use invented classes.

## 1. Source and terms

- `https://schemas.dmtf.org/wbem/cim-xml/2.2.0/cim-schema/<version>/`: one CIM-XML file per class, listed by the
  directory page. Looked at 2026-12-10; the host has no `robots.txt`.
- **Terms.** The class files carry no notice of their own. A DMTF document on the same host (DSP8044, see
  `docs/dmtf.md` §1) allows reproduction of DMTF specifications and documents for uses consistent with DMTF's purpose,
  with attribution and the version noted. The website's Terms of Use have not been read here. The owner asked for the
  download after reading the terms. So: a local copy and index in the user's home, nothing in the repository, a wheel
  or an image, and every citation names DMTF and the schema version.

## 2. Refs

`cimschema:<class>` is the class: its superclass chain, description, qualifiers, and its own and inherited members.
`cimschema:<class>§<member>` is one property or method, with its type, description, values (`ValueMap` against
`Values`) and, for a method, its parameters; an inherited member names the nearest ancestor that declares it.
`¶n` counts blocks. One schema version is active, the last one fetched; `--version 2.55.0+` takes the schema with
its experimental classes. A run that stops is resumed by running it again.

## 3. What it is not

These are DMTF's classes. Windows' `Msvm_*` and `Win32_*` classes subclass them, may narrow or override what a member
means, and are documented by Microsoft (`msdocs`, family `hyperv-wmi`). Which CIM Schema version a Windows release
implements has not been established here.
