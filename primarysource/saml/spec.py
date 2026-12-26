"""The saml collection's settings for the shared skeleton (primarysource.pdfcorpus)."""

from __future__ import annotations

from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.saml.paths import corpus_dir

SPEC = CorpusSpec(
    name="saml",
    server_name="saml",
    env_var="PRIMARYSOURCE_SAML_CORPUS",
    fetch_command="primarysource saml fetch",
    index_command="primarysource saml index",
    default_dir=corpus_dir,
    instructions=(
        "OASIS SAML, fetched by the user from docs.oasis-open.org. The SAML V2.0 OASIS Standard of 15 March 2005 "
        "in its eight parts: saml-core (assertions and protocols), saml-bindings, saml-profiles, saml-metadata, "
        "saml-authn-context, saml-conformance, saml-sec-consider, saml-glossary; the approved Errata 05 "
        "(saml-errata05, 2012); and later documents: saml-metadata-iop, saml-metadata-ui, "
        "saml-metadata-algsupport, saml-subject-id-attr, saml-idp-discovery, saml-request-initiation, "
        "saml-holder-of-key-browser-sso, saml-ecp-2.0, saml-metadata-ext-query, saml-1x-metadata; extensions and "
        "profiles: saml-metadata-attr, saml-metadata-rpi, saml-assurance-profile, saml-delegation, "
        "saml-holder-of-key, saml-deploy-x509, saml-x509-authn-attrib, saml-binding-simplesign, saml-async-slo, "
        "saml-change-notify, saml-channel-binding-ext, saml-session-token, saml-attr-predicate, "
        "saml-attribute-ext, saml-attribute-x500, saml-attribute-kerberos, saml-kerberos-subject-confirmation, "
        "saml-kerberos-browser-sso, saml-1x-assertion-subject; the Technical Overview (saml-tech-overview, a "
        "committee draft, not normative); and Kantara's SAML2int deployment profile 2.0 (saml2int: what "
        "federations require of SAML software, by requirement number). Tools are named saml_<tool>. "
        "search('<words>') -> "
        "read('<doc_id>§<section>') -> cite('<doc_id>§<section>'). A section is its printed number "
        "(saml-core§2.5.1.1, saml-profiles§4.1.4.3); an erratum is its designation (saml-errata05§E12). The "
        "standard is cited by section and line: the number at the start of each line of its text is the line "
        "number the PDF prints in its margin, so quote that number, not the position a line-range ref counts. The "
        "2005 text does not include the errata: after reading a section, search saml-errata05 for its section "
        "number (search('Section 4.1.4.2', doc='saml-errata05')) before relying on it. info('<doc_id>') gives "
        "each document's stage (OASIS Standard, Approved Errata, Committee Specification) and date. The glossary "
        "is read by page (saml-glossary§p5). A missing corpus or index is an error whose 'action:' line is the "
        "command to run (`primarysource saml fetch`, `primarysource saml index`)."
    ),
    cite_example="SAML V2.0 Core §2.5.1.1",
    ref_prefix="saml:",
)
