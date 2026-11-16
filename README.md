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
**16 GB RAM is a planning estimate; this amount has not been validated.** A GPU is
optional, but CPU-only processing speed and minimum hardware requirements have not
been measured.

Setup downloads the finished model once from Hugging Face and verifies it.
After setup, Clear Leaf processes documents locally without a paid model API.
Interrupted downloads can resume when setup is run again.

## Latest measured results

On the same 25 synthetic referral PDFs, OCR and extraction fixes increased facts
recovered from **713 to 839 of 876**, precision from **97.0% to 98.9%**, and recall
from **81.4% to 95.8%**. Documents completing processing increased from **23 to 25
of 25**. Both runs used the same tuned model; the gains came from app processing
changes. These documents were reused to develop and check the fixes.

The updated run still returned **nine extra or incorrect values and missed 37
reference facts**. Scores cover 40 reference-backed fields, while the app supports
66 fields. See [MODEL_CARD.md](MODEL_CARD.md) for metric definitions, scan results,
timing and the saved evidence. These are development results, not clinical validation.

## Included

- Current Clear Leaf app with OCR orientation/extraction fixes and local draft recovery.
- Direct Q4 downloader that checks file size and SHA-256 before installing the model.
- Original tested model template, parameters and upstream license notices.
- Fictional examples, focused tests, the 25-PDF comparison and older model studies.

See [MODEL_CARD.md](MODEL_CARD.md) for results and measured limits,
[VALIDATION.md](VALIDATION.md) for installation verification, and
[docs/WORKBENCH.md](docs/WORKBENCH.md) for the review workflow.

## Scope and licensing

This is an experimental synthetic-data demonstration. Staff must verify output
against its source. It is not clinically validated and does not autonomously
diagnose, triage, send referrals or verify payer coverage.

With the supplied launcher, referral documents, extracted results and review
history are stored in the local `data` folder. Model requests stay on the same
computer; the app has no endpoint for sending referral data to the project author.
Streamlit usage telemetry is disabled. A cloud-synced folder such as OneDrive can
still copy local files through that separate service.

Original application code uses **PolyForm Noncommercial 1.0.0** in LICENSE.
Clear Leaf tuning contributions are offered under **CC BY-NC 4.0**, to the extent
the project owns applicable rights. Read [MODEL_TERMS.md](MODEL_TERMS.md) and
[LICENSING.md](LICENSING.md). Upstream Qwen material retains Apache-2.0 and other
components retain their own licenses. This is noncommercial/source-available,
not OSI open source.
