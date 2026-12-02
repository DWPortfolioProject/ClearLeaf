# Automatic screening defaults

> Historical implementation record. For the current schema, defaults and evaluation limits, see [the scope audit](SCOPE_AUDIT_20261120.md) and [changelog](CHANGELOG.md). Development-only previews and screenshots are not included in this source package.

Setup now shows the **Standard outpatient screening** preset, already selected. The checked, read-only items show checks that always run. They are separate from office-specific requirements: an informational gap does not become mandatory merely because it is screened.

## Selected automatically

- Patient identity, address and contact presence, applicable format checks, and conflicts.
- Referring provider and contact route, including NPI presence/format. Missing NPI remains informational unless the office requires it.
- Destination, referral date and the specific consultation question.
- Relevant history, active problems, medications and allergy information. Explicit “none” is retained; unknown is never converted into none.
- Insurer/member details when insured, with documented self-pay/uninsured respected.
- Secondary member details when secondary coverage applies.
- Approval evidence when authorization is required, including comparison of documented codes, visits and dates.
- Reports explicitly requested or required by the configured specialty checklist.

These are product defaults informed by [AHRQ referral guidance](https://www.ahrq.gov/health-literacy/improve/precautions/tool21.html), [Stanford's referral form](https://stanfordhealthcare.org/content/dam/SHC/referralcomponent/shc-referral-request-form.pdf) and [UC Davis's checklist](https://health.ucdavis.edu/referrals/ways-to-refer/electronic-referral-form-checklist). They are not a universal payer policy.

## Office-specific switches

Group numbers, blanket authorization requirements, mandatory authorization numbers/expiry/signatures, a separate clinic note, and mandatory staff confirmations remain off by default. Existing office selections are preserved. Freshness limits and specialty record lists remain unset until configured. A complete referral's clinical information need not be supplied as a separate document unless the receiving office requires it.

These switches add requirements; leaving them unchecked does not disable screening or extraction. **Save checklist** remains the only action that writes office settings. Staff-confirmation answers always start blank: the model never selects confirmed, not required, or report present on the staff member's behalf.

## Authorization scope

The runtime now has 66 fields. Six additions preserve separate requested and approved information:

| Field | Meaning |
|---|---|
| `authorization_approved_codes` | Explicitly approved procedure/CPT/HCPCS codes |
| `authorization_visit_limit` | Documented authorized visit limit, not visits used or remaining |
| `authorization_start_date` | Start of the documented authorization window |
| `requested_procedure_codes` | Explicitly requested procedure/CPT/HCPCS codes |
| `requested_visits` | Documented number of requested visits |
| `requested_service_date` | Documented planned/scheduled service date |

When authorization is required, a known requested code outside the approved list, requested visits above the authorized limit, or a documented service date outside the validity window produces required attention. If an explicit request cannot be compared because its approval scope is missing or ambiguous, the comparison remains unresolved. General missing authorization details remain informational unless an applicable office requirement makes them mandatory.

Future authorization starts do not automatically block a referral for future scheduling when no service date is documented. The start date is shown for staff verification. Invalid windows and unparseable applicable dates are flagged. Code ranges and ambiguous visit counts remain unresolved; the app does not expand ranges, calculate remaining visits, assign codes from diagnoses, or infer a service date from the referral date. Modifiers are compared literally. Lexical code matching does not establish codebook validity, medical necessity, payment or current eligibility.

An unidentified approval attachment cannot satisfy these checks until staff confirm its patient identity. Wrong-patient approvals are excluded from usable authorization facts and remain required issues. Standalone authorization-approval headings are recognized as supplements rather than new referral requests.

UC Davis specifically requests approved CPT codes, visit counts and valid dates. The basic code-token formats are supported by [CMS HCPCS documentation](https://www.cms.gov/files/document/hcpcs-level-ii-drug-biological-product-coding-development-manual.pdf) and [AMA CPT documentation](https://www.ama-assn.org/practice-management/cpt/cpt-code-set-overview); no code descriptions or online code lookup are bundled.

## Compatibility and validation

Clinical result schema is now **4**; SQLite storage remains version 3. Saved reviews are not rewritten or automatically reprocessed. In a schema-3 review, its prior 60 fields retain their assessed states and only the six new fields become Not assessed. Older schema-1/2 reviews also leave the prior twenty additions Not assessed. Choose **Recheck expanded checklist** to process originals under the updated prompt/schema. In-progress session drafts gain missing field slots without overwriting existing corrections or notes.

The revised QLoRA model weights and decoding settings remain unchanged. A versioned prompt appendix and grammar expose the new fields; cache signatures include the updated prompt/parser/schema. Historical 40-field training contracts and the twelve-packet v3 results remain unchanged. No additional model inference, training, comparison or hardware benchmark was performed for this update; live-model extraction quality for the six new fields is unverified.

Automated checks cover the selected preset, optional defaults, custom-policy preservation, blank staff confirmations, scope matching/mismatches, missing and ambiguous details, explicit unlimited visits, literal modifiers, patient identity, old-result loading and session-draft compatibility. Browser artifacts use the `preset-*` prefix under `output/playwright/`.

Verified on 2026-11-11:

- `.venv/Scripts/python.exe -m pytest -q`: **177 passed**.
- Playwright review at 1280×900, 1440×1000 and 1920×1080, plus actual Chrome 200% zoom at 1440×1000 (720×500 CSS pixels, device-pixel ratio 2). No horizontal overflow or browser console errors were observed. The compact layout reserves space for the native header.
- All eight automatic-screening indicators are checked and read-only; optional office requirements remain unchecked in a fresh policy. Keyboard navigation opens the correct evidence line. At 200%, the focused new field's label starts at 88 CSS pixels, below the 60-pixel header, and its input ends at 155 pixels, above the action bar at 384 pixels.
- The code, visit-count and service-date mismatch fixture shows all three required issues. Its source action selects the actual approval passage. Missing requested scope remains one informational verification check rather than an assumed visit count or service date.
- Before/after fingerprints match for all **10 saved referrals**, **9 attachments**, and `clinic_policy.json`. No jobs are running. The main app reports schema 4, prompt `extract-refinement-v2-admin-v4`, and the same revised QLoRA model digest. The archived experiment retains its 317 files.

Representative screenshots: Setup (`../output/playwright/preset-main-setup.png`, development artifact), Setup at 200% (`../output/playwright/preset-setup-200.png`, development artifact), focused field at 200% (`../output/playwright/preset-field-200.png`, development artifact), and source evidence at 200% (`../output/playwright/preset-source-200.png`, development artifact).
