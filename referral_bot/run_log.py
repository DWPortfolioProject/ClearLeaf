"""A readable record of each processing run, saved for later review.

Records are written beside the app's data, never sent anywhere. They contain what the documents
say about the patient, so the folder needs the same care as the documents themselves.
"""
import json
import os
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
READ_BY = {'pdf_text': 'typed text', 'ocr': 'scan (OCR)', 'text_lines_v2': 'typed text', 'docx_lines_v2': 'typed text'}
KINDS = {'referral_request': 'referral', 'clinic_note': 'clinic note', 'supplement': 'supporting report', 'other': 'not recognised'}


def results_dir(store_root):
    """The office's run-results folder: beside the app for the real data folder, inside any other store."""
    override = os.environ.get('REFERRAL_RESULTS_DIR')
    if override:
        return Path(override)
    store_root = Path(store_root).resolve()
    return ROOT / 'run-results' if store_root == (ROOT / 'data').resolve() else store_root / 'run-results'


def document_rows(documents, extractions):
    rows = []
    for doc in documents:
        extraction = extractions.get(doc.document_id)
        details = extraction.document_details if extraction else {}
        covered = {(b['page'], n) for b in details.get('blocks', []) for n in range(b['start'], b['end'] + 1)}
        nonblank = [(p.number, n) for p in doc.pages for n, text in enumerate(p.text.splitlines(), 1) if text.strip()]
        by_rules = sum(1 for item in nonblank if item in covered)
        skipped = details.get('model_processing') == 'not_needed_fully_labelled'
        rows.append({'filename': doc.filename, 'sha256': doc.sha256, 'status': doc.status, 'error': doc.error,
                     'type': extraction.document_type if extraction else None, 'pages': len(doc.pages),
                     'read_by': sorted({READ_BY.get(p.method, p.method) for p in doc.pages}),
                     'lines': len(nonblank), 'lines_read_by_rules': by_rules,
                     'lines_left_for_ai': 0 if skipped else len(nonblank) - by_rules})
    return rows


def unrecognised_labels(documents, extractions, limit=25):
    """Lines that look like "Label: value" but that the rules left unread, as {label: example line}."""
    import re
    from .source_layout import PROSE_WORDS
    found = {}
    for doc in documents:
        extraction = extractions.get(doc.document_id)
        if not extraction:
            continue
        covered = {(b['page'], n) for b in extraction.document_details.get('blocks', []) for n in range(b['start'], b['end'] + 1)}
        for page in doc.pages:
            for number, text in enumerate(page.text.splitlines(), 1):
                match = re.match(r"^\s*([A-Z][A-Za-z /()'&.-]{1,32}?)\s*:\s*\S", text)
                if match and (page.number, number) not in covered and len(match[1].split()) <= 4 and not PROSE_WORDS.search(match[1]):
                    found.setdefault(match[1].strip(), text.strip()[:70])
    return dict(list(found.items())[:limit])


def record_run(store_root, case_id, documents, extractions, result):
    """Write summary.txt and details.json for one processing run; returns the run folder."""
    now = datetime.now()
    names = {d.document_id: d.filename for d in documents}
    folder = results_dir(store_root) / 'app-runs' / f'{now:%Y-%m-%d_%H%M%S}_{case_id[:8]}'
    suffix = 1
    while folder.exists():
        suffix += 1
        folder = folder.with_name(folder.name.split('~')[0] + f'~{suffix}')
    folder.mkdir(parents=True)
    meta, facts = result.metadata, result.facts
    rows = document_rows(documents, extractions)
    where = lambda e: f'{names.get(e["document_id"], "document")}, page {e["page"]}, line {e["line"]}'
    found = [{'field': c.field, 'value': c.value, 'where': where(c.evidence.model_dump())} for c in facts.candidates]
    held = [{'field': r['candidate']['field'], 'value': r['candidate']['value'], 'reason': r['reason'],
             'where': where(r['candidate']['evidence'])} for r in facts.rejected_candidates]
    issues = [{'severity': i.severity, 'code': i.code, 'field': i.field, 'message': i.message, 'resolved': i.resolved} for i in result.issues]
    calls = meta.get('calls') or []
    details = {'case_id': case_id, 'processed_at': now.isoformat(timespec='seconds'), 'status': result.status, 'summary': result.summary,
               'engine': meta.get('engine'), 'model': meta.get('model'), 'elapsed_seconds': meta.get('elapsed_seconds'),
               'ai_calls': len(calls), 'ai_retries': meta.get('retries'), 'reused_saved_results': meta.get('cache_hits'),
               'versions': meta.get('pipeline_versions'), 'graphics_card': meta.get('graphics_card'),
               'unrecognised_labels': unrecognised_labels(documents, extractions), 'documents': rows,
               'accepted_values': {k: v for k, v in facts.values.items() if v}, 'values_found': found,
               'values_held_back': held, 'items_for_staff': issues}
    (folder / 'details.json').write_text(json.dumps(details, indent=1, ensure_ascii=False), encoding='utf-8')
    lines = [f'Processed {now:%d %B %Y at %H:%M:%S}   case {case_id}',
             f'Result: {result.status.replace("_", " ")}', result.summary, '',
             f'Time taken: {meta.get("elapsed_seconds")} seconds   AI calls: {len(calls)}   '
             f'documents reused from saved results: {meta.get("cache_hits")}',
             f'Engine: {meta.get("engine")} ({meta.get("model")})']
    card = meta.get('graphics_card') or {}
    if card.get('unloaded_first'):
        lines.append('Unloaded first to free the graphics card: ' + ', '.join(card['unloaded_first']))
    if card.get('model_share_on_card') is not None:
        share = round(card['model_share_on_card'] * 100)
        lines.append(f'AI model on the graphics card: {share}%' + ('' if share >= 99 else '  <-- SLOW RUN: part of the model ran on the processor'))
    unknown = unrecognised_labels(documents, extractions)
    lines += ['', 'DOCUMENTS']
    for row in rows:
        if row['status'] != 'complete':
            lines.append(f'  {row["filename"]}: could not be read - {row["error"]}')
            continue
        lines.append(f'  {row["filename"]}: {KINDS.get(row["type"], row["type"])}, {row["pages"]} page(s), read as {" and ".join(row["read_by"])}')
        lines.append(f'      {row["lines"]} lines of text: {row["lines_read_by_rules"]} read by the rules, {row["lines_left_for_ai"]} left for the AI')
    lines += ['', 'ACCEPTED VALUES (what the review used)']
    lines += [f'  {field.replace("_", " ")}: {value}'.replace('\n', '\n      ') for field, value in details['accepted_values'].items()] or ['  none']
    lines += ['', 'EVERY VALUE READ, WITH ITS SOURCE']
    lines += [f'  {row["field"].replace("_", " ")}: {row["value"]}   [{row["where"]}]' for row in found] or ['  none']
    lines += ['', 'VALUES HELD BACK']
    lines += [f'  {row["field"].replace("_", " ")}: {row["value"]}   [{row["where"]}]\n      why: {row["reason"]}' for row in held] or ['  none']
    lines += ['', 'LABELS THE RULES DID NOT RECOGNISE (candidates for referral_bot\\labels.json)']
    lines += [f'  {label}   e.g. "{example}"' for label, example in unknown.items()] or ['  none']
    lines += ['', 'ITEMS FOR STAFF']
    lines += [f'  [{"must resolve" if row["severity"] == "required" else "for information"}] {row["message"]}' for row in issues] or ['  none']
    (folder / 'summary.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return folder
