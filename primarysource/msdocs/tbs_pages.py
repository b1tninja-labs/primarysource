"""The TPM Base Services (TBS) pages on Microsoft Learn: the `tbs.h` functions and structures and the overview pages.

The addresses answered on 2026-12-15 (`docs/msdocs.md`). `Tbsi_Create_Windows_Key`, `Tbsi_Is_Tpm_Present` and
`Tbsi_Trigger_Ctrl` have no page of that name (404 on that date) and are not listed.
"""

from __future__ import annotations

# (kind, names as the pages spell them; lower-cased they are the address after `<kind>-tbs-`)
API: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "nf",
        (
            "Tbsi_Context_Create",
            "Tbsip_Submit_Command",
            "Tbsip_Context_Close",
            "Tbsip_Cancel_Commands",
            "Tbsi_Get_TCG_Log",
            "Tbsi_Get_TCG_Log_Ex",
            "Tbsi_GetDeviceInfo",
            "Tbsi_Physical_Presence_Command",
            "Tbsi_Get_OwnerAuth",
            "Tbsi_Revoke_Attestation",
        ),
    ),
    ("ns", ("TBS_CONTEXT_PARAMS", "TBS_CONTEXT_PARAMS2", "TPM_DEVICE_INFO")),
)

# (id, title, path)
PAGES: tuple[tuple[str, str, str], ...] = (
    ("tbs-header", "tbs.h header", "windows/win32/api/tbs/"),
    ("tbs-portal", "TPM Base Services Portal", "windows/win32/tbs/tpm-base-services-portal"),
    ("tbs-about", "About TPM Base Services", "windows/win32/tbs/about-tbs"),
    ("tbs-functions", "TBS Functions", "windows/win32/tbs/tbs-functions"),
    ("tbs-structures", "TBS Structures", "windows/win32/tbs/tbs-structures"),
    ("tbs-return-codes", "TBS Return Codes", "windows/win32/tbs/tbs-return-codes"),
)
