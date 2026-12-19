"""The certificate enrollment pages on Microsoft Learn: the AD CS server roles, the `certenroll` and `certcli`
COM interfaces, and the `certreq` and `certutil` commands.

The addresses answered 200 on 2026-12-16 (`docs/msdocs.md`). `windows/win32/seccrypto/certificate-enrollment-api`,
`.../certificate-enrollment`, `windows-server/identity/ad-cs/certificate-enrollment-web-services` and
`windows-server/administration/windows-commands/certreq` are 404 on that date and are not listed; the `certreq`
page is `certreq_1`.
"""

from __future__ import annotations

# (id, title, path): pages that are not one API member
PAGES: tuple[tuple[str, str, str], ...] = (
    (
        "adcs-overview",
        "Active Directory Certificate Services overview",
        "windows-server/identity/ad-cs/active-directory-certificate-services-overview",
    ),
    ("adcs-ca-role", "Certification Authority role", "windows-server/identity/ad-cs/certification-authority-role"),
    (
        "adcs-web-enrollment",
        "Certification Authority Web Enrollment",
        "windows-server/identity/ad-cs/certificate-authority-web-enrollment",
    ),
    (
        "adcs-cep-overview",
        "Certificate Enrollment Policy Web Service (CEP) overview",
        "windows-server/identity/ad-cs/certificate-enrollment-policy-web-service-overview",
    ),
    (
        "adcs-ces",
        "Certificate Enrollment Web Service (CES)",
        "windows-server/identity/ad-cs/certificate-enrollment-web-service",
    ),
    (
        "adcs-key-based-renewal",
        "Certificate enrollment certificate key-based renewal",
        "windows-server/identity/ad-cs/certificate-enrollment-certificate-key-based-renewal",
    ),
    (
        "adcs-ndes-overview",
        "Network Device Enrollment Service (NDES) overview",
        "windows-server/identity/ad-cs/network-device-enrollment-service-overview",
    ),
    (
        "adcs-ndes-policy-module",
        "Use a policy module with the Network Device Enrollment Service",
        "windows-server/identity/ad-cs/use-policy-module-with-network-device-enrollment-service",
    ),
    (
        "adcs-ndes-service-account",
        "Create a domain user account for the NDES service account",
        "windows-server/identity/ad-cs/create-domain-user-account-ndes-service-account",
    ),
    ("certreq", "certreq", "windows-server/administration/windows-commands/certreq_1"),
    ("certutil", "certutil", "windows-server/administration/windows-commands/certutil"),
    ("certificate-services", "Certificate Services", "windows/win32/seccrypto/certificate-services"),
    (
        "certificate-services-architecture",
        "Certificate Services Architecture",
        "windows/win32/seccrypto/certificate-services-architecture",
    ),
    ("certenroll-header", "certenroll.h header", "windows/win32/api/certenroll/"),
)

# (header, interface names as the pages spell them; lower-cased they are the address after `nn-<header>-`)
INTERFACES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "certenroll",
        (
            "IX509Enrollment",
            "IX509Enrollment2",
            "IX509EnrollmentHelper",
            "IX509EnrollmentWebClassFactory",
            "IX509EnrollmentPolicyServer",
            "IX509CertificateTemplate",
            "IX509CertificateRequest",
            "IX509CertificateRequestPkcs10",
            "IX509CertificateRequestPkcs10V3",
            "IX509CertificateRequestPkcs7",
            "IX509CertificateRequestCmc",
            "IX509CertificateRequestCmc2",
        ),
    ),
    ("certcli", ("ICertRequest", "ICertRequest2", "ICertRequest3")),
)
