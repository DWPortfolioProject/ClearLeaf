"""Download the finished Clear Leaf model; no base download or training tools."""
import json
from pathlib import Path
import re
import shutil
import time
import urllib.error
import urllib.request

from model_store import install_model, verify

ROOT = Path(__file__).resolve().parents[1]


def download_weights(url, destination, expected, size):
    destination = Path(destination)
    if destination.exists():
        verify(destination, expected)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + '.partial')
    offset = partial.stat().st_size if partial.exists() else 0
    if offset > size:
        raise ValueError(f'Oversized partial download. Move it aside before retrying: {partial}')
    if offset == size:
        verify_or_discard(partial, expected)
        partial.replace(destination)
        return
    if shutil.disk_usage(destination.parent).free < size - offset + 1024**3:
        raise ValueError(f'Not enough free disk space for the model download (about {size / 1e9:.1f} GB plus 1 GB working room).')
    headers = {'User-Agent': 'ClearLeaf-model-setup'}
    if offset:
        headers['Range'] = f'bytes={offset}-'
    try:
        response = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f'Model download returned HTTP {error.code}. The Hugging Face upload may still be unfinished or unavailable. No model was substituted.') from error
    with response:
        if response.status == 206:
            match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
            if not match or int(match[1]) != offset or int(match[3]) != size or int(match[2]) != size - 1:
                raise ValueError('Unexpected download range; refusing to combine different model data.')
        elif response.status == 200:
            offset = 0  # Servers that ignore Range must restart rather than append.
        else:
            raise ValueError(f'Unexpected model download status: {response.status}')
        done = offset
        last = time.monotonic()
        print(f'Downloading tuned model: {done / size:.0%} of {size / 1e9:.2f} GB', flush=True)
        with partial.open('ab' if offset else 'wb') as stream:
            while block := response.read(4 * 1024**2):
                if done + len(block) > size:
                    raise ValueError('Download exceeds the expected model size.')
                stream.write(block)
                done += len(block)
                if time.monotonic() - last >= 10:
                    print(f'  {done / size:.0%} ({done / 1e9:.2f}/{size / 1e9:.2f} GB)', flush=True)
                    last = time.monotonic()
        if done != size:
            raise ValueError(f'Download interrupted at {done}/{size} bytes. Run setup again to resume.')
    print('Download complete. Verifying SHA-256...', flush=True)
    verify_or_discard(partial, expected)
    partial.replace(destination)


def verify_or_discard(partial, expected):
    """A full-size download with the wrong checksum can never resume; remove it so a rerun starts fresh."""
    try:
        verify(partial, expected)
    except ValueError:
        partial.unlink(missing_ok=True)
        raise ValueError('The downloaded model failed its SHA-256 check (corrupted or changed) and was deleted. '
                         'Run setup again to download a fresh copy. No model was installed.') from None


def main():
    lock = json.loads((ROOT / 'model-lock.json').read_text(encoding='utf-8'))
    weight = ROOT / 'vendor/models/blobs' / ('sha256-' + lock['model_sha256'])
    download_weights(lock['download_url'], weight, lock['model_sha256'], lock['model_bytes'])
    install_model(ROOT, weight, lock)
    print('PASS: exact tuned model installed. Double-click Launch Clear Leaf.cmd.', flush=True)


if __name__ == '__main__':
    main()
