"""The Management Infrastructure (MI) API pages on Learn, by their address tails (read 2026-12-06).

Each name is the last part of `https://learn.microsoft.com/en-us/windows/win32/api/mi/<kind>-mi-<name>`; the kind is
`nf` function, `ns` structure, `ne` enumeration, `nc` callback. Chosen: the client-side core (application, session,
operation, instance, class, parameter, property and qualifier sets, serializer, deserializer, operation options,
destination options) and the structures a client reads. Not chosen: the provider-side `MI_Context_*` functions, the
subscription delivery options, the filter, server and hosted provider functions, and the other typed field structures
(`MI_Sint8Field` and the rest of that family: the same three members each).
"""

from __future__ import annotations


def _names(text: str) -> tuple[str, ...]:
    return tuple(text.split())


FUNCTIONS = _names(
    """\
    mi_application_close mi_application_initializev1 mi_application_newclass mi_application_newdeserializer
    mi_application_newdestinationoptions mi_application_newhostedprovider mi_application_newinstance
    mi_application_newinstancefromclass mi_application_newoperationoptions mi_application_newparameterset
    mi_application_newserializer mi_application_newsession mi_application_newsubscriptiondeliveryoptions
    mi_class_clone mi_class_delete mi_class_getclassname mi_class_getclassqualifierset mi_class_getelement
    mi_class_getelementat mi_class_getelementcount mi_class_getmethod mi_class_getmethodat
    mi_class_getmethodcount mi_class_getnamespace mi_class_getparentclass mi_class_getparentclassname
    mi_class_getservername mi_deserializer_class_getclassname mi_deserializer_class_getparentclassname
    mi_deserializer_close mi_deserializer_deserializeclass mi_deserializer_deserializeinstance
    mi_deserializer_instance_getclassname mi_destinationoptions_adddestinationcredentials
    mi_destinationoptions_addproxycredentials mi_destinationoptions_clone mi_destinationoptions_delete
    mi_destinationoptions_getcertcacheck mi_destinationoptions_getcertcncheck
    mi_destinationoptions_getcertrevocationcheck mi_destinationoptions_getcredentialsat
    mi_destinationoptions_getcredentialscount mi_destinationoptions_getcredentialspasswordat
    mi_destinationoptions_getdatalocale mi_destinationoptions_getdestinationport
    mi_destinationoptions_getencodeportinspn mi_destinationoptions_gethttpurlprefix
    mi_destinationoptions_getimpersonationtype mi_destinationoptions_getmaxenvelopesize
    mi_destinationoptions_getnumber mi_destinationoptions_getoption mi_destinationoptions_getoptionat
    mi_destinationoptions_getoptioncount mi_destinationoptions_getpacketencoding
    mi_destinationoptions_getpacketintegrity mi_destinationoptions_getpacketprivacy
    mi_destinationoptions_getproxytype mi_destinationoptions_getstring mi_destinationoptions_gettimeout
    mi_destinationoptions_gettransport mi_destinationoptions_getuilocale
    mi_destinationoptions_setcertcacheck mi_destinationoptions_setcertcncheck
    mi_destinationoptions_setcertrevocationcheck mi_destinationoptions_setdatalocale
    mi_destinationoptions_setdestinationport mi_destinationoptions_setencodeportinspn
    mi_destinationoptions_sethttpurlprefix mi_destinationoptions_setimpersonationtype
    mi_destinationoptions_setmaxenvelopesize mi_destinationoptions_setnumber
    mi_destinationoptions_setpacketencoding mi_destinationoptions_setpacketintegrity
    mi_destinationoptions_setpacketprivacy mi_destinationoptions_setproxytype
    mi_destinationoptions_setstring mi_destinationoptions_settimeout mi_destinationoptions_settransport
    mi_destinationoptions_setuilocale mi_instance_addelement mi_instance_clearelement
    mi_instance_clearelementat mi_instance_clone mi_instance_delete mi_instance_destruct
    mi_instance_getclass mi_instance_getclassname mi_instance_getelement mi_instance_getelementat
    mi_instance_getelementcount mi_instance_getnamespace mi_instance_getservername mi_instance_isa
    mi_instance_normalize mi_instance_setelement mi_instance_setelementat mi_instance_setnamespace
    mi_instance_setservername mi_operation_cancel mi_operation_close mi_operation_getclass
    mi_operation_getindication mi_operation_getinstance mi_operation_getsession mi_operationoptions_clone
    mi_operationoptions_delete mi_operationoptions_disablechannel mi_operationoptions_enablechannel
    mi_operationoptions_getenabledchannels mi_operationoptions_getnumber mi_operationoptions_getoption
    mi_operationoptions_getoptionat mi_operationoptions_getoptioncount mi_operationoptions_getpromptusermode
    mi_operationoptions_getpromptuserregularmode mi_operationoptions_getproviderarchitecture
    mi_operationoptions_getresourceuri mi_operationoptions_getresourceuriprefix
    mi_operationoptions_getstring mi_operationoptions_gettimeout mi_operationoptions_getusemachineid
    mi_operationoptions_getwriteerrormode mi_operationoptions_setcustomoption mi_operationoptions_setnumber
    mi_operationoptions_setpromptusermode mi_operationoptions_setpromptuserregularmode
    mi_operationoptions_setproviderarchitecture mi_operationoptions_setresourceuri
    mi_operationoptions_setresourceuriprefix mi_operationoptions_setstring mi_operationoptions_settimeout
    mi_operationoptions_setusemachineid mi_operationoptions_setwriteerrormode
    mi_parameterset_getmethodreturntype mi_parameterset_getparameter mi_parameterset_getparameterat
    mi_parameterset_getparametercount mi_propertyset_addelement mi_propertyset_clear mi_propertyset_clone
    mi_propertyset_containselement mi_propertyset_delete mi_propertyset_destruct mi_propertyset_getelementat
    mi_propertyset_getelementcount mi_qualifierset_getqualifier mi_qualifierset_getqualifierat
    mi_qualifierset_getqualifiercount mi_serializer_close mi_serializer_serializeclass
    mi_serializer_serializeinstance mi_session_associatorinstances mi_session_close
    mi_session_createinstance mi_session_deleteinstance mi_session_enumerateclasses
    mi_session_enumerateinstances mi_session_getapplication mi_session_getclass mi_session_getinstance
    mi_session_invoke mi_session_modifyinstance mi_session_queryinstances mi_session_referenceinstances
    mi_session_subscribe mi_session_testconnection
"""
)

STRUCTURES = _names(
    """\
    mi_application mi_applicationft mi_array mi_booleanfield mi_class mi_classdecl mi_classft mi_clientft_v1
    mi_datetime mi_datetimefield mi_deserializer mi_deserializerft mi_destinationoptions
    mi_destinationoptionsft mi_featuredecl mi_instance mi_instanceafield mi_instanceexft mi_instancefield
    mi_instanceft mi_interval mi_methoddecl mi_objectdecl mi_operation mi_operationcallbacks mi_operationft
    mi_operationoptions mi_operationoptionsft mi_parameterdecl mi_parameterset mi_parametersetft
    mi_propertydecl mi_propertyset mi_propertysetft mi_qualifier mi_qualifierdecl mi_qualifierset
    mi_qualifiersetft mi_referencefield mi_serializer mi_serializerft mi_session mi_sessioncallbacks
    mi_sessionft mi_stringafield mi_stringfield mi_timestamp mi_uint32field mi_usercredentials
    mi_usernamepasswordcreds mi_value
"""
)

ENUMERATIONS = _names(
    """\
    mi_callbackmode mi_cancellationreason mi_destinationoptions_impersonationtype mi_errorcategory
    mi_localetype mi_operationcallback_responsetype mi_prompttype mi_providerarchitecture mi_result
    mi_subscriptiondeliverytype mi_type
"""
)

CALLBACKS = _names(
    """\
    mi_deserializer_classobjectneeded
"""
)
