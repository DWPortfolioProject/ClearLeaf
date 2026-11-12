"""Download boundaries tested without contacting the unfinished public upload."""
import hashlib
import io
from pathlib import Path
import sys
import urllib.error

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import download_model as download


class Response(io.BytesIO):
    def __init__(self, data, status=200, content_range=None):
        super().__init__(data)
        self.status = status
        self.headers = {'Content-Range': content_range} if content_range else {}


def run_download(tmp_path, monkeypatch, response, partial=b'', expected=None):
    destination = tmp_path / 'model'
    if partial:
        destination.with_name('model.partial').write_bytes(partial)
    calls = []
    def fetch(request, **kwargs):
        calls.append(request)
        return response
    monkeypatch.setattr(download.urllib.request, 'urlopen', fetch)
    download.download_weights('https://example.invalid/model', destination,
                              expected or hashlib.sha256(b'abcdefgh').hexdigest(), 8)
    return destination, calls


def test_verified_download_promotes_and_existing_model_is_reused(tmp_path, monkeypatch):
    path, calls = run_download(tmp_path, monkeypatch, Response(b'abcdefgh'))
    assert path.read_bytes() == b'abcdefgh'
    assert not (tmp_path / 'model.partial').exists()
    download.download_weights('https://example.invalid/model', path, hashlib.sha256(b'abcdefgh').hexdigest(), 8)
    assert len(calls) == 1


def test_range_resume(tmp_path, monkeypatch):
    path, calls = run_download(tmp_path, monkeypatch, Response(b'defgh', 206, 'bytes 3-7/8'), b'abc')
    assert path.read_bytes() == b'abcdefgh' and calls[0].get_header('Range') == 'bytes=3-'


def test_server_ignoring_range_restarts_instead_of_appending(tmp_path, monkeypatch):
    path, _ = run_download(tmp_path, monkeypatch, Response(b'abcdefgh'), b'abc')
    assert path.read_bytes() == b'abcdefgh'


def test_completed_partial_is_verified_without_request(tmp_path, monkeypatch):
    path, calls = run_download(tmp_path, monkeypatch, None, b'abcdefgh')
    assert path.read_bytes() == b'abcdefgh' and not calls


@pytest.mark.parametrize('content_range', ['bytes 2-7/8', 'bytes 3-7/9', 'invalid'])
def test_bad_range_does_not_modify_partial(tmp_path, monkeypatch, content_range):
    with pytest.raises(ValueError, match='range'):
        run_download(tmp_path, monkeypatch, Response(b'defgh', 206, content_range), b'abc')
    assert (tmp_path / 'model.partial').read_bytes() == b'abc'


def test_interrupted_body_retains_partial(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match='interrupted'):
        run_download(tmp_path, monkeypatch, Response(b'abc'))
    assert (tmp_path / 'model.partial').read_bytes() == b'abc'
    assert not (tmp_path / 'model').exists()


def test_checksum_failure_is_never_installed(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match='changed'):
        run_download(tmp_path, monkeypatch, Response(b'abcdefgh'), expected='0' * 64)
    assert not (tmp_path / 'model').exists()


def test_oversized_response_is_rejected(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match='exceeds'):
        run_download(tmp_path, monkeypatch, Response(b'abcdefghi'))
    assert not (tmp_path / 'model').exists()


def test_unfinished_upload_error_is_actionable(tmp_path, monkeypatch):
    def fetch(*args, **kwargs):
        raise urllib.error.HTTPError('https://example.invalid/model', 404, 'Not found', {}, None)
    monkeypatch.setattr(download.urllib.request, 'urlopen', fetch)
    with pytest.raises(RuntimeError, match='unfinished'):
        download.download_weights('https://example.invalid/model', tmp_path / 'model', '0' * 64, 8)
    assert not (tmp_path / 'model').exists()
