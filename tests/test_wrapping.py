import json
from referral_bot.documents import read_document
from referral_bot.extraction import Ollama, baseline, validate_evidence


def test_unindented_wrapped_values_keep_units_negations_and_stop_at_headers():
    doc = read_document('synthetic.txt', (
        'SYNTHETIC REFERRAL\nRequested service: Assess the primary care\nexamination.\n'
        'Previous treatments: 2026-07-01: Example A 2.5\nmg daily; reported no\nimprovement\n'
        'Allergies: No known drug allergies\nASSESSMENT\nUnlabelled new section\n'
        'Medications: 2025-01-01: Example A stopped\nMedications: 2026-01-01: Example B 5 mg'
    ).encode(), 'synthetic')
    result = baseline(doc)
    validate_evidence(result, [doc])
    values = {c.field: c.value for c in result.candidates}
    assert values['requested_service'] == 'Assess the primary care examination.'
    assert values['previous_treatments'] == '2026-07-01: Example A 2.5 mg daily; reported no improvement'
    assert values['allergies'] == 'No known drug allergies'
    assert len([c for c in result.candidates if c.field == 'medications']) == 2


def test_hybrid_discards_dangling_continuation_and_preserves_source_order():
    doc = read_document('synthetic.txt', b'SYNTHETIC REFERRAL\nPrevious treatments: 2026-07-01: Reported no\nimprovement\nMedications: 2025-01: Example A stopped\nMedications: 2026-01: Example B 2.5 mg', 'synthetic')
    client = Ollama()
    client.complete = lambda *args: json.dumps({'document_type': 'referral_request', 'incomplete': False,
        'candidates': [{'field': 'previous_treatments', 'value': 'improvement', 'line': 3},
                       {'field': 'medications', 'value': '2026-01: Example B 2.5 mg', 'line': 5}]})
    result = client.extract(doc)
    validate_evidence(result, [doc])
    assert [(c.field, c.value) for c in result.candidates] == [
        ('previous_treatments', '2026-07-01: Reported no improvement'),
        ('medications', '2025-01: Example A stopped'),
        ('medications', '2026-01: Example B 2.5 mg')]
    assert result.candidates[0].evidence.end_line == 3
