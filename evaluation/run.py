import argparse
import hashlib
import json
import math
import statistics
import subprocess
import threading
import time
from collections import Counter
from pathlib import Path
import psutil
from referral_bot.models import Document, Page
from referral_bot.extraction import Ollama, baseline, reconcile, validate_evidence, comparison, SYSTEM
from referral_bot.rules import review, load_policy
from evaluation.model_client import make_client

ROOT = Path(__file__).resolve().parents[1]

def fingerprint():
    paths = [ROOT / 'referral_bot/extraction.py', ROOT / 'referral_bot/rules.py', ROOT / 'clinic_policy.json']
    paths += sorted(p for p in (ROOT/'referral_bot').rglob('*') if p.is_file() and p.suffix in ('.py','.md','.txt') and '__pycache__' not in p.parts and p not in paths)
    return hashlib.sha256(b''.join(p.read_bytes() for p in paths)).hexdigest()

def percentile(values, fraction):
    return sorted(values)[min(len(values)-1, max(0, math.ceil(len(values)*fraction)-1))] if values else None

class Resources:
    def __init__(self):
        self.peak_rss = 0
        self.peak_gpu = None
        self.stop = threading.Event()
        self.worker = threading.Thread(target=self.sample, daemon=True)
    def sample(self):
        while not self.stop.is_set():
            self.peak_rss = max(self.peak_rss, psutil.Process().memory_info().rss)
            try:
                flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
                output = subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], timeout=2, creationflags=flags)
                self.peak_gpu = max(self.peak_gpu or 0, max(int(x) for x in output.splitlines()))
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            self.stop.wait(1)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--engine', choices=['baseline', 'ollama'], default='baseline')
    p.add_argument('--split', choices=['train', 'validation', 'test'], default='validation')
    p.add_argument('--limit', type=int)
    p.add_argument('--freeze', action='store_true', help='Record implementation fingerprint before held-out test.')
    p.add_argument('--output', type=Path)
    p.add_argument('--model', default='llama3.1:8b')
    p.add_argument('--thinking', choices=['default', 'on', 'off'], default='default')
    args = p.parse_args()
    run_fingerprint = fingerprint()
    dataset = ROOT / 'evaluation/data'
    output = args.output or ROOT / 'evaluation/results' / f'{args.engine}-{args.split}.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    frozen = ROOT / 'evaluation/frozen.json'
    if args.freeze:
        frozen.write_text(json.dumps({'implementation_sha256': fingerprint(), 'frozen_at': time.time()}, indent=2))
    if args.split == 'test' and (not frozen.exists() or json.loads(frozen.read_text())['implementation_sha256'] != fingerprint()):
        raise SystemExit('Freeze the implementation with --freeze after validation, before running test.')
    cases = [json.loads(x) for x in (dataset / 'referrals.jsonl').read_text(encoding='utf-8').splitlines()]
    labels = {x['case_id']: x for x in map(json.loads, (dataset / 'answer_keys/referrals_expected.jsonl').read_text(encoding='utf-8').splitlines())}
    fixtures = {x['case_id']: x for x in map(json.loads, (dataset / 'tool_fixtures/lookup_results.jsonl').read_text(encoding='utf-8').splitlines())}
    ids = set(json.loads((dataset / 'splits' / f'{args.split}_ids.json').read_text()))
    selected = [x for x in cases if x['case_id'] in ids][:args.limit]
    client = make_client(args.model, args.thinking)
    if args.engine == 'ollama':
        client.check()
    resources = Resources(); resources.worker.start()
    results = []
    required = load_policy()['required_referral_fields']
    try:
        for index, case in enumerate(selected):
            start = time.perf_counter()
            expected = labels[case['case_id']]
            row = {'case_id': case['case_id'], 'scenario': expected['scenario'], 'error': None}
            try:
                docs = [Document(document_id=d['document_id'], filename=d['document_id']+'.txt', sha256=hashlib.sha256(d['text'].encode()).hexdigest(), pages=[Page(number=1, text=d['text'])]) for d in case['documents']]
                extracts = {}
                for doc in docs:
                    extraction = client.extract(doc) if args.engine == 'ollama' else baseline(doc)
                    validate_evidence(extraction, [doc]); extracts[doc.document_id] = extraction
                result = review(reconcile(extracts), docs, fixtures[case['case_id']]['existing_referrals'])
                matches = {f: comparison(f, result.facts.values.get(f)) == comparison(f, expected['expected_fields'].get(f)) for f in required}
                populated_matches = {f: matches[f] for f in required if expected['expected_fields'].get(f) is not None}
                unsupported = sum(bool(result.facts.values.get(f)) and comparison(f, result.facts.values[f]) != comparison(f, expected['expected_fields'].get(f)) for f in required)
                actual_duplicate = any(i.code == 'possible_duplicate' for i in result.issues)
                expected_duplicate = expected['duplicate_of_case_id'] is not None
                actual_missing = {i.field for i in result.issues if i.code == 'missing'}
                expected_missing = {i['field'] for i in expected['issues'] if i.get('kind') == 'missing' and i.get('field') in required}
                actual_conflicts = {i.field for i in result.issues if i.code == 'conflict'}
                expected_conflicts = {i['field'] for i in expected['issues'] if i.get('kind') == 'conflict'}
                row.update({'field_matches': matches, 'populated_field_matches': populated_matches, 'unsupported_or_wrong_values': unsupported,
                            'actual_action': result.status, 'expected_action': expected['expected_next_action'],
                            'false_ready': result.status == 'ready_for_staff_review' and expected['expected_next_action'] != 'ready_for_staff_review',
                            'duplicate': [actual_duplicate, expected_duplicate],
                            'missing': [sorted(actual_missing), sorted(expected_missing)],
                            'conflicts': [sorted(actual_conflicts), sorted(expected_conflicts)]})
            except Exception as exc:
                row.update({'error': str(exc), 'field_matches': dict.fromkeys(required, False), 'populated_field_matches': {f: False for f in required if expected['expected_fields'].get(f)}, 'false_ready': False})
            row['seconds'] = time.perf_counter()-start
            results.append(row)
            output.with_suffix('.progress.json').write_text(json.dumps({'completed': len(results), 'total': len(selected), 'last': row}, indent=2))
            print(f'{index+1}/{len(selected)} {case["case_id"]} {row["seconds"]:.2f}s {row["error"] or row["actual_action"]}', flush=True)
    finally:
        resources.stop.set(); resources.worker.join(timeout=4)
    def detection(key):
        tp = fp = fn = 0
        for r in results:
            if key not in r:
                continue
            actual, expected = map(set, r[key])
            tp += len(actual & expected); fp += len(actual-expected); fn += len(expected-actual)
        return {'tp': tp, 'fp': fp, 'fn': fn, 'precision': tp/(tp+fp) if tp+fp else None, 'recall': tp/(tp+fn) if tp+fn else None}
    pairs = [r['duplicate'] for r in results if 'duplicate' in r]
    tp = sum(a and e for a,e in pairs); fp = sum(a and not e for a,e in pairs); fn = sum(not a and e for a,e in pairs)
    all_matches = [v for r in results for v in r['field_matches'].values()]
    populated = [v for r in results for v in r['populated_field_matches'].values()]
    report = {'engine': args.engine, 'split': args.split, 'cases': len(results), 'implementation_sha256': run_fingerprint,
              'model_name': args.model if args.engine == 'ollama' else None, 'thinking': args.thinking,
              'model_digest': client.digest or None, 'field_accuracy': sum(all_matches)/len(all_matches) if all_matches else None,
              'populated_field_accuracy': sum(populated)/len(populated) if populated else None,
              'false_ready': sum(r['false_ready'] for r in results), 'failures': sum(bool(r['error']) for r in results),
              'wrong_or_unsupported_values': sum(r.get('unsupported_or_wrong_values', 0) for r in results),
              'action_accuracy': sum(r.get('actual_action') == r.get('expected_action') for r in results if not r['error'])/len(results) if results else None,
              'median_seconds': statistics.median([r['seconds'] for r in results]) if results else None,
              'p95_seconds': percentile([r['seconds'] for r in results], .95), 'retries': client.retries,
              'process_peak_rss_mb': round(resources.peak_rss/1024**2, 1), 'gpu_peak_used_mb': resources.peak_gpu,
              'duplicate': {'tp': tp, 'fp': fp, 'fn': fn}, 'missing': detection('missing'), 'conflicts': detection('conflicts'),
              'limitations': ['Synthetic template dataset; not clinical validation.', 'GPU measurement is total device usage, not isolated app use.', 'Human review-time study not performed by this script.', 'Model failures are counted as incorrect fields; detection metrics exclude failed cases.'], 'results': results}
    output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k != 'results'}, indent=2))

if __name__ == '__main__':
    main()
