import json
import hashlib
import shutil
import time
import uuid
from pathlib import Path
from .documents import read_document, tesseract_path, MAX_BYTES
from .extraction import Ollama, baseline, reconcile, validate_evidence, PROMPT_VERSION
from .models import SCHEMA_VERSION
from .rules import review, load_policy
from .ocr import OCR_VERSION
from .intake_bundle import bundle_digest, review_digest
from .source_layout import VERSION as PARSER_VERSION, CHUNK_VERSION
from .dates import VERSION as DATE_VERSION


def validate_coverage(extraction, doc):
    expected = {p.number: len(p.text.splitlines()) for p in doc.pages}
    if extraction.coverage != expected:
        raise ValueError('Incomplete extraction coverage for '+doc.filename+'. Retry processing the complete packet.')

def diagnostics(root, client=None):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    checks = {}
    try:
        probe = root / '.write_probe'
        probe.write_text('test'); probe.unlink()
        checks['storage'] = 'ready'
    except OSError as exc:
        checks['storage'] = str(exc)
    checks['free_gb'] = round(shutil.disk_usage(root).free / 1024**3, 2)
    checks['ocr'] = tesseract_path() or 'missing — scanned documents require Tesseract'
    try:
        client = client or Ollama()
        model = client.check()
        checks['model'] = model['name']
        checks['digest'] = model['digest']
        checks['prompt_version'] = getattr(client, 'prompt_version', 'unknown')
        checks['prompt_sha256'] = getattr(client, 'prompt_digest', None)
        checks['clinical_schema'] = SCHEMA_VERSION
        checks['intake_bundle_sha256'] = bundle_digest()
        checks['review_sha256'] = review_digest()
        checks['intake_guidance'] = getattr(client, 'guidance_mode', 'unknown')
    except Exception as exc:
        checks['model'] = 'unavailable: ' + str(exc)
    return checks

def add_upload(store, case_id, filename, data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError('File must be nonempty and at most 20MB.')
    if shutil.disk_usage(store.root).free < 1024**3:
        raise ValueError('At least 1GB free space is required before accepting documents.')
    docs = store.documents(case_id)
    digest = hashlib.sha256(data).hexdigest()
    if any(d.sha256 == digest for d in docs):
        return False
    remaining = 50 - sum(len(d.pages) for d in docs if d.status != 'excluded')
    document = read_document(filename, data, uuid.uuid4().hex, remaining)
    return store.add_document(case_id, document, data)

def process(store, case_id, engine='ollama', client=None, progress=None):
    previous = store.get(case_id)
    job = store.start_job(case_id)
    start = time.perf_counter()
    owns_client = client is None
    try:
        client = Ollama() if owns_client else client
        documents = [d for d in store.documents(case_id) if d.status != 'excluded']
        if not documents:
            raise ValueError('Attach a document or paste referral text first.')
        # Retry decoder failures after installation or replacement; retain all originals.
        remaining = 50
        for index, doc in enumerate(documents):
            if doc.status != 'complete' or any(page.method in ('text','docx_virtual_page') or page.method == 'ocr' and page.ocr_version != OCR_VERSION for page in doc.pages):
                replacement = read_document(doc.filename, (store.root / doc.original_path).read_bytes(), doc.document_id, remaining)
                replacement.original_path = doc.original_path
                replacement.date_order = doc.date_order
                documents[index] = replacement
                store.update_document(replacement)
            remaining -= len(documents[index].pages)
        if engine == 'ollama':
            client.check()
        extractions = {}
        hits = 0
        parser_digest = hashlib.sha256(b''.join(Path(__file__).with_name(name).read_bytes() for name in ('extraction.py','source_layout.py','dates.py'))).hexdigest()
        for doc in documents:
            if progress: progress('Reading ' + doc.filename)
            if doc.status != 'complete':
                continue
            signature = {'document_id': doc.document_id, 'hash': doc.sha256, 'pages': [p.model_dump() for p in doc.pages], 'engine': engine, 'model': getattr(client, 'digest', ''), 'thinking': getattr(client, 'thinking', None), 'prompt': getattr(client, 'prompt_version', PROMPT_VERSION), 'prompt_sha256': getattr(client, 'prompt_digest', None), 'num_predict': getattr(client, 'num_predict', 4096), 'seed': getattr(client, 'seed', None), 'chunk_chars': getattr(client, 'chunk_chars', 2400), 'parser': parser_digest, 'schema': SCHEMA_VERSION, 'bundle':bundle_digest()}
            key = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
            extraction = store.cached_extraction(key)
            cached = extraction is not None
            if cached:
                hits += 1
            else:
                extraction = client.extract(doc) if engine == 'ollama' else baseline(doc)
            validate_evidence(extraction, [doc])
            validate_coverage(extraction, doc)
            if not cached:
                store.cache_extraction(key, extraction)
            extractions[doc.document_id] = extraction
        facts = reconcile(extractions)
        prior = store.prior_referrals(case_id)
        policy = load_policy()
        raw_result = review(facts, documents, prior, policy=policy)
        corrections = json.loads(previous['corrections'])
        resolutions = json.loads(previous['resolutions'])
        result = review(facts, documents, prior, corrections, {}, policy=policy) if corrections else raw_result
        result.metadata['corrections_need_reconfirmation'] = bool(corrections or resolutions)
        result.metadata['cache_hits'] = hits
        result.metadata['calls'] = getattr(client, 'calls', [])
        result.metadata['extraction_splits'] = getattr(client, 'splits', [])
        result.metadata['thinking'] = getattr(client, 'thinking', None) if engine == 'ollama' else None
        result.metadata['num_ctx'] = 8192
        result.metadata['num_predict'] = getattr(client, 'num_predict', 4096)
        result.metadata['prompt_sha256'] = getattr(client, 'prompt_digest', None)
        result.metadata['seed'] = getattr(client, 'seed', None)
        result.metadata['extraction_chunk_chars'] = getattr(client, 'chunk_chars', 2400) if engine == 'ollama' else None
        result.metadata['extraction_coverage'] = {key:value.coverage for key,value in extractions.items()}
        result.metadata['excluded_document_ids'] = [d.document_id for d in store.documents(case_id) if d.status=='excluded']
        result.metadata['intake_guidance'] = getattr(client,'guidance_mode','current') if engine=='ollama' else 'deterministic'
        result.metadata.update({'engine': engine, 'model': client.model if engine == 'ollama' else 'deterministic-label-parser',
                                'model_digest': client.digest if engine == 'ollama' else None,
                                'prompt_version': getattr(client, 'prompt_version', PROMPT_VERSION), 'retries': client.retries,
                                'elapsed_seconds': round(time.perf_counter()-start, 3)})
        if engine == 'ollama' and getattr(client, 'calls', None) and hasattr(client, 'placement'):
            try: on_card = client.placement()
            except Exception: on_card = None
            result.metadata['graphics_card'] = {'model_share_on_card': on_card, 'unloaded_first': getattr(client, 'freed', [])}
        result.metadata['draft_generation'] = 'deterministic template'
        result.metadata['raw_extraction'] = facts.model_dump()
        result.metadata['pipeline_versions'] = {'parser':PARSER_VERSION,'dates':DATE_VERSION,'chunks':CHUNK_VERSION}
        raw_result.metadata = result.metadata.copy()
        if not store.finish_job(job, result=result, raw_result=raw_result):
            raise ValueError('Documents changed during processing. Process the current packet again.')
        try:
            from .run_log import record_run
            record_run(store.root, case_id, documents, extractions, result)
        except Exception:
            pass  # the review is already saved; a record that cannot be written must never fail it
        return result
    except Exception as exc:
        store.finish_job(job, error=str(exc))
        raise
    finally:
        if owns_client and client is not None:
            client.session.close()

def answer_question(result, question):
    q = question.casefold()
    if any(word in q for word in ('missing', 'next', 'issue', 'complete')):
        return '\n'.join('- ' + i.message for i in result.issues if not i.resolved) or 'No unresolved administrative issues under the demo policy. Staff review is still required.'
    fields = [f for f in result.facts.values if f.replace('_', ' ') in q]
    if 'date' in q and not fields:
        fields = ['patient_dob', 'referral_date']
    if 'dob' in q:
        fields.append('patient_dob')
    if 'where' in q or 'evidence' in q or fields:
        candidates = [c for c in result.facts.candidates if not fields or c.field in fields]
        current = '\n'.join(f'Current reviewed/extracted {f.replace("_", " ")}: {result.facts.values.get(f) or "missing or unresolved"}' for f in dict.fromkeys(fields))
        evidence = '\n\n'.join(f'{c.field.replace("_", " ")}: {c.value}\nSource {c.evidence.document_id}, page {c.evidence.page}, line {c.evidence.line}: {c.evidence.quote}' for c in candidates) or 'No source evidence found for that field.'
        return (current + '\n\nOriginal source evidence (staff corrections do not alter originals):\n' if current else '') + evidence
    if 'draft' in q:
        return result.draft or 'No missing-information request is currently needed.'
    return result.summary + '\n\nAsk what is missing, what the next step is, or where a field came from. Use the review fields to make corrections.'


def confirm_attachment_identity(store, case_id, document_id, *, expected_revision, note=None):
    """Staff confirm that a supplied document belongs to this case's patient, so its clinical
    information can be used. Recorded as the same resolution the review panel saves."""
    from .models import CaseReview
    case = store.get(case_id)
    if not case or case['revision'] != expected_revision or case['status'] == 'processing':
        raise ValueError('This case changed or is processing. Reload before confirming the patient.')
    if not case['raw_result'] or not case['result']:
        raise ValueError('Process this case before confirming the patient.')
    documents = store.documents(case_id)
    document = next((d for d in documents if d.document_id == document_id and d.status != 'excluded'), None)
    if document is None:
        raise ValueError('That document is no longer part of this case.')
    raw, current = CaseReview.model_validate_json(case['raw_result']), CaseReview.model_validate_json(case['result'])
    patient = current.facts.values.get('patient_name') or 'this patient'
    note = note or f'Staff confirmed {document.filename} belongs to {patient}.'
    corrections, resolutions = json.loads(case['corrections']), json.loads(case['resolutions'])
    resolutions['attachment_identity:' + document_id] = note
    revised = review(raw.facts, documents, store.prior_referrals(case_id), corrections, resolutions, policy=load_policy())
    revised.metadata = {**current.metadata, **revised.metadata, 'staff_reviewed': False, 'corrections_need_reconfirmation': False}
    store.save_draft(case_id, revised, corrections, resolutions, note, expected_revision=expected_revision)
    return revised


def change_date_order(store, case_id, document_id, order, *, expected_revision):
    """Recheck stored raw extraction and commit date policy plus review atomically."""
    from .models import CaseReview, ReferralFacts
    from .storage import now
    if order not in (None,'auto','DMY','MDY'):
        raise ValueError('Choose office default, auto, DMY or MDY.')
    case=store.get(case_id)
    if not case or case['revision']!=expected_revision or case['status']=='processing':
        raise ValueError('This case changed or is processing. Reload before changing date order.')
    previous=CaseReview.model_validate_json(case['raw_result']) if case['raw_result'] else None
    if not previous or previous.schema_version!=SCHEMA_VERSION or not previous.metadata.get('raw_extraction'):
        raise ValueError('Reprocess this historical result once before changing its date order.')
    if previous.metadata.get('review_sha256')!=review_digest() or previous.metadata.get('bundle_sha256')!=bundle_digest():
        raise ValueError('Reprocess this historical result with the current implementation before changing its date order.')
    documents=store.documents(case_id)
    document=next((d for d in documents if d.document_id==document_id and d.status!='excluded'),None)
    if not document:
        raise ValueError('Select an active document from this case.')
    old=document.date_order
    document.date_order=order
    facts=ReferralFacts.model_validate(previous.metadata['raw_extraction'])
    policy=load_policy()
    raw=review(facts,documents,store.prior_referrals(case_id),policy=policy)
    corrections=json.loads(case['corrections'])
    result=review(facts,documents,store.prior_referrals(case_id),corrections,{},policy=policy)
    metadata={key:value for key,value in previous.metadata.items() if key in (
        'raw_extraction','engine','model','model_digest','prompt_version','prompt_sha256',
        'extraction_coverage','intake_guidance','pipeline_versions','num_ctx','num_predict',
        'seed','thinking','calls','retries','extraction_splits','extraction_chunk_chars',
        'elapsed_seconds','cache_hits','excluded_document_ids','draft_generation')}
    for revised in (raw,result):
        revised.metadata.update(metadata,date_order_rechecked=True,corrections_need_reconfirmation=bool(corrections),staff_reviewed=False)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        store._require_revision(db,case_id,expected_revision)
        db.execute('UPDATE documents SET payload=? WHERE id=? AND case_id=?',(document.model_dump_json(),document_id,case_id))
        db.execute('UPDATE cases SET result=?,raw_result=?,resolutions=?,approved_revision=NULL,revision=revision+1,status=?,updated=? WHERE id=?',
                   (result.model_dump_json(),raw.model_dump_json(),'{}',result.status,now(),case_id))
        db.execute('INSERT INTO events(case_id,at,kind,payload) VALUES(?,?,?,?)',(case_id,now(),'document_date_order_changed',json.dumps({'document_id':document_id,'previous':old,'date_order':order,'previous_result':json.loads(case['result']) if case['result'] else None})))
    return result
