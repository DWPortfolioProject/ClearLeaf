# Current pilot package

There is no prepared offline package for the current model (`clearleaf-qwen3-1.7b:q8`) yet. The earlier packages held a Qwen3 8B model and were removed on 3 December 2026; see [the model change](MODEL_CHANGE_8B_TO_1.7B.md). Build a new one with the command below.

# Offline installation and verification

Normal app processing needs no internet. Initial model, Python, OCR, and dependency downloads do.

## Transfer package

`scripts/build_offline_bundle.py` prepares a folder containing the runtime source, pinned wheelhouse, Python 3.13.9 x64 installer, local Tesseract engine and English data, Ollama runtime, and the selected model's manifest and blobs (default `clearleaf-qwen3-1.7b:q8`). It includes dependency notices and SHA-256 checksums. It does not copy office data, other installed models, or benchmark answer keys.

Example preparation command on this PC:

```powershell
.venv\Scripts\python.exe scripts/build_offline_bundle.py --ollama-dir "$env:LOCALAPPDATA\Programs\Ollama" --models-dir "$env:USERPROFILE\.ollama\models" --python-installer work\python-3.13.9-amd64.exe
```

On a disconnected Windows x64 destination:

1. Copy the entire package folder from trusted removable storage.
2. Install its Python 3.13.9 x64 runtime for the current user (or use an existing compatible Python). The installer is supplied; the app does not silently install it.
3. Run `python scripts/verify_bundle.py` to verify the transfer.
4. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup.ps1 -Offline`.
5. Double-click `Launch Clear Leaf.cmd`. The launcher points Ollama at the bundled model folder when present. If another Ollama server is already running, quit that service first so the bundled configuration can take effect.
6. Open http://127.0.0.1:8501 and check local setup.

Use Windows x64 with Python 3.13 because wheels are platform-specific. Keep all model and dependency licenses. The folder is large because it contains real model weights and inference libraries. It is a portable application folder plus Python installation, not a signed enterprise installer.

## Acceptance checklist

- Disconnect Wi-Fi/Ethernet and restart the computer.
- Launch the app and process the complete example with the local model.
- Process independently authored PNG and scanned PDF examples.
- Save a review, close/reopen the app, and confirm persistence.
- Attach a follow-up; confirm the old approval is cleared.
- Stop Ollama and verify a useful recoverable error, then restart it and retry.
- Back up and restore into a new data directory.

Automated tests block external socket connections for the local inference test and all sockets for deterministic processing. They do not substitute for physically disconnecting and restarting a second Windows PC. A completed automated test must not be described as a completed physical offline restart test.

## Troubleshooting

- Model unavailable: start Ollama; ensure `clearleaf-qwen3-1.7b:q8` appears in its local inventory. Do not download it during disconnected operation.
- OCR missing: `vendor/tesseract/tesseract.exe` and `vendor/tesseract/tessdata/eng.traineddata` must exist. `TESSERACT_CMD` can select another installation.
- Slow inference: the app asks the local model service to unload other models before processing and warns when its model is not fully on the graphics card; close other programs using the graphics card and use one processing job at a time. The rules now read most labelled details without the model, and "Rules only, no AI" (Local setup and diagnostics) needs no graphics card. See [rules first, AI second](RULES_FIRST_20261202.md). The application never silently selects a cloud model.
- Bad scan: inspect extracted source text, then supply a clearer copy or a staff transcription. Handwriting is outside this demo.
- Storage issue: keep at least 1GB free for intake; large offline bundles need substantially more space.
