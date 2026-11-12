# Optional developer reconstruction

Normal users follow INSTALL.md to download the finished tuned Q4 model. These
steps are only for developers who want to reconstruct it from the included
checkpoint-50 adapter. Reconstruction requires Windows x64, Python 3.12 x64,
32 GB installed RAM and 70 GiB free disk space. This is not training.

From this repository folder in PowerShell:

```powershell
py -3.12 -m venv .modelenv
.modelenv\Scripts\python.exe -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
.modelenv\Scripts\python.exe -m pip install -r requirements-build-lock.txt
.modelenv\Scripts\python.exe -m pip check
.modelenv\Scripts\python.exe -B scripts/build_model.py
```

Stop if any command fails. The builder downloads the pinned original Qwen3-8B
revision (about 16.4 GB), verifies the base and adapter, merges on CPU, exports F16
and quantizes Q4_K_M. It requires the final weight hash to match the tested release.
It does not start, stop or import into your ordinary Ollama service.

Build logs and verified stage markers are under `.model-build`. Completed stages
are reused after checking their hashes. If a stage was interrupted, inspect its
log and move only its named incomplete output aside before retrying. The optional
`--base-path` argument reuses an existing exact base directory after verification.

Install application dependencies using Setup Clear Leaf.cmd after a successful
reconstruction; the downloader will recognize the verified model already installed.
Read MODEL_TERMS.md for noncommercial terms on the tuning contributions and the
separate upstream Apache license. Rebuilding does not grant additional model rights.
