# saml: OASIS SAML V2.0 (the standard, Errata 05, later profiles) and Kantara SAML2int

Recorded 2026-12-26, asked for by `samlkit` (SAML 2.0 web sign-on), whose plan cited every SAML section from a
web relay. The collection fetches the documents from docs.oasis-open.org and keeps them in the owner's home, never
in this repository.

```
primarysource saml list                        # every document, its stage, address and the licence line
primarysource saml fetch                       # no environment variable needed
primarysource saml verify                      # recheck what is stored against the pins
primarysource mcp --collection saml            # saml_search, saml_read, saml_outline, saml_info, saml_cite
```

The extra `[saml]` is `pypdf` (a fallback reader); `pdftotext` is the primary reader. Home:
`$PRIMARYSOURCE_SAML_HOME`, else `$PRIMARYSOURCE_HOME/saml`. Built on `primarysource/refdocs.py` like `pkcs11`,
which is the other OASIS collection here.

## 1. Documents

| doc_id | Document | Stage |
|---|---|---|
| `saml-core`, `saml-bindings`, `saml-profiles`, `saml-metadata`, `saml-authn-context`, `saml-conformance`, `saml-sec-consider`, `saml-glossary` | the eight parts of SAML V2.0 | OASIS Standard, 2005-03-15 (PDF only) |
| `saml-errata05` | SAML Version 2.0 Errata 05 | OASIS Approved Errata, 2012-05-01 (read from its HTML) |
| `saml-metadata-iop` | SAML V2.0 Metadata Interoperability Profile 1.0 | OASIS Standard, 2019-10-24 |
| `saml-metadata-ui` | SAML V2.0 Metadata Extensions for Login and Discovery User Interface 1.0 | OASIS Standard, 2019-10-24 |
| `saml-metadata-algsupport` | SAML v2.0 Metadata Profile for Algorithm Support 1.0 | Committee Specification 01, 2011-02-21 |
| `saml-subject-id-attr` | SAML V2.0 Subject Identifier Attributes Profile 1.0 | Committee Specification 01, 2019-01-16 |
| `saml-idp-discovery` | Identity Provider Discovery Service Protocol and Profile | Committee Specification 01, 2008-03-27 |
| `saml-request-initiation` | Service Provider Request Initiation Protocol and Profile 1.0 | Committee Specification 01, 2010-11-05 |
| `saml-holder-of-key-browser-sso` | SAML V2.0 Holder-of-Key Web Browser SSO Profile 1.0 | Committee Specification 02, 2010-08-10 |
| `saml-ecp-2.0` | SAML V2.0 Enhanced Client or Proxy Profile 2.0 | Committee Specification 01, 2013-08-26 |
| `saml-metadata-ext-query` | Metadata Extension for SAML V2.0 and V1.x Query Requesters | OASIS Standard, 2007-11-01 |
| `saml-1x-metadata` | Metadata Profile for SAML V1.x | OASIS Standard, 2007-11-01 |
| `saml-attribute-x500` | SAML V2.0 X.500/LDAP Attribute Profile | Committee Specification 01, 2008-03-27 |
| `saml-binding-simplesign` | SAML V2.0 HTTP POST "SimpleSign" Binding | Committee Specification 01, 2008-03-27 |
| `saml-deploy-x509` | SAML V2.0 Deployment Profiles for X.509 Subjects | Committee Specification 01, 2008-03-27 |
| `saml-x509-authn-attrib` | SAML V2.0 Attribute Sharing Profile for X.509 Authentication-Based Systems | Committee Specification 01, 2008-03-27 |
| `saml-1x-assertion-subject` | Subject-based Profiles for SAML V1.1 Assertions | Committee Specification 01, 2008-10-07 |
| `saml-metadata-attr` | SAML V2.0 Metadata Extension for Entity Attributes 1.0 | Committee Specification 01, 2009-08-04 |
| `saml-attribute-ext` | SAML V2.0 Attribute Extensions 1.0 | Committee Specification 01, 2009-08-04 |
| `saml-delegation` | SAML V2.0 Condition for Delegation Restriction 1.0 | Committee Specification 01, 2009-11-15 |
| `saml-holder-of-key` | SAML V2.0 Holder-of-Key Assertion Profile 1.0 | Committee Specification 02, 2010-01-23 |
| `saml-assurance-profile` | SAML V2.0 Identity Assurance Profiles 1.0 | Committee Specification 01, 2010-11-05 |
| `saml-attribute-kerberos` | SAML V2.0 Kerberos Attribute Profile 1.0 | Committee Specification 01, 2011-08-29 |
| `saml-kerberos-subject-confirmation` | SAML V2.0 Kerberos Subject Confirmation Method 1.0 | Committee Specification 01, 2011-08-29 |
| `saml-change-notify` | SAML V2.0 Change Notify Protocol 1.0 | Committee Specification 01, 2011-09-22 |
| `saml-session-token` | SAML 2.0 Session Token Profile 1.0 | Committee Specification 01, 2011-11-23 |
| `saml-attr-predicate` | SAML V2.0 Attribute Predicate Profile 1.0 | Committee Specification 01, 2011-11-28 |
| `saml-kerberos-browser-sso` | SAML V2.0 Kerberos Web Browser SSO Profile 1.0 | Committee Specification 01, 2012-02-07 |
| `saml-metadata-rpi` | SAML V2.0 Metadata Extensions for Registration and Publication Information 1.0 | Committee Specification 01, 2012-04-03 |
| `saml-async-slo` | SAML V2.0 Asynchronous Single Logout Profile Extension 1.0 | Committee Specification 01, 2012-11-22 |
| `saml-channel-binding-ext` | SAML V2.0 Channel Binding Extensions 1.0 | Committee Specification 01, 2013-07-10 |
| `saml-tech-overview` | SAML V2.0 Technical Overview (not normative) | Committee Draft 02, 2008-03-25 |
| `saml2int` | SAML V2.0 Deployment Profile for Federation Interoperability 2.00 (Kantara, not OASIS) | Group Recommendation, 2019-12-09 |

Stages and dates are from each document's own title page. `status` in the source list is `final` for all of them but
`saml-tech-overview`, which is `draft` (the list has no word for "Committee Specification"); the `version:` line of
`saml_info` says which stage. Of each document family only the highest approved stage is listed.

## 2. Line numbers

SAML is cited by section and line ("saml-core section 2.5.1.1, lines 860-881"), and Errata 05 names the lines it
changes. The PDFs that print a line number in the margin, counting through the whole document, are stored **with**
those numbers (`keep_line_numbers` in the source list): the number at the start of a line of `saml_read` output is
the PDF's own. The sections are found in the text with the numbers taken out, which keeps every line count, so the
two agree.

Two counts appear in `saml_read` output and they are different things: `1617: 860 2.5.1.1 General ...` is stored
line 1617 (what a line-range ref `saml-core:1617-1656` counts) holding printed line 860 (what a citation gives).
A page footer has a small count of its own (`43 saml-core-2.0-os`); it is the PDF's and is left as printed.
`saml-metadata-iop`, `saml-metadata-ui`, `saml-metadata-algsupport`, `saml-ecp-2.0`, `saml-attribute-kerberos`,
`saml-kerberos-subject-confirmation`, `saml-kerberos-browser-sso` and `saml-attr-predicate` print no line numbers.

## 3. Errata

The 2005 texts are the standard as approved and do **not** include the errata. Errata 05 is the latest approved set
(E0 to E94, with gaps); each erratum is a section named by its designation and says which document, section and
lines it changes, with the original and the new text:

```
saml_search('Section 4.1.4.2', doc='saml-errata05')     # the errata that touch profiles 4.1.4.2
saml_read('saml-errata05§E26')
```

Check it for every section relied on. The committee's merged "with errata" texts are working drafts, not approved
documents, and are not fetched.

## 4. Terms (read 2026-12-26)

Every document carries the OASIS notice: it "may be copied and furnished to others", and works that explain or
implement it may be published, provided the copyright notice is kept; the document itself may not be modified.
The 2005 parts say so in their Notices appendix, the later ones in a Notices section that refers to the OASIS IPR
Policy. The sentence was found in every OASIS file listed; the notice was read in full in `saml-core` and
`saml-metadata-ui`. `docs.oasis-open.org/robots.txt` has no rules.

`saml2int` is Kantara's, from `kantarainitiative.github.io` (no `robots.txt`): its License section says Creative
Commons Attribution-ShareAlike 4.0 International, copyright 2019 by the respective contributors.

The list sets `robots = true`, so `saml fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

**No gate.** `saml fetch` needs no variable. Each PDF is pinned by sha256 in `sources.toml`. The errata page is
not: OASIS adds description tags to its head when serving it, so its bytes are not the committee's file;
`pins.json` pins what was first fetched.

## 5. Refs

`saml:<doc_id>§<section>` (`saml:saml-core§2.5.1.1`, `saml:saml-profiles§4.1.4.3`, `saml:saml-errata05§E12`), or
a line range of the stored text `<doc_id>:<first>-<last>`.

## 6. Gaps

- `saml-glossary` is one section a page (`saml-glossary§p5`): it is a two-column table under one heading whose
  chapter number the PDF prints in front of the margin number. Search finds a term; the ref is a page.
- `saml-idp-discovery`: the PDF itself misnumbers a heading (its contents list 1.4 and 1.4.1, the body prints 2.4
  and 2.4.1 before chapter 2), so 1.4 is not a section and section 2 has the wrong heading.
- In the documents that head an appendix `Appendix A Acknowledgments` with no full stop (`saml-ecp-2.0`,
  `saml-subject-id-attr`, `saml-metadata-ui`, `saml-attribute-kerberos`, `saml-kerberos-subject-confirmation`,
  `saml-async-slo`, `saml-channel-binding-ext`, `saml-metadata-rpi`, `saml-session-token`), the acknowledgments and
  revision history are read with the last numbered section.
- `saml-tech-overview` prints each chapter number in front of the margin line number, so chapters 1 to 6 are not
  sections: a chapter's opening text is read with the section before it. Its numbered sections are found.
- A printed line number cannot be used as a ref: find the line by reading its section.
- Not fetched: the XML schemas, and the drafts and unversioned rolling copies under `Post2.0/` and `v2.0/`,
  among them the two errata committee drafts under `v2.0/` (`sstc-saml-approved-errata-2.0-cd-02`, 2007, and
  `sstc-saml-errata-2.0-cd-04`, 2009), which are older than Errata 05.

## 7. Tests

`tests/test_openid_saml.py` checks the shipped source list's shape, the registration, the kept line numbers, a
line count whose first number is missing, and an errata page in windows-1252, all on invented text; it fetches
nothing from the network.
