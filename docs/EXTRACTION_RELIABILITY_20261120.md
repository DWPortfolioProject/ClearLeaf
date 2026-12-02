# ClearLeaf extraction reliability repair

## What changed

- Text, JSON and Word virtual pages preserve complete source lines and short paragraphs instead of cutting words at 6,000 characters. Overlong indivisible lines fail with an actionable error. Explicit reprocessing refreshes older virtual-page boundaries from the untouched original.
- Schema-valid values absent from their cited text receive the existing single repair attempt, with the exact validation reason. Persistent unsupported values are retained only as rejected candidates; supported fields remain available. A required source-linked review issue blocks readiness until staff explicitly correct or discard the affected field. Internal extraction-review issues do not become missing-information requests. Malformed JSON, invalid citations, exhausted length recovery and incomplete coverage still fail processing.
- Recognized referral letters separate recipient headers from signed sender roles, retain RE/MRN identity and corroborated continuation headers, and preserve complete complaint, history, examination, investigation and request sections. First-name narrative mentions and copied signatures no longer generate false identity/provider conflicts in the repaired layouts. Sender information before the header date is not treated as the recipient.
- Prescriptions are supporting documents. Their complete medication tables, including differing doses, remain documented information; the app does not choose an authoritative list or infer reconciliation. Prescriber identifiers, issue dates, indication and instructions remain separate metadata. Combined documents retain report and letter section roles.

Schema 6 and all 70 field names remain. Parser/prompt versions, cache signatures, review digests and bundle maintenance guidance are updated. The model-facing guidance remains 477 words and on by default; weights, seed, decoding, 8,192-token context and 4,096-token output limit are unchanged. Earlier saved reviews require explicit rechecking before current saving/exporting. Originals, corrections and history remain available.

## Evidence

The first frozen 18-packet set recovered all 124 keyed fields in both conditions. It exposed no regression, but additional known failures showed that the initial candidate still relied too heavily on model interpretation of letter and prescription layouts. That initial candidate was not promoted. Its code, raw replies and results remain in the work folder.

The final frozen set contains 18 newly populated targeted synthetic packets: two physical two-page letters, two prescription tables, other referral/report/context/wrong-patient cases and three scans. PDF fixtures were rendered and visually checked. Each packet ran once per condition in alternating order with isolated data and unchanged model weights. Failed reference packets remain in the denominator. Expected omissions were checked by field as well as issue code.

| Final targeted comparison | Reference | Repaired pipeline |
| --- | ---: | ---: |
| Packets | 18 | 18 |
| Failed packets | 2 | 0 |
| Keyed fields recovered | 92 / 128 | 128 / 128 |
| Scored extra/mismatched fields | 2 | 0 |
| Accepted-field precision | 97.9% | 100% |
| Recall including failed packets | 71.9% | 100% |
| Median extraction/review time | 0.719 s | 0.570 s |

No designated required issues were missed by the repaired pipeline; no scored unsupported/wrong-role or false-ready cases were accepted. These scores describe the targeted answer keys, not clinical accuracy across arbitrary documents. Clearly labelled content often bypasses model generation; the result does not show that the raw model became more accurate. Timings start after initial upload decoding and do not measure end-to-end OCR latency.

All three known development failures recovered. The long pasted note required five real model calls and about 24 seconds. The letter and prescription needed no generation after structural parsing (about 0.08 and 0.06 seconds for extraction/review). Their previous failures remain in the reference records. Development replays are not unseen validation.

All 334 automated tests passed in the final isolated source, including cache/evidence, identity, mixed sections, invalid-citation failure, incomplete coverage, corrections and recovery checks. Packaged nested resources and guidance loading passed. Internal-browser checks verified sender/recipient roles, complete doses, source navigation, explicit staff correction of a simulated unsupported value, report-only status and model-free date-order recalculation.

## Default and preservation

The verified files are promoted to the normal local app on port 8501. Only the active failed prescription was reprocessed. It now shows its patient identity and complete medication table, with referral request still needed. The failed letter was already in Trash and remains untouched; its repair was verified in isolated copies. The other 14 case rows, all original files and office policy are unchanged. Prior failed jobs remain in history. No case is automatically approved.

Evidence is under `work/extraction-reliability-20261120`: immutable per-packet outputs in `comparison` and `comparison-v2`, separate `development-runs*`, frozen fixtures/answer keys, source fingerprints, suite logs, staged package checks, pre-promotion backups and `default-reprocessed.json`. A runner aggregate-path error was corrected by separating the final aggregate and reconstructing the first aggregate from its unchanged packet records; no packet was rerun or overwritten. The final runtime was finalized on unit-test evidence before the first final-candidate output; all final-candidate result review fingerprints agree.

Staff review remains necessary. Ambiguous dates, missing routing/contact information, genuine source disagreements and absent referral requests remain unresolved rather than guessed. This is targeted reliability improvement, not a claim of production readiness or independent clinical validation.
