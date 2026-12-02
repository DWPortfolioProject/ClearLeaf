import json
import pytest
from referral_bot.documents import read_document, virtual_pages
from referral_bot.extraction import Ollama, REFINED_MODEL, reconcile, validate_evidence
from referral_bot.rules import review
from referral_bot.service import validate_coverage, process, add_upload
from referral_bot.storage import Store


def model_doc():
    return read_document('synthetic.txt',b'SPECIALIST CONSULTATION REQUEST\nPatient name: Fictional Reed\nDate of birth: 1985-01-23\nPatient phone: 202-555-0191\nReferring clinician: Dr Fictional\nReferring organization: Test Practice\nDirect referral contact: test@example.invalid\nRequested specialty: Cardiology\nRequested service: Review the documented symptoms\nReferral date: 2026-11-19\nThe patient describes a racing heart.\nNo known drug allergies.','synthetic')


def reply(bad=True):
    rows=[dict(field='allergies',value='No known drug allergies.',line=12)]
    rows.append(dict(field='presenting_complaint',value='invented symptom' if bad else 'a racing heart',line=11))
    return json.dumps(dict(document_type='referral_request',candidates=rows,incomplete=False))


def test_bad_value_is_withheld_after_one_repair_without_discarding_verified_fields():
    doc=model_doc();client=Ollama(REFINED_MODEL);calls=[]
    def complete(system,content,schema):calls.append(content);return reply()
    client.complete=complete
    extracted=client.extract(doc)
    assert len(calls)==2 and client.retries==1 and 'Unsupported value for presenting_complaint' in calls[1]
    validate_evidence(extracted,[doc]);validate_coverage(extracted,doc)
    checked=review(reconcile({doc.document_id:extracted}),[doc])
    assert checked.facts.values['allergies']=='No known drug allergies.'
    assert checked.facts.values['presenting_complaint'] is None
    assert checked.facts.states['presenting_complaint']=='unverified'
    assert checked.status=='needs_manual_review'
    assert any(i.code=='extraction_value_review' and i.severity=='required' for i in checked.issues)
    assert 'AI-proposed' not in checked.draft
    corrected=review(reconcile({doc.document_id:extracted}),[doc],corrections={'presenting_complaint':'a racing heart'})
    assert not any(i.code=='extraction_value_review' and i.severity=='required' for i in corrected.issues)
    assert corrected.facts.rejected_candidates==checked.facts.rejected_candidates


def test_successful_repair_needs_no_extra_review_and_does_not_add_calls():
    doc=model_doc();client=Ollama(REFINED_MODEL);answers=iter([reply(),reply(False)])
    client.complete=lambda *args:next(answers)
    extracted=client.extract(doc)
    assert client.retries==1 and not extracted.rejected_candidates
    assert any(c.value=='a racing heart' for c in extracted.candidates)


def test_withheld_value_is_visible_even_when_another_value_for_same_field_is_accepted():
    doc=model_doc();client=Ollama(REFINED_MODEL)
    payload=json.loads(reply());payload['candidates'].append(dict(field='presenting_complaint',value='a racing heart',line=11))
    client.complete=lambda *args:json.dumps(payload)
    checked=review(reconcile({'synthetic':client.extract(doc)}),[doc])
    assert checked.facts.values['presenting_complaint']=='a racing heart'
    assert any(i.code=='extraction_value_review' and i.severity=='required' for i in checked.issues)


@pytest.mark.parametrize('candidate',[dict(field='presenting_complaint',value='a racing heart',line=999),dict(field='presenting_complaint',value='a racing heart',line=11,end_line=999)])
def test_invalid_citations_still_fail_whole_job_and_do_not_create_cache(tmp_path,candidate):
    store=Store(tmp_path);cid=store.new_case();doc=model_doc();add_upload(store,cid,doc.filename,doc.pages[0].text.encode())
    client=Ollama(REFINED_MODEL);client.check=lambda:None
    client.complete=lambda *a:json.dumps(dict(document_type='referral_request',candidates=[candidate],incomplete=False))
    with pytest.raises(ValueError,match='outside this chunk'):process(store,cid,client=client)
    assert store.get(cid)['status']=='processing_failed' and store.get(cid)['result'] is None
    with store.connect() as db:assert db.execute('select count(*) from extraction_cache').fetchone()[0]==0


def test_virtual_pages_preserve_exact_text_whole_lines_and_paragraphs():
    text=('A complete source statement.\n'*230)+'\nMedications: Test medicine 0.25 mg once daily\nPatient phone: 202-555-0191\n'
    pages=list(virtual_pages(text))
    assert len(pages)>1 and ''.join(pages)==text and all(len(p)<=6000 for p in pages)
    assert any('Medications: Test medicine 0.25 mg once daily\nPatient phone: 202-555-0191' in p for p in pages)
    assert all(p.endswith(('\n','\r')) for p in pages[:-1])
    with pytest.raises(ValueError,match='line exceeds'):list(virtual_pages('x'*6001))


def test_reprocessing_refreshes_old_text_page_boundaries(tmp_path):
    store=Store(tmp_path);cid=store.new_case();add_upload(store,cid,'old.txt',model_doc().pages[0].text.encode())
    doc=store.documents(cid)[0];doc.pages[0].method='text';store.update_document(doc)
    process(store,cid,'baseline')
    assert store.documents(cid)[0].pages[0].method=='text_lines_v2'
