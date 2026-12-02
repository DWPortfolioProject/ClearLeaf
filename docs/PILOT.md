# Offline referral pilot — implementation and verification

The local launcher uses the revised QLoRA Qwen3 8B Q4_K_M candidate (`referral-refinement-v2:q4`) with thinking off for user-requested synthetic testing. It uses the revised extraction prompt, 8,192-token context, 2,048-token output cap, temperature zero and seed 20261110. The [revised experiment](REFINEMENT_V2.md) records its remaining limitations. Set `REFERRAL_MODEL=qwen3:8b` before launching to select original Qwen with thinking enabled. No model is silently substituted.

## Start

Double-click `Launch Referral Bot.cmd`. The launcher starts a separate localhost Ollama service on port 11435, disables cloud features, and opens the local browser. No internet or login is required after offline installation. The regular Ollama service on port 11434 is left alone. Keep the launch window open; Ctrl+C stops the application and the model service started by that launcher.

Attach a packet to create a referral and process it automatically. Attach additional documents to the same case for follow-up. Review missing items, conflicts, grouped information, and the original source together. Save changes before copying or exporting. Every saved review remains distinct from administrative completeness.

The baseline is available under Local setup and diagnostics for engineering comparison. It is not silently substituted for Qwen. Since 2 December 2026 the screen calls it "Rules only, no AI"; with the model on, the same rules run first and the model fills blank details only ([rules first, AI second](RULES_FIRST_20261202.md)). The measurements on this page predate that change.

## Data and recovery

Originals, draft corrections, reviewed results, and events remain local in `data/` (or REFERRAL_DATA_DIR). First opening an older database creates `before-v2-backup.zip`, including originals and a checksummed SQLite snapshot, before migration. Old cases require reprocessing. Changed packets invalidate signoff but retain corrections for reconfirmation. Mismatched-patient clinical content is withheld; unreadable files cannot be waived as complete.

No production privacy/compliance claim is made. Use fictional or appropriately de-identified packets for this pilot. No external messages, chart changes, bookings, diagnosis, or clinical triage are performed.

## Expanded dataset

`evaluation/expanded-v2` contains 500 cases (50 per specialty), including 50 individually authored vignettes, 450 patient groups, 60 follow-ups, 500 searchable two-page PDFs, 1,000 text documents, 100 scanned PDFs, and 200 PNG pages. The 300/100/100 development/validation/test split keeps related records and variants together. Source and rendered counts are not independent sample sizes.

This is a synthetic engineering dataset, not an independent clinical benchmark. Most layouts explicitly label facts, so the deterministic baseline can perform well. More natural-language and real-world document diversity remains necessary. Reference labels were not approved by clinicians. Final-test manual review remains incomplete; previous coverage results have been removed. The manual-review manifest is deliberately absent, and the final-test runner refuses to run until it is supplied.

Commands from the project directory:

```powershell
.venv\Scripts\python.exe -m evaluation.validate_expansion
.venv\Scripts\python.exe -m evaluation.pilot --mode baseline --split validation --output evaluation/results/pilot-baseline-validation.json
.venv\Scripts\python.exe -m evaluation.pilot --mode models --split validation --limit 10 --output evaluation/results/pilot-models-cpu-validation.json
.venv\Scripts\python.exe -m evaluation.pilot --mode ocr --split validation --output evaluation/results/pilot-ocr-validation.json
.venv\Scripts\python.exe -m evaluation.pilot --mode ocr --with-model --split validation --limit 2 --output evaluation/results/pilot-ocr-qwen-validation.json
```

For final testing, inspect every test packet and create `manual-review.json` in the dataset directory with `reviewer` and `case_ids` containing exactly the 100 test IDs. Freeze model/prompt/policy/OCR settings and record their fingerprint before using the final split. Do not tune against final-test answers afterward.

## OCR

The application defaults to improved Tesseract. It applies orientation checks, bounded deskewing and contrast preparation; preserves uncertain text, scores and original-image coordinates; and reads mixed text/image PDF pages through OCR. The original page remains the visual authority. DOCX files containing images must be exported to PDF.

RapidOCR 3.10.0 with ONNX Runtime 1.31.1 installed on Windows/Python 3.13. The 9.47MB PP-OCRv6 small detector, 20.25MB recognizer, and 0.56MB classifier are pinned in `vendor/rapidocr/models.json`. Missing/damaged assets fail visibly before inference; runtime does not download them. Use `REFERRAL_OCR_ENGINE=rapidocr` only for controlled comparison until the promotion gates are satisfied. OCR-only comparisons use deterministic downstream extraction unless `--with-model` is specified; do not attribute those scores to Qwen.

## Pilot gates still requiring evidence

Required-field accuracy >=95%; checklist-state precision/recall >=95%; no fabricated facts or false-complete outcomes in the designated blocking set; CPU packet median <=60s/P95 <=120s with combined process RAM <=10GB; fresh installation and reboot with networking physically disconnected; and a counterbalanced staff study showing >=25% faster median intake without increased errors.

CPU-only inference is measured with `num_gpu=0` on the available ~32GB machine; it is not validation on a physical 16GB office PC. Resource totals include visible Ollama processes and are conservative when another model is loaded. Measurements can include concurrent development/OCR activity and are feasibility observations, not controlled performance claims. No reference-PC or staff-study pass is claimed.

