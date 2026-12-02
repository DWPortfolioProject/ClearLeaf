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
- Plan for **20 GB free disk space**, plus documents/backups. The model download
  is 5,027,783,680 bytes, about 5.03 GB. It is stored directly in the project's
  Ollama model store, without retaining an extra downloaded model copy.
- **16 GB RAM is a planning estimate; this amount has not been validated.** A GPU
  is optional; recorded GPU experiments used an RTX 4070 Laptop GPU with 8 GB VRAM.
  CPU-only processing speed and minimum CPU requirements have not been measured.
  The app reads with written rules first, which need no GPU; "Rules only, no AI"
  (Local setup and diagnostics) processes referrals without the model. See
  [rules first, AI second](docs/RULES_FIRST_20261202.md).
- Internet for package installation and the finished-model download. There is no
  paid model API or training requirement.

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
   intake guidance and a fictional baseline example.
3. Setup downloads the finished model from
   [TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4](https://huggingface.co/TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4),
   file `ClearLeaf-Qwen3-8B-Q4_K_M.gguf` at the verified repository revision
   pinned in `model-lock.json`. Progress is printed during the transfer.
   The downloader resumes a partial transfer when supported by the server.
4. It verifies the exact file size and SHA-256:
   `8b004a8e3ac4f27d3ddb27a7682ef4c1c742d54848b4b3164f73bd66e8551cde`.
   Only verified bytes are installed. The original tested template, settings and
   model tag `referral-refinement-v2:q4` are preserved.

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
missing-information checks are expected. The model should be **Revised QLoRA Qwen3
8B**, with thinking off. Verify all results against the displayed source evidence.
The app uses a 4,096-token output allowance, smaller source sections and bounded
automatic splitting. Exhausted recovery or incomplete coverage still fails
explicitly. Use fictional documents.

Scanned PDFs/images use the included, checksum-pinned RapidOCR assets with
independent Tesseract checks. Setup copies these assets into `vendor/rapidocr`;
the launcher selects automatic OCR and enables intake-v2 guidance. Printed English
is the documented input scope. Keep the launch terminal open. Press Ctrl+C to stop
it; the launcher stops only the model service it started.

Existing saved reviews stay readable. Explicitly reprocess their originals before
saving a current assessment; changing date order cannot refresh old extraction.
Back up existing `data` and office policy before replacing an installed version.

## Retry and recovery

- **Model download / HTTP 404:** the file at the pinned Hugging Face revision
  could not be found. Check the model repository link and retry setup.
  See VALIDATION.md for the verified download details.
- **Interrupted transfer:** run setup again. The `.partial` file is retained for
  resume. A server that does not support resume restarts the transfer safely.
- **Checksum mismatch:** setup stops. Move the named partial file aside and retry
  from the published source. Do not bypass the check.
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

Run `.venv\Scripts\python.exe -m pytest -q` for the focused synthetic tests.
Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tests/test_prerequisites.ps1`
for the prerequisite install/check tests (installations are mocked).
These do not establish clinical accuracy.

Publish source using PUBLISH.md. Do not upload your installed environment,
`vendor/models`, `data`, backups or secrets. `.gitignore` excludes these paths.
