"""Known scan regressions: read pixels; never replace lookalike characters."""
import json
from pathlib import Path

import pytest

from referral_bot.documents import read_document, tesseract_path
from referral_bot.extraction import Ollama, baseline, reconcile, validate_evidence
from referral_bot.models import Document, Page
from referral_bot.ocr import critical_review_lines,align_word_spacing


def test_independent_word_spacing_never_changes_characters_or_numeric_boundaries():
    assert align_word_spacing('No bleedingreported','No bleeding reported')=='No bleeding reported'
    assert align_word_spacing('No bleed ing reported','No bleeding reported')=='No bleeding reported'
    assert align_word_spacing('Dose 0. 125 mg','Dose 0.125 mg')=='Dose 0. 125 mg'
    assert align_word_spacing('No bleedingreported','No bleading reported')=='No bleedingreported'
    assert align_word_spacing('Dose 0.05 mg','Dose 0.5 mg')=='Dose 0.05 mg'
    assert align_word_spacing('Dose 0. 05 mg','Dose 0.05 mg')=='Dose 0. 05 mg'
    assert align_word_spacing('Dose 5 mg','Dose 5mg')=='Dose 5 mg'
    assert align_word_spacing('No bleedingreported','No bleeding reported.')=='No bleedingreported'


def test_known_spacing_failure_retains_both_pixel_readings(monkeypatch):
    monkeypatch.setenv('REFERRAL_OCR_ENGINE','auto')
    fixture=Path(__file__).parent/'fixtures/ocr/word-spacing.pdf'
    doc=read_document('word-spacing.pdf',fixture.read_bytes(),'spacing')
    assert doc.status=='complete',doc.error
    assert 'Sample obtained; no immediate bleeding reported' in doc.pages[0].text
    region=next(r for r in doc.pages[0].regions if r.get('spacing_adjusted') and 'bleeding' in r['text'])
    assert region['primary_text']=='Sample obtained; no immediate bleedingreported'
    assert region['reference_text']=='Sample obtained; no immediate bleeding reported'
    result=review(reconcile({'spacing':baseline(doc)}),[doc])
    assert result.facts.values['procedure_notes']=='Sample obtained; no immediate bleeding reported'
    assert 'procedure_notes' in result.metadata['field_source_warnings']
from referral_bot.rules import review


def reading(primary, reference, score=.99):
    regions=[dict(line=1,box=[0,0,800,30],score=score,text=primary)]
    references=[dict(box=[10,0,790,30],text=reference)]
    return critical_review_lines([primary],regions,'rapidocr',references),regions


@pytest.mark.parametrize('value', ['0.05 mg','0.5 mg','5 mg','50 mcg','0.05ml','5 units'])
def test_agreeing_doses_retain_decimal_and_units(value):
    text='Medications: Fictional agent '+value+' nightly'
    assert reading(text,text)[0]==[]


@pytest.mark.parametrize('wrong', ['@.@5 mg','0.O5 mg','5O mg','0.5 mg','0.05 mcg'])
def test_disputed_or_malformed_dose_requires_review_even_with_high_score(wrong):
    assert reading('Medications: Fictional agent '+wrong,'Medications: Fictional agent 0.05 mg')[0]==[1]


def test_identifier_agreement_boundaries_low_score_and_unrelated_patient_labels():
    assert reading('Patient local id: RP07','Patient local id: RPQ7')[0]==[1]
    assert reading('Patient local id: RP07','Patient local id: RP070')[0]==[1]
    assert reading('Patient local id: RP07','Patient local id: RP07')[0]==[]
    assert reading('Patient local id: RP07','Patient local id: RP07',.5)[0]==[1]
    assert reading('Patient expectations: Review requested','Patient expectations: Review requested')[0]==[]
    assert reading('Referrer email: intake@example.invalid','Referrer email: intake@example.invalid')[0]==[]
    assert reading('ECG REPORT','ECG REPORT')[0]==[]
    assert critical_review_lines(['Patient local id: RP07'],[],'tesseract')==[1]


def test_vertical_identifier_and_missing_independent_ocr_are_held():
    regions=[dict(line=n,box=[0,n*30,800,n*30+20],score=.99) for n in (1,2)]
    assert critical_review_lines(['Local patient id:','RP07'],regions,'rapidocr')==[1,2]


@pytest.mark.parametrize('engine', ['baseline','model'])
def test_both_engines_withhold_disputed_reading_but_keep_source_and_staff_correction(engine):
    text='ECG REPORT\nPatient name: Fictional Test\nDate of birth: 1972-08-19\nPatient local id: RP07\nFindings: Fictional source finding'
    doc=Document(document_id='scan',filename='scan.pdf',sha256='test',pages=[Page(number=1,text=text,method='ocr',
        ocr_review_lines=[4],regions=[dict(line=n,score=.99,corroborated=True) for n in (2,3)])])
    if engine=='model':
        client=Ollama()
        def complete(system,content,schema):
            assert 4 not in {r['line'] for r in json.loads(content)['source_lines']}
            return json.dumps(dict(document_type='supplement',incomplete=False,candidates=[]))
        client.complete=complete
        extraction=client.extract(doc)
    else:
        extraction=baseline(doc)
    validate_evidence(extraction,[doc])
    extraction.rejected_candidates+=extraction.rejected_candidates[:1]
    result=review(reconcile({'scan':extraction}),[doc])
    assert result.facts.values['patient_local_id'] is None
    assert result.facts.states['patient_local_id']=='unverified'
    assert any(i.code=='ocr_review' and i.field=='patient_local_id' and i.severity=='required' for i in result.issues)
    assert len([i for i in result.issues if i.code=='ocr_review' and i.field=='patient_local_id'])==1
    assert any(x['candidate']['value']=='RP07' for x in result.facts.rejected_candidates)
    corrected=review(reconcile({'scan':extraction}),[doc],corrections={'patient_local_id':'RP07'})
    assert corrected.facts.values['patient_local_id']=='RP07'
    assert not any(i.code=='ocr_review' and i.field=='patient_local_id' for i in corrected.issues)
    assert doc.pages[0].text==text and corrected.facts.rejected_candidates


def test_unlabelled_model_identifier_without_corroboration_cannot_bypass_guard():
    doc=Document(document_id='scan',filename='scan.pdf',sha256='test',pages=[Page(number=1,text='ECG REPORT\nRPQ7',method='ocr')])
    client=Ollama()
    client.complete=lambda *a: json.dumps(dict(document_type='supplement',incomplete=False,candidates=[dict(field='patient_local_id',value='RPQ7',line=2)]))
    extraction=client.extract(doc)
    assert not extraction.candidates
    assert any(r['reason'].startswith('OCR ') for r in extraction.rejected_candidates)


@pytest.mark.skipif(not tesseract_path(),reason='Bundled offline OCR unavailable')
@pytest.mark.parametrize('uid', ['RP-07','RP-09','RP-17'])
def test_real_scans_recover_pixels_and_never_accept_disputed_identifiers(uid,monkeypatch):
    assets=Path(__file__).resolve().parents[1]/'vendor/rapidocr/models.json'
    if not assets.is_file():pytest.skip('Bundled RapidOCR assets unavailable')
    monkeypatch.setenv('REFERRAL_OCR_ENGINE','auto')
    fixture=Path(__file__).parent/'fixtures/ocr'/f'{uid}.pdf'
    doc=read_document('scan.pdf',fixture.read_bytes(),uid)
    assert doc.status=='complete',doc.error
    assert all(p.ocr_engine=='rapidocr' for p in doc.pages)
    extraction=baseline(doc);validate_evidence(extraction,[doc])
    assert extraction.document_type=='supplement'
    result=review(reconcile({uid:extraction}),[doc])
    assert result.status!='ready_for_staff_review'
    if uid=='RP-17':
        assert result.facts.values['medications']=='Example D 0.05 mg, documented 2026-10-17'
        assert result.facts.values['procedure_notes']=='No immediate complication reported'
        assert not any(i.code=='ocr_review' and i.field=='medications' for i in result.issues)
    else:
        identifier=uid.replace('-','')
        assert identifier in doc.pages[0].text
        assert result.facts.values['patient_local_id'] is None
        assert any(i.code=='ocr_review' and i.field=='patient_local_id' for i in result.issues)
        assert any(r['candidate']['value']==identifier for r in result.facts.rejected_candidates)
        if uid=='RP-09':
            assert result.facts.values['laboratory_results']=='Example analyte: 4.2 mmol/L'
    for p in doc.pages:
        assert all(0<=r['box'][0]<=r['box'][2]<=p.width and 0<=r['box'][1]<=r['box'][3]<=p.height for r in p.regions)


def test_document_heading_is_not_report_inventory_but_labelled_inventory_survives():
    doc=read_document('report.txt',b'ECG REPORT\nReport inventory: ECG report supplied','d')
    client=Ollama()
    client.complete=lambda *a: json.dumps(dict(document_type='supplement',incomplete=False,candidates=[dict(field='report_inventory',value='ECG REPORT',line=1)]))
    assert [c.value for c in client.extract(doc).candidates if c.field=='report_inventory']==['ECG report supplied']


def test_corrupt_bundled_models_fail_without_silent_engine_switch(tmp_path,monkeypatch):
    import referral_bot.ocr as ocr
    folder=tmp_path/'vendor/rapidocr'
    folder.mkdir(parents=True)
    (folder/'broken.onnx').write_bytes(b'not a model')
    (folder/'models.json').write_text(json.dumps({'det':{'filename':'broken.onnx','sha256':'wrong'}}))
    monkeypatch.setattr(ocr,'ROOT',tmp_path)
    ocr.rapid_engine.cache_clear()
    try:
        with pytest.raises(ValueError,match='damaged local OCR model'):
            ocr.rapid_engine()
    finally:
        ocr.rapid_engine.cache_clear()
