# Publish Clear Leaf source updates

The project repository is [DWPortfolioProject/ClearLeaf](https://github.com/DWPortfolioProject/ClearLeaf).
Work from its local checkout, which contains `.git`, `app.py` and `MODEL_CARD.md`.
The checkout folder can have any name. The `ClearLeaf-GitHub` folder in the
development workspace is a prepared source copy, not necessarily the Git checkout.
Do not publish the parent Referral Bot workspace or an installed ClearLeaf-Release
folder.

## Update an existing checkout

1. Review the changed files in GitHub Desktop. Keep `.venv`, `vendor`, `data`,
   backups and secrets out of the commit; `.gitignore` excludes runtime files.
2. Update only the `SOURCE_SHA256SUMS.json` entries for files intentionally changed.
   Each key is a path relative to the repository root and each value is that file's
   SHA-256. The manifest does not include itself. Do not accept unrelated checksum
   differences without reviewing those files.
3. Verify the full source manifest from the repository root:

   ```powershell
   python -B scripts/verify_source.py
   ```

   Use Python 3.13, or the project's `.venv\Scripts\python.exe` if installed.
   Resolve changed or missing file errors before publishing: setup runs this same
   check and will refuse a source package whose manifest is stale.
4. Run the checks appropriate to the changes. For documentation, confirm metric
   values against the saved research files and check local document links. For
   runtime or installer changes, run the tests listed in [INSTALL.md](INSTALL.md).
5. Review the final diff, commit with a description of the changes, then use
   **Push origin** in GitHub Desktop to publish the commit.

People downloading the updated repository can use **Code → Download ZIP** and
follow [INSTALL.md](INSTALL.md). The repository contains the app, setup scripts,
fictional examples, tests, research summaries and required notices.

## Model distribution

The model is hosted separately at
[TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4](https://huggingface.co/TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4).
Setup downloads the model at the revision pinned in `model-lock.json`.
The recorded anonymous download and checksum check are in
[VALIDATION.md](VALIDATION.md) and
[the download receipt](research/public-download-validation.json).

Documentation edits do not require replacing model weights or changing the pinned
model revision. Keep the upstream license and Clear Leaf tuning terms with the
hosted model. Preserve the app and dependency notices when distributing source.
The project uses noncommercial/source-available terms; see [LICENSING.md](LICENSING.md).

The updated source also includes about 32 MB of checksum-pinned OCR assets under
`model/ocr`. Keep these files, their manifest and notices in the source commit;
each file is below GitHub's ordinary per-file limit. Setup installs them locally
without OCR downloads. Continue to exclude generated `vendor`, referral storage,
environment files and the separately downloaded GGUF model. The parent workspace's
`ClearLeaf-GitHub-Source.zip` is a convenience archive of the prepared source.
