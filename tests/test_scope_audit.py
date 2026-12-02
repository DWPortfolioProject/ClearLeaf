import json
import pytest
from referral_bot.documents import read_document
from referral_bot.models import Page
from referral_bot.extraction import baseline,reconcile,validate_evidence,Ollama
from referral_bot.rules import review,intake_summary,load_policy
from referral_bot.service import add_upload,process,change_date_order
from referral_bot.storage import Store
from referral_bot.intake_bundle.scripts.review_details import report_details
from referral_bot.completeness import make_verification,report_key
from tests.test_completeness import TODAY
from tests.test_intake_bundle import report,report_policy
from tests.test_completeness import calculate,active


@pytest.mark.parametrize('status,blocked',[('Final',False),('Withdrawn',True),('Cancelled',True)])
def test_vertical_report_status_is_checked(status,blocked):
    policy,_=report_policy(final=True)
    doc=report(status);doc.pages[0].text=doc.pages[0].text.replace('Report status: '+status,'Report status\n'+status)
    result,_=calculate(policy=policy,additional=[doc])
    row=next(iter(result.metadata['report_checks'].values()))['matches'][0]
    assert row['status']==status.casefold()
    assert bool(active(result,'missing_report'))is blocked


def test_report_content_and_dates_can_continue_on_next_page():
    policy,_=report_policy(final=True,age=30)
    doc=report();doc.pages[0].text=doc.pages[0].text.split('Report status:')[0].rstrip()
    doc.pages.append(Page(number=2,text='Report status\nFinal\nStudy date\n2026-11-05\nIssue date\n2026-11-10\nImaging results: Fictional source finding'))
    result,_=calculate(policy=policy,additional=[doc])
    row=next(iter(result.metadata['report_checks'].values()))['matches'][0]
    assert row['status']=='final'and row['study_date']=='2026-11-05'and row['content_evidence'][0]['page']==2
    assert not active(result,'missing_report')


def test_report_section_stops_before_a_different_document_heading():
    _,req=report_policy()
    doc=report();doc.pages[0].text=doc.pages[0].text.split('Imaging results:')[0]+'REFERRAL REQUEST\nImaging results: This is only a sender summary'
    facts=reconcile({'report':baseline(doc)})
    row=report_details(req,facts,[doc],{'report'})[0]
    assert not row['content_present']


def test_narrative_report_mention_cannot_satisfy_supplied_report():
    policy,_=report_policy()
    doc=report();doc.pages[0].text=doc.pages[0].text.replace('SYNTHETIC IMAGING REPORT','This IMAGING REPORT describes a prior investigation')
    result,_=calculate(policy=policy,additional=[doc])
    assert active(result,'missing_report')


def test_joined_report_heading_uses_shared_source_classification():
    _,req=report_policy();req.update(name='ECG REPORT',kind='diagnostic_results')
    doc=report();doc.pages[0].text=doc.pages[0].text.replace('IMAGING REPORT','ECGREPORT').replace('Imaging results:','Diagnostic results:')
    rows=report_details(req,reconcile({'report':baseline(doc)}),[doc],{'report'})
    assert len(rows)==1 and rows[0]['content_present']


def test_date_change_cannot_refresh_an_outdated_extraction(tmp_path):
    store=Store(tmp_path);cid=store.new_case()
    add_upload(store,cid,'a.txt',b'ECG REPORT\nPatient name: Fictional Reader\nPatient local ID: R17\nPatient dob: 03/04/1980\nFindings\nDocumented finding')
    process(store,cid,engine='baseline')
    case=store.get(cid);raw=json.loads(case['raw_result']);raw['metadata']['review_sha256']='outdated'
    with store.connect()as con:con.execute('update cases set raw_result=? where id=?',(json.dumps(raw),cid))
    before=store.get(cid);doc=store.documents(cid)[0]
    with pytest.raises(ValueError,match='Reprocess'):
        change_date_order(store,cid,doc.document_id,'DMY',expected_revision=before['revision'])
    assert store.get(cid)==before and store.documents(cid)[0].date_order is None


def test_date_change_preserves_original_processing_provenance(tmp_path):
    store=Store(tmp_path);cid=store.new_case()
    add_upload(store,cid,'a.txt',b'ECG REPORT\nPatient name: Fictional Reader\nPatient local ID: R17\nPatient dob: 03/04/1980')
    original=process(store,cid,engine='baseline');case=store.get(cid);doc=store.documents(cid)[0]
    assert original.metadata.get('prompt_sha256')
    revised=change_date_order(store,cid,doc.document_id,'DMY',expected_revision=case['revision'])
    for name in ('prompt_sha256','num_predict','num_ctx','seed','thinking','calls','extraction_chunk_chars'):
        assert name in revised.metadata and revised.metadata[name]==original.metadata[name]


def test_staff_confirmation_on_continuation_cannot_override_withdrawal():
    policy,req=report_policy(final=True)
    doc=report('Withdrawn');doc.pages.append(Page(number=2,text='Imaging results: Continued source finding'))
    result,documents=calculate(policy=policy,additional=[doc])
    key=report_key(req)
    confirmation=make_verification(key,'present','Checked second report page',result.facts,documents,policy,'report',2,final=True)
    revised=review(result.facts,documents,policy=policy,resolutions={'staff_verifications':{key:confirmation}},as_of=TODAY)
    assert active(revised,'missing_report')
    rows=revised.metadata['report_checks'][key]['matches']
    assert len(rows)==1 and rows[0]['withdrawn'] and rows[0]['pages']==[1,2]


def test_withheld_ocr_reading_keeps_field_linked_warning():
    from tests.test_workflow import docs
    documents=docs();c=next(c for c in baseline(documents[0]).candidates if c.field=='patient_phone')
    page=documents[0].pages[0];page.warnings=['Disputed reading'];page.regions=[{'line':c.evidence.line,'score':.99,'requires_review':True}]
    facts=reconcile({d.document_id:baseline(d)for d in documents})
    facts.candidates=[x for x in facts.candidates if x.field!='patient_phone'];facts.source_candidates=list(facts.candidates)
    facts.rejected_candidates.append({'candidate':c.model_dump(),'reason':'OCR disagreement requires source review.'})
    result=review(facts,documents)
    assert result.metadata['field_source_warnings']['patient_phone']


def test_summary_overview_includes_medication_currentness_and_report_checks():
    policy,_=report_policy()
    result,_=calculate(policy=policy,additional=[report()])
    overview=intake_summary(result).split('Patient and coverage')[0]
    assert 'Medication documentation:'in overview and 'list currentness:'in overview and 'Required reports:'in overview


@pytest.mark.parametrize('other_patient',[False,True])
def test_combined_referral_and_note_match_by_section(other_patient):
    from tests.test_workflow import docs
    documents=docs();referral=documents[0]
    note=documents[1].pages[0].text
    if other_patient:note=note.replace('Patient name:', 'Patient name: Another')
    referral.pages.append(Page(number=2,text=note))
    policy=load_policy();policy['require_matching_note']=True
    result=review(reconcile({referral.document_id:baseline(referral)}),[referral],policy=policy)
    assert bool(active(result,'missing_attachment'))is other_patient
    if other_patient:assert active(result,'mixed_patient_packet')


@pytest.mark.parametrize('text',['Sister needs an interpreter','If the patient needs an interpreter, request one','Patient may need an interpreter','Spanish surname','Wheelchair access'])
def test_accommodation_does_not_infer_patient_language_or_need(text):
    doc=read_document('source.txt',('REFERRAL REQUEST\nAccommodations: '+text).encode(),'d')
    ex=baseline(doc)
    assert not any(c.field in ('interpreter_needed','preferred_language','patient_expectations')for c in ex.candidates)


@pytest.mark.parametrize('flag',['recovery_method','requires_review','numeric_disagreement'])
def test_high_score_ocr_warnings_still_link_to_the_affected_field(flag):
    from tests.test_workflow import docs
    documents=docs();page=documents[0].pages[0]
    c=next(c for c in baseline(documents[0]).candidates if c.field=='patient_phone')
    page.warnings=['Check independently recovered text'];page.regions=[{'line':c.evidence.line,'score':.99,flag:True}]
    result=review(reconcile({d.document_id:baseline(d)for d in documents}),documents)
    assert result.metadata['field_source_warnings']['patient_phone'][0]['evidence']['line']==c.evidence.line


def test_summary_keeps_page_warnings_when_no_field_can_be_linked():
    doc=read_document('report.txt',b'ECG REPORT\nPatient name: Fictional Reader\nPatient local ID: R17\nUnrecognized reading','r')
    doc.pages[0].warnings=['An unreadable image region requires original-source review']
    result=review(reconcile({'r':baseline(doc)}),[doc])
    assert 'An unreadable image region requires original-source review'in intake_summary(result)
    assert 'Processing coverage'in intake_summary(result)


@pytest.mark.parametrize('value',['Interpreter requested; confirm language with patient','No interpreter needed'])
def test_explicit_interpreter_need_in_accommodations_is_not_lost(value):
    doc=read_document('a.txt',('REFERRAL REQUEST\nAccommodations: '+value).encode(),'a')
    ex=baseline(doc);validate_evidence(ex,[doc])
    assert next(c.value for c in ex.candidates if c.field=='interpreter_needed')==value
    assert not any(c.field=='preferred_language'for c in ex.candidates)


@pytest.mark.parametrize('value',['Spanish speaker; wheelchair access','Mother needs an interpreter','Consider interpreter if needed'])
def test_needs_are_not_inferred_from_language_family_or_plans(value):
    doc=read_document('a.txt',('REFERRAL REQUEST\nAccommodations: '+value).encode(),'a')
    assert not any(c.field=='interpreter_needed'for c in baseline(doc).candidates)


@pytest.mark.parametrize('value',['Receptionist needs an interpreter','Neighbour requires an interpreter','Employer requests an interpreter'])
def test_other_explicit_subjects_are_not_patient_interpreter_needs(value):
    doc=read_document('a.txt',('REFERRAL REQUEST\nAccommodations: '+value).encode(),'a')
    assert not any(c.field=='interpreter_needed'for c in baseline(doc).candidates)
