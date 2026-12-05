"""The nist collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from primarysource.nist.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec


_REVISION = re.compile(r"^(\d+-\d+[a-z]?)\s*(?:r|rev\.?|revision)\s*(\d+)$")
_FRAMEWORK_VERSION = re.compile(r"^(csf|cybersecurity framework)\s*v?(\d+)(?:\.(\d+))?$")


def publication_name(key: str) -> str:
    """A reference as the defaults map names it.

    The issuer is stripped ("nist sp 800-53 low" -> "800-53 low", "nist csf" -> "csf"). A revision named by its
    number takes the CSRC form ("800-53 Rev 5", "800-53r5", "800-53 revision 5" -> "800-53 rev. 5"), and a
    framework version a bare ``major.minor`` ("CSF 2", "csf v2.0" -> "csf 2.0").
    """
    name = re.sub(r"^nist ", "", key)
    name = re.sub(r"^(special publication|sp|csrc) ", "", name).strip()
    if m := _REVISION.match(name):
        return f"{m[1]} rev. {m[2]}"
    if m := _FRAMEWORK_VERSION.match(name):
        return f"csf {m[2]}.{m[3] or '0'}"
    return name


def _read_defaults(root: Path) -> Mapping[str, str]:
    from primarysource.nist.ingest.status import read_defaults

    return read_defaults(root)


SPEC = CorpusSpec(
    name="nist",
    server_name="nistlib",
    env_var="NISTLIB_CORPUS",
    fetch_command="primarysource nist fetch",
    index_command="primarysource nist index",
    default_dir=corpus_dir,
    instructions=(
        "NIST publications (SP 800-73 PIV, SP 800-78, SP 800-76, FIPS 201) from a locally fetched corpus. search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). Search hits start with that ref; a read's 'next:' line is a ref to pass back to read. Documents are addressed by doc_id or by number. Check info(doc) for status before quoting. A missing corpus or search index is an error whose 'action:' line is the command to run (`primarysource nist fetch`, `primarysource nist index`)."
    ),
    cite_example='NIST SP 800-73pt2-5 §3.2.4',
    read_defaults=_read_defaults,
    alias=publication_name,
)
