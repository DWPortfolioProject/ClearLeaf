# Publish this source repository

Use this folder, **ClearLeaf-GitHub**, as the repository root. Do not upload the
parent Referral Bot project or the installed ClearLeaf-Release folder.

The finished Q4 model and three documentation/license files are published at
https://huggingface.co/TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4. The anonymous full-model
download and checksum check passed. Setup is pinned to the verified repository
revision; see VALIDATION.md and research/public-download-validation.json.
Do not overwrite model weights to change licensing metadata. Keep the upstream
license and noncommercial terms alongside the hosted model.

1. Create an empty GitHub repository under your account, without an automatically
   generated README or license; this folder already includes both.
2. Add this folder using GitHub Desktop, or run the following commands from it.
   Replace `YOUR_REPOSITORY_URL` with the URL GitHub gives you:

```powershell
git init -b main
git add .
git status --short
git commit -m "Prepare Clear Leaf source and tuned-model setup"
git remote add origin YOUR_REPOSITORY_URL
git push -u origin main
```

Before committing, confirm that `.venv`, `.modelenv`, `.model-build`, `vendor`,
`data`, backups and secrets are absent from staged files. `.gitignore` covers
these runtime paths. Never force-add them. `SOURCE_SHA256SUMS.json` identifies
the reviewed source payload; its verifier rejects changed/missing payload files.

The 43.7 MB adapter is small enough for a normal Git commit; it does not need Git
LFS. GitHub's browser uploader has a 25 MiB per-file limit, so use GitHub Desktop
or Git for the initial upload. After publishing, testers can use GitHub's normal
Code → Download ZIP button to obtain it, then follow INSTALL.md.

Do not rename this noncommercial project "OSI open source". Preserve the app
license and separate model/dependency licenses. No upload is performed by setup.

GitHub limits: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github
