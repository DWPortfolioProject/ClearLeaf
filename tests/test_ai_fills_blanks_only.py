"""Rules first, then the AI fills only the details the rules left blank. All people are fictional."""
from referral_bot.extraction import baseline, cross_check
from referral_bot.models import Candidate, Document, Evidence, Extraction, Page

TEXT = '''REFERRAL
Patient name: Jane Citizen
Date of birth: 21/07/1963
Medications: Metformin 500 mg twice daily

Jane has also recently started Ramipril 5 mg daily.
She reports no known drug allergies apart from a rash with Penicillin.
The letter about John Citizen was filed in error.
'''


def document():
    return Document(document_id='d', filename='referral.txt', sha256='x', pages=[Page(number=1, text=TEXT)])


def proposed(field, value, line):
    return Candidate(field=field, value=value, evidence=Evidence(document_id='d', page=1, line=line, quote=TEXT.splitlines()[line - 1]))


def ai_answers():
    return Extraction(document_type='referral_request', candidates=[
        proposed('medications', 'Ramipril 5 mg daily', 6), proposed('allergies', 'rash with Penicillin', 7),
        proposed('patient_name', 'John Citizen', 8)])


def test_ai_fills_a_blank_but_does_not_add_to_a_detail_the_rules_already_read():
    doc = document()
    assert 'medications' in {c.field for c in baseline(doc).candidates}
    assert 'allergies' not in {c.field for c in baseline(doc).candidates}
    result = cross_check(doc, ai_answers(), withhold_unsupported=True)
    assert [c.value for c in result.candidates if c.field == 'medications'] == ['Metformin 500 mg twice daily']
    assert [c.value for c in result.candidates if c.field == 'allergies'] == ['rash with Penicillin']
    assert result.document_details['ai_fills_blanks_only'] is True
    assert result.document_details['ai_passed_over_fields'] == ['medications']
    # Passed over quietly: it is not listed as a value staff need to check.
    assert not [r for r in result.rejected_candidates if r['candidate']['field'] == 'medications']


def test_a_different_patient_name_is_still_raised_even_though_the_name_is_not_blank():
    result = cross_check(document(), ai_answers(), withhold_unsupported=True)
    assert sorted(c.value for c in result.candidates if c.field == 'patient_name') == ['Jane Citizen', 'John Citizen']


def test_the_switch_restores_the_earlier_behaviour(monkeypatch):
    monkeypatch.setenv('REFERRAL_AI_BLANKS_ONLY', '0')
    result = cross_check(document(), ai_answers(), withhold_unsupported=True)
    assert sorted(c.value for c in result.candidates if c.field == 'medications') == ['Metformin 500 mg twice daily', 'Ramipril 5 mg daily']
    assert 'ai_fills_blanks_only' not in result.document_details
