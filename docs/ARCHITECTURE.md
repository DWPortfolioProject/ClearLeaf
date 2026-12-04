# Architecture

`app.py` is a local Streamlit UI. `referral_bot/service.py` coordinates intake, processing, checks, generated draft wording, and persistence. It never loads benchmark labels.

1. `documents.py` validates file types and resource limits, extracts PDF text, renders image pages, and invokes local Tesseract. Original bytes are preserved. Every source page retains numbered lines and its extraction method.
2. **Rules first.** `source_layout.py` reads labels, sign-offs, request sentences, packed fax lines, memo headers and hospital-record sections on the processor, with no model. `extraction.py` then sends the local model (a fine-tuned Qwen3 1.7B) only the lines the rules did not read; a section the rules read completely is not sent. The model's answers are used only for fields the rules left blank in that document (patient name, date of birth and patient number stay open to a second reading so a wrong-patient page is still raised; `REFERRAL_AI_BLANKS_ONLY=0` restores the earlier merging). Before processing, other models are unloaded from the local model service and a warning is shown when the model is not fully on the graphics card. "Rules only, no AI" runs this step without the model. See [rules first, AI second](RULES_FIRST_20261202.md). Model-call details: It sends bounded document chunks to the local model. Compact JSON contains field, value, and source line; code attaches the actual source quote. Pydantic validates the schema; evidence validation rejects out-of-source values. One repair is allowed. All chunks are reconciled without silently truncating documents. A deterministic label-parser cross-check supplies explicit labeled values and repeated-label conflicts; the model handles unrecognized and narrative text. Model claims on a recognized labeled line are replaced by that line's deterministic parse. Reported model-workflow results therefore measure a hybrid system.
3. `rules.py` applies `clinic_policy.json`, handles conflicts, checks attachment identity, and compares active prior referrals. Dates are normalized under the demo's US date convention. Missing values remain null. Prior records never backfill document facts.
4. `storage.py` uses SQLite transactions and retains original extraction, reviewed results, document hashes, processing jobs, timestamps, review notes, model metadata, and case-scoped chat. Follow-up uploads clear old corrections/resolutions and invalidate approval to prevent stale overrides.
5. The model generates only generic request opening and closing. The factual checklist comes from code. Generation failure preserves extraction and uses a template. Generated prose remains an editable draft, not an approved communication.

## Persistence contracts

Tables: `cases`, `documents`, `jobs`, `events`, `messages`. SQLite schema version is 1. Originals live under `documents/` using generated IDs, never user-supplied paths. `CaseReview` contains facts, issues, status, target clinic, summary, draft, and version metadata. All final reviews require staff signoff.

`ReferralFacts` separates accepted values from all extracted candidates and per-document classifications. `Evidence` points to a document/page/line plus exact quote. `ReviewIssue` has a code, affected field, explanation, evidence, and staff resolution state.

## Isolation and limits

One active reviewer and one model call at a time. No external service URLs are configurable in the app. Requests ignore proxy environment variables and target loopback only. Documents cannot choose tools, execute code, change policy, or send requests. Uploaded text is treated as untrusted even if it looks like an instruction.

Quoted text is rendered as text, not HTML. LLM semantic mistakes can still occur despite schema and evidence checks. Patient linkage, clinical interpretation, and low-quality OCR remain review responsibilities. This release is a synthetic-data demonstration, not an operational healthcare deployment.

## Change management

Keep clinic rules in the versioned policy file. Record policy, prompt, and model digest with runs. Benchmark clean text and OCR separately. When an implementation changes, rerun relevant tests and validation; freeze a new fingerprint before a fresh evaluation. Do not present previously inspected test cases as unseen.
