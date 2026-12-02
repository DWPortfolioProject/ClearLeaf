import json
import numpy as np
import pytest
from PIL import Image
from referral_bot.documents import read_document
from referral_bot.extraction import Ollama, baseline, validate_evidence, normalize
from referral_bot.ocr import fallback_orientation, prepare, original_box


def test_uncertain_rotation_uses_confidence_and_preserves_original_coordinates(monkeypatch):
    import pytesseract
    import referral_bot.ocr as ocr
    monkeypatch.setattr(pytesseract, 'image_to_osd', lambda *a, **k: {'rotate': 0, 'orientation_conf': 1})
    monkeypatch.setattr(ocr, 'fallback_orientation', lambda image: 180)
    monkeypatch.setattr('cv2.HoughLinesP', lambda *a, **k: None)
    image = Image.new('RGB', (1800, 900), 'white')
    _, inverse, size = prepare(image, 'not-executed')
    assert size == (1800, 900)
    assert original_box([[10, 20], [30, 40]], inverse, size) == [1769, 859, 1789, 879]


def test_orientation_fallback_requires_material_improvement(monkeypatch):
    import pytesseract
    scores = iter([30, 25, 95, 20])
    monkeypatch.setattr(pytesseract, 'image_to_data', lambda *a, **k: {'text':['Readable']*12, 'conf':[next(scores)]*12})
    assert fallback_orientation(Image.new('RGB', (100, 100))) == 180
    scores = iter([65, 64, 68, 66])
    assert fallback_orientation(Image.new('RGB', (100, 100))) == 0


def test_explicit_source_values_replace_wrong_model_values_before_validation():
    doc = read_document('synthetic.txt', b'SYNTHETIC REFERRAL\nRequested service: Review the documented episodes.\nPatient phone: 202-555-0100', 'synthetic')
    client = Ollama()
    client.complete = lambda *a: json.dumps({'document_type':'referral_request', 'incomplete':False,
        'candidates':[{'field':'requested_service','value':'Guessed paraphrase','line':2},
                      {'field':'patient_phone','value':'202-555-9999','line':3}]})
    result = client.extract(doc)
    validate_evidence(result, [doc])
    assert {c.field:c.value for c in result.candidates} == {
        'requested_service':'Review the documented episodes.', 'patient_phone':'202-555-0100'}


def test_unsupported_narrative_is_withheld_and_metadata_is_not_a_clinical_value():
    doc = read_document('synthetic.txt', b'SYNTHETIC REFERRAL\nA narrative without explicit field labels.', 'synthetic')
    client = Ollama()
    client.complete = lambda *a: json.dumps({'document_type':'referral_request','incomplete':False,
        'candidates':[{'field':'patient_phone','value':'202-555-9999','line':2}]})
    extracted=client.extract(doc)
    assert not extracted.candidates
    assert len(extracted.rejected_candidates)==1 and extracted.rejected_candidates[0]['category']=='unsupported_model_value'
    from referral_bot.extraction import reconcile
    from referral_bot.rules import review
    checked=review(reconcile({doc.document_id:extracted}),[doc])
    assert checked.status!='ready_for_staff_review'
    assert any(i.code=='extraction_value_review' and i.severity=='required' for i in checked.issues)
    doc = read_document('synthetic.txt', b'SYNTHETIC REFERRAL\nThe patient has a penicillin allergy.', 'synthetic')
    client.complete = lambda *a: json.dumps({'document_type':'referral_request','incomplete':False,
        'candidates':[{'field':'allergies','value':'penicillin allergy','line':2}]})
    assert [c.value for c in client.extract(doc).candidates] == ['penicillin allergy']
    doc = read_document('synthetic.txt', b'SYNTHETIC REFERRAL\nFamily history: None reported\nSource context: negative', 'synthetic')
    client.complete = lambda *a: json.dumps({'document_type':'referral_request','incomplete':False,
        'candidates':[{'field':'family_history','value':'negative','line':3}]})
    assert [c.value for c in client.extract(doc).candidates] == ['None reported']


def test_wrapped_dated_entries_and_email_spacing_remain_source_backed():
    doc = read_document('synthetic.txt', b'LAB REPORT\nLaboratory results: 2026-09-02: Analyte 4.2 mmol/L;\n2025-04-01: Analyte 3.8 mmol/L\nReferrer email: intake8@example. invalid', 'synthetic')
    result = baseline(doc)
    validate_evidence(result, [doc])
    values = {c.field:c.value for c in result.candidates}
    assert values['laboratory_results'] == '2026-09-02: Analyte 4.2 mmol/L; 2025-04-01: Analyte 3.8 mmol/L'
    assert 'referrer_email' not in values
    assert any(x['key']=='referrer_email' and x['value']=='intake8@example. invalid' for x in result.document_details['facts'])
    assert normalize('referrer_email', 'intakeQ@example. invalid') == 'intakeQ@example.invalid'


def test_retry_redecodes_pages_from_an_older_ocr_version(tmp_path, monkeypatch):
    import hashlib
    import referral_bot.service as service
    from referral_bot.models import Document, Page
    from referral_bot.storage import Store
    from referral_bot.ocr import OCR_VERSION
    store = Store(tmp_path)
    cid = store.new_case()
    original = b'synthetic original'
    old = Document(document_id='scan', filename='scan.pdf', sha256=hashlib.sha256(original).hexdigest(),
                   pages=[Page(number=1, text='Old unreadable OCR', method='ocr')])
    store.add_document(cid, old, original)
    seen = []
    def decode(filename, data, document_id, remaining):
        seen.append(data)
        return Document(document_id=document_id, filename=filename, sha256=old.sha256,
            pages=[Page(number=1, text='SYNTHETIC REFERRAL\nPatient name: Synthetic Example', method='ocr', ocr_version=OCR_VERSION,
                        regions=[{'line':2,'score':.99,'corroborated':True}])])
    monkeypatch.setattr(service, 'read_document', decode)
    result = service.process(store, cid, 'baseline')
    assert seen == [original] and result.facts.values['patient_name'] == 'Synthetic Example'
    assert store.documents(cid)[0].pages[0].ocr_version == OCR_VERSION
    service.process(store, cid, 'baseline')
    assert seen == [original]


@pytest.mark.parametrize('angle,expected', [(90,[20,1769,40,1789]), (270,[1759,10,1779,30])])
def test_quarter_turn_coordinates_map_back_to_original(monkeypatch, angle, expected):
    import pytesseract
    import referral_bot.ocr as ocr
    monkeypatch.setattr(pytesseract, 'image_to_osd', lambda *a, **k: {'rotate':0,'orientation_conf':0})
    monkeypatch.setattr(ocr, 'fallback_orientation', lambda image: angle)
    monkeypatch.setattr('cv2.HoughLinesP', lambda *a, **k: None)
    _, inverse, size = prepare(Image.new('RGB',(1800,1800),'white'), 'not-executed')
    assert original_box([[10,20],[30,40]],inverse,size) == expected
