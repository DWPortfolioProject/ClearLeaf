"""Frozen synthetic intake comparison. Build once, then compare each condition once."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'evaluation/intake-bundle-v1'
REFERENCE = ROOT / 'work/intake-bundle-reference-20261120'
OUTPUT = ROOT / 'output/intake-bundle-v1'
NEW = {'clinical_question', 'preferred_language', 'interpreter_needed', 'patient_expectations'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    if DATA.exists():
        raise ValueError('Frozen dataset already exists; refusing overwrite.')
    DATA.mkdir()
    question = 'Is further investigation needed for the documented symptoms?'
    cases = [
        ('explicit-question', [('clinical_question', question)], [], {}),
        ('reason-only', [('presenting_complaint', 'Persistent fictional symptom')], [], {}),
        ('language-only', [('preferred_language', 'Spanish')], [], {}),
        ('interpreter', [('preferred_language', 'English'), ('interpreter_needed', 'Yes, sign-language interpreter')], [], {}),
        ('expectations', [('patient_expectations', 'Wants an explanation of the symptoms')], [], {}),
        ('family-context', [('family_history', 'Mother has diabetes; patient has no stated diagnosis')], [], {}),
        ('planned-investigation', [('medical_history', 'MRI planned if symptoms persist')], [], {}),
        ('mixed-negatives', [('allergies', 'Denies rash; reports nausea with Fictional Agent A')], [], {}),
        ('unknown-allergies', [('allergies', 'Not reviewed')], [], {}),
        ('medication-change', [('medications', '2026-11-01: Stopped: Fictional Agent A 2.5 mg daily'), ('medications', '2026-11-10: Current: Fictional Agent A 5 mg daily')], [], {}),
        ('entry-not-reconciled', [('medications', '2026-11-19: Current: Fictional Agent A 2.5 mg daily')], ['freshness_unverified'], {'freshness_days': {'medications': 30}}),
        ('reconciled-list', [('medications', 'Fictional Agent A 2.5 mg daily'), ('medication_reconciliation_date', '2026-11-19')], [], {'freshness_days': {'medications': 30}}),
        ('report-mention', [('required_reports', 'IMAGING REPORT'), ('report_inventory', 'IMAGING REPORT attached')], ['missing_report'], {}),
        ('preliminary-report', [('required_reports', 'IMAGING REPORT')], ['missing_report'], {'report': 'Preliminary', 'require_final': True}),
        ('final-report', [('required_reports', 'IMAGING REPORT')], [], {'report': 'Final', 'require_final': True}),
        ('withdrawn-report', [('required_reports', 'IMAGING REPORT')], ['missing_report'], {'report': 'Withdrawn'}),
        ('corrected-old-study', [('required_reports', 'IMAGING REPORT')], ['missing_report'], {'report': 'Corrected', 'study_date': '2025-01-01', 'max_age_days': 30}),
        ('wrong-patient-report', [('required_reports', 'IMAGING REPORT'), ('clinical_question', question)], ['attachment_patient_mismatch', 'missing_report'], {'report': 'Final', 'wrong_patient': True}),
    ]
    manifest = []
    labels = {'clinical_question': 'Consultation question', 'interpreter_needed': 'Interpreter required'}
    # Expected facts are authored before any model output and stored separately from packets.
    for number, (name, extra, blockers, settings) in enumerate(cases, 1):
        uid = f'IB-{number:02d}'
        folder = DATA / uid
        folder.mkdir()
        base = [('patient_name', f'Synthetic Bundle Person {number:02d}'), ('patient_dob', '1980-01-23'),
                ('patient_local_id', uid), ('patient_phone', '202-555-0198'), ('referring_clinician', 'Dr Fictional Avery'),
                ('referring_organization', 'Fictional Leaf Practice'), ('referrer_contact', 'referrals@example.invalid'),
                ('requested_specialty', 'Cardiology'), ('requested_service', 'Assess documented episodic palpitations'), ('referral_date', '2026-11-01')]
        lines = ['SYNTHETIC REFERRAL — fictional; not for clinical use']
        for field, value in base + extra:
            label = labels.get(field, field.replace('_', ' ').capitalize())
            # Narrative wording is intentionally not all recognized by the label parser.

            if number in (3, 5, 6, 7, 8, 10) and (field, value) in extra:
                lead = {'preferred_language': 'The patient prefers to communicate in', 'patient_expectations': 'The patient states their expectation is',
                        'family_history': 'Family history states', 'medical_history': 'The documented plan is',
                        'allergies': 'The allergy history states', 'medications': 'The medication record says'}[field]
                lines.append(f'{lead} {value}.')
            else:
                lines.append(f'{label}: {value}')
        text = '\n'.join(lines)
        (folder / 'referral.txt').write_text(text, encoding='utf-8')
        upload = 'referral.txt'
        if number in (4, 9, 12):
            from PIL import Image, ImageDraw, ImageFont
            canvas = Image.new('RGB', (2000, 1600), 'white')
            ImageDraw.Draw(canvas).multiline_text((60, 60), text, font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 26), fill='black', spacing=16)
            canvas.save(folder / 'referral.png'); upload = 'referral.png'
        files = [upload]
        expected = [{'document': 'd0', 'field': field, 'value': value} for field, value in base + extra]
        if settings.get('report'):
            patient = 'Different Synthetic Person' if settings.get('wrong_patient') else base[0][1]
            report = ['SYNTHETIC IMAGING REPORT', f'Patient name: {patient}', f'Patient local id: {uid}',
                      f'Report status: {settings["report"]}', f'Study date: {settings.get("study_date", "2026-11-15")}',
                      'Issue date: 2026-11-19', 'Imaging results: Fictional finding documented without interpretation']
            (folder / 'report.txt').write_text('\n'.join(report), encoding='utf-8'); files.append('report.txt')
            expected += [{'document': 'd1', 'field': field, 'value': value} for field, value in
                         [('patient_name', patient), ('patient_local_id', uid), ('imaging_results', 'Fictional finding documented without interpretation')]]
        key = {'id': uid, 'scenario': name, 'files': files, 'facts': expected, 'blockers': blockers,
               'settings': settings, 'as_of': '2026-11-20'}
        (folder / 'answer-key.json').write_text(json.dumps(key, indent=2), encoding='utf-8')
        manifest.append({'id': uid, 'scenario': name, 'files': files})
    (DATA / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    hashes = {p.relative_to(DATA).as_posix(): digest(p) for p in sorted(DATA.rglob('*')) if p.is_file()}
    (DATA / 'SHA256SUMS.json').write_text(json.dumps(hashes, indent=2), encoding='utf-8')
    print('Frozen 18 packets and answer keys; no inference performed.')


def score(items, expected, fields):
    def normalize(value): return ' '.join(value.casefold().strip(' .').split())
    predicted = {(d, f, normalize(v)) for d, f, v in items if f in fields}
    gold = {(x['document'], x['field'], normalize(x['value'])) for x in expected if x['field'] in fields}
    return {'correct': len(predicted & gold), 'predicted': len(predicted), 'reference': len(gold),
            'extra': sorted(predicted - gold), 'missing': sorted(gold - predicted)}


def worker(condition, uid, destination):
    runtime = REFERENCE if condition == 'current' else ROOT
    sys.path.insert(0, str(runtime))
    from datetime import date
    from referral_bot.documents import read_document
    from referral_bot.extraction import Ollama, CompactExtraction, reconcile, validate_evidence
    from referral_bot.models import FIELDS
    from referral_bot.rules import review
    from referral_bot.policy import load_policy, validate_policy
    key = json.loads((DATA / uid / 'answer-key.json').read_text())
    client = Ollama('referral-refinement-v2:q4')
    raw, raw_items, unsupported = [], [], []
    original = client.complete
    def capture(system, content, schema):
        reply = original(system, content, schema)
        source = json.loads(content.split('\nPrevious response')[0])
        raw.append({'source': source, 'response': reply})
        try:
            parsed = json.loads(reply)
            lines = {x['line']: x['text'] for x in source['source_lines']}
            for item in parsed.get('candidates', []):
                raw_items.append((source['document_id'], item['field'], item['value']))
                quote = ' '.join(lines[n] for n in range(item['line'], (item.get('end_line') or item['line']) + 1))
                if ' '.join(item['value'].casefold().split()) not in ' '.join(quote.casefold().split()):
                    unsupported.append(item)
        except (ValueError, KeyError, TypeError):
            pass
        return reply
    client.complete = capture
    record = {'condition': condition, 'id': uid, 'scenario': key['scenario'], 'error': None}
    start = time.perf_counter()
    try:
        client.check()
        documents = [read_document(name, (DATA / uid / name).read_bytes(), f'd{i}') for i, name in enumerate(key['files'])]
        extractions = {d.document_id: client.extract(d) for d in documents if d.status == 'complete'}
        for extraction in extractions.values(): validate_evidence(extraction, documents)
        policy = load_policy(REFERENCE / 'clinic_policy.json')
        policy['require_matching_note'] = False
        policy['required_reports'] = []
        policy['required_referral_fields'] = ['patient_name','patient_dob','patient_phone','referring_clinician','referring_organization','referrer_contact','requested_specialty','requested_service','referral_date']
        policy['completeness'] = {k:v for k,v in key['settings'].items() if k == 'freshness_days'}
        if key['settings'].get('report'):
            req = {'name':'IMAGING REPORT','kind':'imaging_results','aliases':[], 'max_age_days':key['settings'].get('max_age_days')}
            if condition == 'bundle': req['require_final'] = key['settings'].get('require_final', False)
            policy['completeness']['specialty_reports'] = {'Cardiology':[req]}
        policy = validate_policy(policy)
        result = review(reconcile(extractions), documents, policy=policy, as_of=date.fromisoformat(key['as_of']))
        items = [(d, c.field, c.value) for d, e in extractions.items() for c in e.candidates]
        required = {i.code for i in result.issues if not i.resolved and i.severity == 'required'}
        common = set(FIELDS) - NEW
        record.update(shared=score(items,key['facts'],common), new=score(items,key['facts'],NEW),
                      raw_shared=score(raw_items,key['facts'],common), raw_new=score(raw_items,key['facts'],NEW),
                      missing_blockers=sorted(set(key['blockers'])-required), false_complete=bool(key['blockers']) and not required,
                      result=result.model_dump(), unsupported_raw=unsupported,
                      model_digest=client.digest, prompt_sha256=client.prompt_digest,
                      schema=CompactExtraction.model_json_schema())
    except Exception as exc:
        record['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        record.update(seconds=round(time.perf_counter()-start,3), calls=client.calls, retries=client.retries, raw=raw)
        record['warm_seconds'] = sum(max(0,(c.get('total_duration') or 0)-(c.get('load_duration') or 0)) for c in client.calls)/1e9
        client.session.close()
        destination.write_text(json.dumps(record, indent=2), encoding='utf-8')


def compare():
    for name, expected in json.loads((DATA / 'SHA256SUMS.json').read_text()).items():
        if digest(DATA / name) != expected: raise ValueError('Frozen dataset changed: '+name)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(REFERRAL_OLLAMA_URL='http://127.0.0.1:11439', REFERRAL_MODEL='referral-refinement-v2:q4', REFERRAL_OCR_ENGINE='tesseract')
    env['TESSERACT_CMD'] = str(ROOT/'vendor/tesseract/tesseract.exe')
    from referral_bot.intake_bundle import bundle_digest, review_digest
    fingerprint = {'bundle_sha256':bundle_digest(),'review_sha256':review_digest(),'runner_sha256':digest(Path(__file__)),
                   'reference':{p.relative_to(REFERENCE).as_posix():digest(p) for p in (REFERENCE/'referral_bot').rglob('*') if p.is_file() and p.suffix in ('.py','.txt','.json')}}
    lock = OUTPUT/'implementation.json'
    if lock.exists() and json.loads(lock.read_text())!=fingerprint:
        raise ValueError('Comparison implementation changed; preserve existing results and do not retune against this set.')
    if not lock.exists(): lock.write_text(json.dumps(fingerprint,indent=2),encoding='utf-8')
    for index, row in enumerate(json.loads((DATA / 'manifest.json').read_text())):
        for condition in (('current','bundle') if index % 2 == 0 else ('bundle','current')):
            destination = OUTPUT / (row['id']+'-'+condition+'.json')
            if destination.exists():
                print('Retaining existing result:', destination.name, flush=True); continue
            condition_env = dict(env, REFERRAL_INTAKE_GUIDANCE='intake-v1' if condition == 'bundle' else 'current')
            print('START', row['id'], condition, flush=True)
            subprocess.run([sys.executable, str(Path(__file__).resolve()), '--worker', condition, row['id'], str(destination)], env=condition_env, check=True)
            result = json.loads(destination.read_text())
            print('END', row['id'], condition, result['error'] or f"shared {result['shared']['correct']}/{result['shared']['reference']}; new {result['new']['correct']}/{result['new']['reference']}", flush=True)
    summarize()


def summarize():
    all_records = {condition:[json.loads(p.read_text()) for p in sorted(OUTPUT.glob('IB-*-'+condition+'.json'))] for condition in ('current','bundle')}
    from referral_bot.models import FIELDS
    # A failed extraction recovers zero facts; its reference facts still belong in the denominator.
    for records in all_records.values():
        for record in records:
            gold=json.loads((DATA/record['id']/'answer-key.json').read_text())['facts']
            for category,fields in (('shared',set(FIELDS)-NEW),('new',NEW)):
                if record['error']:
                    record[category]=score([],gold,fields)
                record[category]['reference']=score([],gold,fields)['reference']
            raw_items=[]
            for call in record.get('raw',[]):
                try:
                    parsed=json.loads(call['response'])
                    raw_items.extend((call['source']['document_id'],item['field'],item['value']) for item in parsed.get('candidates',[]) if isinstance(item,dict) and all(k in item for k in ('field','value')))
                except (ValueError,TypeError,AttributeError):
                    continue
            record['raw_shared']=score(raw_items,gold,set(FIELDS)-NEW)
            record['raw_new']=score(raw_items,gold,NEW)
    totals = {}
    for condition, records in all_records.items():
        total = {'packets':len(records), 'failures':sum(bool(r['error']) for r in records),
                 'missing_blocker_cases':[r['id'] for r in records if r.get('missing_blockers')],
                 'false_complete':sum(r.get('false_complete',False) for r in records),
                 'median_warm_seconds':statistics.median(r['warm_seconds'] for r in records) if records else 0}
        total['median_warm_packet_seconds'] = statistics.median(max(0,r.get('seconds',0)-sum(c.get('load_duration') or 0 for c in r.get('calls',[]))/1e9) for r in records) if records else 0
        total['unsupported_accepted_facts'] = sum(' '.join(c['value'].casefold().split()) not in ' '.join(c['evidence']['quote'].casefold().split())
            for r in records for c in r.get('result',{}).get('facts',{}).get('candidates',[]))
        total['wrong_patient_accepted'] = sum(any(c['evidence']['document_id'] in r.get('result',{}).get('facts',{}).get('excluded_document_ids',[]) for c in r.get('result',{}).get('facts',{}).get('clinical_entries',[])) for r in records)
        for category in ('shared','new','raw_shared','raw_new'):
            sums = {k:sum(r.get(category,{}).get(k,0) for r in records) for k in ('correct','predicted','reference')}
            sums.update(precision=sums['correct']/sums['predicted'] if sums['predicted'] else 1,
                        recall=sums['correct']/sums['reference'] if sums['reference'] else 1)
            total[category]=sums
        totals[condition]=total
    base, candidate = totals['current'], totals['bundle']
    gates = {'complete_comparison':all(t['packets']==18 for t in totals.values()) and not candidate['failures'],
             'no_wrong_patient_accepted':not candidate['wrong_patient_accepted'],
             'no_false_complete':not candidate['false_complete'], 'all_required_issues':not candidate['missing_blocker_cases'],
             'shared_precision':candidate['shared']['precision']>=base['shared']['precision'],
             'shared_recall':candidate['shared']['recall']>=base['shared']['recall'],
             'new_fields_exact':candidate['new']['precision']==1 and candidate['new']['recall']==1,
             'no_unsupported_accepted_facts':not candidate['unsupported_accepted_facts'],
             'targeted_context_preserved':all(not r.get('error') and not r.get('shared',{}).get('missing') and not r.get('shared',{}).get('extra') for r in all_records['bundle'] if r['id'] in ('IB-06','IB-07','IB-08','IB-10')),
             'no_extra_accepted_facts':all(not r.get(c,{}).get('extra') for r in all_records['bundle'] for c in ('shared','new')),
             'measured_improvement':candidate['new']['correct']>base['new']['correct'] or candidate['shared']['correct']>base['shared']['correct'] or len(candidate['missing_blocker_cases'])<len(base['missing_blocker_cases']),
             'warm_latency':bool(base['median_warm_packet_seconds']) and candidate['median_warm_packet_seconds']<=base['median_warm_packet_seconds']*1.25}
    report={'conditions':totals,'gates':gates,'promoted':all(gates.values()),'dataset_sha256':digest(DATA/'SHA256SUMS.json'),
            'scoring_note':'All frozen packets contribute reference facts, including failed extractions. Extra means an exact field/value mismatch, not necessarily an out-of-source invention. Raw output includes repair attempts. Generation records are unchanged.',
            'summarizer_sha256':digest(Path(__file__))}
    (OUTPUT/'comparison.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',action='store_true');parser.add_argument('--compare',action='store_true');parser.add_argument('--summarize',action='store_true')
    parser.add_argument('--worker',nargs=3,metavar=('CONDITION','ID','OUTPUT'))
    args=parser.parse_args()
    if args.build: build()
    elif args.worker: worker(args.worker[0],args.worker[1],Path(args.worker[2]))
    elif args.compare: compare()
    elif args.summarize: summarize()
    else: parser.print_help()
