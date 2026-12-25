"""The stored bundles: the ZIPs as fetched, their record, and the schema files read out of them in place.

<home>/schema/<bundle_id>.zip   the ZIP as fetched
<home>/schema/install.json      per bundle: version, sha256, size, url, when retrieved
<home>/schema/index.sqlite      the full-text index over the latest version of every schema and registry

A schema ZIP holds `json-schema/<Name>.json` (the unversioned root, with the enumerations shared between versions)
and `json-schema/<Name>.v<major>_<minor>_<errata>.json` (every version, each complete). The latest versioned file is
the most complete statement of a resource: every property carries the `versionAdded` that says when it arrived. A
registry ZIP holds `<Prefix>.<major>.<minor>.<errata>.json`, each a whole message registry.
"""

from __future__ import annotations

import json
import re
import zipfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from primarysource import index
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write, sha256_file
from primarysource.model import Document, Section, Unit
from primarysource.redfish.schema import model, render
from primarysource.redfish.schema.bundles import Bundle
from primarysource.redfish.schema.refs import DOC_PATTERN

INSTALL_RECORD = "install.json"
INDEX_FILE = "index.sqlite"
REBUILD = "primarysource redfish schema index"
FETCH = "primarysource redfish schema fetch"
OVERVIEW = "_resource"
_SCHEMA_FILE = re.compile(r"(?:^|/)json-schema/(?P<name>[A-Za-z0-9_-]+?)(?:\.(?P<version>v\d+_\d+_\d+))?\.json$")
_REGISTRY_FILE = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9_]*)\.(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)\.json$"
)
_VERSION = re.compile(r"v(\d+)_(\d+)_(\d+)")
_DOC = re.compile(DOC_PATTERN)


def version_key(text: str) -> tuple[int, ...]:
    found = _VERSION.fullmatch(text)
    return tuple(int(part) for part in found.groups()) if found else (0, 0, 0)


def read_record(home: Path) -> dict[str, Any]:
    try:
        loaded = json.loads((home / INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"bundles": {}}
    if isinstance(loaded, dict) and isinstance(loaded.get("bundles"), dict):
        return loaded
    return {"bundles": {}}


def write_record(home: Path, record: dict[str, Any]) -> None:
    atomic_write(home / INSTALL_RECORD, (json.dumps(record, indent=1, sort_keys=True) + "\n").encode("utf-8"))


def zip_path(home: Path, bundle_id: str) -> Path:
    return home / f"{bundle_id}.zip"


@dataclass(frozen=True, slots=True)
class SchemaFiles:
    """What a schema ZIP holds for one schema name."""

    name: str
    root: str = ""
    """The unversioned file's path in the ZIP, or empty."""
    versions: tuple[tuple[str, str], ...] = ()
    """(version, path) of each versioned file, oldest first."""

    @property
    def latest(self) -> tuple[str, str] | None:
        return self.versions[-1] if self.versions else None


class Store:
    """The stored bundles of one home. Reads are local; a ZIP is opened once and its digest checked against the
    record the first time it is opened."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.loaded = self.stamp()
        self.record = read_record(home)
        self._zips: dict[str, zipfile.ZipFile] = {}
        self._verified: dict[str, tuple[int, int]] = {}
        self._files: dict[str, dict[str, SchemaFiles]] = {}
        self._json: dict[tuple[str, str], Any] = {}
        self._defs: dict[str, Mapping[str, Any] | None] = {}
        self._spec: dict[str, str] | None = None

    def close(self) -> None:
        """Let go of the open ZIPs (a fetch replaces them, and Windows refuses while one is open). What was read
        stays cached; the next read opens the ZIP again."""
        for archive in self._zips.values():
            archive.close()
        self._zips.clear()

    def stamp(self) -> tuple[int, int]:
        """The record's modification time and size: a store made before a fetch is stale after it."""
        try:
            stat = (self.home / INSTALL_RECORD).stat()
        except OSError:
            return (0, 0)
        return (stat.st_mtime_ns, stat.st_size)

    # --- the ZIPs ---------------------------------------------------------------------------------------------

    def kinds(self, kind: str) -> list[str]:
        return [b for b, e in sorted(self.record["bundles"].items()) if e.get("kind") == kind]

    def entry(self, bundle_id: str) -> dict[str, Any]:
        found = self.record["bundles"].get(bundle_id)
        if not isinstance(found, dict):
            raise LibError(f"bundle {bundle_id} is not imported", "", FETCH)
        return found

    def archive(self, bundle_id: str) -> zipfile.ZipFile:
        if bundle_id in self._zips:
            return self._zips[bundle_id]
        entry = self.entry(bundle_id)
        path = zip_path(self.home, bundle_id)
        remedy = f"{FETCH} {bundle_id} --force"
        if not path.is_file():
            raise LibError(f"the stored ZIP {path} is missing", "", remedy)
        stat = path.stat()
        if self._verified.get(bundle_id) != (stat.st_mtime_ns, stat.st_size):
            if sha256_file(path) != entry["sha256"]:
                raise LibError(f"{path.name} does not match its recorded sha256", "", remedy)
            self._verified[bundle_id] = (stat.st_mtime_ns, stat.st_size)
        try:
            self._zips[bundle_id] = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile) as exc:
            raise LibError(f"cannot open {path}: {exc}", "", remedy) from exc
        return self._zips[bundle_id]

    def load(self, bundle_id: str, member: str) -> Any:
        key = (bundle_id, member)
        if key not in self._json:
            try:
                self._json[key] = json.loads(self.archive(bundle_id).read(member))
            except (KeyError, ValueError, zipfile.BadZipFile) as exc:
                raise LibError(f"cannot read {member} from {bundle_id}.zip: {exc}", "", FETCH) from exc
        return self._json[key]

    # --- schemas ----------------------------------------------------------------------------------------------

    def schema_files(self, bundle_id: str) -> dict[str, SchemaFiles]:
        if bundle_id not in self._files:
            roots: dict[str, str] = {}
            versions: dict[str, list[tuple[str, str]]] = {}
            for member in self.archive(bundle_id).namelist():
                found = _SCHEMA_FILE.search(member)
                if found is None:
                    continue
                if found["version"]:
                    versions.setdefault(found["name"], []).append((found["version"], member))
                else:
                    roots[found["name"]] = member
            self._files[bundle_id] = {
                name: SchemaFiles(
                    name,
                    roots.get(name, ""),
                    tuple(sorted(versions.get(name, ()), key=lambda item: version_key(item[0]))),
                )
                for name in sorted({*roots, *versions})
            }
        return self._files[bundle_id]

    def schemas(self) -> dict[str, tuple[str, SchemaFiles]]:
        """Every schema held, by name, with the bundle it is in."""
        out: dict[str, tuple[str, SchemaFiles]] = {}
        for bundle_id in self.kinds("schema"):
            for name, files in self.schema_files(bundle_id).items():
                out[name] = (bundle_id, files)
        return out

    def version_member(self, key: str) -> str:
        """The ZIP member of version `key` names (`ComputerSystem.v1_5_0`), the latest for a bare name, or empty."""
        name, version = model.split_key(key)
        held = self.schemas().get(name)
        if held is None:
            return ""
        if not version:
            return held[1].latest[1] if held[1].latest else ""
        return next((path for v, path in held[1].versions if v == version), "")

    def definitions(self, key: str) -> Mapping[str, Any] | None:
        """The definitions of schema `key` (a name, or `Name.vX_Y_Z`): the unversioned file's, over which the chosen
        version's (by default the latest's) are laid. None when no such schema or version is held."""
        if key not in self._defs:
            merged: dict[str, Any] | None = None
            name, version = model.split_key(key)
            held = self.schemas().get(name)
            chosen = self.version_member(key)
            if held is not None and not (version and not chosen):
                bundle_id, files = held
                merged = {}
                for member in (files.root, chosen):
                    if member:
                        body = self.load(bundle_id, member)
                        merged.update(body.get("definitions") or {})
            self._defs[key] = merged
        return self._defs[key]

    def main_definition(self, key: str) -> model.Node:
        """The definition that is the resource itself: the one named for the schema, or the one with `@odata.id`."""
        name = model.split_key(key)[0]
        defs = self.definitions(key) or {}
        if name in defs:
            return model.Node(key, name)
        member = self.version_member(key)
        held = self.schemas().get(name)
        top = self.load(held[0], member).get("$ref") if held is not None and member else None
        if isinstance(top, str) and top.startswith("#/definitions/") and top.removeprefix("#/definitions/") in defs:
            return model.Node(key, top.removeprefix("#/definitions/"))
        for found, body in defs.items():
            props = model.object_body(body).get("properties") if isinstance(body, dict) else None
            if isinstance(props, dict) and "@odata.id" in props:
                return model.Node(key, found)
        return model.Node(key, name)

    def capabilities(self, name: str) -> dict[str, Any]:
        """What the unversioned file says of the resource as a whole: `uris` (and `urisDeprecated`), and whether a
        client may `insertable` (POST to the collection), `updatable` (PATCH, PUT) or `deletable` (DELETE) it. Empty
        for a schema that is not a resource. These sit on the unversioned definition, which a version's own
        definition replaces in `definitions`, so they are read from the file itself."""
        held = self.schemas().get(model.split_key(name)[0])
        if held is None or not held[1].root:
            return {}
        defs = self.load(held[0], held[1].root).get("definitions") or {}
        main = defs.get(model.split_key(name)[0])
        if not isinstance(main, dict):
            return {}
        return {k: main[k] for k in ("uris", "urisDeprecated", "insertable", "updatable", "deletable") if k in main}

    def spec_sections(self, name: str) -> str:
        """Where DSP0268 describes the resource `name`, as `dsp0268§6.28 (6.28.1 Description, 6.28.2 URIs, ...)`, read
        from the imported specification's section list; empty when the specification is not imported or has no
        chapter for it. DSP0268 numbers its resources alphabetically, so the number is found, not remembered."""
        if self._spec is None:
            self._spec = {}
            try:
                loaded = json.loads((self.home.parent / "corpus" / "index.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                loaded = {}
            documents = loaded.get("documents") if isinstance(loaded, dict) else None
            for document in documents if isinstance(documents, list) else []:
                if not isinstance(document, dict) or document.get("doc_id") != "dsp0268":
                    continue
                rows = [r for r in document.get("sections", []) if isinstance(r, dict)]
                for row in rows:
                    found = re.fullmatch(r"6\.\d+", str(row.get("id")))
                    title = re.match(r"([A-Za-z0-9]+) \d+\.\d+\.\d+", str(row.get("heading")))
                    if found and title and title[1] not in self._spec:
                        children = [
                            f"{r['id']} {str(r['heading']).split('  ')[0].strip()}"
                            for r in rows
                            if re.fullmatch(re.escape(str(row["id"])) + r"\.\d+", str(r.get("id")))
                        ]
                        self._spec[title[1]] = (
                            f"dsp0268§{row['id']} ({', '.join(children)})" if children else f"dsp0268§{row['id']}"
                        )
        return self._spec.get(model.split_key(name)[0], "")

    def release(self, key: str) -> str:
        member = self.version_member(key)
        held = self.schemas().get(model.split_key(key)[0])
        if held is None or not member:
            return ""
        body = self.load(held[0], member)
        return str(body.get("release") or "")

    # --- registries -------------------------------------------------------------------------------------------

    def registries(self) -> dict[str, tuple[str, str, str]]:
        """Latest registry by prefix: (bundle id, member, version)."""
        found: dict[str, tuple[tuple[int, ...], str, str, str]] = {}
        for bundle_id in self.kinds("registry"):
            for member in self.archive(bundle_id).namelist():
                match = _REGISTRY_FILE.match(member)
                if match is None:
                    continue
                key = (int(match["major"]), int(match["minor"]), int(match["patch"]))
                version = ".".join(str(n) for n in key)
                old = found.get(match["name"])
                if old is None or key > old[0]:
                    found[match["name"]] = (key, bundle_id, member, version)
        return {name: (b, m, v) for name, (_k, b, m, v) in sorted(found.items())}

    def registry_versions(self, prefix: str) -> dict[str, tuple[str, str]]:
        """Every version of registry `prefix` held, oldest first: version -> (bundle id, member)."""
        found: dict[tuple[int, ...], tuple[str, str, str]] = {}
        for bundle_id in self.kinds("registry"):
            for member in self.archive(bundle_id).namelist():
                match = _REGISTRY_FILE.match(member)
                if match is None or match["name"] != prefix:
                    continue
                key = (int(match["major"]), int(match["minor"]), int(match["patch"]))
                found[key] = (".".join(str(n) for n in key), bundle_id, member)
        return {version: (bundle_id, member) for _k, (version, bundle_id, member) in sorted(found.items())}

    def registry(self, prefix: str, version: str = "") -> tuple[dict[str, Any], str, str]:
        """(the registry's JSON, version, bundle id) for `version` of `prefix`, by default the latest."""
        held = self.registries().get(prefix)
        if held is None:
            raise LibError(f"no message registry {prefix} is imported", "schema_docs('.registry') lists them")
        bundle_id, member, latest = held
        version = version or latest
        if version != latest:
            versions = self.registry_versions(prefix)
            if version not in versions:
                raise LibError(
                    f"{prefix} has no version {version}",
                    "its versions are: " + ", ".join(versions),
                )
            bundle_id, member = versions[version]
        body = self.load(bundle_id, member)
        if not isinstance(body, dict) or not isinstance(body.get("Messages"), dict):
            raise LibError(f"{member} is not a message registry", "")
        return body, version, bundle_id

    # --- the index --------------------------------------------------------------------------------------------

    def documents(self) -> Iterator[Document]:
        """One document per schema (its overview, then every property and action) and per message registry (its
        overview, then every message), from the latest version of each."""
        for name, (bundle_id, files) in sorted(self.schemas().items()):
            if not _DOC.fullmatch(name):
                continue
            yield self._schema_document(name, bundle_id, files)
        for prefix in self.registries():
            if not _DOC.fullmatch(prefix):
                continue
            body, version, bundle_id = self.registry(prefix)
            versions = tuple(self.registry_versions(prefix))
            sections = [
                Section(
                    OVERVIEW,
                    f"{prefix} message registry",
                    render.registry_overview(body, version, bundle_id, versions),
                )
            ]
            sections += [
                Section(key, f"{prefix}.{key}", render.message(prefix, key, value, version), 2)
                for key, value in body["Messages"].items()
                if isinstance(value, dict)
            ]
            yield Document(f"{prefix}.registry", f"{prefix} message registry {version}", Unit.BLOCK, tuple(sections))

    def _schema_document(self, name: str, bundle_id: str, files: SchemaFiles) -> Document:
        main = self.main_definition(name)
        sections = [Section(OVERVIEW, name, render.overview(self, name, bundle_id, files))]
        reached = {main.name}
        for path, item in model.walk(self, main):
            sections.append(Section(path, f"{name}.{path}", render.member_blocks(self, name, path, item), 2))
            if item.children is not None and item.children.schema == name:
                reached.add(item.children.name)
            if item.values_from.startswith(f"{name}."):
                reached.add(item.values_from.partition(".")[2])
        held = model.actions(self, main)
        for action in held:
            sections.append(
                Section(
                    f"Actions.{action.name}",
                    f"{name}.Actions.{action.name}",
                    render.action_blocks(self, name, action),
                    2,
                )
            )
        action_types = {a.definition for a in held}
        for key, body in (self.definitions(name) or {}).items():
            if key in reached or key in action_types or not isinstance(body, dict) or not _DOC.fullmatch(key):
                continue
            if "enum" in body or isinstance(model.object_body(body).get("properties"), dict):
                sections.append(
                    Section(key, f"{name}.{key} (type)", render.definition_blocks(self, model.Node(name, key)), 2)
                )
        version = files.latest[0] if files.latest else "unversioned"
        return Document(name, f"{name} ({version})", Unit.BLOCK, tuple(sections))

    def rebuild_index(self) -> int:
        try:
            return index.rebuild(self.home / INDEX_FILE, self.documents(), rebuild_command=REBUILD)
        finally:
            self.close()


def describe(bundle: Bundle) -> str:
    kind = f"{bundle.kind}, {bundle.size:,} bytes"
    return f"{bundle.bundle_id:<8} {bundle.number} {bundle.version}  [{kind}]  {bundle.url}"
