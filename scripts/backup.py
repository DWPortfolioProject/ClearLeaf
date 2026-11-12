"""Stop the app before backup/restore. Restore only to a NEW directory."""
import argparse
import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

def backup(source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    if not (source / 'referrals.sqlite3').is_file():
        raise ValueError('No database found.')
    if output.exists():
        raise ValueError('Backup output already exists; choose a new filename.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)
        with sqlite3.connect(source / 'referrals.sqlite3') as db, sqlite3.connect(stage / 'referrals.sqlite3') as dest:
            db.backup(dest)
        db.close()
        dest.close()
        shutil.copytree(source / 'documents', stage / 'documents')
        manifest = {p.relative_to(stage).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.rglob('*') if p.is_file()}
        (stage / 'manifest.json').write_text(json.dumps(manifest, indent=2))
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED) as z:
            for p in stage.rglob('*'):
                if p.is_file(): z.write(p, p.relative_to(stage))

def restore(archive, target):
    target = Path(target).resolve()
    if target.exists():
        raise ValueError('Restore destination must not exist. Existing data will never be overwritten.')
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            raise ValueError('Duplicate archive paths.')
        for name in names:
            path = (target / name).resolve()
            if not path.is_relative_to(target) or ':' in name or '\\' in name:
                raise ValueError('Unsafe archive path.')
        manifest = json.loads(z.read('manifest.json'))
        if set(names) != set(manifest) | {'manifest.json'}:
            raise ValueError('Unexpected files in backup.')
        for name, digest in manifest.items():
            if hashlib.sha256(z.read(name)).hexdigest() != digest:
                raise ValueError('Backup checksum mismatch.')
        z.extractall(target)

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['backup', 'restore']); p.add_argument('source'); p.add_argument('destination')
    a = p.parse_args()
    (backup if a.action == 'backup' else restore)(a.source, a.destination)
    print('Completed:', a.destination)
