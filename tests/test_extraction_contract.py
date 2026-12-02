import pytest
from pydantic import ValidationError
from referral_bot.extraction_contract import SparseExtraction


def test_tuned_chunks_keep_all_source_lines_and_original_numbering(monkeypatch):
    monkeypatch.setenv('REFERRAL_WHOLE_PAGE','0')  # this test covers the leftover-lines mode
    import json
    from referral_bot.documents import read_document
    from referral_bot.extraction import Ollama, REFINED_MODEL
    client = Ollama(REFINED_MODEL)
    captured = []
    def complete(system, content, schema):
        captured.append(json.loads(content)['source_lines'])
        return '{"document_type":"other","candidates":[],"incomplete":false}'
    client.complete = complete
    lines = ['SYNTHETIC TEST'] + ['Source line ' + str(n) + ': ' + 'x' * 80 for n in range(60)]
    client.extract(read_document('synthetic.txt', '\n'.join(lines).encode(), 'synthetic'))
    assert len(captured) > 1
    assert [row for chunk in captured for row in chunk] == [{'line': n, 'text': text} for n, text in enumerate(lines, 1)]
    assert all(sum(len(row['text']) + 30 for row in chunk) <= 2000 and len(chunk)<=24 for chunk in captured)
    note = read_document('note.txt', ('Patient name: Synthetic Example\n' + 'Context only.\n' * 13 + 'No treatment changes are supplied.').encode(), 'note')
    captured.clear()
    client.extract(note)
    assert len(captured) == 1 and captured[0][-1]['text'] == 'No treatment changes are supplied.'
    assert client.num_predict == 4096 and client.thinking is False
    assert Ollama('qwen3:8b').chunk_chars == 2400


def parse(values):
    return SparseExtraction.model_validate({'document_type': 'clinic_note', 'candidates': values, 'incomplete': False})


@pytest.mark.parametrize('value', ['Not supplied', '[Not documented]', 'Unknown', 'N/A', '   '])
def test_missing_values_are_rejected(value):
    with pytest.raises(ValidationError):
        parse([{'field': 'allergies', 'value': value, 'line': 1}])


@pytest.mark.parametrize('value', ['No known drug allergies', 'No medications', 'None reported'])
def test_explicit_negatives_are_preserved(value):
    assert parse([{'field': 'allergies', 'value': value, 'line': 1}]).candidates[0].value == value


def test_duplicates_rejected_but_conflicting_values_retained():
    one = {'field': 'patient_dob', 'value': '1976-04-18', 'line': 1}
    with pytest.raises(ValidationError):
        parse([one, {**one, 'line': 2}])
    assert len(parse([one, {**one, 'value': '1980-01-01', 'line': 2}]).candidates) == 2


def test_invalid_span_and_unknown_fields_are_rejected():
    with pytest.raises(ValidationError):
        parse([{'field': 'allergies', 'value': 'Example drug: rash', 'line': 2, 'end_line': 1}])
    with pytest.raises(ValidationError):
        parse([{'field': 'diagnosis_guess', 'value': 'invented', 'line': 1}])


def test_size_limits_are_local_to_avoid_ollama_grammar_expansion():
    with pytest.raises(ValueError):
        parse([{'field': 'allergies', 'value': 'x' * 2401, 'line': 1}])
    with pytest.raises(ValueError):
        parse([{'field': 'allergies', 'value': str(n), 'line': 1} for n in range(129)])
    schema = SparseExtraction.model_json_schema()
    assert 'maxLength' not in schema['$defs']['SparseCandidate']['properties']['value']
    assert 'maxItems' not in schema['properties']['candidates']
