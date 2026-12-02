"""Check dependencies, OCR, and a synthetic baseline without starting a model service."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import streamlit
import pydantic
import pypdf
import pypdfium2
import docx
import rapidocr
import onnxruntime
from PIL import Image
from referral_bot.documents import tesseract_path
from referral_bot.extraction import Ollama, REFINED_MODEL
from referral_bot.service import add_upload, process
from referral_bot.storage import Store
from referral_bot.ocr import rapid_engine
from referral_bot.intake_bundle.scripts.validate_bundle import validate
from referral_bot.intake_bundle.instructions import guidance_enabled

client = Ollama(REFINED_MODEL)
assert client.thinking is False and client.num_predict == 4096 and client.chunk_chars == 2000
client.session.close()
bundle=validate()
assert guidance_enabled(), 'Set REFERRAL_INTAKE_GUIDANCE=intake-v2 for the supported default.'
rapid_engine()  # Load only explicit local paths after checksum verification.
ocr = tesseract_path()
if not ocr:
    raise SystemExit('Tesseract is missing. Install English data, or set TESSERACT_CMD. See INSTALL.md.')
subprocess.run([ocr, '--version'], check=True, capture_output=True)
languages = subprocess.run([ocr, '--list-langs'], check=True, capture_output=True, text=True).stdout.splitlines()
languages = {line.strip() for line in languages}
if 'eng' not in languages:
    raise SystemExit('Tesseract needs eng language data. See INSTALL.md.')
if 'osd' not in languages:
    print('Optional osd data is absent; the app uses its right-angle orientation fallback.')
with tempfile.TemporaryDirectory(prefix='clearleaf-install-') as folder:
    store = Store(folder)
    cid = store.new_case()
    for path in sorted((ROOT / 'examples/complete').glob('*.txt')):
        add_upload(store, cid, path.name, path.read_bytes())
    result = process(store, cid, 'baseline')
    assert result.facts.values.get('patient_name'), 'Synthetic extraction failed'
    store.save_draft(cid, result, {}, {}, 'Installation check', expected_revision=store.get(cid)['revision'])
print(json.dumps({'installation': 'PASS', 'model_tag': REFINED_MODEL, 'thinking': False,
                  'baseline': 'PASS', 'ocr_binary': 'PASS', 'rapidocr_models': 'PASS',
                  'bundle':bundle,'output_tokens':4096,'source_units':2000,
                  'model_inference': 'not run; launch the app to test'}))
