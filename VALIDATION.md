# Recorded installation checks and app results

Clear Leaf installs app dependencies and downloads the finished 1.83 GB tuned
model from Hugging Face. The model is configured automatically using its tested
Ollama template and parameters. The user-facing installation guide is INSTALL.md.

## Installation checks recorded December 4, 2026

All of these were run on the development PC, not on a separate clean PC.

- The Hugging Face model repository allowed anonymous downloads when checked.
- An anonymous full-file download through `scripts/download_model.py` passed the
  expected byte count (1,834,426,208) and SHA-256
  (`fae5c9860d7e20c2493b8647e978c46b84f6640e2c0e10a08a553572c2aac0bf`) and
  installed the model manifest. `scripts/check_model.py` then passed.
- The download is pinned to revision `439cdbd800d3aa6cb9301010953bcbcd3b5f1f29`.
- An Ollama service pointed at the installed model store listed
  `clearleaf-qwen3-1.7b:q8` with the digest recorded in `model-lock.json`, loaded
  the model and returned an answer.
- The uploaded model file has the same SHA-256 as the model used for the scores
  in MODEL_CARD.md.
- `scripts/check_installation.py` passed: imports, OCR loading, a fictional
  rules-only example and draft saving.
- The Python tests passed: **559 passed**. The prerequisite installer tests
  passed; they use mocked installations and do not install tools on a clean PC.
- `scripts/install_ocr.py` installed the three checksum-pinned OCR models from
  `model/ocr` without a download.
- Downloader tests cover resumed and interrupted transfers, unexpected ranges,
  servers ignoring resume, unavailable files, oversized data and wrong checksums.
- Model-storage tests checked that unrelated model files are preserved and model
  bytes with a different checksum are refused.

- In a fresh copy of this source folder, `scripts/setup.ps1` ran to the end:
  source verification, `.venv` creation, dependency installation from PyPI, the
  installation check and the model download. Python, Ollama and Tesseract were
  already installed, so the WinGet installs were not exercised.
- `scripts/launch.ps1` then started the app from that folder. The isolated model
  service listed only `clearleaf-qwen3-1.7b:q8`, the app answered on port 8501,
  and the bundled complete example was read with rules and the model.

These checks record what passed on the day; they do not guarantee future
availability of the download.

## Latest app results — December 3, 2026

25 fictional text referrals, 242 details, run through the app's own pipeline. Precision is the share of filled-in values that were right. Recall is the share of all 242 details the app got right.

| Run | Right | Wrong | Blank | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rules only, no model | 204 | 0 | 38 | 100% | 84.3% |
| Rules + tuned model (the default) | 221 | 0 | 21 | 100% | 91.3% |

These are development results on text files. The rules were written while looking
at these referrals. Scanned documents were not part of this test.
[MODEL_CARD.md](MODEL_CARD.md) gives the comparison with the untuned model, the
limits and links to the saved score files.

## Limits

The prerequisite installer has Windows PowerShell tests with mocked installs for
ready/missing tools, check-only operation, installer failure and missing English
OCR data. A fresh Windows installation of all three tools through WinGet has not
been tested on a separate clean PC.

No separate clean physical PC or minimum-spec machine was tested. The 10 GB disk
and 16 GB RAM suggestions are planning estimates; neither has been validated.
CPU only, with no graphics card, was measured on one computer (Intel i9-14900HX,
32 GB RAM): 136.6 seconds for 25 referrals, with Ollama using 3.5 GB; see
[MODEL_CARD.md](MODEL_CARD.md). A computer with 8 GB of RAM in total and any other
processor have not been measured.
Installation/model-identity checks do not establish clinical accuracy or staff-time
savings.
