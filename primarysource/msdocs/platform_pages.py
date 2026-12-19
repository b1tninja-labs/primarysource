"""The Win32 reference pages of the platform TLS families, by header: certificate stores and chains (`certstore`),
CNG (`cng`) and SSPI/Schannel (`schannel`). The addresses answered on 2026-12-12 (`docs/msdocs.md` §7).
"""

from __future__ import annotations

# (family, header, kind, names as the pages spell them; lower-cased they are the address after `<kind>-<header>-`)
API: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (
        "certstore",
        "wincrypt",
        "nf",
        (
            "CertOpenSystemStoreW",
            "CertOpenStore",
            "CertEnumCertificatesInStore",
            "CertFreeCertificateContext",
            "CertCloseStore",
            "CertFindCertificateInStore",
            "CertCreateCertificateContext",
            "CertAddCertificateContextToStore",
            "CertGetCertificateContextProperty",
            "CertGetEnhancedKeyUsage",
            "CertGetCertificateChain",
            "CertFreeCertificateChain",
            "CertVerifyCertificateChainPolicy",
            "CryptAcquireCertificatePrivateKey",
        ),
    ),
    (
        "certstore",
        "wincrypt",
        "ns",
        (
            "CERT_CHAIN_ENGINE_CONFIG",
            "CERT_CHAIN_PARA",
            "CERT_CHAIN_POLICY_PARA",
            "CERT_TRUST_STATUS",
        ),
    ),
    ("certstore", "certenroll", "ne", ("CERTENROLL_PROPERTYID",)),
    (
        "cng",
        "ncrypt",
        "nf",
        (
            "NCryptOpenStorageProvider",
            "NCryptOpenKey",
            "NCryptCreatePersistedKey",
            "NCryptFinalizeKey",
            "NCryptSignHash",
            "NCryptVerifySignature",
            "NCryptDecrypt",
            "NCryptEncrypt",
            "NCryptExportKey",
            "NCryptImportKey",
            "NCryptDeleteKey",
            "NCryptFreeObject",
            "NCryptGetProperty",
            "NCryptSetProperty",
            "NCryptEnumKeys",
            "NCryptEnumAlgorithms",
            "NCryptEnumStorageProviders",
            "NCryptSecretAgreement",
            "NCryptDeriveKey",
            "NCryptIsAlgSupported",
        ),
    ),
    (
        "cng",
        "bcrypt",
        "nf",
        (
            "BCryptOpenAlgorithmProvider",
            "BCryptCloseAlgorithmProvider",
            "BCryptGenRandom",
            "BCryptCreateHash",
            "BCryptHashData",
            "BCryptFinishHash",
            "BCryptDestroyHash",
            "BCryptGenerateSymmetricKey",
            "BCryptGenerateKeyPair",
            "BCryptFinalizeKeyPair",
            "BCryptEncrypt",
            "BCryptDecrypt",
            "BCryptSignHash",
            "BCryptVerifySignature",
            "BCryptSecretAgreement",
            "BCryptDeriveKey",
            "BCryptKeyDerivation",
            "BCryptImportKeyPair",
            "BCryptExportKey",
            "BCryptSetProperty",
            "BCryptDestroyKey",
        ),
    ),
    (
        "schannel",
        "sspi",
        "nf",
        (
            "AcquireCredentialsHandleW",
            "InitializeSecurityContextW",
            "AcceptSecurityContext",
            "EncryptMessage",
            "DecryptMessage",
            "QueryContextAttributesW",
            "ApplyControlToken",
            "CompleteAuthToken",
            "DeleteSecurityContext",
            "FreeCredentialsHandle",
            "FreeContextBuffer",
        ),
    ),
    (
        "schannel",
        "schannel",
        "ns",
        (
            "SCH_CREDENTIALS",
            "SCHANNEL_CRED",
            "TLS_PARAMETERS",
            "CRYPTO_SETTINGS",
        ),
    ),
)

# (id, title, path)
SCHANNEL_PAGES: tuple[tuple[str, str, str], ...] = (
    ("secure-channel", "Secure Channel", "windows/win32/secauthn/secure-channel"),
    (
        "acquirecredentialshandle--schannel",
        "AcquireCredentialsHandle (Schannel) function (Sspi.h)",
        "windows/win32/secauthn/acquirecredentialshandle--schannel",
    ),
    (
        "initializesecuritycontext--schannel",
        "InitializeSecurityContext (Schannel) function (Sspi.h)",
        "windows/win32/secauthn/initializesecuritycontext--schannel",
    ),
    (
        "acceptsecuritycontext--schannel",
        "AcceptSecurityContext (Schannel) function (Sspi.h)",
        "windows/win32/secauthn/acceptsecuritycontext--schannel",
    ),
    (
        "encryptmessage--schannel",
        "EncryptMessage (Schannel) function",
        "windows/win32/secauthn/encryptmessage--schannel",
    ),
    (
        "decryptmessage--schannel",
        "DecryptMessage (Schannel) function",
        "windows/win32/secauthn/decryptmessage--schannel",
    ),
    (
        "querycontextattributes--schannel",
        "QueryContextAttributes (Schannel) function (Sspi.h)",
        "windows/win32/secauthn/querycontextattributes--schannel",
    ),
    (
        "manually-validating-schannel-credentials",
        "Manually Validating Schannel Credentials",
        "windows/win32/secauthn/manually-validating-schannel-credentials",
    ),
    (
        "obtaining-schannel-credentials",
        "Obtaining Schannel Credentials",
        "windows/win32/secauthn/obtaining-schannel-credentials",
    ),
    (
        "performing-authentication-using-schannel",
        "Performing Authentication Using Schannel",
        "windows/win32/secauthn/performing-authentication-using-schannel",
    ),
    (
        "creating-a-secure-connection-using-schannel",
        "Creating a Secure Connection Using Schannel",
        "windows/win32/secauthn/creating-a-secure-connection-using-schannel",
    ),
    (
        "creating-an-schannel-security-context",
        "Creating an Schannel Security Context",
        "windows/win32/secauthn/creating-an-schannel-security-context",
    ),
    (
        "getting-information-about-schannel-connections",
        "Getting Information About Schannel Connections",
        "windows/win32/secauthn/getting-information-about-schannel-connections",
    ),
    (
        "renegotiating-an-schannel-connection",
        "Renegotiating an Schannel Connection",
        "windows/win32/secauthn/renegotiating-an-schannel-connection",
    ),
    (
        "shutting-down-an-schannel-connection",
        "Shutting Down an Schannel Connection",
        "windows/win32/secauthn/shutting-down-an-schannel-connection",
    ),
    ("encrypting-a-message", "Encrypting a Message", "windows/win32/secauthn/encrypting-a-message"),
    ("decrypting-a-message", "Decrypting a Message", "windows/win32/secauthn/decrypting-a-message"),
    (
        "specifying-schannel-ciphers-and-cipher-strengths",
        "Specifying Schannel Ciphers and Cipher Strengths",
        "windows/win32/secauthn/specifying-schannel-ciphers-and-cipher-strengths",
    ),
    (
        "protocols-in-tls-ssl--schannel-ssp-",
        "Protocols in TLS/SSL (Schannel SSP)",
        "windows/win32/secauthn/protocols-in-tls-ssl--schannel-ssp-",
    ),
    (
        "cipher-suites-in-schannel",
        "Cipher Suites in TLS/SSL (Schannel SSP)",
        "windows/win32/secauthn/cipher-suites-in-schannel",
    ),
    ("sspi-context-semantics", "SSPI Context Semantics", "windows/win32/secauthn/sspi-context-semantics"),
    ("stream-contexts", "Stream Contexts", "windows/win32/secauthn/stream-contexts"),
    ("datagram-contexts", "Datagram Contexts", "windows/win32/secauthn/datagram-contexts"),
    (
        "tls-ssl-schannel-ssp-overview",
        "TLS/SSL overview (Schannel SSP)",
        "windows-server/security/tls/tls-ssl-schannel-ssp-overview",
    ),
    (
        "tls-schannel-ssp",
        "TLS (Schannel SSP) changes in Windows",
        "windows-server/security/tls/tls-schannel-ssp-changes-in-windows-10-and-windows-server",
    ),
    (
        "tls-ssl-schannel-ssp-whats-new",
        "What's new in TLS/SSL (Schannel SSP)",
        "windows-server/security/tls/what-s-new-in-tls-ssl-schannel-ssp-overview",
    ),
)

# (id, title, path)
CNG_PAGES: tuple[tuple[str, str, str], ...] = (
    ("key-storage-and-retrieval", "Key Storage and Retrieval", "windows/win32/seccng/key-storage-and-retrieval"),
    ("cng-key-storage-functions", "CNG Key Storage Functions", "windows/win32/seccng/cng-key-storage-functions"),
    (
        "key-storage-property-identifiers",
        "Key Storage Property Identifiers (Ncrypt.h)",
        "windows/win32/seccng/key-storage-property-identifiers",
    ),
    (
        "cng-algorithm-identifiers",
        "CNG Algorithm Identifiers (Bcrypt.h)",
        "windows/win32/seccng/cng-algorithm-identifiers",
    ),
    (
        "cng-named-elliptic-curves",
        "CNG Named Elliptic Curves (Bcrypt.h)",
        "windows/win32/seccng/cng-named-elliptic-curves",
    ),
)

# (id, title, path)
TRUST_PAGES: tuple[tuple[str, str, str], ...] = (
    (
        "certificate-trust",
        "Certificates and Trust Management in Windows",
        "windows-server/identity/ad-cs/certificate-trust",
    ),
    (
        "configure-trusted-roots-disallowed-certificates",
        "Configure trusted roots and disallowed certificates in Windows",
        "windows-server/identity/ad-cs/configure-trusted-roots-disallowed-certificates",
    ),
    (
        "system-store-locations",
        "Windows Certificate System Store Locations and Registry Paths",
        "windows/win32/seccrypto/system-store-locations",
    ),
    (
        "managing-certificates-with-certificate-stores",
        "Managing Certificates with Certificate Stores",
        "windows/win32/seccrypto/managing-certificates-with-certificate-stores",
    ),
    (
        "driver-certificate-stores",
        "Certificate Stores - Windows drivers",
        "windows-hardware/drivers/install/certificate-stores",
    ),
    (
        "trusted-root-certification-authorities-certificate-store",
        "Trusted Root Certification Authorities Certificate Store",
        "windows-hardware/drivers/install/trusted-root-certification-authorities-certificate-store",
    ),
    (
        "local-machine-and-current-user-certificate-stores",
        "Local Machine and Current User Certificate Stores",
        "windows-hardware/drivers/install/local-machine-and-current-user-certificate-stores",
    ),
    (
        "trusted-root-release-notes",
        "Release notes - Microsoft Trusted Root Certificate Program",
        "security/trusted-root/release-notes",
    ),
    (
        "manage-connections-windows-components",
        "Manage connections from Windows operating system components to Microsoft services",
        "windows/privacy/manage-connections-from-windows-operating-system-components-to-microsoft-services",
    ),
    (
        "policy-csp-admx-icm",
        "ADMX_ICM Policy CSP",
        "windows/client-management/mdm/policy-csp-admx-icm",
    ),
    (
        "troubleshoot-kb931125",
        "SSL/TLS communication problems after you install KB 931125",
        "troubleshoot/windows-server/windows-security/ssltls-communication-problems-after-install-kb931125",
    ),
    (
        "troubleshoot-secured-website-validation",
        "Secured website certificate validation fails",
        "troubleshoot/windows-server/certificates-and-public-key-infrastructure-pki/secured-website-certificate-validation-fails",
    ),
    (
        "troubleshoot-imds-certificates",
        "Certificate issues with the Instance Metadata Service",
        "troubleshoot/azure/virtual-machines/windows/windows-vm-imds-certissues",
    ),
    (
        "logical-and-physical-stores",
        "Logical and Physical Stores",
        "windows/win32/seccrypto/logical-and-physical-stores",
    ),
    (
        "trusted-root-release-2020-02",
        "February 2020 Deployment Notice - Microsoft Trusted Root Program",
        "security/trusted-root/2020/feb2020",
    ),
    (
        "trusted-root-release-2025-08",
        "August 2025 Deployment Notice - Microsoft Trusted Root Program",
        "security/trusted-root/2025/august-2025",
    ),
)
