"""The Redfish schema bundle (DSP8010) and message registries (DSP8011), read from the ZIPs as fetched.

`primarysource redfish schema fetch` downloads each ZIP listed in `data/bundles.toml` from dmtf.org into
`<home>/schema/`, pins it by sha256 and builds a search index. The ZIP is read in place with `zipfile`; nothing is
unpacked to disk. `model` reads one resource's JSON Schema; `store` finds the files in the ZIP and builds the index
documents; `library` answers `schema_read`, `schema_search`, `schema_cite` and `schema_docs`.
"""
