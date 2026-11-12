# Install Clear Leaf from GitHub

## Requirements for normal installation

- Windows 10/11 x64 and a desktop browser; the UI targets 1280×900 or larger.
- Python 3.13 x64, standard build, from [python.org](https://www.python.org/downloads/windows/).
  Include the Python launcher. Python 3.12 and PyTorch are not needed.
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
- **16 GB RAM recommended provisionally.** A minimum has not been verified. A GPU
  is optional; recorded GPU experiments used an RTX 4070 Laptop GPU with 8 GB VRAM.
  CPU-only inference throughput and minimum CPU specifications are not certified.
- Internet for package installation and the finished-model download. There is no
  paid model API or training requirement.

The 32 GB RAM / 70 GiB reconstruction requirements apply only to optional BUILD.md.

## Download and install

1. Download the GitHub repository using **Code → Download ZIP**, then extract the
   whole folder to a writable location such as Documents. Do not run inside a ZIP
   or Program Files. You can also clone the repository using its actual Git URL.
2. Double-click **Setup Clear Leaf.cmd**, keeping its terminal open. It verifies
   the source files, creates `.venv`, installs pinned app dependencies from PyPI,
   and checks imports, OCR loading and a fictional baseline example.
3. Setup downloads the finished model from
   [TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4](https://huggingface.co/TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4),
   file `ClearLeaf-Qwen3-8B-Q4_K_M.gguf` at the verified repository revision
   pinned in `model-lock.json`. Progress is printed during the transfer.
   The downloader resumes a partial transfer when supported by the server.
4. It verifies the exact file size and SHA-256:
   `8b004a8e3ac4f27d3ddb27a7682ef4c1c742d54848b4b3164f73bd66e8551cde`.
   Only verified bytes are installed. The original tested template, settings and
   model tag `referral-refinement-v2:q4` are preserved.

No original base weights, merge tools or quantizer are downloaded during normal
setup. The optional adapter and builder in the source repository are not run.
Setup does not start or stop your ordinary Ollama service.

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
Larger inputs may still fail validation or output limits. Use fictional documents.

Scanned PDFs/images require Tesseract. The launcher selects that engine; optional
RapidOCR model files are not bundled in this source distribution. Printed English
is the documented input scope. Keep the launch terminal open. Press Ctrl+C to stop
it; the launcher stops only the model service it started.

## Retry and recovery

- **Upload unavailable / HTTP 404:** the public Hugging Face file may not yet be
  uploaded or may have moved. Wait for publication and retry. Setup will not
  substitute an untuned model. See VALIDATION.md for the current check status.
- **Interrupted transfer:** run setup again. The `.partial` file is retained for
  resume. A server that does not support resume restarts the transfer safely.
- **Checksum mismatch:** setup stops. Move the named partial file aside and retry
  from the published source. Do not bypass the check or use generic `qwen3:8b`.
- **OCR missing:** install Tesseract and its English data, or set `TESSERACT_CMD`.
- **Port occupied:** close the other app on 8501. A different model on 11435 must
  be stopped before launching; no existing service is forcibly replaced.
- **Repair download only:** after app installation, run
  `.venv\Scripts\python.exe -B scripts/download_model.py`.
- Referrals, originals and recovery drafts live in `data`. Close the app before
  backup: `.venv\Scripts\python.exe scripts/backup.py backup data backups/demo.zip`.
- First-install source verification expects unmodified files. Preserve an original
  download before changing code or office settings.

## Developer checks

Run `.venv\Scripts\python.exe -m pytest -q` for the focused synthetic tests.
These do not establish clinical accuracy. Optional model reconstruction is in
BUILD.md and uses a separate environment; it is not required to use Clear Leaf.

Publish source using PUBLISH.md. Do not upload your installed environment,
`vendor/models`, `data`, backups or secrets. `.gitignore` excludes these paths.
