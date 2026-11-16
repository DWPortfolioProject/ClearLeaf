# Recorded installation checks and app results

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

## Latest app comparison — November 11, 2026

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
40 reference-backed fields, not all 66 app fields. Processing completion is not a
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
