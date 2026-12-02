from referral_bot.extraction import CompactExtraction
from evaluation.qlora_compare import score


def fixture():
    return {'source': {'source_lines': [
        {'line': 1, 'text': 'Date of birth is 1984-01-02.'},
        {'line': 2, 'text': 'Allergies: Not supplied'},
        {'line': 3, 'text': 'Medications: No medications'}]},
        'expected': {'document_type': 'clinic_note', 'incomplete': False, 'candidates': [
            {'field': 'patient_dob', 'value': '1984-01-02', 'line': 1},
            {'field': 'medications', 'value': 'No medications', 'line': 3}]}}


def test_score_penalizes_placeholders_and_wrong_citations():
    row = fixture()
    parsed = CompactExtraction.model_validate({**row['expected'], 'candidates': [
        {'field': 'patient_dob', 'value': '1984-01-02', 'line': 2},
        {'field': 'allergies', 'value': 'Not supplied', 'line': 2}]})
    result = score(row, parsed)
    assert (result['tp'], result['fp'], result['fn']) == (1, 1, 1)
    assert len(result['placeholders']) == len(result['unsupported']) == len(result['wrong_evidence_lines']) == 1
    assert not result['perfect_document']


def test_score_accepts_explicit_negative_and_counts_failed_answers_as_missed():
    row = fixture()
    assert score(row, CompactExtraction.model_validate(row['expected']))['perfect_document']
    result = score(row, None, 'truncated')
    assert result['fn'] == 2 and result['field_exact'] == 0 and not result['perfect_document']
