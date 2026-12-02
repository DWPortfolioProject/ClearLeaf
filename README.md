# Clear Leaf

A local referral-review workbench built around a fine-tuned Qwen3 8B model.
It extracts source-backed information, checks administrative completeness and
prepares editable summaries for staff review. All bundled examples are fictional.

**Start with [INSTALL.md](INSTALL.md). Windows x64 is the supported setup path.**

1. Download this repository using **Code → Download ZIP**, then extract it to a writable folder.
2. Double-click **Setup Clear Leaf.cmd**. It checks Python 3.13 x64, Ollama and
   Tesseract, and uses Windows Package Manager to install missing tools. Complete
   any installer prompts; include English data in Tesseract. Manual installation
   links are in [INSTALL.md](INSTALL.md).
3. Setup then installs app dependencies and downloads
   the finished **5.03 GB tuned Q4 model** from
   [TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4](https://huggingface.co/TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4).
   It verifies the exact release checksum and installs the original model template.
4. Double-click **Launch Clear Leaf.cmd**. Open `http://127.0.0.1:8501` and upload
   `examples/quickstart/referral.txt`.

Plan for **20 GB free storage**, plus referral documents and backups.
**16 GB RAM is a planning estimate; this amount has not been validated.** A GPU is
optional, but CPU-only processing speed and minimum hardware requirements have not
been measured. The app reads with written rules first, which need no GPU, and the
"Rules only, no AI" choice runs without the model at all.

Setup downloads the finished model once from Hugging Face and verifies it.
After setup, Clear Leaf processes documents locally without a paid model API.
Interrupted downloads can resume when setup is run again.

## Latest measured results

The November 20 audit compared the installed reference with the repaired pipeline
on the remaining **25 previously uninspected synthetic packets**, including seven
scan variants. Both builds recovered **842 of 871 scored facts**, with **100%
precision and 96.7% recall**, no processing failures and no false-ready cases.
Scores cover the original 40 fields; the app now supports **70 fields**. Related
templates have been used before, and these results are not clinical validation.

There was no shared-field accuracy increase in this comparison. Targeted checks
caught and repaired report, date, patient-context and source-warning edge cases.
The final version replayed the now-seen packets as regression testing. The local
app passed **391 automated tests** before this source-package update; package
verification is recorded in [VALIDATION.md](VALIDATION.md).

The **23 November update** improved document reading, scan layout, the model
checks and the review screen; see [the list of improvements](docs/IMPROVEMENTS_20261123.md).
It added no new model accuracy benchmark.

The **2 December update** made the app **rules first, AI second**. Written rules read
the referral on the processor; the model is shown only the lines the rules could not
read and fills blank details only. On 25 fictional text referrals the rules alone,
with no model and no GPU, now get **198 of 242 scored details right with none wrong**
(76 right and 15 wrong before 23 November). The rules were developed against those
files, so this is a progress check. No timing or GPU-usage test was run, and there is
no scored run with the model on since the change. See
[rules first, AI second](docs/RULES_FIRST_20261202.md) for the details and settings.

See [MODEL_CARD.md](MODEL_CARD.md) for current and historical results, and
[the changelog](docs/CHANGELOG.md) for the complete change history. Staff-time
savings and performance on a separate clean PC remain unmeasured.

## Included

- Rules-first reading: the model sees only what the rules could not read and fills
  blank details only; a "Rules only, no AI" choice needs no model or GPU.
- Current 70-field app with default-on offline intake guidance, source-backed
  report/date checks, partial-case review, draft recovery and copy/export.
- A 4,096-token output allowance, smaller source sections and bounded automatic
  splitting for longer reports.
- Checksum-pinned RapidOCR assets with independent Tesseract checks for disputed
  scanned identifiers and doses. Setup installs these assets without OCR downloads.
- Direct Q4 downloader that checks file size and SHA-256 before installing the model.
- Original tested model template, parameters and upstream license notices.
- Fictional examples, regression tests, recent comparison summaries and older model studies.

See [MODEL_CARD.md](MODEL_CARD.md) for results and measured limits,
[VALIDATION.md](VALIDATION.md) for installation verification, and
[docs/WORKBENCH.md](docs/WORKBENCH.md) for the review workflow.

## Scope and licensing

This is an experimental synthetic-data demonstration. Staff must verify output
against its source. It is not clinically validated and does not autonomously
diagnose, triage, send referrals or verify payer coverage.

With the supplied launcher, referral documents, extracted results and review
history are stored in the local `data` folder. Model requests stay on the same
computer; the app has no endpoint for sending referral data to the project author.
Streamlit usage telemetry is disabled. A cloud-synced folder such as OneDrive can
still copy local files through that separate service.

Original application code uses **PolyForm Noncommercial 1.0.0** in LICENSE.
Clear Leaf tuning contributions are offered under **CC BY-NC 4.0**, to the extent
the project owns applicable rights. Read [MODEL_TERMS.md](MODEL_TERMS.md) and
[LICENSING.md](LICENSING.md). Upstream Qwen material retains Apache-2.0 and other
components retain their own licenses. This is noncommercial/source-available,
not OSI open source.
