"""Install checksum-pinned OCR assets from this source package, without downloads."""
import hashlib
import json
from pathlib import Path
import shutil


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def install(root):
    root=Path(root).resolve();source=root/'model/ocr';target=root/'vendor/rapidocr'
    manifest=json.loads((source/'models.json').read_text(encoding='utf-8'))
    if set(manifest)!={'Det','Cls','Rec'}:
        raise ValueError('OCR manifest must contain the detector, classifier and recognizer.')
    files=[]
    for record in manifest.values():
        name=record['filename'];path=(source/name).resolve()
        if path.parent!=source or path.suffix!='.onnx' or not path.is_file()or digest(path)!=record['sha256']:
            raise ValueError('Missing, unsafe or damaged packaged OCR asset: '+name)
        files.append(path)
    files.extend([source/'models.json',source/'NOTICE.txt'])
    if not all(path.is_file()for path in files):
        raise ValueError('OCR manifest or attribution notice is missing. Restore the source package.')
    target.mkdir(parents=True,exist_ok=True)
    for path in files:
        destination=target/path.name
        if destination.is_file()and digest(destination)==digest(path):continue
        temporary=destination.with_name(destination.name+'.partial')
        shutil.copy2(path,temporary)
        if digest(temporary)!=digest(path):raise ValueError('OCR copy failed verification: '+path.name)
        temporary.replace(destination)
    return len(manifest)


if __name__=='__main__':
    count=install(Path(__file__).resolve().parents[1])
    print(f'PASS: installed {count} pinned OCR models locally; no download needed.')
