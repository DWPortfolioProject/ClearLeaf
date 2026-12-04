# Third-party notices

Original Clear Leaf application code uses PolyForm Noncommercial 1.0.0. Clear Leaf
model tuning contributions are offered under CC BY-NC 4.0 to the extent the project
owns applicable rights; see MODEL_TERMS.md and MODEL_NONCOMMERCIAL_LICENSE.txt.

- Upstream Qwen3-1.7B material retains Apache-2.0 in QWEN_APACHE-2.0.txt and the original
  model license blob. Applicable upstream attribution and rights are preserved.
- Ollama is installed separately: MIT, dependency-notices/OLLAMA_LICENSE and
  https://github.com/ollama/ollama/blob/main/LICENSE.
- Python and the app dependencies (including Streamlit, Pydantic, Requests, Pillow,
  pypdf, PDFium/pypdfium2, pytesseract, python-docx, psutil, RapidOCR, ONNX Runtime
  and transitive packages) retain their respective licenses. App dependency notices
  are preserved under dependency-notices; installed distributions include metadata.
- Tesseract is installed separately; its engine and English/orientation data retain
  their upstream Apache-2.0 terms and installation notices.
- The OCR assets under `model/ocr` retain their RapidOCR/PaddleOCR attribution
  and Apache-2.0 terms. Exact asset checksums are in `model/ocr/models.json`;
  package license and model notices remain in `dependency-notices`. Setup copies
  only these verified local assets into the ignored `vendor/rapidocr` directory.
- The three checksum-pinned OCR models under `model/ocr` retain their upstream
  PaddleOCR/RapidOCR terms. See `model/ocr/NOTICE.txt` and the RapidOCR model
  attribution/license notice under `dependency-notices`. Setup copies these files
  locally; the app does not download OCR models while reviewing documents.

The application code and model-specific terms do not replace the licenses on
independently licensed upstream material. Preserve applicable notices when sharing.
