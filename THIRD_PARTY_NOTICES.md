# Third-party notices

Original Clear Leaf code uses PolyForm Noncommercial 1.0.0. Third-party material
retains its own terms; see LICENSING.md and the preserved dependency-notices folder.

- Clear Leaf tuning contributions: CC BY-NC 4.0, MODEL_TERMS.md and MODEL_NONCOMMERCIAL_LICENSE.txt, to the extent the project owns applicable rights.
- Upstream Qwen3-8B material: Apache-2.0, MODEL_LICENSE.txt and adapter/LICENSE.
- llama.cpp conversion source: MIT, tools/llama.cpp/LICENSE. The included converter,
  conversion modules and GGUF Python package are unmodified files from commit
  `940a30ee3b5593e1a66fe0aadc3b731989022552`. Their hashes are in model-lock.json.
- Only the optional developer builder downloads the official llama.cpp b12255 Windows CPU quantizer archive and
  verifies SHA-256. Preserve its included notices if redistributing it.
- Ollama is installed separately: MIT, dependency-notices/OLLAMA_LICENSE and
  https://github.com/ollama/ollama/blob/main/LICENSE.
- Python, PyTorch, Transformers, PEFT, Hugging Face Hub, Streamlit, Pydantic,
  Requests, Pillow, pypdf, PDFium/pypdfium2, pytesseract, python-docx, psutil,
  RapidOCR, ONNX Runtime and other packages retain their upstream licenses.
  App dependency notices are preserved under dependency-notices; installed
  distributions also provide their metadata/licenses.
- Tesseract is installed separately; its engine and English/orientation data
  retain their upstream Apache-2.0 terms and installation notices.

This source distribution does not bundle Python, Ollama, Tesseract binaries,
GPU runtime DLLs, offline wheels or original/merged Qwen weights. Downloads made
by setup are ignored by Git. Do not apply the app's noncommercial license to
independently licensed dependencies.
