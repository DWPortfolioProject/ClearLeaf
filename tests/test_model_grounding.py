"""AI-proposed values must be whole, keep their negation and agree with the label on their line.
All people and organisations are fictional."""
import json
import pytest
from referral_bot.extraction import Ollama, cross_check, model_value_problem
from referral_bot.models import Candidate, Document, Evidence, Extraction, Page

TEXT = ('Dear colleague,\n'
        'Thank you for seeing Jane Citizen who has exertional chest pain; no syncope or palpitations.\n'
        'Allergies reviewed: no allergy to penicillin; tolerates amoxicillin\n'
        'She takes ramipril 2.5 mg daily and aspirin 100 mg daily. BP 120/80.\n'
        'Mobile 0412 345 678, born 04/03/1960\n'
        'Next of kin: Mary Citizen 0400 111 222\n'
        'Family history: mother had bowel cancer\n'
        'No fever but productive cough for two weeks.\n'
        'Chest x-ray: consolidation not seen. Diabetes is not well controlled.')
LINES = TEXT.splitlines()


def candidate(field, value, line):
    return Candidate(field=field, value=value, evidence=Evidence(document_id='d1', page=1, line=line, quote=LINES[line - 1]))


@pytest.mark.parametrize('field,value,line,reason', [
    ('patient_name', 'e', 2, 'fragment'),
    ('medications', 'ramipril 5 mg daily', 4, 'fragment'),            # decimal dropped
    ('examination_findings', 'BP 120', 4, 'fragment'),                # half a reading
    ('patient_dob', '1960', 5, 'fragment'),
    ('patient_phone', '345', 5, 'complete phone'),
    ('allergies', 'penicillin', 3, 'negates'),
    ('presenting_complaint', 'syncope', 2, 'negates'),
    ('presenting_complaint', 'palpitations', 2, 'negates'),
    ('imaging_results', 'consolidation', 9, 'negates'),
    ('medications', 'amoxicillin', 3, 'labelled'),
    ('patient_phone', '0400 111 222', 6, 'labelled'),
    ('medical_history', 'bowel cancer', 7, 'labelled'),
])
def test_unsafe_model_values_are_refused(field, value, line, reason):
    assert reason in model_value_problem(candidate(field, value, line))


@pytest.mark.parametrize('field,value,line', [
    ('patient_name', 'Jane Citizen', 2),
    ('presenting_complaint', 'exertional chest pain', 2),
    ('presenting_complaint', 'no syncope or palpitations', 2),
    ('allergies', 'no allergy to penicillin', 3),
    ('medications', 'ramipril 2.5 mg daily', 4),
    ('medications', 'aspirin 100 mg daily', 4),
    ('examination_findings', 'BP 120/80', 4),
    ('patient_phone', '0412 345 678', 5),
    ('patient_dob', '04/03/1960', 5),
    ('family_history', 'mother had bowel cancer', 7),
    ('presenting_complaint', 'productive cough for two weeks', 8),   # "but" ends the negated clause
    ('imaging_results', 'consolidation not seen', 9),
    ('medical_history', 'Diabetes is not well controlled', 9),
    ('medical_history', 'Diabetes', 9),                               # qualified, not negated
])
def test_sound_model_values_are_accepted(field, value, line):
    assert model_value_problem(candidate(field, value, line)) is None


def test_a_whole_sentence_after_an_earlier_not_is_not_a_dropped_negation():
    quote = ('faith based on my professional clinical assessment. The specific medical condition is not disclosed in this certificate to\n'
             "protect the patient's privacy, in accordance with common practice. Further information may be provided directly to the")
    value = "protect the patient's privacy, in accordance with common practice. Further information may be provided directly to the"
    found = Candidate(field='examination_findings', value=value, evidence=Evidence(document_id='d1', page=1, line=45, end_line=46, quote=quote))
    assert model_value_problem(found) is None
    short = Candidate(field='medical_history', value='disclosed', evidence=Evidence(document_id='d1', page=1, line=45, end_line=46, quote=quote))
    assert 'negates' in model_value_problem(short)


REPORT = ('HISTOPATHOLOGY REPORT\n'
          'Patient Name\n'
          'Brenda Amelia Kaminski\n'
          'Address\n'
          '58 Eucalyptus Cres, Killara NSW 2071\n'
          'Specimen Collected\n'
          '21/09/2026\n'
          'Specimen Type\n'
          'Tissue specimen\n'
          'CLINICAL NOTES\n'
          'Mrs Kaminski presents with a 6-week history of progressive jaundice, unintentional weight loss (8kg), and\n'
          'steatorrhoea. CT demonstrated 28mm pancreatic head mass with biliary obstruction.')


def report_candidate(field, value, line):
    return Candidate(field=field, value=value, evidence=Evidence(document_id='d1', page=1, line=line, quote=REPORT.splitlines()[line - 1]))


def test_report_shaped_like_the_kaminski_run():
    doc = Document(document_id='d1', filename='report.pdf', sha256='x', pages=[Page(number=1, text=REPORT)])
    merged = Extraction(document_type='supplement', candidates=[
        report_candidate('patient_name', 'Mrs Kaminski', 11),
        # Copied correctly, but the sentence wraps onto line 12 and only line 11 was cited.
        report_candidate('presenting_complaint', '6-week history of progressive jaundice, unintentional weight loss (8kg), and steatorrhoea', 11),
        # Not in the document at all: still withheld.
        report_candidate('examination_findings', 'palpable abdominal mass on examination today', 11)])
    result = cross_check(doc, merged, withhold_unsupported=True)
    assert [c.value for c in result.candidates if c.field == 'patient_name'] == ['Brenda Amelia Kaminski']
    assert [c.value for c in result.candidates if c.field == 'patient_address'] == ['58 Eucalyptus Cres, Killara NSW 2071']
    complaint = next(c for c in result.candidates if c.field == 'presenting_complaint')
    assert (complaint.evidence.line, complaint.evidence.end_line) == (11, 12)
    withheld = [r['candidate']['field'] for r in result.rejected_candidates if r.get('category') == 'unsupported_model_value']
    assert withheld == ['examination_findings']


def test_a_genuinely_different_name_is_still_a_conflict():
    doc = Document(document_id='d1', filename='report.pdf', sha256='x', pages=[Page(number=1, text=REPORT.replace('Mrs Kaminski', 'Mrs Nowak'))])
    result = cross_check(doc, Extraction(document_type='supplement', candidates=[
        Candidate(field='patient_name', value='Mrs Nowak', evidence=Evidence(document_id='d1', page=1, line=11, quote=doc.pages[0].text.splitlines()[10]))]), withhold_unsupported=True)
    assert sorted(c.value for c in result.candidates if c.field == 'patient_name') == ['Brenda Amelia Kaminski', 'Mrs Nowak']


def document():
    return Document(document_id='d1', filename='letter.txt', sha256='x', pages=[Page(number=1, text=TEXT)])


def test_cross_check_withholds_instead_of_accepting():
    merged = Extraction(document_type='other', candidates=[candidate('allergies', 'penicillin', 3),
                                                           candidate('presenting_complaint', 'exertional chest pain', 2)])
    result = cross_check(document(), merged, withhold_unsupported=True)
    assert [c.value for c in result.candidates if c.field == 'presenting_complaint'] == ['exertional chest pain']
    assert not [c for c in result.candidates if c.field == 'allergies']
    withheld = [r for r in result.rejected_candidates if r.get('category') == 'unsupported_model_value']
    assert len(withheld) == 1 and 'negates' in withheld[0]['reason']


def test_model_is_told_why_and_can_repair(monkeypatch):
    replies = [{'document_type': 'other', 'incomplete': False, 'candidates': [{'field': 'allergies', 'value': 'penicillin', 'line': 3}]},
               {'document_type': 'other', 'incomplete': False, 'candidates': [{'field': 'allergies', 'value': 'no allergy to penicillin', 'line': 3}]}]
    prompts = []
    client = Ollama()

    def complete(system, content, schema):
        prompts.append(content)
        return json.dumps(replies[min(len(prompts), 2) - 1])
    monkeypatch.setattr(client, 'complete', complete)
    result = client.extract(document())
    assert client.retries == 1 and 'negates' in prompts[1]
    assert [c.value for c in result.candidates if c.field == 'allergies'] == ['no allergy to penicillin']
