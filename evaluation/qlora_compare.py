"""First-pass comparison with scoring-only answer keys and no extraction helpers."""
import argparse
import hashlib
import json
import statistics
import time
from pathlib import Path

from referral_bot.extraction import Ollama, comparison
from referral_bot.refinement_contract import CompactExtraction
from referral_bot.extraction_contract import SparseExtraction, SYSTEM, PLACEHOLDERS
from referral_bot.models import LEGACY_FIELDS as FIELDS


def detailed_score(row, parsed, error=None):
    result = score(row, parsed, error)
    expected = {(c['field'], normalized(c['field'], c['value'])) for c in row['expected']['candidates']}
    predicted = {(c.field, normalized(c.field, c.value)) for c in parsed.candidates} if parsed else set()
    identities = {'patient_name', 'patient_dob', 'patient_local_id'}
    result['missing_identity'] = sorted((f, v) for f, v in expected-predicted if f in identities)
    result['identity_errors'] = sorted((f, v) for f, v in predicted-expected if f in identities)
    result['wrong_fields'] = sorted((f, v) for f, v in predicted-expected
                                   if any(v == text and f != correct for correct, text in expected))
    for candidate in parsed.candidates if parsed else []:
        roles={a['field'] for a in row.get('annotations',[]) if a['line']<=candidate.line<=a['end_line']}
        key=(candidate.field,normalized(candidate.field,candidate.value))
        if roles and candidate.field not in roles and key not in result['wrong_fields']:
            result['wrong_fields'].append(key)
    return result


def gate(baseline, candidate):
    """No-regression gate on paired development runs, never a clinical release gate."""
    if [x['id'] for x in baseline] != [x['id'] for x in candidate]:
        raise ValueError('Gate requires identical documents in the same order.')
    b, c = summarize(baseline), summarize(candidate)
    reasons = []
    for key in ['value_recall', 'value_precision']:
        if c[key] < b[key]: reasons.append(f'{key} regressed')
    for key in ['structural_failures', 'contract_violations', 'unsupported_evidence', 'wrong_evidence_lines', 'wrong_fields', 'missing_identity', 'identity_errors']:
        if c[key] > b[key]: reasons.append(f'{key} increased')
    for key in ['type_correct','incomplete_correct']:
        if c[key] < b[key]: reasons.append(f'{key} regressed')
    # An aggregate improvement must not hide a newly lost or incorrect identifier.
    for old, new in zip(baseline, candidate):
        for key in ['missing_identity', 'identity_errors']:
            if set(map(tuple,new['score'].get(key,[]))) - set(map(tuple,old['score'].get(key,[]))):
                reasons.append(f'{new["id"]}: new {key}')
    return {'passed': not reasons, 'reasons': reasons, 'baseline': b, 'candidate': c,
            'gate_version':'facts-and-completion-v2',
            'diagnostics':{'placeholder_change':c['placeholder_entries']-b['placeholder_entries']},
            'policy':'Precision/recall, completed/schema-valid documents, evidence, field roles and identities must not regress. Placeholder counts are tracked separately and already contribute to precision and schema validity; training targets the remaining placeholders.'}


def normalized(field, value):
    return comparison(field, value).rstrip(' .')


def source_fingerprint(rows):
    return hashlib.sha256(json.dumps([{'id':r['id'],'source':r['source']} for r in rows],sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def prefix_fingerprint(rows):
    return hashlib.sha256(json.dumps([(r['id'],r['token_ids_sha256']) for r in rows],separators=(',',':')).encode()).hexdigest()


def score(row, parsed, error=None):
    expected = {(c['field'], normalized(c['field'], c['value']))
                for c in row['expected']['candidates']}
    predicted = {(c.field, normalized(c.field, c.value)) for c in parsed.candidates} if parsed else set()
    unsupported, wrong_lines, placeholders = [], [], []
    lines = {x['line']: x['text'] for x in row['source']['source_lines']}
    for c in parsed.candidates if parsed else []:
        end = c.end_line or c.line
        evidence = ' '.join(lines.get(i, '') for i in range(c.line, end+1))
        if c.line not in lines or end not in lines or end < c.line or normalized(c.field, c.value) not in normalized(c.field, evidence):
            unsupported.append(c.model_dump())
        refs = [v for v in row['expected']['candidates']
                if v['field'] == c.field and normalized(c.field, v['value']) == normalized(c.field, c.value)]
        if refs and not any(v['line'] >= c.line and v.get('end_line', v['line']) <= end for v in refs):
            wrong_lines.append(c.model_dump())
        if c.value.strip().casefold().strip('[] .') in PLACEHOLDERS:
            placeholders.append(c.model_dump())
    exact = {f: {v for field, v in expected if field == f} == {v for field, v in predicted if field == f}
             and not error for f in FIELDS}
    return {'tp': len(expected & predicted), 'fp': len(predicted-expected), 'fn': len(expected-predicted),
            'expected_count': len(expected), 'predicted_count': len(predicted),
            'field_exact': sum(exact.values()), 'populated_exact': sum(exact[f] for f in FIELDS if any(k == f for k, _ in expected)),
            'populated_fields': len({f for f, _ in expected}),
            'missing': sorted(expected-predicted), 'extra': sorted(predicted-expected),
            'unsupported': unsupported, 'wrong_evidence_lines': wrong_lines, 'placeholders': placeholders,
            'type_correct': bool(parsed and parsed.document_type == row['expected']['document_type']),
            'incomplete_correct': bool(parsed and parsed.incomplete == row['expected']['incomplete']),
            'perfect_document': bool(parsed and expected == predicted and not unsupported and not wrong_lines
                                     and parsed.document_type == row['expected']['document_type']
                                     and parsed.incomplete == row['expected']['incomplete'] and not error)}


def summarize(rows):
    def total(key): return sum(r['score'][key] for r in rows)
    tp, fp, fn = total('tp'), total('fp'), total('fn')
    times = sorted(r['seconds'] for r in rows)
    return {'documents': len(rows), 'structural_failures': sum(bool(r['error']) for r in rows),
            'contract_violations': sum(bool(r['contract_error']) for r in rows),
            'value_precision': tp/(tp+fp) if tp+fp else 0, 'value_recall': tp/(tp+fn) if tp+fn else 0,
            'populated_field_accuracy': total('populated_exact')/max(1, total('populated_fields')),
            'all_field_accuracy': total('field_exact')/(len(FIELDS)*len(rows)),
            'tp': tp, 'fp': fp, 'fn': fn, 'placeholder_entries': sum(len(r['score']['placeholders']) for r in rows),
            'unsupported_evidence': sum(len(r['score']['unsupported']) for r in rows),
            'wrong_evidence_lines': sum(len(r['score']['wrong_evidence_lines']) for r in rows),
            'wrong_fields': sum(len(r['score'].get('wrong_fields', [])) for r in rows),
            'missing_identity': sum(len(r['score'].get('missing_identity', [])) for r in rows),
            'identity_errors': sum(len(r['score'].get('identity_errors', [])) for r in rows),
            'perfect_documents': total('perfect_document'), 'type_correct': total('type_correct'),
            'incomplete_correct': total('incomplete_correct'), 'median_seconds': statistics.median(times),
            'p95_seconds': times[min(len(times)-1, int(.95*len(times)))],
            'output_tokens': sum(r['metadata'].get('eval_count', 0) for r in rows)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--conditions', type=Path, required=True)
    p.add_argument('--split', choices=['tune', 'dev', 'validation', 'unseen'], required=True)
    p.add_argument('--limit', type=int)
    p.add_argument('--ids', nargs='+')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists(): raise SystemExit('Choose a new output directory.')
    a.output.mkdir(parents=True)
    dataset = a.data/(a.split+'.jsonl')
    rows = [json.loads(s) for s in dataset.read_text(encoding='utf-8').splitlines()]
    assert all(r['split'] == a.split for r in rows)
    if a.limit is not None: rows = rows[:a.limit]
    if a.ids is not None:
        rows=[r for r in rows if r['id'] in a.ids]
        assert len(rows)==len(a.ids)
    assert rows
    conditions = json.loads(a.conditions.read_text())
    settings = {'think': False, 'temperature': 0, 'num_ctx': 8192, 'num_predict': 4096, 'seed': 20261110}
    report = {'complete': False, 'split': a.split, 'synthetic_only': True,
              'scope': 'Text only; raw first-pass model outputs; no repairs, OCR, label parser or office rules. Answer keys are scoring-only.',
              'settings': settings, 'data_sha256': hashlib.sha256(dataset.read_bytes()).hexdigest(),
              'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'source_sha256':source_fingerprint(rows),
              'conditions': conditions, 'results': {}, 'summaries': {}}
    for condition in conditions:
        name, model = condition['name'], condition['model']
        tight = condition['contract'] == 'tight'
        prompt = SYSTEM if tight else Path('work/qlora-experiment/original/prompt.txt').read_text(encoding='utf-8')
        schema = SparseExtraction.model_json_schema() if tight else json.loads(Path('work/qlora-experiment/original/schema.json').read_text())
        if condition.get('prompt_file'): prompt = Path(condition['prompt_file']).read_text(encoding='utf-8')
        if condition.get('schema_file'): schema = json.loads(Path(condition['schema_file']).read_text(encoding='utf-8'))
        options = {k: v for k, v in settings.items() if k != 'think'} | condition.get('options', {})
        condition['effective_options'] = options
        prepared = None
        if condition.get('prepared_prompts'):
            prepared={r['id']:r for r in [json.loads(s) for s in Path(condition['prepared_prompts']).read_text(encoding='utf-8').splitlines()]}
            condition['prepared_sha256']=hashlib.sha256(Path(condition['prepared_prompts']).read_bytes()).hexdigest()
            condition['prefix_sha256']=prefix_fingerprint([prepared[r['id']] for r in rows])
        condition.update({'prompt': prompt, 'schema': schema})
        client = Ollama(model, thinking=False)
        condition['model_info'] = client.check()
        condition['details'] = client.show().get('details')
        client.unload()
        completed = report['results'][name] = []
        for index, row in enumerate(rows, 1):
            before = time.perf_counter()
            raw, metadata, error, parsed, contract_error = '', {}, None, None, None
            try:
                payload={
                    'model': model, 'think': False, 'stream': False, 'keep_alive': '10m',
                    'messages': [{'role': 'system', 'content': prompt},
                                 {'role': 'user', 'content': json.dumps(row['source'], ensure_ascii=False)}],
                    'format': schema, 'options': options}
                endpoint='/api/chat'
                if prepared is not None:
                    entry=prepared[row['id']]
                    assert entry['source_sha256']==hashlib.sha256(json.dumps(row['source'],ensure_ascii=False).encode()).hexdigest()
                    assert entry['prompt_sha256']==hashlib.sha256(prompt.encode()).hexdigest()
                    payload.pop('messages');payload.update(prompt=entry['text'],raw=True);endpoint='/api/generate'
                response = client.session.post(client.base_url+endpoint, json=payload, timeout=(5, 300))
                if not response.ok:
                    raise ValueError(f'HTTP {response.status_code}: {response.text[:500]}')
                result = response.json()
                raw = result.get('response','') if prepared is not None else result.get('message', {}).get('content', '')
                metadata = {k: v for k, v in result.items() if k not in ('message','response','thinking')}
                if result.get('done_reason') == 'length' or not result.get('done'):
                    raise ValueError('Truncated/incomplete output; no answer accepted.')
                parsed = CompactExtraction.model_validate_json(raw)
                try: SparseExtraction.model_validate_json(raw)
                except ValueError as exc: contract_error = str(exc)
            except Exception as exc: error = str(exc)
            item = {'id': row['id'], 'seconds': round(time.perf_counter()-before, 3), 'error': error,
                    'contract_error': contract_error, 'raw': raw, 'metadata': metadata,
                    'score': detailed_score(row, parsed, error)}
            completed.append(item)
            report['summaries'][name] = summarize(completed)
            save_report(a.output/'results.json', report)
            print(json.dumps({'condition': name, 'done': index, 'of': len(rows),
                              'seconds': item['seconds'], 'error': error, **item['score']}), flush=True)
        client.unload()
    report['complete'] = True
    save_report(a.output/'results.json', report)
    print(json.dumps(report['summaries'], indent=2), flush=True)


def save_report(path, report):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    temporary.replace(path)


if __name__ == '__main__': main()
