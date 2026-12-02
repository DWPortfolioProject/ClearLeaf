import hashlib
import io
from contextlib import contextmanager
from pathlib import Path

import pytest
from pypdf import PdfWriter
from streamlit.testing.v1 import AppTest

from referral_bot import documents, service
from referral_bot.models import CaseReview, Candidate, Document, Evidence, Extraction, Page, ReferralFacts
from referral_bot.storage import Store
from tests.test_workflow import docs

ROOT = Path(__file__).resolve().parents[1]


def test_prior_lookup_uses_one_connection_and_preserves_validation(tmp_path, monkeypatch):
    store = Store(tmp_path)
    current, prior, empty = [store.new_case() for _ in range(3)]
    result = CaseReview(facts=ReferralFacts(values={'patient_name': 'Synthetic Prior Patient'}))
    with store.connect() as db:
        db.execute('UPDATE cases SET result=? WHERE id=?', (result.model_dump_json(), prior))
        db.execute("UPDATE cases SET result='' WHERE id=?", (empty,))
    connect, connections = store.connect, []

    @contextmanager
    def counted_connect():
        connections.append(1)
        with connect() as db:
            yield db

    monkeypatch.setattr(store, 'connect', counted_connect)
    assert store.prior_referrals(current) == [
        {'case_id': prior, 'status': 'active', 'fields': result.facts.values}]
    assert len(connections) == 1
    with connect() as db:
        db.execute("UPDATE cases SET result='{}' WHERE id=?", (prior,))
    with pytest.raises(ValueError):
        store.prior_referrals(current)


def test_duplicate_upload_hashes_bytes_once(tmp_path, monkeypatch):
    store = Store(tmp_path)
    cid = store.new_case()
    for i in range(3):
        service.add_upload(store, cid, f'{i}.txt', f'Patient name: Synthetic Patient {i}'.encode())
    sha256, calls = hashlib.sha256, []

    def counted_hash(data):
        calls.append(len(data))
        return sha256(data)

    monkeypatch.setattr(service.hashlib, 'sha256', counted_hash)
    assert not service.add_upload(store, cid, 'duplicate.txt', b'Patient name: Synthetic Patient 2')
    assert len(calls) == 1


def test_processing_reuses_packet_inputs_and_keeps_cache_keys(tmp_path, monkeypatch):
    store = Store(tmp_path)
    cid = store.new_case()
    for doc in docs():
        service.add_upload(store, cid, doc.filename, doc.pages[0].text.encode())
    counts = dict.fromkeys(('validate', 'prior', 'policy', 'review'), 0)

    def counted(name, function):
        def call(*args, **kwargs):
            counts[name] += 1
            return function(*args, **kwargs)
        return call

    monkeypatch.setattr(service, 'validate_evidence', counted('validate', service.validate_evidence))
    monkeypatch.setattr(store, 'prior_referrals', counted('prior', store.prior_referrals))
    monkeypatch.setattr(service, 'load_policy', counted('policy', service.load_policy))
    monkeypatch.setattr(service, 'review', counted('review', service.review))
    first = service.process(store, cid, 'baseline')
    assert counts == {'validate': 2, 'prior': 1, 'policy': 1, 'review': 1}
    second = service.process(store, cid, 'baseline')
    assert second.metadata['cache_hits'] == 2
    assert first.facts == second.facts and first.issues == second.issues


@pytest.mark.parametrize('caller_owned', [False, True])
def test_processing_closes_only_its_own_http_session(tmp_path, monkeypatch, caller_owned):
    client = service.Ollama()
    closed = []
    monkeypatch.setattr(client.session, 'close', lambda: closed.append(True))
    monkeypatch.setattr(service, 'Ollama', lambda: client)
    store = Store(tmp_path)
    cid = store.new_case()
    with pytest.raises(ValueError, match='Attach a document'):
        service.process(store, cid, 'baseline', client=client if caller_owned else None)
    assert closed == ([] if caller_owned else [True])


@pytest.mark.parametrize('cached', [False, True])
def test_unsupported_facts_rejected_before_caching_or_using_cache(tmp_path, monkeypatch, cached):
    store = Store(tmp_path)
    cid = store.new_case()
    service.add_upload(store, cid, 'synthetic.txt', b'Patient name: Source Person')
    doc = store.documents(cid)[0]
    bad = Extraction(document_type='referral_request', candidates=[Candidate(
        field='patient_name', value='Invented Person', evidence=Evidence(
            document_id=doc.document_id, page=1, line=1, quote=doc.pages[0].text))])
    if cached:
        service.process(store, cid, 'baseline')
        with store.connect() as db:
            db.execute('UPDATE extraction_cache SET payload=?', (bad.model_dump_json(),))
    monkeypatch.setattr(service, 'baseline', lambda doc: bad)
    with pytest.raises(ValueError, match='Unsupported value'):
        service.process(store, cid, 'baseline')
    assert store.get(cid)['status'] == 'processing_failed'
    if not cached:
        with store.connect() as db:
            assert db.execute('SELECT count(*) FROM extraction_cache').fetchone()[0] == 0


@pytest.mark.parametrize('fail', [False, True])
def test_pdf_renderer_reused_and_released_before_ocr(tmp_path, monkeypatch, fail):
    import pypdfium2 as pdfium

    writer = PdfWriter()
    for _ in range(2):
        writer.add_blank_page(width=300, height=300)
    path = tmp_path / 'synthetic.pdf'
    writer.write(path)
    constructor, opened, calls = pdfium.PdfDocument, [], []

    def open_pdf(data):
        pdf = constructor(data)
        opened.append(pdf)
        return pdf

    def fake_ocr(image):
        assert not documents.PDF_LOCK.locked()
        assert image.getpixel((0, 0)) is not None
        calls.append(1)
        if fail:
            raise ValueError('Synthetic OCR failure')
        return 'Synthetic readable page'

    monkeypatch.setattr(pdfium, 'PdfDocument', open_pdf)
    monkeypatch.setattr(documents, 'ocr', fake_ocr)
    doc = documents.read_document(path.name, path.read_bytes(), 'synthetic')
    assert len(opened) == 1 and opened[0].raw is None
    assert doc.status == ('error' if fail else 'complete')
    assert len(calls) == (1 if fail else 2)


def test_workbench_defers_original_io_and_closed_history(tmp_path, monkeypatch):
    from referral_bot import rules
    from PIL import Image, ImageDraw

    store = Store(tmp_path)
    cid = store.new_case()
    text = 'SYNTHETIC REFERRAL\nPatient name: Synthetic Test Patient\nPatient dob: 1980-01-23'
    image = Image.new('RGB', (600, 200), 'white')
    ImageDraw.Draw(image).multiline_text((10, 10), text, fill='black')
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    data = buffer.getvalue()
    doc = Document(document_id='synthetic', filename='synthetic.png', sha256=hashlib.sha256(data).hexdigest(),
                   pages=[Page(number=1, text=text)])
    store.add_document(cid, doc, data)
    service.process(store, cid, 'baseline')
    monkeypatch.setenv('REFERRAL_DATA_DIR', str(tmp_path))
    reads, policies, histories = [], [], []
    read_bytes, load_policy, events = Path.read_bytes, rules.load_policy, Store.events

    def counted_read(path):
        if path.suffix == '.bin':
            reads.append(path)
        return read_bytes(path)

    def counted_policy():
        policies.append(1)
        return load_policy()

    def counted_events(self, case_id):
        histories.append(case_id)
        return events(self, case_id)

    monkeypatch.setattr(Path, 'read_bytes', counted_read)
    monkeypatch.setattr(rules, 'load_policy', counted_policy)
    monkeypatch.setattr(Store, 'events', counted_events)
    app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=20)
    app.session_state['case_id'] = cid
    app.run()
    assert not app.exception
    assert reads == [] and histories == [] and len(policies) == 1
    app.session_state['source_open_' + cid] = True
    app.session_state['source_tabs_' + cid] = 'Original document'
    app.run()
    assert not app.exception and len(reads) == 1
    app.run()
    assert not app.exception and len(reads) == 1
    app.session_state['history_' + cid] = True
    app.run()
    assert not app.exception and histories == [cid]
