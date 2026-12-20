"""The redfish collection's settings for the shared skeleton (primarysource.pdfcorpus): the two specifications."""

from __future__ import annotations

from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.redfish.paths import corpus_dir

SPEC = CorpusSpec(
    name="redfish",
    server_name="redfish",
    env_var="PRIMARYSOURCE_REDFISH_CORPUS",
    fetch_command="primarysource redfish fetch",
    index_command="primarysource redfish index",
    default_dir=corpus_dir,
    instructions=(
        "The DMTF Redfish specifications, fetched by the user from dmtf.org: DSP0266 (the protocol: service root, "
        "URIs, ETags, actions, query parameters, eventing) and DSP0268 (the data model, in prose), plus the "
        "machine-readable schemas of DSP8010 and registries of DSP8011. Tools are named redfish_<tool>. For the "
        "documents: search('<words>') -> read('<doc_id>§<section>') -> cite('<doc_id>§<section>'); a section is its "
        "printed number (dsp0266§...). For a resource's properties, types, enumerations and versions use "
        "schema_search('<words>') and schema_read('<Resource>') (e.g. ComputerSystem, or ComputerSystem§Boot, or "
        "ComputerSystem§Actions.Reset for an action); a resource read gives its URIs, the HTTP methods its schema "
        "allows, its links and its actions. schema_read('ComputerSystem.v1_5_0§Boot') reads an older version "
        "(the `@odata.type` form), 'Base.registry@1.15.0§Success' an older registry. Check the version with "
        "info/schema_docs before quoting: properties are added in each release and every property names the schema "
        "version that added it. A table in the two documents is read as dsp0266§table-3 where the document has one "
        "(the section text interleaves its columns). A missing corpus or "
        "index is an error whose 'action:' line is the command to run (`primarysource redfish fetch`, "
        "`primarysource redfish schema fetch`)."
    ),
    cite_example="Redfish Specification (DSP0266) §7",
    ref_prefix="redfish:",
    blend_search=True,
)
