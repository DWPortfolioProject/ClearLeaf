# Recorded installation checks and app results

The November 21 [independent source/ZIP double-check](docs/GITHUB_DOUBLE_CHECK_20261121.md)
confirmed current-app parity and repeated all 407 Python tests from a fresh
archive extraction with no failures or skips. See the linked checklist for
feature coverage, installer checks and the remaining verification limits.

Clear Leaf installs app dependencies and downloads the finished 5.03 GB Q4 model
from Hugging Face. The model is configured automatically using its tested Ollama
template and parameters. The user-facing installation guide is INSTALL.md.

## Installation checks recorded November 11, 2026

- The Hugging Face model repository allowed anonymous downloads when checked.
  Its README/license files matched the prepared noncommercial model notices and
  preserved upstream Apache terms.
- An anonymous full-file download through the installer passed the expected byte
  count and SHA-256 and installed the exact tested model manifest.
- The download is pinned to revision `6d0a231600b548f9ea1a9d4bd6bc5df9399756df`.
- Downloader tests cover resumed and interrupted transfers, unexpected ranges,
  servers ignoring resume, unavailable files, oversized data and wrong checksums.
- Model-storage tests checked that unrelated model files are preserved and model
  bytes with a different checksum are refused.
- App dependency installation, OCR loading, synthetic extraction and draft
  persistence passed on the development PC. Actual tuned quick-start extraction,
  image OCR and Streamlit startup passed with isolated ports and temporary data.
- The recorded package check passed **52 Python tests**. Prerequisite installer
  tests use mocked installations; they do not install tools on a clean PC.

See research/public-download-validation.json for the public model download receipt.
The download receipt records that check; it does not guarantee future availability.

## Source update — November 21, 2026

This prepared source folder now includes the installed 70-field schema-6 pipeline,
default-on intake-v2 guidance, 4,096-token output, smaller sections, bounded
splitting, scan recovery and the November 20 scope-audit repairs. The source
copy retains the exact tuned model weights, download revision, original Ollama
template and model-lock manifest; no new training or model download was performed.

Setup now installs the included checksum-pinned OCR assets and checks local model
loading, guidance, settings and a synthetic baseline. The launcher selects
automatic OCR rather than forcing the earlier Tesseract-only path. Source
checksums cover nested Markdown/Python resources and packaged OCR assets.

The original installed app passed 391 tests. The updated source folder passed
**407 Python tests**, including the retained downloader/model-store tests and
four new OCR-installation checks. Source-package test results and checks are
recorded in `research/source-update-validation.json`. The first local
package test attempt lacked a configured Tesseract path; it is retained separately
from the configured rerun. The Windows prerequisite tests use mocked installs.
These checks do not constitute a new clean-PC installation or a new accuracy run.

The November 20 remaining-25 comparison scored 842 correct accepted facts, zero
incorrect scored facts and 29 misses in both builds: 100% precision and 96.7%
recall on the original 40 fields. See [the current model card](MODEL_CARD.md),
[paired records](research/scope-audit-20261120.json) and
[final regression summary](research/scope-audit-final-regression.json). Full raw
model replies and deployment backups remain in the development workspace.

## Historical app comparison — November 11, 2026

The same 25 synthetic PDFs were rerun after OCR and extraction fixes, using the
same tuned model, prompts, reference answers and scoring rules.

| Metric | Before fixes | After fixes |
|---|---:|---:|
| Facts recovered | 713/876 | 839/876 |
| Fact precision | 97.0% | 98.9% |
| Fact recall, including failed attempts | 81.4% | 95.8% |
| Extra or incorrect values | 22 | 9 |
| Missed reference facts | 163 | 37 |
| Documents completing processing | 23/25 | 25/25 |

These are app regression results on reused development documents. Scoring covers
40 reference-backed fields, not all 66 fields available then (70 now). Processing completion is not a
claim that a document was extracted without errors. [MODEL_CARD.md](MODEL_CARD.md)
defines the metrics and links the paired results and summaries.

## Limits

The prerequisite installer has Windows PowerShell tests with mocked installs for
ready/missing tools, check-only operation, installer failure and missing English
OCR data. Read-only detection was also checked against the development PC's Python,
Ollama and Tesseract. A fresh Windows installation of all three tools through
WinGet has not been tested on a separate clean PC.

No separate clean physical PC or minimum-spec machine was tested. The 16 GB RAM
suggestion is a planning estimate; this amount has not been validated. Minimum RAM
and CPU-only processing speed have not been measured.
Installation/model-identity checks do not establish clinical accuracy or staff-time
savings.
