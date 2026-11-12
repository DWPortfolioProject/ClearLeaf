# Clear Leaf

A local referral-review workbench built around a fine-tuned Qwen3 8B model.
It extracts source-backed information, checks administrative completeness and
prepares editable summaries for staff review. All bundled examples are fictional.

**Start with [INSTALL.md](INSTALL.md). Windows x64 is the supported setup path.**

1. Download this repository using **Code → Download ZIP**, then extract it to a writable folder.
2. Double-click **Setup Clear Leaf.cmd**. It checks Python 3.13 x64, Ollama and
   Tesseract, and uses Windows Package Manager to install missing tools. Complete
   any installer prompts; include English data in Tesseract. Manual installation
   links are in [INSTALL.md](INSTALL.md).
3. Setup then installs app dependencies and downloads
   the finished **5.03 GB tuned Q4 model** from
   [TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4](https://huggingface.co/TimeSeriesDave/ClearLeaf-Qwen3-8B-Q4).
   It verifies the exact release checksum and installs the original model template.
4. Double-click **Launch Clear Leaf.cmd**. Open `http://127.0.0.1:8501` and upload
   `examples/quickstart/referral.txt`.

Plan for **20 GB free storage**, plus referral documents and backups.
**16 GB RAM is a provisional recommendation, not a tested minimum.** GPU
acceleration is optional; minimum-spec and CPU-only throughput are not established.

Setup downloads the finished model once from Hugging Face and verifies it.
After setup, Clear Leaf processes documents locally without a paid model API.
Interrupted downloads can resume when setup is run again.

## Included

- Current Clear Leaf app with OCR orientation/extraction fixes and local draft recovery.
- Direct Q4 downloader with fixed file size, SHA-256 verification and safe installation.
- Original tested model template, parameters and upstream license notices.
- Synthetic examples, focused tests and historical results.

See [MODEL_CARD.md](MODEL_CARD.md) for measured limits,
[VALIDATION.md](VALIDATION.md) for installation verification, and
[docs/WORKBENCH.md](docs/WORKBENCH.md) for the review workflow.

## Scope and licensing

This is an experimental synthetic-data demonstration. Staff must verify output
against its source. It is not clinically validated and does not autonomously
diagnose, triage, send referrals or verify payer coverage.

Original application code uses **PolyForm Noncommercial 1.0.0** in LICENSE.
Clear Leaf tuning contributions are offered under **CC BY-NC 4.0**, to the extent
the project owns applicable rights. Read [MODEL_TERMS.md](MODEL_TERMS.md) and
[LICENSING.md](LICENSING.md). Upstream Qwen material retains Apache-2.0 and other
components retain their own licenses. This is noncommercial/source-available,
not OSI open source.
