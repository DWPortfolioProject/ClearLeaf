import json
from pathlib import Path
import pytest
from referral_bot.documents import read_document
from referral_bot.extraction import baseline, reconcile
from referral_bot.rules import review
from referral_bot.service import process, add_upload
from referral_bot.storage import Store
from tests.test_workflow import docs, calculate

def test_unknown_routing():
    ds=docs()
    result=calculate(ds,corrections={'requested_specialty':'Unlisted specialty'})
    assert result.status=='needs_routing_review'

def test_priority_not_inferred():
    ds=docs()
    import re
    ds[0].pages[0].text=re.sub(r'(?m)^Sender-requested priority.*$','',ds[0].pages[0].text)
    ds[0].pages[0].text+='\nClinical context: alarming symptoms described in synthetic narrative.\n'
    assert calculate(ds).facts.values['requested_priority'] is None

def test_unreadable_cannot_be_waived():
    ds=docs()+[read_document('broken.pdf',b'broken','broken')]
    facts=reconcile({d.document_id:baseline(d) for d in ds})
    result=review(facts,ds,resolutions={'processing_error:':'Staff checked'})
    assert result.status=='needs_manual_review'

def test_staff_correction_retains_original(tmp_path):
    store=Store(tmp_path); case=store.new_case()
    for doc in docs(): add_upload(store,case,doc.filename,doc.pages[0].text.encode())
    original=process(store,case,'baseline')
    changed=review(original.facts,store.documents(case),corrections={'patient_phone':'202-555-0198'})
    store.save_review(case,changed,{'patient_phone':'202-555-0198'},{},'Corrected from staff transcription',changed.draft,expected_revision=store.get(case)['revision'])
    row=store.get(case)
    assert json.loads(row['raw_result'])['facts']['values']['patient_phone']==original.facts.values['patient_phone']
    assert json.loads(row['result'])['facts']['values']['patient_phone']=='202-555-0198'

def test_empty_case_does_not_finish_ready(tmp_path):
    store=Store(tmp_path); case=store.new_case()
    with pytest.raises(ValueError): process(store,case,'baseline')
    assert store.get(case)['status']=='processing_failed'

def test_replace_bad_scan_without_deleting_history(tmp_path):
    store=Store(tmp_path); case=store.new_case()
    add_upload(store,case,'corrupt.pdf',b'not a pdf')
    bad=store.documents(case)[0]
    for doc in docs(): add_upload(store,case,doc.filename,doc.pages[0].text.encode())
    assert process(store,case,'baseline').status=='needs_manual_review'
    store.set_document_excluded(case,bad.document_id,True,'Superseded by the readable synthetic originals.')
    assert process(store,case,'baseline').status=='ready_for_staff_review'
    assert (store.root/bad.original_path).exists()
    assert any(e['kind']=='document_excluded' for e in store.events(case))
    store.set_document_excluded(case,bad.document_id,False,'Testing restoration.')
    assert process(store,case,'baseline').status=='needs_manual_review'

def test_successful_retry_not_erased_by_old_job_recovery(tmp_path):
    store=Store(tmp_path); case=store.new_case()
    for doc in docs(): add_upload(store,case,doc.filename,doc.pages[0].text.encode())
    store.start_job(case)  # Simulate a stopped request with no completion callback.
    result=process(store,case,'baseline')
    assert result.status=='ready_for_staff_review'
    assert Store(tmp_path).recover_jobs()==0
    assert store.get(case)['result'] is not None
    event=next(e for e in store.events(case) if e['kind']=='processing_finished')
    assert json.loads(event['payload'])['result']['facts']['values']==result.facts.values
