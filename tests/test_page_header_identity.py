import pytest
from referral_bot.documents import read_document
from referral_bot.models import Page
from referral_bot.extraction import baseline,reconcile,validate_evidence
from referral_bot.rules import review


@pytest.mark.parametrize('header,matched',[
    ('MRN: 00843752 | King, H. | TEST-42',True),
    ('MRN: 00843752 | King, H. L. | TEST-42',True),
    ('MRN: 00843752 | King, J. | TEST-42',False),
    ('MRN: 843752 | King, H. | TEST-42',False),
    ('MRN: 00843752 | Different, H. | TEST-42',False)])
def test_page_header_alias_requires_full_name_and_exact_local_id(header,matched):
    doc=read_document('assessment.txt',b'Speech Pathology Assessment\nPatient name: Helen Laura King\nPatient local ID: 00843752\nDate of birth: 1960-05-26','assessment')
    doc.pages.append(Page(number=2,text=header+'\nExamination findings: Documented synthetic finding'))
    extraction=baseline(doc);validate_evidence(extraction,[doc])
    result=review(reconcile({'assessment':extraction}),[doc])
    codes={i.code for i in result.issues}
    assert ('mixed_patient_packet' not in codes)==matched
    assert bool(result.facts.values['examination_findings'])==matched
    assert any(d['key']=='page_header_name' for d in extraction.document_details['facts'])
    if matched:assert result.facts.values['patient_name']=='Helen Laura King'


def test_assessment_sections_preserve_findings_and_keep_future_therapy_as_metadata():
    text='Speech Pathology Assessment\nPatient name: Fictional Reader\nPatient local ID: X42\nREASON FOR REFERRAL\nReview after a documented event.\nRELEVANT BACKGROUND\nHistorical fictional condition.\nASSESSMENT FINDINGS\nAphasia Type\nDocumented expressive finding\nScore\n52/100\nFUNCTIONAL COMMUNICATION\nCommunicates using gestures.\nTHERAPY GOALS\nImprove naming accuracy.\nTHERAPY PLAN\nOutpatient therapy planned post-discharge.'
    doc=read_document('assessment.txt',text.encode(),'assessment')
    extraction=baseline(doc);validate_evidence(extraction,[doc])
    result=review(reconcile({'assessment':extraction}),[doc])
    assert result.facts.values['patient_name']=='Fictional Reader'
    assert result.facts.values['medical_history']=='Historical fictional condition.'
    assert '52/100' in result.facts.values['examination_findings']
    assert 'Communicates using gestures.' in result.facts.values['examination_findings']
    assert result.facts.values['requested_service'] is None and result.facts.values['previous_treatments'] is None
    metadata=result.facts.document_details['assessment']['facts']
    assert next(f['value'] for f in metadata if f['key']=='therapy_plan')=='Outpatient therapy planned post-discharge.'
    assert next(f['value'] for f in metadata if f['key']=='clinical_indication')=='Review after a documented event.'


def test_wrapped_report_indication_and_future_therapy_remain_complete_metadata():
    text='Speech Pathology Assessment\nPatient name: Fictional Wrapped\nPatient local ID: W42\nREASON FOR REFERRAL\nReview after an event.\nContinuation of the documented reason.\nTHERAPY GOALS\n1. Documented goal one\n2. Documented goal two\nTHERAPY PLAN\nPlanned first step.\nPlanned second step.'
    doc=read_document('wrapped.txt',text.encode(),'wrapped')
    extraction=baseline(doc);validate_evidence(extraction,[doc])
    metadata={f['key']:f['value'] for f in extraction.document_details['facts']}
    assert metadata['clinical_indication']=='Review after an event. Continuation of the documented reason.'
    assert metadata['therapy_goals']=='1. Documented goal one 2. Documented goal two'
    assert metadata['therapy_plan']=='Planned first step. Planned second step.'
    assert not any(c.field in ('requested_service','previous_treatments') for c in extraction.candidates)


def test_report_boilerplate_and_facility_header_cannot_become_patient_facts():
    text='Fictional Hospital\nSpeech Pathology Assessment\n44 Fictional Road, Example NSW 2515\nSpeech Pathology Australia (Certified Practising)\nSYNTHETIC TRAINING DOCUMENT\nAll patient data is fictional.\nGenerated for Fictional Document AI training\nPatient name: Fictional Reader\nPatient local ID: TEST-001\nReference No.\nREF-07\nREPORTED BY\nDr Fictional Reporter\nSenior Speech Pathologist'
    doc=read_document('assessment.txt',text.encode(),'assessment');extraction=baseline(doc)
    assert not any(c.field=='patient_address' for c in extraction.candidates)
    assert next(f['value'] for f in extraction.document_details['facts'] if f['key']=='facility_address')=='44 Fictional Road, Example NSW 2515'
    assert next(f['value'] for f in extraction.document_details['facts'] if f['key']=='reference_identifier')=='REF-07'
    assert next(f['value'] for f in extraction.document_details['facts'] if f['key']=='reporting_role')=='Senior Speech Pathologist'
    from referral_bot.extraction import Ollama,REFINED_MODEL
    client=Ollama(REFINED_MODEL)
    def unexpected(*args):pytest.fail('Recognized nonpatient header requested a model call')
    client.complete=unexpected;client.extract(doc)
