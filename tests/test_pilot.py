import json
from pathlib import Path
import pytest
from referral_bot.models import Candidate,Evidence,Extraction,Document,Page,CaseReview
from referral_bot.documents import read_document
from referral_bot.extraction import Ollama,baseline,reconcile,validate_evidence
from referral_bot.rules import review
from referral_bot.service import process,add_upload
from referral_bot.storage import Store
from tests.test_workflow import docs,calculate


def test_default_model_request_and_final_answer_only(monkeypatch):
    client=Ollama();captured=[]
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'done':True,'done_reason':'stop','message':{'thinking':'PRIVATE REASONING','content':'{}'},'eval_count':4}
    def post(url,**kwargs):captured.append((url,kwargs));return Response()
    monkeypatch.setattr(client.session,'post',post)
    assert client.complete('system','source',{})=='{}'
    payload=captured[0][1]['json']
    assert payload['model']=='clearleaf-qwen3-1.7b:q8' and payload['think'] is False
    assert payload['options']=={'temperature':0,'num_ctx':8192,'num_predict':4096}
    assert captured[0][1]['timeout']==(5,300)
    assert 'PRIVATE' not in json.dumps(client.calls)

@pytest.mark.parametrize('response',[{'done_reason':'length','message':{'content':'{}'}},{'done':False,'message':{'content':'{}'}},{'done':True,'message':{'content':'','thinking':'not final'}}])
def test_no_partial_answers(monkeypatch,response):
    client=Ollama()
    class Response:
        def raise_for_status(self):pass
        def json(self):return response
    monkeypatch.setattr(client.session,'post',lambda *a,**kw:Response())
    with pytest.raises(ValueError):client.complete('x','x',{})


def test_wrapped_and_cutoff_fields():
    d=read_document('referral.txt',b'SYNTHETIC REFERRAL\nRequested service: Please review persistent\n  symptoms following previous assessment.\nPatient phone: [cut off - transmission interrupted]','r')
    e=baseline(d);validate_evidence(e,[d]); facts=reconcile({'r':e})
    assert facts.values['requested_service']=='Please review persistent symptoms following previous assessment.'
    assert facts.values['patient_phone'] is None
    assert e.candidates[0].evidence.end_line==3


def test_clinical_identity_and_repeated_history():
    ds=docs();ds[1].pages[0].text+='\nMedications: 2026-01: Example A 2.5 mg\nMedications: 2025-01: Example A stopped\nAllergies: No known drug allergies'
    good=calculate(ds)
    assert len([c for c in good.facts.clinical_entries if c.evidence.document_id==ds[1].document_id])==3
    assert good.facts.states['allergies']=='explicitly_none'
    assert not any(i.code=='conflict' and i.field=='medications' for i in good.issues)
    ds[1].pages[0].text=ds[1].pages[0].text.replace('Ada Reese Rowan','Wrong Patient')
    bad=calculate(ds)
    # The wrong-patient note's entries are excluded; only the referral's own statement remains.
    assert 'Example A' not in (bad.facts.values['medications'] or '')
    assert not any(c.evidence.document_id==ds[1].document_id for c in bad.facts.clinical_entries)
    assert bad.status=='needs_manual_review'


def test_identity_confirmation_is_explicit():
    ds=docs()+[read_document('lab.txt',b'SYNTHETIC LAB REPORT\nLaboratory results: Example analyte 2.5 units','lab')]
    facts=reconcile({d.document_id:baseline(d) for d in ds})
    result=review(facts,ds)
    assert result.facts.values['laboratory_results'] is None
    assert any(i.code=='attachment_identity' for i in result.issues)
    confirmed=review(facts,ds,resolutions={'attachment_identity:lab':'Checked identifiers manually'})
    assert confirmed.facts.values['laboratory_results']=='Example analyte 2.5 units'


def test_report_mention_is_not_attachment():
    ds=docs();ds[0].pages[0].text+='\nRequired reports: CT chest report\nReport inventory: CT chest report attached'
    result=calculate(ds)
    assert result.facts.states['report_inventory']=='report_absent'
    assert result.status!='ready_for_staff_review'
    assert any(i.code=='missing_report' for i in result.issues)


def test_not_applicable_required_and_informational():
    ds=docs();facts=reconcile({d.document_id:baseline(d) for d in ds})
    assert review(facts,ds,resolutions={'not_applicable:family_history':'Reviewed'}).facts.states['family_history']=='not_applicable'
    with pytest.raises(ValueError):review(facts,ds,resolutions={'not_applicable:patient_dob':'No'})
    assert review(facts,ds).status=='ready_for_staff_review'


def test_cache_and_followup_preserve_corrections(tmp_path):
    store=Store(tmp_path);cid=store.new_case()
    for d in docs():add_upload(store,cid,d.filename,d.pages[0].text.encode())
    first=process(store,cid,'baseline')
    assert process(store,cid,'baseline').metadata['cache_hits']==2
    corrected=review(first.facts,store.documents(cid),corrections={'patient_phone':'202-555-0199'})
    store.save_review(cid,corrected,{'patient_phone':'202-555-0199'},{},'Source checked',corrected.draft,expected_revision=store.get(cid)['revision'])
    add_upload(store,cid,'extra.txt',b'Supplement\nReferrer fax: 202-555-0190')
    after=process(store,cid,'baseline')
    assert after.facts.values['patient_phone']=='202-555-0199'
    assert after.metadata['corrections_need_reconfirmation'] and after.metadata['cache_hits']==2
    assert store.get(cid)['approved_revision'] is None
    assert json.loads(store.get(cid)['raw_result'])['facts']['values']['patient_phone']!=after.facts.values['patient_phone']


def test_stale_job_cannot_overwrite_newer_documents(tmp_path):
    store=Store(tmp_path);cid=store.new_case();job=store.start_job(cid)
    add_upload(store,cid,'new.txt',b'Patient name: Newly Attached')
    assert store.finish_job(job,result=CaseReview(facts=reconcile({}))) is False
    assert store.get(cid)['result'] is None


def test_schema_migration_backup_can_restore(tmp_path):
    import sqlite3
    from scripts.backup import restore
    store=Store(tmp_path/'old');cid=store.new_case()
    add_upload(store,cid,'one.txt',b'Patient name: Original')
    with store.connect() as db:db.execute('PRAGMA user_version=1')
    Store(tmp_path/'old')
    restore(tmp_path/'old/before-v2-backup.zip',tmp_path/'restored')
    copied=Store(tmp_path/'restored')
    assert copied.documents(cid)[0].pages[0].text=='Patient name: Original'


def test_missing_rapid_assets_does_not_download(monkeypatch,tmp_path):
    import referral_bot.ocr as module
    monkeypatch.setattr(module,'ROOT',tmp_path);module.rapid_engine.cache_clear()
    with pytest.raises(ValueError,match='missing'):module.rapid_engine()


def test_original_box_maps_rotation():
    import numpy as np
    from referral_bot.ocr import original_box
    assert original_box([[10,20],[30,40]],np.eye(3),(100,100))==[10,20,30,40]

def test_wrong_patient_page_in_single_pdf_is_withheld():
    d=Document(document_id='packet',filename='packet.pdf',sha256='x',pages=[Page(number=1,text='SYNTHETIC REFERRAL\nPatient name: First Person\nPatient dob: 1980-01-01\nPatient local id: ONE'),Page(number=2,text='SYNTHETIC CLINIC NOTE\nPatient name: Different Person\nPatient dob: 1990-01-01\nPatient local id: TWO\nMedications: Example B 2.5 mg')])
    facts=reconcile({'packet':baseline(d)})
    result=review(facts,[d],corrections={'patient_name':'First Person','patient_dob':'1980-01-01','patient_local_id':'ONE'})
    assert result.facts.values['medications'] is None
    assert any(i.code=='mixed_patient_packet' and not i.resolved for i in result.issues)
    assert result.status=='needs_manual_review'

def test_matched_note_supplies_optional_fields_and_conflicts():
    ds=docs();ds[1].pages[0].text+='\nInsurance: Example Plan\nAccommodations: Interpreter requested\nPatient phone: 202-555-0100'
    result=calculate(ds)
    assert result.facts.values['insurance']=='Example Plan'
    assert result.facts.values['accommodations']=='Interpreter requested'
    assert result.facts.values['patient_phone'] is None
    assert any(i.code=='conflict' and i.field=='patient_phone' for i in result.issues)

def test_hybrid_preserves_supported_unindented_wrapping():
    d=read_document('referral.txt',b'SYNTHETIC REFERRAL\nRequested service: Review persistent\nsymptoms after prior assessment.','wrap')
    client=Ollama()
    client.complete=lambda *args:json.dumps({'document_type':'referral_request','candidates':[{'field':'requested_service','value':'Review persistent symptoms after prior assessment.','line':2,'end_line':3}],'incomplete':False})
    e=client.extract(d);validate_evidence(e,[d])
    assert e.candidates[0].value=='Review persistent symptoms after prior assessment.'

def test_mentioned_report_is_informational_without_office_requirement():
    ds=docs();ds[0].pages[0].text+='\nImaging results: Prior CT report summarized; actual report not supplied'
    result=calculate(ds)
    assert result.facts.states['imaging_results']=='report_absent'
    assert any(i.code=='mentioned_report' and i.severity=='informational' for i in result.issues)
    assert result.status=='ready_for_staff_review'

@pytest.mark.parametrize('reference,actual,expected',[('kitten','sitting',.5),('abc','abc',0),('abc','',1),('a','ab',1)])
def test_character_error_rate(reference,actual,expected):
    from evaluation.pilot import character_error_rate
    assert character_error_rate(reference,actual)==expected


def test_synthetic_localization():
    from evaluation.pilot import localization
    result=localization([{'line':1,'text':'Example value','box':[0,0,10,10]}],[{'text':'Example value','box':[0,0,10,10]}])
    assert result['mean_matched_line_iou']==1 and result['matched_lines']==1
