"""Source-package OCR setup integrity and preservation; no network/model loading."""
import hashlib
import json
import pytest
from scripts.install_ocr import install


def fixture(root):
    source=root/'model/ocr';source.mkdir(parents=True)
    manifest={}
    for task in ('Det','Cls','Rec'):
        path=source/(task+'.onnx');path.write_bytes(task.encode())
        manifest[task]=dict(filename=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    (source/'models.json').write_text(json.dumps(manifest))
    (source/'NOTICE.txt').write_text('Fictional test models only')
    return source,manifest


def test_ocr_installation_repairs_assets_and_preserves_other_models(tmp_path):
    source,manifest=fixture(tmp_path)
    sentinel=tmp_path/'vendor/rapidocr/unrelated.onnx';sentinel.parent.mkdir(parents=True);sentinel.write_bytes(b'keep')
    assert install(tmp_path)==3
    (sentinel.parent/'Det.onnx').write_bytes(b'damaged')
    install(tmp_path);install(tmp_path)
    assert sentinel.read_bytes()==b'keep'
    for record in manifest.values():assert(source/record['filename']).read_bytes()==(sentinel.parent/record['filename']).read_bytes()


@pytest.mark.parametrize('failure',['checksum','unsafe_path','missing_notice'])
def test_invalid_ocr_source_is_refused_before_installation(tmp_path,failure):
    source,manifest=fixture(tmp_path)
    if failure=='checksum':(source/'Rec.onnx').write_bytes(b'bad')
    elif failure=='unsafe_path':
        manifest['Rec']['filename']='../Rec.onnx';(source/'models.json').write_text(json.dumps(manifest))
    else:(source/'NOTICE.txt').unlink()
    with pytest.raises(ValueError):install(tmp_path)
    assert not(tmp_path/'vendor').exists()
