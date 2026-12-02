"""Fixes from the laws-of-UX review: dates the app can read itself, plain failure messages, and a
failure that no longer takes the whole document down. All people are fictional."""
import json
import pytest
from referral_bot.dates import assess_date
from referral_bot.extraction import Ollama, REFINED_MODEL, baseline
from referral_bot.models import Document, Page
from referral_bot.storage import Store
from referral_bot.service import add_upload
from referral_bot.workspace_ui import plain_error
from referral_bot.workbench import queue_status


@pytest.mark.parametrize('text,iso', [('17.11.2026', '2026-11-17'), ('21.07.1963', '1963-07-21'), ('17-11-2026', '2026-11-17'), ('17/11/2026', '2026-11-17')])
def test_dates_with_dots_or_dashes_are_read(text, iso):
    assert assess_date(text)['iso'] == iso


def test_a_dotted_date_that_reads_two_ways_is_still_asked_about():
    assert assess_date('05.02.1971')['status'] == 'ambiguous'
    assert assess_date('05.02.1971', 'DMY')['iso'] == '1971-02-05'
    assert assess_date('17.11-2026')['status'] == 'invalid'


@pytest.mark.parametrize('raw,expected', [
    ('Invalid extraction after repair: 1 validation error for Evidence quote String should have at least 1 character [type=string_too_short]', 'could not use'),
    ('HTTPConnectionPool(host=127.0.0.1): Max retries exceeded (Connection refused)', 'not running'),
    ('Model qwen3:8b is not installed. Run the online setup first.', 'not installed'),
    ('App stopped during processing. Retry this case.', 'was closed'),
    ('Encrypted PDF: supply an unlocked copy.', 'Encrypted PDF: supply an unlocked copy.'),
    ('', 'did not finish'),
])
def test_failures_are_explained_in_plain_words(raw, expected):
    message = plain_error(raw)
    assert expected in message and 'pydantic' not in message and 'validation error' not in message


def test_value_cited_to_a_blank_line_is_left_out_instead_of_failing_the_document():
    text = 'Hi team,\n\nCould you please see Jane Citizen for review of her asthma.\n\nThanks,\nDr Alan Brown\n'
    doc = Document(document_id='d', filename='note.txt', sha256='x', pages=[Page(number=1, text=text)])
    client = Ollama(REFINED_MODEL)
    client.complete = lambda *a: json.dumps({'document_type': 'referral_request', 'incomplete': False, 'candidates': [
        {'field': 'patient_name', 'value': 'Jane Citizen', 'line': 3}, {'field': 'medical_history', 'value': 'asthma', 'line': 2}]})
    result = client.extract(doc)
    assert [c.value for c in result.candidates if c.field == 'patient_name'] == ['Jane Citizen']
    assert not [c for c in result.candidates if c.field == 'medical_history']


def test_specialty_in_brackets_after_the_clinic_is_read():
    doc = Document(document_id='d', filename='fax.txt', sha256='x', pages=[Page(number=1, text=(
        'FAX REFERRAL\nTo: Hunter Diabetes and Endocrine Centre (Endocrinology)\nFrom: Dr Helena Voss, Stonebridge General Practice\nDate: 17.11.2026\n'))])
    assert [c.value for c in baseline(doc).candidates if c.field == 'requested_specialty'] == ['Endocrinology']
    other = Document(document_id='d', filename='fax.txt', sha256='x', pages=[Page(number=1, text='FAX REFERRAL\nTo: Reception (please file)\n')])
    assert not [c for c in baseline(other).candidates if c.field == 'requested_specialty']


def test_queue_names_an_unnamed_referral_by_its_file_and_uses_plain_statuses(tmp_path):
    store = Store(tmp_path); case = store.new_case()
    add_upload(store, case, 'referral from Dr Brown.txt', b'Some referral text that is long enough to be read.')
    assert store.first_filenames()[case] == 'referral from Dr Brown.txt'
    assert queue_status({'status': 'draft_missing_information_request', 'approved_revision': None, 'revision': 1}) == 'Information needed'
    assert store.latest_job_error(case) is None
