import json
from datetime import date
from pathlib import Path
import pytest
from referral_bot.documents import read_document
from referral_bot.dates import assess_date
from referral_bot.extraction import baseline, reconcile, Ollama, REFINED_MODEL, validate_evidence
from referral_bot.rules import review, intake_summary
from referral_bot.policy import load_policy
from referral_bot.storage import Store
from referral_bot.service import process, change_date_order


def test_compact_model_input_preserves_source_spaces_unicode_and_line_numbers(monkeypatch):
    monkeypatch.setenv('REFERRAL_WHOLE_PAGE','0')  # this test covers the leftover-lines mode
    text='CLINIC NOTE\nThe patient describes a fictional symptom.\nPatient name: Fictional Compact\nMedications: Fictional agent 0.05 µg — stopped'
    doc=read_document('compact.txt',text.encode(),'compact')
    client=Ollama(REFINED_MODEL);captured=[]
    def complete(system,content,schema):
        captured.append(content)
        return json.dumps({'document_type':'clinic_note','incomplete':False,'candidates':[]})
    client.complete=complete
    result=client.extract(doc)
    payload=json.loads(captured[0])
    assert payload['source_lines']==[{'line':2,'text':text.splitlines()[1]}]
    assert next(c.value for c in result.candidates if c.field=='medications')=='Fictional agent 0.05 µg — stopped'
    assert len(captured[0])<len(json.dumps(payload))
    assert '\\u' not in captured[0]

def evaluate(text, order='auto'):
    doc=read_document('unknown.txt',text.encode(),'d')
    policy=load_policy();policy['date_order']=order
    result=review(reconcile({'d':baseline(doc)}),[doc],policy=policy,as_of=date(2026,11,20))
    return doc,result

@pytest.mark.parametrize('raw,order,status,iso',[
    ('22/12/1944 (Age 81)','auto','resolved','1944-12-22'),
    ('03/04/2026','auto','ambiguous',None),('03/04/2026','DMY','resolved','2026-04-03'),
    ('03/04/2026','MDY','resolved','2026-03-04'),('29/02/2024','auto','resolved','2024-02-29'),
    ('29/02/2025','auto','invalid',None),('12/22/1944','auto','resolved','1944-12-22'),
    ('22 December 1944','auto','resolved','1944-12-22'),('December 22, 1944','auto','resolved','1944-12-22')])
def test_dates(raw,order,status,iso):
    assessment=assess_date(raw,order,birth=True)
    assert (assessment['status'],assessment['iso'])==(status,iso)

def test_known_ecg_development_fixture():
    fixture=Path(__file__).resolve().parent/'fixtures/failed-ecg.pdf'
    doc=read_document('ignored-name.pdf',fixture.read_bytes(),'ecg')
    extraction=baseline(doc);validate_evidence(extraction,[doc])
    result=review(reconcile({'ecg':extraction}),[doc],as_of=date(2026,11,20))
    v=result.facts.values
    assert extraction.document_type=='supplement'
    assert v['patient_dob']=='1944-12-22'
    assert v['patient_address']=='289 Castlereagh Rd, Willoughby NSW 2068'
    assert v['patient_name']=='Ruth Scarlett Jenkins' and v['patient_local_id']=='507312'
    assert '(Age 81)' in next(c.evidence.quote for c in result.facts.candidates if c.field=='patient_dob')
    assert 'No acute ST-segment changes' in v['diagnostic_results']
    assert 'Normal sinus rhythm.' in v['diagnostic_results']
    assert all(v[f] is None for f in ('referral_date','requested_priority','referring_clinician','referrer_phone','referrer_fax','referrer_email','patient_phone','requested_specialty','imaging_results'))
    details=result.facts.document_details['ecg']['facts']
    assert any(x['key']=='requesting_clinician' and x['value']=='Dr P. Nguyen' for x in details)
    assert any(x['key']=='reporting_clinician' and x['value']=='A/Prof Andrew Goldstein, FRACP' for x in details)
    assert any(x['key']=='examination_date' and x['normalized_value']=='2026-04-29' for x in details)
    assert not any(i.code=='conflict' for i in result.issues)
    assert result.status=='supporting_documents_only'
    assert [i.code for i in result.issues if i.severity=='required']==['missing_referral_request']
    assert 'Provider identifier: TRN-PROV-79822' in intake_summary(result)

def test_wrong_role_model_output_cannot_override_labelled_report_blocks():
    doc=read_document('fake-diagnosis-URGENT.txt',b'ECG REPORT\nPatient name: Fictional Noor\nDate of birth: 22/12/1944\nAddress\n12 Test Road\nExample NSW 2000\nREPORTED BY\nDr Fictional Author\nProvider No.: TEST-9988\nExamination date: 29/04/2026\nFINDINGS\nNo acute changes','d')
    doc.pages[0].text=doc.pages[0].text.replace('ECG REPORT\n','ECG REPORT\nAn unlabelled narrative passage.\n')
    client=Ollama(REFINED_MODEL)
    client.complete=lambda *a: json.dumps({'document_type':'referral_request','incomplete':False,'candidates':[
        {'field':'referrer_phone','value':'TEST-9988','line':10},
        {'field':'referring_clinician','value':'Dr Fictional Author','line':9},
        {'field':'patient_address','value':'12 Test Road','line':6},
        {'field':'referral_date','value':'29/04/2026','line':11}]})
    from referral_bot.extraction import cross_check
    from referral_bot.models import Extraction,Candidate,Evidence
    fake=json.loads(client.complete())
    result=cross_check(doc,Extraction(document_type='referral_request',candidates=[Candidate(
        field=c['field'],value=c['value'],evidence=Evidence(document_id=doc.document_id,page=1,line=c['line'],quote=doc.pages[0].text.splitlines()[c['line']-1])) for c in fake['candidates']]))
    client.complete=lambda *a:json.dumps({'document_type':'supplement','incomplete':False,'candidates':[]})
    validate_evidence(client.extract(doc),[doc])
    assert result.document_type=='supplement'
    assert not any(c.field in ('referrer_phone','referral_date','referring_clinician') for c in result.candidates)
    assert next(c.value for c in result.candidates if c.field=='patient_address')=='12 Test Road Example NSW 2000'
    assert result.rejected_candidates


def test_fully_labelled_sources_do_not_call_the_model_and_preserve_coverage():
    doc=read_document('fast.txt',b'REFERRAL REQUEST\nPatient name: Fictional Fast\nMedications: Fictional agent 0.05 mg, stopped\nClinical question: Is assessment needed?','fast')
    client=Ollama(REFINED_MODEL)
    def unexpected(*args):raise AssertionError('Redundant model call')
    client.complete=unexpected
    result=client.extract(doc)
    assert result.document_details['model_processing']=='not_needed_fully_labelled'
    assert result.coverage=={1:4}
    assert [c.model_dump() for c in result.candidates]==[c.model_dump() for c in baseline(doc).candidates]
    doc.pages[0].text+='\nMedical history: transmission interrupted'
    assert client.extract(doc).incomplete


def test_unclassified_narrative_still_uses_model_even_after_labelled_fields():
    doc=read_document('narrative.txt',b'REFERRAL REQUEST\nThis referral concerns Fictional Narrative.\nDate of birth: 1980-01-01','narrative')
    client=Ollama(REFINED_MODEL);calls=[]
    def complete(*args):
        calls.append(args)
        return json.dumps({'document_type':'referral_request','incomplete':False,'candidates':[{'field':'patient_name','value':'Fictional Narrative','line':2}]})
    client.complete=complete
    result=client.extract(doc)
    assert len(calls)==1 and any(c.field=='patient_name' and c.value=='Fictional Narrative' for c in result.candidates)


@pytest.mark.parametrize('heading',['CLINIC NOTE','Cardiology Clinic Note','OUTPATIENT CLINIC NOTE','SYNTHETIC CLINIC NOTE'])
def test_clinic_headings_match_titles_only(heading):
    from referral_bot.source_layout import heading_kind
    assert heading_kind(heading)=='clinic_note'


@pytest.mark.parametrize('sentence',[
    'This clinic note concerns Fictional Beatrice Rowan.',
    'The clinic note was supplied yesterday.',
    'A clinic note is pending.',
    'This is a clinic note'])
def test_clinic_note_mentions_are_not_document_headings(sentence):
    from referral_bot.source_layout import heading_kind
    assert heading_kind(sentence) is None


@pytest.mark.parametrize('heading',['ECG REPORT','12-lead ECG report','MRI Brain Report (Final)','Final Laboratory Report','PATHOLOGY REPORT — AMENDED','Authorization Approval','PROCEDURE NOTE','ADDENDUM'])
def test_supporting_headings_match_titles(heading):
    from referral_bot.source_layout import heading_kind
    assert heading_kind(heading)=='supplement'


@pytest.mark.parametrize('sentence',['ECG report shows no acute changes.','Clinical report findings were discussed.','Patient has a report','This report concerns Fictional Patient.'])
def test_report_mentions_are_not_document_headings(sentence):
    from referral_bot.source_layout import heading_kind
    assert heading_kind(sentence) is None


def test_clinic_identity_sentence_is_sent_to_model_and_can_establish_report_identity():
    doc=read_document('narrative.txt',b'CLINIC NOTE\nThis clinic note concerns Fictional Named Person.\nDate of birth: 1980-01-01\nPatient local ID: NARRATIVE\nFamily history: Mother has asthma','narrative')
    client=Ollama(REFINED_MODEL);calls=[]
    def complete(*args):
        calls.append(args)
        return json.dumps({'document_type':'clinic_note','incomplete':False,'candidates':[{'field':'patient_name','value':'Fictional Named Person','line':2}]})
    client.complete=complete
    extraction=client.extract(doc)
    result=review(reconcile({'narrative':extraction}),[doc])
    assert len(calls)==1
    assert result.facts.values['patient_name']=='Fictional Named Person'
    assert result.facts.values['family_history']=='Mother has asthma'
    assert result.facts.values['active_problems'] is None
    assert len(extraction.document_details['sections'])==1


def test_clinic_identity_sentence_reaches_model_and_keeps_correct_source_line():
    doc=read_document('note.txt',b'CLINIC NOTE\nThis clinic note concerns Fictional Beatrice Rowan.\nDate of birth: 1988-03-21\nPatient local ID: DM403\nFamily history: Father had dermatitis','note')
    client=Ollama(REFINED_MODEL);calls=[]
    def complete(system,content,schema):
        calls.append(json.loads(content))
        return json.dumps({'document_type':'clinic_note','incomplete':False,'candidates':[{'field':'patient_name','value':'Fictional Beatrice Rowan','line':2}]})
    client.complete=complete
    extraction=client.extract(doc)
    assert len(calls)==1
    assert [s['line'] for s in extraction.document_details['sections']]==[1]
    candidate=next(c for c in extraction.candidates if c.field=='patient_name')
    assert candidate.evidence.line==2 and candidate.value=='Fictional Beatrice Rowan'
    result=review(reconcile({'note':extraction}),[doc])
    assert result.facts.values['family_history']=='Father had dermatitis'
    assert not any(i.code in ('attachment_identity','provisional_identity_unverified') for i in result.issues)

def test_unknown_document_and_ambiguous_date_remain_unverified():
    _,result=evaluate('Unknown layout\nPatient name: Fictional Nobody\nDate of birth: 03/04/2026\nProvider phone: TEST-PROVIDER-456')
    assert result.facts.document_types=={'d':'other'}
    assert result.facts.values['patient_dob'] is None
    assert any(i.code=='date_ambiguous' for i in result.issues)
    assert result.status!='ready_for_staff_review'

def test_report_only_wrong_patient_cannot_supply_clinical_entries():
    docs=[read_document('a.txt',b'ECG REPORT\nPatient name: Fictional One\nPatient local ID: ONE\nFINDINGS\nNo acute changes','a'),
          read_document('b.txt',b'ECG REPORT\nPatient name: Fictional Two\nPatient local ID: TWO\nFINDINGS\nSinus rhythm','b')]
    result=review(reconcile({d.document_id:baseline(d) for d in docs}),docs)
    assert not result.facts.clinical_entries
    assert result.status!='ready_for_staff_review'

def test_date_order_recheck_is_atomic_and_never_calls_model(tmp_path,monkeypatch):
    from referral_bot.service import add_upload
    store=Store(tmp_path);cid=store.new_case()
    add_upload(store,cid,'synthetic.txt',b'ECG REPORT\nPatient name: Fictional Date\nDate of birth: 03/04/1944\nPatient local ID: DATE\nExamination date: 04/05/2026\nFINDINGS\nNo acute changes')
    process(store,cid,engine='baseline')
    before=store.get(cid);doc=store.documents(cid)[0]
    original=(tmp_path/doc.original_path).read_bytes()
    monkeypatch.setattr(Ollama,'complete',lambda *a:pytest.fail('Date recheck called model'))
    result=change_date_order(store,cid,doc.document_id,'DMY',expected_revision=before['revision'])
    assert result.facts.values['patient_dob']=='1944-04-03'
    assert store.get(cid)['revision']==before['revision']+1
    assert store.get(cid)['approved_revision'] is None
    assert result.metadata['staff_verifications']=={}
    assert store.events(cid)[-1]['kind']=='document_date_order_changed'
    assert (tmp_path/doc.original_path).read_bytes()==original
    with pytest.raises(ValueError):change_date_order(store,cid,doc.document_id,'MDY',expected_revision=before['revision'])

def test_combined_document_keeps_section_roles():
    _,result=evaluate('REFERRAL REQUEST\nPatient name: Fictional Combined\nDate of birth: 1944-12-22\nReferring clinician: Dr Fictional Referrer\nReferral date: 2026-11-01\nECG REPORT\nREPORTED BY\nDr Fictional Reporter\nExamination date: 2026-10-31\nFINDINGS\nNo acute changes')
    assert result.facts.values['referring_clinician']=='Dr Fictional Referrer'
    assert result.facts.values['referral_date']=='2026-11-01'
    assert result.facts.values['diagnostic_results']=='No acute changes'
    assert not result.metadata['supporting_documents_only']

def test_compound_values_and_report_priority_are_metadata():
    _,result=evaluate('ECG REPORT\nPatient name: Fictional Compound | Date of birth: 22/12/1944 | Patient local ID: COMPOUND\nReport Priority\nRoutine\nExamination Date\n29/04/2026\nFINDINGS\nNo acute changes')
    assert result.facts.values['patient_dob']=='1944-12-22'
    assert result.facts.values['patient_name']=='Fictional Compound'
    assert result.facts.values['patient_local_id']=='COMPOUND'
    assert any(item['key']=='report_priority' and item['value']=='Routine' for item in result.facts.document_details['d']['facts'])
    assert result.facts.values['requested_priority'] is None

def test_equivalent_dates_reconcile_before_conflicts():
    _,result=evaluate('REFERRAL REQUEST\nPatient name: Fictional Date\nDate of birth: 22/12/1944\nDate of birth: 1944-12-22')
    assert result.facts.values['patient_dob']=='1944-12-22'
    assert not any(i.code=='conflict' and i.field=='patient_dob' for i in result.issues)

def test_ambiguous_reading_order_requires_source_review():
    _,result=evaluate('ECG REPORT\nPatient name: Fictional Ambiguous    Date of birth: 22/12/1944\nFINDINGS\nNo acute changes')
    assert any(i.code=='source_review' for i in result.issues)
    assert not result.facts.clinical_entries

def test_ambiguous_date_survives_repeated_review():
    doc,result=evaluate('ECG REPORT\nPatient name: Fictional Ambiguity\nDate of birth: 03/04/1944\nPatient local ID: ABC\nFINDINGS\nNo acute changes')
    assert any(i.code=='date_ambiguous' for i in review(result.facts,[doc]).issues)
    doc.date_order='MDY'
    revised=review(result.facts,[doc])
    assert revised.facts.values['patient_dob']=='1944-03-04'
    assert not any(i.code=='date_ambiguous' for i in revised.issues)

def test_staff_correction_resolves_invalid_date_but_preserves_original():
    doc,result=evaluate('ECG REPORT\nPatient name: Fictional Correction\nPatient local ID: CORR\nDate of birth: 31/02/1944\nFINDINGS\nNo acute changes')
    corrected=review(result.facts,[doc],corrections={'patient_dob':'1944-02-22'})
    assert corrected.facts.values['patient_dob']=='1944-02-22'
    assert not any(i.code=='date_invalid' and i.field=='patient_dob' and i.severity=='required' for i in corrected.issues)
    assert any(i.code=='source_date_corrected' and i.evidence[0].quote.endswith('31/02/1944') for i in corrected.issues)
    assert any(c.raw_value=='31/02/1944' or c.value=='31/02/1944' for c in corrected.facts.source_candidates)
    invalid=review(result.facts,[doc],corrections={'patient_dob':'still invalid'})
    assert any(i.code=='date_invalid' and i.severity=='required' for i in invalid.issues)

def test_a_negative_sentence_cannot_establish_a_referral_request():
    _,result=evaluate('This is not a referral\nPatient name: Fictional Negative\nDate of birth: 1944-12-22')
    assert result.facts.document_types['d']=='other'
    assert result.metadata['supporting_documents_only']

def test_ambiguous_original_still_requires_an_explicit_date_order():
    doc,result=evaluate('ECG REPORT\nPatient name: Fictional Order\nDate of birth: 03/04/1944\nPatient local ID: ORDER')
    corrected=review(result.facts,[doc],corrections={'patient_dob':'1944-04-03'})
    assert any(i.code=='date_ambiguous' and i.severity=='required' for i in corrected.issues)
    doc.date_order='DMY'
    corrected=review(result.facts,[doc],corrections={'patient_dob':'1944-04-03'})
    assert not any(i.code=='date_ambiguous' for i in corrected.issues)

def test_table_headers_cannot_become_patient_values():
    doc,result=evaluate('REFERRAL REQUEST\nPatient name | Date of birth\nFictional Table Review | 1944-12-22')
    assert result.facts.values['patient_name']=='Fictional Table Review'
    assert result.facts.values['patient_dob']=='1944-12-22'
    validate_evidence(baseline(doc),[doc])
    doc,result=evaluate('REFERRAL REQUEST\nPatient name | Date of birth\nFictional Table Review | 1944-12-22 | extra column')
    assert result.facts.values['patient_name'] is None
    assert any(i.code=='source_review' for i in result.issues)
    client=Ollama(REFINED_MODEL)
    client.complete=lambda *args:json.dumps({'document_type':'referral_request','incomplete':False,'candidates':[{'field':'patient_name','value':'Date of birth','line':2}]})
    assert not client.extract(doc).candidates
