"""Verify the installed model without loading it or starting a service."""
import json
from pathlib import Path
from model_store import verify

root = Path(__file__).resolve().parents[1]
lock = json.loads((root / 'model-lock.json').read_text(encoding='utf-8'))
manifest_path = root / 'vendor/models/manifests/registry.ollama.ai/library/referral-refinement-v2/q4'
verify(manifest_path, lock['manifest_sha256'])
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
for layer in [manifest['config'], *manifest['layers']]:
    verify(root / 'vendor/models/blobs' / layer['digest'].replace(':', '-'), layer['digest'].split(':', 1)[1])
print('PASS: exact Clear Leaf tuned Q4 model and template verified.')
