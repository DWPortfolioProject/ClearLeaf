"""Download the pinned Qwen base, apply the saved adapter, and reproduce the release.

No training, paid API, or model service is used during the build.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(path, expected):
    if not Path(path).is_file() or digest(path) != expected:
        raise ValueError(f'Missing or changed file: {path}')


def download(url, destination, expected):
    destination = Path(destination)
    if destination.exists():
        verify(destination, expected)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + '.partial')
    request = urllib.request.Request(url, headers={'User-Agent': 'ClearLeaf-model-setup'})
    with urllib.request.urlopen(request, timeout=60) as response, temporary.open('wb') as out:
        shutil.copyfileobj(response, out, length=1024 * 1024)
    verify(temporary, expected)
    temporary.replace(destination)


def extract_zip(archive, target):
    target = Path(target).resolve()
    with zipfile.ZipFile(archive) as zipped:
        for item in zipped.infolist():
            path = (target / item.filename).resolve()
            if not path.is_relative_to(target) or item.filename.startswith(('/', '\\')):
                raise ValueError('Unsafe archive member')
            if (item.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Archive links are not supported')
        zipped.extractall(target)


def run(command, log):
    print('Running ' + Path(str(command[0])).name + '; log: ' + str(log), flush=True)
    environment = os.environ.copy()
    environment.update(PYTHONUNBUFFERED='1', PYTHONDONTWRITEBYTECODE='1',
                       HF_HUB_DISABLE_TELEMETRY='1', DO_NOT_TRACK='1')
    started = time.monotonic()
    with log.open('w', encoding='utf-8') as stream:
        process = subprocess.Popen([str(x) for x in command], cwd=ROOT, env=environment,
                                   stdout=stream, stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    print(f'  Still working ({int(time.monotonic()-started)} seconds); see {log.name}', flush=True)
        except BaseException:
            process.terminate()
            process.wait()
            raise
    if process.returncode:
        raise RuntimeError(f'Build step failed ({process.returncode}). Read {log}')


def stage(folder, name, action, outputs):
    """Only reuse complete stages whose output hashes still match."""
    marker = folder / (name + '-complete.json')
    if marker.exists():
        saved = json.loads(marker.read_text(encoding='utf-8'))
        for relative, expected in saved.items():
            verify(folder / relative, expected)
        print('Reusing verified stage: ' + name, flush=True)
        return
    if any(path.exists() for path in outputs):
        raise ValueError(f'Incomplete {name} stage. Move its output aside before retrying: {outputs}')
    action()
    files = []
    for path in outputs:
        files.extend(sorted(path.rglob('*')) if path.is_dir() else [path])
    hashes = {path.relative_to(folder).as_posix(): digest(path) for path in files if path.is_file()}
    if not hashes:
        raise ValueError('Build produced no files: ' + name)
    marker.write_text(json.dumps(hashes, indent=2) + '\n', encoding='utf-8')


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
                os.link(source, temporary)  # Same-volume hard link avoids a second 5 GB copy.
            except OSError:
                shutil.copyfile(source, temporary)
        else:
            shutil.copyfile(source, temporary)
        verify(temporary, expected)
        temporary.replace(destination)
    destination = store / 'manifests/registry.ollama.ai/library/referral-refinement-v2/q4'
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        verify(destination, lock['manifest_sha256'])
    else:
        temporary = destination.with_name('q4.partial')
        shutil.copyfile(root / 'model/manifest.json', temporary)
        temporary.replace(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-path', type=Path, help='Reuse a local copy of the exact pinned base; verified before use.')
    args = parser.parse_args()
    lock = json.loads((ROOT / 'model-lock.json').read_text(encoding='utf-8'))
    verify(ROOT / 'adapter/adapter_model.safetensors', lock['adapter_sha256'])
    verify(ROOT / 'adapter/adapter_config.json', lock['adapter_config_sha256'])
    for name, expected in lock['converter_files'].items():
        verify(ROOT / 'tools/llama.cpp' / name, expected)
    store_weight = ROOT / 'vendor/models/blobs' / ('sha256-' + lock['model_sha256'])
    if store_weight.exists():
        install_model(ROOT, store_weight, lock)
        print('Exact tuned model is already installed.', flush=True)
        return
    if sys.platform != 'win32' or sys.version_info[:2] != (3, 12):
        raise SystemExit('The tested model builder requires Windows x64 and Python 3.12.')
    import psutil
    if psutil.virtual_memory().total < 30 * 1024**3:
        raise SystemExit('The one-time CPU model build needs a PC with at least 32 GB installed RAM.')
    build = ROOT / '.model-build'
    build.mkdir(exist_ok=True)
    if shutil.disk_usage(build).free < (45 if args.base_path else 70) * 1024**3:
        raise SystemExit('Allow 70 GiB free for a first build (45 GiB when reusing a local base).')
    print('One-time model build: no training. Large downloads and CPU work follow.', flush=True)
    base = args.base_path.resolve() if args.base_path else build / 'base-hf'
    if not args.base_path:
        from huggingface_hub import hf_hub_download
        for name in lock['base_files']:
            print('Downloading/resuming pinned Qwen file: ' + name, flush=True)
            hf_hub_download(repo_id=lock['base_repo'], revision=lock['base_revision'],
                            filename=name, local_dir=base)
    print('Verifying all base-model files...', flush=True)
    for name, info in lock['base_files'].items():
        verify(base / name, info['sha256'])
    archive = build / 'llama-quantizer.zip'
    print('Downloading/verifying pinned CPU quantizer...', flush=True)
    download(lock['quantizer_url'], archive, lock['quantizer_sha256'])
    tools = build / 'quantizer'
    extract_zip(archive, tools)
    quantizers = list(tools.rglob('llama-quantize.exe'))
    if len(quantizers) != 1:
        raise ValueError('Expected exactly one quantizer in the pinned archive.')
    merged = build / 'merged-hf'
    stage(build, 'merge', lambda: run([sys.executable, '-B', ROOT / 'scripts/merge_adapter.py',
          '--base', base, '--adapter', ROOT / 'adapter', '--output', merged], build / 'merge.log'), [merged])
    f16 = build / 'merged-F16.gguf'
    stage(build, 'convert', lambda: run([sys.executable, '-B', ROOT / 'tools/llama.cpp/convert_hf_to_gguf.py',
          merged, '--outfile', f16, '--outtype', 'f16'], build / 'convert.log'), [f16])
    q4 = build / 'refined-Q4_K_M.gguf'
    stage(build, 'quantize', lambda: run([quantizers[0], f16, q4, 'Q4_K_M', '8'], build / 'quantize.log'), [q4])
    print('Verifying against the tested Clear Leaf model...', flush=True)
    install_model(ROOT, q4, lock)
    (build / 'build-result.json').write_text(json.dumps({'complete': True,
        'model_sha256': lock['model_sha256'], 'base_revision': lock['base_revision'],
        'adapter_sha256': lock['adapter_sha256']}, indent=2) + '\n', encoding='utf-8')
    print('PASS: exact tuned release model installed. Launch Clear Leaf.cmd is ready.', flush=True)


if __name__ == '__main__':
    main()
