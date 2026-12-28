"""The openid collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.openid.paths import corpus_dir
from primarysource.pdfcorpus.spec import CorpusSpec

SPEC = CorpusSpec(
    name="openid",
    server_name="openid",
    env_var="PRIMARYSOURCE_OPENID_CORPUS",
    fetch_command="primarysource openid fetch",
    index_command="primarysource openid index",
    default_dir=corpus_dir,
    instructions=(
        "OpenID Foundation specifications, fetched by the user from openid.net/specs: OpenID Connect Core 1.0 "
        "(core), Discovery 1.0 (discovery), Dynamic Client Registration 1.0 (registration), RP-Initiated Logout "
        "1.0 (rpinitiated-logout), Session Management 1.0 (session), Front-Channel Logout 1.0 "
        "(frontchannel-logout), Back-Channel Logout 1.0 (backchannel-logout), the Shared Signals Framework 1.0 "
        "(ssf), the Continuous Access Evaluation Profile 1.0 (caep), its interoperability profile (caep-interop), "
        "RISC (risc), FAPI 2.0 (fapi2-security, fapi2-attacker, fapi2-signing), FAPI 1.0 (fapi1-baseline, "
        "fapi1-advanced), JARM (jarm), Grant Management (grant-management), CIBA (ciba, fapi-ciba), Federation "
        "(federation for 1.0; federation-1.1, federation-connect), OpenID4VC (oid4vci, oid4vp, haip, siopv2), "
        "identity assurance (ida, ida-schema, ida-claims), AuthZEN (authzen), iGov (igov-oauth2, igov-openid), "
        "response types and modes (response-types, form-post) and smaller Connect extensions (native-sso, "
        "prompt-create, unmet-authn, rp-metadata-choices, eap-acr-values). Tools are named openid_<tool>. "
        "search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). A section is its printed "
        "number (core§3.1.3.7, discovery§4.1); an appendix is its letter (core§A.2). Name the document you mean: "
        "search covers every document unless you pass doc. Each text is a fixed revision, a Final specification or "
        "an Implementer's Draft: info('<doc_id>') says which, and which errata set it incorporates, so check it "
        "before quoting. OAuth 2.0 and JOSE are RFCs and are in the rfc collection. A missing corpus or index is "
        "an error whose 'action:' line is the command to run (`primarysource openid fetch`, `primarysource openid "
        "index`)."
    ),
    cite_example="OpenID Connect Core 1.0 §3.1.3.7",
    ref_prefix="openid:",
)
