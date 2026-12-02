# Offline intake bundle — implementation and validation

> Historical implementation record. For the current schema, defaults and evaluation limits, see [the scope audit](SCOPE_AUDIT_20261120.md) and [changelog](CHANGELOG.md). Development-only previews and screenshots are not included in this source package.

Implemented 2026-11-20 for ClearLeaf's local administrative intake workbench. Clinical result schema is **5**, with **70 fields**. SQLite table structure, model weights, original documents, historical reviews and the saved office policy are unchanged.

## What is available

The runtime bundle lives in `referral_bot/intake_bundle`. It contains a `SKILL.md`, extraction examples, checking/summary guidance, research references and fixed Python helpers. The model-facing addition is **494 words**. The application loads resources in a fixed order; documents cannot select scripts, execute commands or change policy. No runtime internet, training or extra model calls were added.

- Separate consultation question, preferred language, interpreter need and documented patient concerns/expectations. These four fields are optional by default. A missing consultation question is informational unless the office adds it to required fields. Existing requested service remains independently required.
- Medication source entries retain dates and stopped/current wording. List freshness requires explicit reconciliation/review dates or a valid scoped staff confirmation; the date on one entry cannot establish reconciliation of the whole list.
- Whole-statement, field-specific negative handling distinguishes unknown/missing information from documented negatives. Mixed positive/negative text is retained.
- Report evidence distinguishes supplied content, patient matching, status, study/specimen/procedure date and issue date. Cancelled/withdrawn reports cannot satisfy usable-report requirements. Optional **Require a final report** is available for each configured specialty record. Presence and finality confirmations are separate and bound to the packet, values, policy and review implementation.
- Source controls expose report and medication evidence. Existing OCR warnings are linked to affected evidence where possible, with page-level warnings retained. Recognition scores are not clinical-confidence scores.
- Extraction records page/line coverage and rejects incomplete coverage before caching or accepting a result. Failed documents remain required issues. Exclusions remain recorded separately.
- The deterministic intake summary includes an overview, all populated grouped fields, uncertainties, source locations, report checks and clearly marked staff corrections. Information requests still include unresolved required items only.

## Default and experimental instructions

**The new bundled instructions (`intake-v1`) are enabled by default at the user's explicit request.** This overrides the earlier opt-in default; it does not change the recorded comparison or imply that its promotion gates passed. Narrative extraction with the bundle remains experimental.

Normal launches use the bundle without setting an environment variable. To explicitly select it in a PowerShell session:

```powershell
$env:REFERRAL_INTAKE_GUIDANCE = 'intake-v1'
.\scripts\launch.ps1
```

Set `REFERRAL_INTAKE_GUIDANCE` to `current` to explicitly select the previous extraction guidance. This override is honored on launch. The switch does not change model weights or turn off the new administrative checks. The refined model's archived prompt files and historical training contract were not edited.

Earlier reviews remain historical. The four additions show **Not assessed** until an explicit recheck. Schema, policy or bundle/review-code changes require a current assessment before saving/exporting. Reprocessing retains stored corrections with reconfirmation and preserves history. Source files are never rewritten by corrections.

## Fixed synthetic comparison

The pre-change runtime is preserved under `work/intake-bundle-reference-20261120`. Eighteen new synthetic packets and answer keys were frozen before inference under `evaluation/intake-bundle-v1`, including narrative cases, three scans, report versions and wrong-patient attachments. Fixtures have checksums; keys are not runtime inputs.

Each packet ran once per condition, in alternating order, on local `referral-refinement-v2:q4`, digest `655ec00c44442908ac7706930557c607faba7dbda39d79a692a7642295378124`. Decoding, chunking and the existing single repair allowance were retained. All **36 generation records** are preserved; failed extractions were not rerun.

| Measure | Frozen previous runtime | Bundled candidate |
|---|---:|---:|
| Packet failures | 1/18 | 0/18 |
| Original-field exact matches | 200/212 | 208/212 |
| Original-field exact precision | 93.46% | 91.23% |
| Original-field exact recall | 94.34% | 98.11% |
| Designated new-field facts recovered | 0/6 | 6/6 |
| Designated required issues missed | 3 cases | 0 cases |
| False-complete packets under the new test contract | 3 | 0 |
| Out-of-source accepted candidate values | 0 | 0 |
| Wrong-patient clinical entries accepted | 0 | 0 |
| Median warm packet time, model-load time removed | 7.77 s | 8.13 s |

**Promotion failed** because exact precision decreased, unmatched field/value entries remained, and targeted context was not fully retained. Examples include omitted medication dates, a shortened family-history statement and a planned investigation placed under examination findings. Some extra report-inventory entries are source-backed metadata rather than invented facts; exact-match scoring conservatively counts them as unmatched against the frozen keys.

The original runtime does not support the four new field names or final-report requirement. Their results demonstrate added pipeline capability, not a prompt-only accuracy improvement. Designated blockers are judged against the new test contract, not retroactive claims that historical reviews violated their original policy.

Failed packets contribute all their reference facts as omissions. Raw-output metrics are reported separately and include initial and repair replies, including rejected placeholders. The initial summary excluded failed-packet reference facts; `comparison-initial.json` preserves it, while `comparison.json` uses the corrected denominator. Individual generation records and answer keys are unchanged.

The package frontmatter was subsequently made compatible with the skill validator. Canonicalization keeps the model-facing prompt **byte-for-byte identical** to every evaluated candidate prompt; the output schema is also identical. `packaging-validation.json` records this check. No extraction guidance, rules or weights were retuned using these cases.

These are synthetic development results, not a clinical evaluation or a claim of real-world safety, accuracy or time savings. A future promotion attempt needs fresh validation cases, not repeated tuning against this set.

## Verification and artifacts

- Existing suite before changes: **195 passed**. Final suite: **221 passed**, including resource errors, coverage rejection, report age/status/finality, scoped confirmations, optional fields, historical loading, correction provenance and UI controls.
- Internal bundle validation and the skill frontmatter validator passed. The UI detector reported no findings.
- A source-only staging check at `output/intake-bundle-source-final` verified nested Markdown/Python resources. It is a packaging smoke check, not a newly distributed full offline installer. Both release builders already copy the runtime recursively.
- Browser checks used only `work/intake-bundle-browser-20261120` synthetic data. Desktop review, medication entries, report evidence and keyboard source navigation worked without console errors. A 720×500 CSS viewport verified the reflow equivalent of 200% zoom at 1440×1000, including no horizontal overflow and a focused field above the footer. Native browser zoom was unavailable in the in-app browser; screen-reader testing was not performed.
- Main-data and office-policy hashes were checked against the pre-change snapshot; no protected files changed.

Artifacts:

- Comparison: `output/intake-bundle-v1/comparison.json`; per-condition outputs: `IB-01-current.json` through `IB-18-bundle.json`.
- Model-input/package verification: `output/intake-bundle-v1/packaging-validation.json`.
- Browser evidence: `output/playwright/intake-bundle-desktop.jpg`, `intake-bundle-keyboard-source.jpg`, `intake-bundle-medications.jpg`, `intake-bundle-200-reflow.jpg` and `intake-bundle-browser-checks.json`.

Offline verification commands:

```powershell
.venv\Scripts\python.exe -m referral_bot.intake_bundle.scripts.validate_bundle
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m evaluation.intake_bundle --summarize
```

`--summarize` reads saved results without inference. The comparison runner protects frozen fixtures and implementation signatures and never overwrites a condition's existing result. No automatic promotion, publication or change to existing release folders was performed.
