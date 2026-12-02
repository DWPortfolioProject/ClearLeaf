# Expanded referral completeness checks

> Historical implementation record. For the current schema, defaults and evaluation limits, see [the scope audit](SCOPE_AUDIT_20261120.md) and [changelog](CHANGELOG.md). Development-only previews and screenshots are not included in this source package.

This is the historical v3 implementation and twelve-packet development report. The current runtime uses the [automatic screening preset and clinical schema 4](SCREENING_DEFAULTS.md), adding six authorization/request fields. The results below have not been rerun or changed.

Clear Leaf now extracts 60 fields: the original 40 plus 20 coverage, authorization, consultation, clinical-currentness, record and provider fields. The revised QLoRA weights remain unchanged. Its archived prompt remains intact; a versioned administrative-fields appendix and expanded runtime grammar are applied locally. Thinking stays off, with 8,192 context tokens, 2,048 output tokens, temperature zero, seed 20261110, sequential calls and one repair allowance. Check local setup displays the active prompt version/digest and clinical schema.

## Office checklist

Open **Setup → Office checklist**. Core identity, patient phone, referrer, referral contact, specialty, consultation question and referral date remain required. Add always-required fields such as NPI, phone or fax as appropriate for the office.

The initial conditional rules require insurer/member details when insurance is documented, secondary member details when secondary coverage is documented, and approval evidence when prior authorization is explicitly required. Documented self-pay/uninsured and no-secondary-coverage statements are handled explicitly. Unknown applicability remains a verification check. The office can require group numbers, authorization number/expiry/sign-off, a matching clinic note, and staff contact or clinical-currentness confirmations.

Use **Add required record** for each specialty report: choose the specialty and record type, enter a title and optional aliases, and optionally set its maximum age. A mention, order or cover-sheet claim is not proof that a report was supplied. Automatic matching conservatively requires a recognizable report heading, substantive extracted content and patient matching. Unrecognized layouts remain unresolved for staff verification. No specialty requirements or age limits are invented.

Clinical freshness limits apply to medications, allergies and active problems. A missing/ambiguous date does not establish currentness. Phone/email checks establish format only. NPI validation uses [CMS's ten-digit/check-digit specification](https://www.cms.gov/Regulations-and-Guidance/Administrative-Simplification/NationalProvIdentStand/Downloads/NPIcheckdigit.pdf); it does not query a registry or establish ownership. ICD-10 codes are copied, not assigned or checked against an online code set.

Only **Save checklist** writes settings. The policy is validated, locked during saving and atomically replaced. Its previous valid bytes are retained as `clinic_policy.json.previous`. Another window's intervening save is rejected. Invalid record entries show errors beside the entry. Unsaved checklist edits survive referral navigation in the same session; use Reload saved checklist to discard them. Policy changes do not process documents or rewrite case history.

## Review and existing cases

Required issues appear first and explain applicability. Related coverage/authorization omissions share compact rows; duplicate generic missing-item notices are suppressed. Review field focuses the missing control; View source opens the collapsed bottom viewer when evidence exists. Summaries and information requests include the expanded required omissions without additional model calls.

Under **Review decisions and note → Dated staff confirmations**, choose what was actually confirmed and provide a review note. Report confirmations require the actual document/page. These decisions remain separate from extracted facts and are bound to packet hashes, relevant values and the policy digest. Changes invalidate their current applicability while preserving the historical record. Staff confirmation does not replace a configured report-date requirement.

Clinical result schema 3 is separate from SQLite storage version 3 (Trash). No new database column or automatic reprocessing is introduced. Earlier reviews remain readable, with expanded fields marked **Not assessed**. Choose **Recheck expanded checklist** to process the originals under the new contract. Corrections remain stored and require reconfirmation; the prior sign-off becomes historical. A changed office policy also requires rechecking before current saves/exports. Save reviewed continues to record staff review separately from checklist completeness.

## Focused validation: twelve synthetic packets

The new fixture set is `evaluation/completeness-v3`. It contains 12 distinct authored fictional packets, three with narrative additions and three uploaded as scanned PNGs. Searchable PDFs/text alternatives are variants, not additional cases. The separate answer keys were authored independently of model/parser output, cover all 20 new field names and contain 188 labeled facts (46 new-field facts). Serialized PDF values were checked against the keys; every artifact is labeled synthetic. Assessment date is fixed at 2026-11-11.

The local model ran once per packet: 15 document calls for 12 packets, no repairs, no training, no comparison model and no hardware benchmark. Model digest: `655ec00c44442908ac7706930557c607faba7dbda39d79a692a7642295378124`. Prompt digest: `490270b5ebeb4d0cef47a6d7c921536a4c26bdda0b09da1b8a274fa52a9cf5b5`.

| Stage | Recovered labeled facts | Extra field/value entries | New-field facts recovered | False-complete packets |
|---|---:|---:|---:|---:|
| Initial application pass | 183/188 | 5 | 42/46 | 2/12 |
| Final deterministic replay of saved outputs | 188/188 | 0 | 46/46 | 0/12 |

The initial narrative authorization answer copied whole sentences into values, preventing the original applicability check from recognizing “required.” Another answer assigned a cover-sheet report claim to imaging results. Independent parsing of explicit narrative roles now preserves the value and field correctly, and the required-report statement cannot be displaced by the cover-sheet claim. Regression tests cover these failures. These scores describe the **combined model and deterministic pipeline**, not raw model accuracy.

Original per-packet results and failures remain under `output/checklist-v3/model-check`. `summary.json` preserves the initial result, while `final-replay.json` records the final source-backed replay and processing hashes. No inference was repeated. The initial runner also carried previous scenario policy settings into later scenarios; this was corrected, and the final replay uses each packet's intended isolated settings. Office policy is not a generation input, so the same saved generations could be reused. Final replay validated all evidence spans, had no missing designated blockers and no false-complete outcomes.

This is a development check corrected using these inspected fixtures, not a held-out clinical evaluation or a claim of 100% real-world accuracy. Model omissions can still occur in other wording/layouts. Staff must verify source documents; the app does not establish payer eligibility, current insurer approval, clinical appropriateness or contact reachability.

## Reproduction

Run the existing test suite with `.venv/Scripts/python.exe -m pytest -q`. All 157 automated tests passed. The focused extension tests cover conditions, explicit negatives, date/format checks, medication decimal preservation, report presence, verification invalidation, historical loading, policy persistence and UI navigation. Playwright reviewed Setup and referral flows at 1280×900, 1440×1000 and 1920×1080, plus actual 200% Chrome zoom in a separate private profile. Labeled record controls, inline validation, save feedback, missing-field focus, keyboard source navigation and historical-review access were checked; there was no horizontal page overflow. Browser screenshots use the `checklist-v3-*` prefix under `output/playwright/`.

To reproduce the authorized run on a fresh output directory, use `python -m evaluation.completeness_v3 --run evaluation/completeness-v3 --output YOUR_NEW_OUTPUT` with the local Ollama service configured. Existing recorded packet files are skipped, never repeated. Do not rerun simply to improve scores. To audit saved answers without inference, use `--replay evaluation/completeness-v3 --output output/checklist-v3/model-check`.

Historical refinement datasets/results and model files were not rewritten. Existing local cases and attachments were not reprocessed by implementation or browser verification. Screen-reader certification and real-patient deployment remain outside this change.
