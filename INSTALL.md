# Install Clear Leaf from GitHub

## Requirements

- Windows 10/11 x64 and a desktop browser; the UI targets 1280×900 or larger.
- Python 3.13 x64, standard build, from [python.org](https://www.python.org/downloads/windows/).
  Include the Python launcher.
- Ollama for Windows from [ollama.com](https://ollama.com/download/windows/).
  Install the runtime; no separate generic Qwen pull is needed.
- Tesseract OCR with English (`eng`) data. Follow
  [Tesseract's Windows installation links](https://tesseract-ocr.github.io/tessdoc/Installation.html).
  Orientation (`osd`) data is recommended; the app has a right-angle fallback.
  The default Program Files location and PATH are detected. For another location,
  set `TESSERACT_CMD` to the executable before setup and launch.
- Plan for **10 GB free disk space**, plus documents/backups. The model download
  is 1,834,426,208 bytes, about 1.83 GB. It is stored directly in the project's
  Ollama model store, without retaining an extra downloaded model copy.
- **10 GB disk and 16 GB RAM are planning estimates; neither has been validated.**
  A graphics card is optional; the model fits fully on an RTX 4070 Laptop GPU with
  8 GB VRAM (measured). CPU only was measured on one computer
  (Intel i9-14900HX, 32 GB RAM): 136.6 seconds for 25 referrals, with Ollama
  using 3.5 GB. A computer with 8 GB of RAM in total and any other processor
  have not been measured.
- Internet for package installation and the finished-model download. There is no
  paid model API or training requirement.

Setup does all of the steps below for you. You only need to install the three
tools yourself if Windows Package Manager is not available.

## Download and install

1. Download the GitHub repository using **Code → Download ZIP**, then extract the
   whole folder to a writable location. Choose a folder outside OneDrive or other
   cloud sync if you want documents and saved results to stay off those services.
   Do not run inside a ZIP or Program Files. You can also clone the repository
   using its actual Git URL.
2. Double-click **Setup Clear Leaf.cmd**, keeping its terminal open. It checks
   the required standard Python 3.13 x64, Ollama runtime and Tesseract OCR.
   Missing tools are installed using Windows Package Manager (`winget`), which
   downloads publisher installers and verifies their package checksums. Complete
   any license, installer or Windows permission prompts. In Tesseract's installer,
   keep English (`eng`) data selected; orientation (`osd`) data is recommended.
   Existing working tools are reused. No generic Qwen model is pulled.
   Setup then verifies the source files, creates `.venv`, installs pinned app dependencies from PyPI,
   installs the checksum-pinned OCR assets, and checks imports, OCR loading,
   intake guidance and a fictional rules-only example.
3. Setup downloads the finished model from
   [TimeSeriesDave/clearleaf-qwen3-1.7b-referral-GGUF](https://huggingface.co/TimeSeriesDave/clearleaf-qwen3-1.7b-referral-GGUF),
   file `clearleaf-1.7b-Q8_0.gguf` at the verified repository revision
   pinned in `model-lock.json`. Progress is printed during the transfer.
   The downloader resumes a partial transfer when supported by the server.
4. It verifies the exact file size and SHA-256:
   `fae5c9860d7e20c2493b8647e978c46b84f6640e2c0e10a08a553572c2aac0bf`.
   Only verified bytes are installed. The tested template, settings and
   model tag `clearleaf-qwen3-1.7b:q8` are installed with it.

The completed Clear Leaf model is configured automatically. Setup does not
start or stop your ordinary Ollama service.

The GitHub folder contains the setup scripts, not copies of third-party installers.
Internet is required. If `winget` is unavailable, install/update **App Installer**
from Microsoft Store, or install the three tools using the links above and rerun
setup. Managed PCs may require your IT administrator to install them. An installer
failure stops setup with an error; rerunning setup checks what is already installed.
Tesseract with missing English data needs its installation modified before retrying.

To check prerequisites without installing anything, open PowerShell in this folder:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/prerequisites.ps1 -CheckOnly
```

To supply a Python executable explicitly, open PowerShell in this folder:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/setup.ps1 -Python 'C:\path\to\Python313\python.exe'
```

## Launch and review

Double-click **Launch Clear Leaf.cmd**. It verifies the local model, starts an
isolated Ollama service on `127.0.0.1:11435` and launches Streamlit at
`http://127.0.0.1:8501`. Ordinary Ollama on port 11434 remains separate. An existing
service on 11435 can be reused only if its model digest matches exactly.

Upload `examples/quickstart/referral.txt`. It intentionally lacks most details, so
missing-information checks are expected. Under *Local setup and diagnostics* the
model should be **Clear Leaf Qwen3 1.7B (tuned)**, with thinking off. Verify all
results against the displayed source evidence. Use fictional documents.

To add several files at once, the app asks whether they are for one patient or
for different patients before it reads anything. See
[docs/WORKBENCH.md](docs/WORKBENCH.md).

Scanned PDFs/images use the included, checksum-pinned RapidOCR assets with
independent Tesseract checks. Setup copies these assets into `vendor/rapidocr`;
the launcher selects automatic OCR and enables intake-v2 guidance. Printed English
is the documented input scope. Keep the launch terminal open. Press Ctrl+C to stop
it; the launcher stops only the model service it started.

## Retry and recovery

- **Model download / HTTP 404:** the file at the pinned Hugging Face revision
  could not be found. Check the model repository link and retry setup.
  See VALIDATION.md for the verified download details.
- **Interrupted transfer:** run setup again. The `.partial` file is retained for
  resume. A server that does not support resume restarts the transfer safely.
- **Checksum mismatch:** setup deletes the bad download and stops. Run setup again
  to download a fresh copy. Do not bypass the check.
- **OCR missing:** install Tesseract and its English data, or set `TESSERACT_CMD`.
- **OCR assets missing or damaged:** rerun setup, or run
  `.venv\Scripts\python.exe -B scripts/install_ocr.py` from an intact source copy.
- **Port occupied:** close the other app on 8501. A different model on 11435 must
  be stopped before launching; no existing service is forcibly replaced.
- **Repair download only:** after app installation, run
  `.venv\Scripts\python.exe -B scripts/download_model.py`.
- Referrals, originals and recovery drafts live in `data`. Close the app before
  backup: `.venv\Scripts\python.exe scripts/backup.py backup data backups/demo.zip`.
- The launcher keeps model requests on this computer and disables Streamlit usage
  telemetry. The app does not send referral documents or results to the project
  author. Files in cloud-synced folders remain subject to that service's sync.
- First-install source verification expects unmodified files. Preserve an original
  download before changing code or office settings.

## Developer checks

Run `.venv\Scripts\python.exe -m pytest -q` for the synthetic tests.
Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tests/test_prerequisites.ps1`
for the prerequisite install/check tests (installations are mocked).
These do not establish clinical accuracy.

Publish source using PUBLISH.md. Do not upload your installed environment,
`vendor/models`, `data`, backups or secrets. `.gitignore` excludes these paths.
