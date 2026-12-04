"""Verify and install the downloaded Clear Leaf model in its local Ollama store."""
import hashlib
import json
import os
from pathlib import Path
import shutil


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(path, expected):
    if not Path(path).is_file() or digest(path) != expected:
        raise ValueError(f'Missing or changed file: {path}')



def install_model(root, gguf, lock):
    """Use the original manifest/template so the app recognizes the exact tuned model."""
    verify(gguf, lock['model_sha256'])
    verify(root / 'model/manifest.json', lock['manifest_sha256'])
    manifest = json.loads((root / 'model/manifest.json').read_text(encoding='utf-8'))
    store = root / 'vendor/models'
    for layer in [manifest['config'], *manifest['layers']]:
        name = layer['digest'].replace(':', '-')
        destination = store / 'blobs' / name
        expected = layer['digest'].split(':', 1)[1]
        source = gguf if layer['mediaType'] == 'application/vnd.ollama.image.model' else root / 'model/blobs' / name
        verify(source, expected)
        if destination.exists():
            verify(destination, expected)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + '.partial')
        if source == gguf:
            try:
                os.link(source, temporary)  # Same-volume hard link avoids a second copy of the model.
            except OSError:
                shutil.copyfile(source, temporary)
        else:
            shutil.copyfile(source, temporary)
        verify(temporary, expected)
        temporary.replace(destination)
    destination = store / 'manifests/registry.ollama.ai/library' / lock['model_tag'].replace(':', '/')
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        verify(destination, lock['manifest_sha256'])
    else:
        temporary = destination.with_name(destination.name + '.partial')
        shutil.copyfile(root / 'model/manifest.json', temporary)
        temporary.replace(destination)

