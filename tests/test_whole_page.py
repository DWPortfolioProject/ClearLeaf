"""Whole-page reading: the model sees the whole page, the page text checks every value it returns.
All people and organisations are fictional."""
import json
import pytest
from referral_bot.extraction import Ollama, REFINED_MODEL
from referral_bot.models import Document, Page
from referral_bot.service import validate_coverage

TEXT = ('REFERRAL REQUEST\n'
        'Patient name: Jane Citizen\n'
        'Date of birth: 1960-03-04\n'
        'She has had exertional chest pain for three weeks.\n'
        'Requested specialty: Cardiology\n'
        + 'Further unlabelled narrative about the presentation.\n' * 30)


@pytest.fixture(autouse=True)
def whole_page_mode(monkeypatch):
    monkeypatch.setenv('REFERRAL_WHOLE_PAGE', '1')


def document(text=TEXT, **page):
    return Document(document_id='d1', filename='referral.txt', sha256='x', pages=[Page(number=1, text=text, **page)])


def client_returning(candidates, calls):
    client = Ollama(REFINED_MODEL)
    def complete(system, content, schema):
        calls.append(json.loads(content.split('\nPrevious response')[0]))
        return json.dumps({'document_type': 'referral_request', 'incomplete': False, 'candidates': candidates})
    client.complete = complete
    return client


def test_model_sees_the_whole_page_in_one_request():
    calls = []; doc = document()
    result = client_returning([{'field': 'presenting_complaint', 'value': 'exertional chest pain for three weeks', 'line': 4}], calls).extract(doc)
    assert len(calls) == 1
    assert [row['line'] for row in calls[0]['source_lines']] == list(range(1, len(TEXT.splitlines()) + 1))
    assert calls[0]['source_lines'][1] == {'line': 2, 'text': 'Patient name: Jane Citizen'}   # rule-read lines are context
    assert [c.value for c in result.candidates if c.field == 'presenting_complaint'] == ['exertional chest pain for three weeks']
    validate_coverage(result, doc)


def test_rule_reading_of_a_labelled_line_still_wins():
    calls = []
    result = client_returning([{'field': 'patient_name', 'value': 'Jane', 'line': 2},
                               {'field': 'requested_specialty', 'value': 'Cardiology', 'line': 5}], calls).extract(document())
    assert [c.value for c in result.candidates if c.field == 'patient_name'] == ['Jane Citizen']
    assert [c.value for c in result.candidates if c.field == 'requested_specialty'] == ['Cardiology']


def test_value_not_on_its_cited_line_is_withheld_for_staff():
    calls = []
    result = client_returning([{'field': 'presenting_complaint', 'value': 'crushing chest pain at rest', 'line': 4}], calls).extract(document())
    assert len(calls) == 2    # one retry, told why
    assert not [c for c in result.candidates if c.field == 'presenting_complaint']
    withheld = [r for r in result.rejected_candidates if r.get('category') == 'unsupported_model_value']
    assert withheld and withheld[0]['candidate']['evidence']['line'] == 4


def test_disputed_ocr_reading_is_not_shown_even_as_context():
    calls = []
    doc = document(method='ocr', ocr_review_lines=[3], regions=[{'line': 2, 'score': .99, 'corroborated': True}])
    client_returning([], calls).extract(doc)
    shown = {row['line'] for call in calls for row in call['source_lines']}
    assert 3 not in shown and {2, 4, 5} <= shown


def test_fully_labelled_document_still_needs_no_model():
    calls = []
    result = client_returning([], calls).extract(document('REFERRAL REQUEST\nPatient name: Jane Citizen\nRequested specialty: Cardiology'))
    assert not calls and result.document_details['model_processing'] == 'not_needed_fully_labelled'


def test_thinking_is_off_for_the_fine_tuned_model_and_can_be_turned_on(monkeypatch):
    monkeypatch.delenv('REFERRAL_THINKING', raising=False)
    assert Ollama(REFINED_MODEL).thinking is False
    monkeypatch.setenv('REFERRAL_THINKING', '1')
    assert Ollama(REFINED_MODEL).thinking is True


def test_small_sections_are_the_default(monkeypatch):
    monkeypatch.delenv('REFERRAL_WHOLE_PAGE')
    calls = []
    client_returning([], calls).extract(document())
    sent = [row['line'] for call in calls for row in call['source_lines']]
    assert len(calls) > 1 and not {1, 2, 3, 5} & set(sent) and 4 in sent
