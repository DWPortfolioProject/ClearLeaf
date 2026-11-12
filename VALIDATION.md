# Current installation verification

Clear Leaf installs app dependencies and downloads the finished 5.03 GB Q4 model
from Hugging Face. The model is configured automatically using its tested Ollama
template and parameters. The user-facing installation guide is INSTALL.md.

## Verified

- The public repository is ungated, and its README/license files match the prepared
  noncommercial model notices and preserved upstream Apache terms.
- An anonymous full-file download through the installer passed the expected byte
  count and SHA-256 and installed the exact tested model manifest.
- The download is pinned to revision `6d0a231600b548f9ea1a9d4bd6bc5df9399756df`.
- Downloader tests cover resumed and interrupted transfers, unexpected ranges,
  servers ignoring resume, unavailable files, oversized data and wrong checksums.
- The required downloaded-model storage helper preserves unrelated model files
  and refuses changed model bytes.
- App dependency installation, OCR loading, synthetic extraction and draft
  persistence passed on the development PC. Actual tuned quick-start extraction,
  image OCR and Streamlit startup passed with isolated ports and temporary data.
- All **52 packaged tests passed** after removing the obsolete build-only tests.
  PowerShell setup and launch scripts retain their verified runtime workflow.

See research/public-download-validation.json for the public model download receipt.
Historical research summaries are retained as evidence, not installation procedures.
MODEL_CARD.md distinguishes the historical model benchmark from the 25-PDF app
regression and records known failures.

## Limits

The prerequisite installer has Windows PowerShell tests with mocked installs for
ready/missing tools, check-only operation, installer failure and missing English
OCR data. Read-only detection was also checked against the development PC's Python,
Ollama and Tesseract. A fresh Windows installation of all three tools through
WinGet has not been tested on a separate clean PC.

No separate clean physical PC or minimum-spec machine was tested. 16 GB RAM is a
provisional recommendation; minimum RAM and CPU-only throughput are not established.
Installation/model-identity checks do not establish clinical accuracy or staff-time
savings. Model weights and application processing behavior are unchanged by this
packaging cleanup.
