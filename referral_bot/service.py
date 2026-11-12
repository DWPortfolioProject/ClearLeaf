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
    client = Ollama() if owns_client else client
    try:
        documents = [d for d in store.documents(case_id) if d.status != 'excluded']
        if not documents:
            raise ValueError('Attach a document or paste referral text first.')
        # Retry decoder failures after installation or replacement; retain all originals.
        remaining = 50
        for index, doc in enumerate(documents):
            if doc.status != 'complete' or any(page.method == 'ocr' and page.ocr_version != OCR_VERSION for page in doc.pages):
                replacement = read_document(doc.filename, (store.root / doc.original_path).read_bytes(), doc.document_id, remaining)
                replacement.original_path = doc.original_path
                documents[index] = replacement
                store.update_document(replacement)
            remaining -= len(documents[index].pages)
        if engine == 'ollama':
            client.check()
        extractions = {}
        hits = 0
        parser_digest = hashlib.sha256(Path(__file__).with_name('extraction.py').read_bytes()).hexdigest()
        for doc in documents:
            if progress: progress('Reading ' + doc.filename)
            if doc.status != 'complete':
                continue
            signature = {'document_id': doc.document_id, 'hash': doc.sha256, 'pages': [p.model_dump() for p in doc.pages], 'engine': engine, 'model': getattr(client, 'digest', ''), 'thinking': getattr(client, 'thinking', None), 'prompt': getattr(client, 'prompt_version', PROMPT_VERSION), 'prompt_sha256': getattr(client, 'prompt_digest', None), 'num_predict': getattr(client, 'num_predict', 4096), 'seed': getattr(client, 'seed', None), 'chunk_chars': getattr(client, 'chunk_chars', 2400), 'parser': parser_digest, 'schema': SCHEMA_VERSION}
            key = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
            extraction = store.cached_extraction(key)
            cached = extraction is not None
            if cached:
                hits += 1
            else:
                extraction = client.extract(doc) if engine == 'ollama' else baseline(doc)
            validate_evidence(extraction, [doc])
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
        result.metadata['thinking'] = getattr(client, 'thinking', None) if engine == 'ollama' else None
        result.metadata['num_ctx'] = 8192
        result.metadata['num_predict'] = getattr(client, 'num_predict', 4096)
        result.metadata['seed'] = getattr(client, 'seed', None)
        result.metadata['extraction_chunk_chars'] = getattr(client, 'chunk_chars', 2400) if engine == 'ollama' else None
        result.metadata.update({'engine': engine, 'model': client.model if engine == 'ollama' else 'deterministic-label-parser',
                                'model_digest': client.digest if engine == 'ollama' else None,
                                'prompt_version': getattr(client, 'prompt_version', PROMPT_VERSION), 'retries': client.retries,
                                'elapsed_seconds': round(time.perf_counter()-start, 3)})
        result.metadata['draft_generation'] = 'deterministic template'
        raw_result.metadata = result.metadata.copy()
        if not store.finish_job(job, result=result, raw_result=raw_result):
            raise ValueError('Documents changed during processing. Process the current packet again.')
        return result
    except Exception as exc:
        store.finish_job(job, error=str(exc))
        raise
    finally:
        if owns_client:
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
