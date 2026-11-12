"""Verify the published source payload, excluding generated runtime files."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
manifest = json.loads((root / 'SOURCE_SHA256SUMS.json').read_text(encoding='utf-8'))
for name, expected in manifest.items():
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise SystemExit('Missing or unsafe source file: ' + name)
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
            raise SystemExit('Changed source file: ' + name)
print(f'PASS: verified {len(manifest)} published source files.')
