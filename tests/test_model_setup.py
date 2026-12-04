"""Downloaded-model installation integrity; no network or model loading."""
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import model_store as store


def test_model_store_requires_exact_weights_and_preserves_other_models(tmp_path):
    root = tmp_path
    (root / 'model/blobs').mkdir(parents=True)
    weight = root / 'weight.gguf'
    weight.write_bytes(b'model')
    weight_hash = store.digest(weight)
    config = b'config'
    config_hash = hashlib.sha256(config).hexdigest()
    (root / 'model/blobs' / ('sha256-' + config_hash)).write_bytes(config)
    manifest = {'config': {'mediaType': 'config', 'digest': 'sha256:' + config_hash},
                'layers': [{'mediaType': 'application/vnd.ollama.image.model', 'digest': 'sha256:' + weight_hash}]}
    manifest_file = root / 'model/manifest.json'
    manifest_file.write_text(json.dumps(manifest))
    lock = {'model_sha256': weight_hash, 'manifest_sha256': store.digest(manifest_file),
            'model_tag': 'synthetic-model:q8'}
    sentinel = root / 'vendor/models/blobs/another-model'
    sentinel.parent.mkdir(parents=True)
    sentinel.write_bytes(b'keep')
    store.install_model(root, weight, lock)
    store.install_model(root, weight, lock)
    assert sentinel.read_bytes() == b'keep'
    assert (root / 'vendor/models/blobs' / ('sha256-' + weight_hash)).read_bytes() == b'model'
    assert (root / 'vendor/models/manifests/registry.ollama.ai/library/synthetic-model/q8').is_file()
    weight.write_bytes(b'bad')
    with pytest.raises(ValueError):
        store.install_model(root, weight, lock)

