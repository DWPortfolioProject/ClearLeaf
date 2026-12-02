"""Frozen 25-packet test of the existing release service; never starts/stops Ollama."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / 'ClearLeaf-Release'
sys.path.insert(0, str(RELEASE))
from referral_bot.extraction import Ollama, REFINED_MODEL, absent
from referral_bot.models import LEGACY_FIELDS, CaseReview


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
    temporary.replace(path)


def configure(output):
    os.environ.update(REFERRAL_MODEL=REFINED_MODEL, REFERRAL_OLLAMA_URL='http://127.0.0.1:11435',
                      REFERRAL_POLICY_PATH=str(output / 'policy.json'), REFERRAL_OCR_ENGINE='tesseract')


def prepare(source, output, retest_of=None):
    if retest_of:
        previous = json.loads((retest_of / 'selection.json').read_text(encoding='utf-8'))
        assert len(previous['selected']) == 25
        assert all(sha(row['path']) == row['sha256'] for row in previous['selected']), 'Original PDFs changed'
        output.mkdir(parents=True, exist_ok=False)
        (output / 'policy.json').write_bytes((retest_of / 'policy.json').read_bytes())
        previous.update(baseline_run=str(retest_of.resolve()),
            model=json.loads((RELEASE / 'release-info.json').read_text(encoding='utf-8')),
            runtime_hashes={str(p.relative_to(RELEASE)): sha(p) for p in sorted((RELEASE / 'referral_bot').glob('*')) if p.is_file()},
            created_utc=datetime.now(timezone.utc).isoformat(),
            scope=previous['scope'] + ' Rerun after fixes on the same development inputs; not an independent evaluation.')
        write(output / 'selection.json', previous)
        return previous
    rows = list(csv.DictReader((source / 'Referral index.csv').open(encoding='utf-8-sig', newline='')))
    groups = {}
    for row in rows:
        groups.setdefault(row['Specialty'], []).append(row)
    assert len(groups) == 10
    rng = random.Random(20261111)
    specialties = sorted(groups)
    rng.shuffle(specialties)
    scans = set(specialties[:6])
    selected = []
    for specialty in specialties:
        members = sorted(groups[specialty], key=lambda row: row['CaseId'])
        searchable = [row for row in members if row['Format'] == 'Searchable']
        selected.append(searchable[0])
        selected.append(next(row for row in members if row['Format'] == 'Scanned') if specialty in scans else searchable[1])
    for specialty in specialties[:5]:
        selected.append(next(row for row in sorted(groups[specialty], key=lambda row: row['CaseId'])
                             if row['Format'] == 'Searchable' and row not in selected))
    rng.shuffle(selected)
    assert len(selected) == len({row['CaseId'] for row in selected}) == 25
    assert sum(row['Format'] == 'Scanned' for row in selected) == 6
    dataset = ROOT / 'evaluation/expanded-v2'
    metadata = {row['case_id']: row for row in map(json.loads, (dataset / 'referrals.jsonl').read_text(encoding='utf-8').splitlines())}
    for row in selected:
        path = source / row['File']
        original = dataset / ('scans' if row['Format'] == 'Scanned' else 'cases') / row['CaseId'] / 'packet.pdf'
        row.update(path=str(path), sha256=sha(path), dataset_split=metadata[row['CaseId']]['split'])
        assert row['sha256'] == sha(original), 'Desktop PDF does not match the keyed dataset: ' + row['File']
    output.mkdir(parents=True, exist_ok=False)
    (output / 'policy.json').write_bytes((RELEASE / 'clinic_policy.json').read_bytes())
    runtime_hashes = {str(p.relative_to(RELEASE)): sha(p) for p in sorted((RELEASE / 'referral_bot').glob('*')) if p.is_file()}
    plan = {'selected': selected, 'selection_seed': 20261111, 'case_timeout_seconds': 180,
            'model': json.loads((RELEASE / 'release-info.json').read_text()), 'runtime_hashes': runtime_hashes,
            'policy_sha256': sha(output / 'policy.json'), 'reference_sha256': sha(dataset / 'answer_keys/expected.jsonl'),
            'created_utc': datetime.now(timezone.utc).isoformat(),
            'scope': 'Current hybrid release pipeline, including PDF decoding/OCR and deterministic cross-checks. Development examples, not a held-out or clinical benchmark. Original 40 fields scored; 26 added fields have no reference keys here.'}
    write(output / 'selection.json', plan)
    return plan


def worker(output, index):
    from referral_bot.service import add_upload, process
    from referral_bot.storage import Store
    plan = json.loads((output / 'selection.json').read_text(encoding='utf-8'))
    item = plan['selected'][index]
    directory = output / 'cases' / item['CaseId']
    directory.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    calls_started = 0
    def progress(stage):
        write(directory / 'progress.json', {'stage': stage, 'seconds': round(time.perf_counter() - started, 2),
                                           'model_requests_started': calls_started})
    record = {'case_id': item['CaseId'], 'file': item['File'], 'format': item['Format'],
              'specialty': item['Specialty'], 'error': None, 'result': None}
    client = Ollama(REFINED_MODEL)
    original_post = client.session.post
    def tracked_post(*args, **kwargs):
        nonlocal calls_started
        calls_started += 1
        progress('Model request started')
        response = original_post(*args, **kwargs)
        progress('Model request finished')
        return response
    client.session.post = tracked_post
    try:
        client.check()
        assert client.digest == plan['model']['model_manifest_sha256'], 'Running model digest changed'
        assert sha(item['path']) == item['sha256'], 'Input PDF changed'
        store = Store(directory / 'storage')
        cid = store.new_case(item['CaseId'])
        progress('Decoding PDF / OCR')
        add_upload(store, cid, item['File'], Path(item['path']).read_bytes())
        documents = store.documents(cid)
        write(directory / 'decoded-documents.json', [doc.model_dump() for doc in documents])
        result = process(store, cid, 'ollama', client=client, progress=progress)
        assert client.calls and result.metadata['engine'] == 'ollama', 'No model inference was performed'
        assert all(doc.status == 'complete' for doc in store.documents(cid)), 'Document decoding was incomplete'
        record['result'] = result.model_dump()
    except Exception as exc:
        record['error'] = type(exc).__name__ + ': ' + str(exc)
    finally:
        record.update(seconds=round(time.perf_counter() - started, 3), calls=client.calls,
                      requests_started=calls_started, retries=client.retries, model_digest=client.digest)
        client.session.close()
        write(directory / 'result.json', record)


def frozen_comparison(field, value):
    # Keep scoring independent of later app normalization changes.
    if value is None:
        return ''
    value = ' '.join(value.strip().split())
    if field in ('patient_dob', 'referral_date'):
        for fmt in ('%Y-%m-%d', '%d %b %Y', '%d %B %Y', '%m/%d/%Y'):
            try:
                value = datetime.strptime(value, fmt).date().isoformat()
                break
            except ValueError:
                pass
    value = value.casefold()
    if field == 'patient_phone':
        return re.sub(r'\D', '', value) or value
    return value


def normalized(field, value):
    return frozen_comparison(field, value) if value and not absent(value) else ''


def score(record, key):
    actual = record['result']['facts']['values'] if record.get('result') and not record.get('error') else {}
    counts = {'tp': 0, 'fp': 0, 'fn': 0}
    mismatches = []
    for field in LEGACY_FIELDS:
        expected, predicted = normalized(field, key['values'].get(field)), normalized(field, actual.get(field))
        if expected and predicted == expected:
            counts['tp'] += 1
        else:
            counts['fn'] += bool(expected)
            counts['fp'] += bool(predicted)
        if expected != predicted:
            mismatches.append({'field': field, 'expected': key['values'].get(field), 'actual': actual.get(field)})
    result = record.get('result') or {}
    counts.update(mismatches=mismatches, false_complete=bool(key['must_block_complete'] and result.get('status') == 'ready_for_staff_review'))
    return counts


def summarize(records, plan):
    successful = [row for row in records if not row.get('error')]
    tp, fp, fn = (sum(row['score'][key] for row in records) for key in ('tp', 'fp', 'fn'))
    times = sorted(row['seconds'] for row in records)
    success_times = [row['seconds'] for row in successful]
    return {'tested': len(records), 'planned': len(plan['selected']), 'completed': len(successful),
            'failed': len(records) - len(successful), 'timeouts': sum(row.get('timeout', False) for row in records),
            'scanned_tested': sum(row['format'] == 'Scanned' for row in records),
            'fact_tp': tp, 'fact_fp': fp, 'fact_fn': fn,
            'fact_precision': tp / (tp + fp) if tp + fp else None,
            'fact_recall_including_failed_cases': tp / (tp + fn) if tp + fn else None,
            'median_attempt_seconds': statistics.median(times) if times else None,
            'p95_attempt_seconds': times[math.ceil(len(times) * .95) - 1] if times else None,
            'median_success_seconds': statistics.median(success_times) if success_times else None,
            'false_complete_observed': sum(row['score']['false_complete'] for row in records)}


def run(output, plan):
    client = Ollama(REFINED_MODEL)
    try:
        client.check()
        assert client.digest == plan['model']['model_manifest_sha256'], 'Running service is not the selected release model'
    finally:
        client.session.close()
    keys = {row['case_id']: row for row in map(json.loads, (ROOT / 'evaluation/expanded-v2/answer_keys/expected.jsonl').read_text(encoding='utf-8').splitlines())}
    assert sha(ROOT / 'evaluation/expanded-v2/answer_keys/expected.jsonl') == plan['reference_sha256']
    records = []
    for index, item in enumerate(plan['selected']):
        assert all(sha(RELEASE / name) == value for name, value in plan['runtime_hashes'].items()), 'Runtime files changed during testing'
        directory = output / 'cases' / item['CaseId']
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / 'result.json'
        if not path.exists():
            print(f'START {index + 1}/25 {item["CaseId"]} {item["Format"]}', flush=True)
            with (directory / 'console.log').open('w', encoding='utf-8') as logs:
                process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--output', str(output), '--worker', str(index)],
                    env=os.environ.copy(), cwd=ROOT, stdout=logs, stderr=logs,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                started = time.perf_counter()
                timed_out = False
                try:
                    while True:
                        elapsed = time.perf_counter() - started
                        write(output / 'progress.json', {'completed': len(records), 'total': 25, 'current': item['CaseId'],
                            'current_seconds': round(elapsed, 1), 'summary': summarize(records, plan)})
                        try:
                            process.wait(timeout=min(5, max(.01, 180 - elapsed)))
                            break
                        except subprocess.TimeoutExpired:
                            if time.perf_counter() - started >= 180:
                                timed_out = True
                                process.terminate()
                                process.wait(timeout=10)
                                break
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=10)
                if timed_out or not path.exists():
                    write(path, {'case_id': item['CaseId'], 'file': item['File'], 'format': item['Format'],
                        'specialty': item['Specialty'], 'result': None, 'timeout': timed_out,
                        'seconds': round(time.perf_counter() - started, 3),
                        'error': '180-second case limit exceeded' if timed_out else 'Worker exited without a result; see console.log'})
        record = json.loads(path.read_text(encoding='utf-8'))
        record['score'] = score(record, keys[item['CaseId']])
        records.append(record)
        report = {'complete': len(records) == 25, 'scope': plan['scope'], 'settings': {'case_timeout_seconds':180, 'thinking':False,
                   'num_predict':2048, 'seed':20261110, 'chunk_chars':600, 'model': REFINED_MODEL,
                   'service': 'Existing running service reused without loading/unloading; concurrent usage is not controlled'}, 'summary': summarize(records, plan), 'results': records}
        write(output / 'results.json', report)
        print(json.dumps({'done':len(records), 'case_id':record['case_id'], 'seconds':record['seconds'],
                          'error':record['error'], 'summary':report['summary']}), flush=True)
    write(output / 'progress.json', {'completed':25, 'total':25, 'complete':True, 'summary':summarize(records,plan)})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path.home() / 'OneDrive/Desktop/Clear Leaf - 40 Synthetic Referrals')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--worker', type=int)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--retest-of', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    assert output.is_relative_to(ROOT / 'output'), 'Test output must be inside the project output folder'
    if args.worker is not None:
        configure(output)
        worker(output, args.worker)
    else:
        plan = json.loads((output/'selection.json').read_text(encoding='utf-8')) if output.exists() else prepare(args.source, output, args.retest_of)
        if args.prepare_only:
            print(json.dumps({'output':str(output), 'cases':len(plan['selected']), 'scanned':sum(r['Format']=='Scanned' for r in plan['selected']),
                             'specialties':sorted({r['Specialty'] for r in plan['selected']}), 'timeout_seconds':180}, indent=2))
        else:
            configure(output)
            run(output, plan)
