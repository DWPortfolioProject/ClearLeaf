"""Small boundary tests for the download/build installer; no model downloads."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import zipfile

import pytest

spec = importlib.util.spec_from_file_location('clearleaf_build', Path(__file__).resolve().parents[1] / 'scripts/build_model.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def test_download_validates_before_promoting_and_reuses_cache(tmp_path, monkeypatch):
    payload = b'verified archive'
    calls = []
    def fetch(*args, **kwargs):
        calls.append(args)
        return io.BytesIO(payload)
    monkeypatch.setattr(build.urllib.request, 'urlopen', fetch)
    destination = tmp_path / 'tool.zip'
    expected = hashlib.sha256(payload).hexdigest()
    build.download('https://example.invalid/tool', destination, expected)
    build.download('https://example.invalid/tool', destination, expected)
    assert destination.read_bytes() == payload and len(calls) == 1
    destination.write_bytes(b'changed')
    with pytest.raises(ValueError):
        build.download('https://example.invalid/tool', destination, expected)


def test_download_never_promotes_bad_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(build.urllib.request, 'urlopen', lambda *a, **kw: io.BytesIO(b'bad'))
    destination = tmp_path / 'tool.zip'
    with pytest.raises(ValueError):
        build.download('https://example.invalid/tool', destination, '0' * 64)
    assert not destination.exists()


@pytest.mark.parametrize('name', ['../escaped.txt', '/absolute.txt', '..\\escaped.txt'])
def test_zip_rejects_paths_outside_destination(tmp_path, name):
    archive = tmp_path / 'tool.zip'
    with zipfile.ZipFile(archive, 'w') as zipped:
        zipped.writestr(name, b'bad')
    with pytest.raises(ValueError):
        build.extract_zip(archive, tmp_path / 'unpacked')
    assert not (tmp_path / 'escaped.txt').exists()


def test_stage_reuses_verified_output_and_rejects_changed_output(tmp_path):
    output = tmp_path / 'merged'
    calls = []
    def action():
        calls.append(1)
        output.mkdir()
        (output / 'weight').write_bytes(b'weight')
    build.stage(tmp_path, 'merge', action, [output])
    build.stage(tmp_path, 'merge', action, [output])
    assert len(calls) == 1
    (output / 'weight').write_bytes(b'changed')
    with pytest.raises(ValueError):
        build.stage(tmp_path, 'merge', action, [output])


def test_stage_does_not_overwrite_partial_work(tmp_path):
    output = tmp_path / 'merged'
    output.mkdir()
    with pytest.raises(ValueError, match='Incomplete'):
        build.stage(tmp_path, 'merge', lambda: pytest.fail('must not run'), [output])


def test_model_store_requires_exact_weights_and_preserves_other_models(tmp_path):
    root = tmp_path
    (root / 'model/blobs').mkdir(parents=True)
    weight = root / 'weight.gguf'
    weight.write_bytes(b'model')
    weight_hash = build.digest(weight)
    config = b'config'
    config_hash = hashlib.sha256(config).hexdigest()
    (root / 'model/blobs' / ('sha256-' + config_hash)).write_bytes(config)
    manifest = {'config': {'mediaType': 'config', 'digest': 'sha256:' + config_hash},
                'layers': [{'mediaType': 'application/vnd.ollama.image.model', 'digest': 'sha256:' + weight_hash}]}
    manifest_file = root / 'model/manifest.json'
    manifest_file.write_text(json.dumps(manifest))
    lock = {'model_sha256': weight_hash, 'manifest_sha256': build.digest(manifest_file)}
    sentinel = root / 'vendor/models/blobs/another-model'
    sentinel.parent.mkdir(parents=True)
    sentinel.write_bytes(b'keep')
    build.install_model(root, weight, lock)
    build.install_model(root, weight, lock)
    assert sentinel.read_bytes() == b'keep'
    assert (root / 'vendor/models/blobs' / ('sha256-' + weight_hash)).read_bytes() == b'model'
    weight.write_bytes(b'bad')
    with pytest.raises(ValueError):
        build.install_model(root, weight, lock)


def test_published_adapter_and_base_are_pinned():
    root = Path(__file__).resolve().parents[1]
    lock = json.loads((root / 'model-lock.json').read_text())
    config = json.loads((root / 'adapter/adapter_config.json').read_text())
    assert config['base_model_name_or_path'] == lock['base_repo'] == 'Qwen/Qwen3-8B'
    assert config['revision'] == lock['base_revision'] and len(lock['base_revision']) == 40
    build.verify(root / 'adapter/adapter_model.safetensors', lock['adapter_sha256'])
    build.verify(root / 'adapter/adapter_config.json', lock['adapter_config_sha256'])
