# Direct-download installer readiness - November 11, 2026

Normal setup now downloads the finished Q4 model from
`TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4`, using the exact expected filename, byte count
and SHA-256 in model-lock.json. It does not install Python 3.12, PyTorch or any
model-reconstruction dependencies. Application extraction code and weights are unchanged.

## Current checks

- **60 packaged tests passed**, including resume, server-ignores-range, interrupted
  body, wrong range, wrong checksum, oversized data and unavailable-upload cases.
- Setup and launch PowerShell scripts passed syntax parsing.
- The direct downloader is tested against a temporary localhost HTTP fixture
  serving the actual 5.03 GB Q4 file, with checksum verification and installation
  of the original tested Ollama manifest. See `research/direct-download-validation.json`.
- Source manifests, Git-safe line endings and the clean archive are refreshed.
- App/model terms now state noncommercial intent for Clear Leaf contributions,
  while retaining Qwen's Apache license and notices. No legal-enforceability
  guarantee or revocation of earlier irrevocable grants is claimed.

## Public Hugging Face download verified

The repository is public and ungated. All three uploaded documentation/license
files match the prepared copies, and the model-card metadata is cc-by-nc-4.0.
An anonymous download through the actual installer fetched all 5,027,783,680 bytes,
passed the expected SHA-256 and installed the original tested Ollama manifest.
The test used a separate local directory and did not change the running app or data.
See `research/public-download-validation.json` for the verification receipt.

The downloader is pinned to repository revision
`6d0a231600b548f9ea1a9d4bd6bc5df9399756df` so subsequent repository edits do not
silently change a tester's model download. This is an installation/model-identity
check, not a new accuracy or staff-time benchmark. No GitHub or Hugging Face writes
were performed by this verification; the owner uploaded the model and documents.

No clean physical PC or minimum-spec hardware was tested. 16 GB RAM is a provisional
recommendation; the 32 GB / 70 GiB requirement applies only to optional reconstruction.

## Earlier optional-builder and app verification - historical

# GitHub source-distribution verification

Prepared November 11, 2026. This is a Windows x64 source distribution with a saved
adapter and model-reconstruction scripts. It is not a new fine-tuning run.

## Verified on the development PC

- A public Hugging Face download of the pinned Qwen configuration matched the
  recorded hash. Existing local base-weight files were reused and all twelve
  required base files were verified against model-lock.json. The full 16.4 GB
  base was not downloaded again during this check.
- The CPU quantizer was downloaded from the official pinned llama.cpp GitHub
  release and its archive checksum passed.
- The shipped portable adapter was merged into the pinned base on CPU, exported
  to F16 and quantized to Q4_K_M. The final weight hash matched the tested Clear
  Leaf release exactly:
  `8b004a8e3ac4f27d3ddb27a7682ef4c1c742d54848b4b3164f73bd66e8551cde`.
- The original release model manifest, template, parameters and non-weight blobs
  were preserved. Installed Ollama recognized the reconstructed model with digest
  `5a9669b6b74538b31b8250051ba066b38c24f1e0393c167be96afd299efe21ad`.
- A new Python 3.13 environment installed the pinned app requirements through pip;
  `pip check` passed. The app's imports, external Tesseract loading, synthetic
  baseline extraction and draft persistence passed. Missing Tesseract was rejected
  with an installation message. English data is required; orientation data is optional
  because the app has a right-angle fallback.
- A separate new Python 3.12 environment installed CPU-only PyTorch 2.7.1 and the
  model-build dependencies from public package indexes. Its dependency check
  passed and its versions are frozen in requirements-build-lock.txt.
  Its CPU-only adapter merge reproduced all nineteen checkpoint/tokenizer files
  byte-for-byte (elapsed-time metadata excluded). The final PowerShell setup
  completed with source verification and the frozen CPU dependency lock.
- All **49 packaged tests passed**, including nine installer/download/model-store
  boundary cases. Both PowerShell scripts passed syntax parsing.
- The actual reconstructed tuned model extracted the quick-start name and date
  of birth correctly. OCR decoded a supplied fictional image, and Streamlit's
  startup health check passed. These checks used temporary data and isolated ports;
  the existing app/model service was not changed. CPU quick-start timing is a smoke
  observation, not an accuracy or throughput benchmark.

## Historical extraction results

The model and application extraction code have not changed in this packaging step.
The original 30-document benchmark and the same-25-PDF regression summaries remain
under research. On the known 25-PDF set, before/after OCR/extraction fixes recovered
713/876 versus 839/876 reference facts, with 22 versus nine extra/wrong values.
This is a development regression comparison, not independent clinical validation.
See MODEL_CARD.md for the matched untuned/tuned short-text benchmark and failures.

## Limits

No independent clean physical PC, other operating system, minimum-spec machine,
clinical dataset, antivirus certification or staff-time study was tested. The build
requires more memory and storage than inference. If another machine cannot reproduce
the exact model hash, setup stops; do not bypass that check and claim model equivalence.

Ollama and Tesseract are external prerequisites rather than bundled binaries. A
compatible existing Ollama install and the existing Tesseract executable were used
for the development smoke check. Installing those prerequisites from scratch on a
clean PC remains an external installation check.

The newer reserved-30 evaluation stays separate in the development project's output
directory and is not mixed into these historical app/model benchmark summaries.
