"""At-a-glance next step: what to ask the referrer for, what staff settle here, and the two actions.
All people and organisations are fictional."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from referral_bot.extraction import baseline, reconcile
from referral_bot.models import Document, Page
from referral_bot.next_steps import plan, request_text, item_key
from referral_bot.rules import review
from referral_bot.storage import Store
from referral_bot.workbench import queue_status
from tests.test_form_layouts import SECTIONED_FORM

ROOT = Path(__file__).resolve().parents[1]


def run(text):
    doc = Document(document_id='d1', filename='referral.txt', sha256='0' * 64, pages=[Page(number=1, text=text)])
    return review(reconcile({'d1': baseline(doc)}), [doc])


def test_complete_referral_is_ready_with_nothing_to_request():
    steps = plan(run(SECTIONED_FORM))
    assert steps['verdict'] == 'ready'
    assert steps['headline'] == 'Ready to process — nothing missing from this referral'
    assert steps['ask'] == [] and steps['here'] == []


def test_missing_items_go_to_the_referrer_and_dates_stay_here():
    text = SECTIONED_FORM.replace('Specialty: Cardiology\n', '').replace('DOB: 1971-05-02', 'DOB: 05/02/1971')
    result = run(text)
    steps = plan(result)
    assert steps['verdict'] == 'ask'
    assert steps['headline'] == '1 item missing from this referral · 1 to check here'
    assert [item_key(i) for i in steps['ask']] == ['missing:requested_specialty']
    assert [item_key(i) for i in steps['here']] == ['date_ambiguous:patient_dob']
    assert steps['referrer'] == 'Dr. Casey Lin'

    request = request_text(result, steps['ask'])
    assert 'To: (555) 900-1200' in request
    assert 'Attention: Dr. Casey Lin, Springfield Family Medicine' in request
    assert 'Regarding: Jordan Avery' in request
    assert '- Requested specialty\n' in request
    # Staff can settle the date themselves, so it is not in the default request.
    assert 'date of birth' not in request.lower()
    # ...unless they choose to ask the referrer instead.
    assert 'Please confirm the date of birth' in request_text(result, steps['ask'] + steps['here'])


def test_only_office_issues_mean_nothing_to_request():
    result = run(SECTIONED_FORM.replace('DOB: 1971-05-02', 'DOB: 05/02/1971'))
    steps = plan(result)
    assert steps['verdict'] == 'check'
    assert steps['headline'] == 'Nothing to request from the referrer · 1 to check here'


def test_next_step_decisions_are_recorded(tmp_path):
    store = Store(tmp_path)
    case_id = store.new_case()
    assert store.latest_next_step(case_id) is None
    with pytest.raises(ValueError):
        store.record_next_step(case_id, 'request', [])
    store.record_next_step(case_id, 'request', ['missing:referral_date'], 'Dr. Casey Lin', 'request text')
    latest = store.latest_next_step(case_id)
    assert latest['decision'] == 'request' and latest['recipient'] == 'Dr. Casey Lin' and latest['request'] == 'request text'
    assert queue_status(store.get(case_id)) == 'Waiting on referrer'
    store.record_next_step(case_id, 'continue', ['missing:referral_date'])
    assert queue_status(store.get(case_id)) == 'In progress · items open'
    assert [e['kind'] for e in store.events(case_id)].count('next_step') == 2


def open_pasted(tmp_path, monkeypatch, text):
    monkeypatch.setenv('REFERRAL_DATA_DIR', str(tmp_path / 'ui-data'))
    app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=30).run()
    app.radio[0].set_value('Rules only, no AI').run()
    next(x for x in app.text_area if x.label == 'Referral text').set_value(text).run()
    next(b for b in app.button if b.label == 'Process pasted text').click().run()
    assert not app.exception
    return app


def test_card_shows_verdict_and_records_continue(tmp_path, monkeypatch):
    app = open_pasted(tmp_path, monkeypatch, SECTIONED_FORM)
    assert any('Ready to process' in x.body for x in app.get('html') if hasattr(x, 'body'))
    next(b for b in app.button if b.label in ('Proceed without asking', 'Proceed with this referral')).click().run()
    assert not app.exception
    assert any('Staff chose to proceed' in x.value for x in app.caption)


def test_card_prepares_request_for_the_referrer(tmp_path, monkeypatch):
    app = open_pasted(tmp_path, monkeypatch, SECTIONED_FORM.replace('Specialty: Cardiology\n', ''))
    assert any('1 item missing from this referral' in x.body for x in app.get('html') if hasattr(x, 'body'))
    next(b for b in app.button if b.label == 'Request missing info from Dr. Casey Lin').click().run()
    assert not app.exception
    request = next(x for x in app.text_area if x.label == 'Request text').value
    assert '- Requested specialty' in request and 'Regarding: Jordan Avery' in request
    assert any('Information requested from Dr. Casey Lin' in x.value for x in app.caption)


def test_same_check_in_two_places_is_one_row_and_does_not_crash(tmp_path, monkeypatch):
    text = SECTIONED_FORM.replace('DOB: 1971-05-02', 'DOB: 05/02/1971') + 'Date of birth: 05/02/1971\n'
    steps = plan(run(text))
    assert [item_key(i) for i in steps['here']] == ['date_ambiguous:patient_dob']
    assert len(steps['here'][0].evidence) == 2
    app = open_pasted(tmp_path, monkeypatch, text)
    assert any('Found in 2 places' in x.value for x in app.caption)
    next(b for b in app.button if b.label == 'Day/Month').click().run()
    assert not app.exception
    # The single choice settled the date in both places, so the row is gone.
    assert not any(b.label == 'Day/Month' for b in app.button)


# Name only, like a scan whose OCR date of birth is held for checking.
ED_NOTE = """Parramatta South Hospital
ED Assessment
Patient Name:
Mia Stewart
Allergies:
Aspirin (asthma)
"""


def test_confirming_the_patient_fills_held_clinical_details(tmp_path):
    from referral_bot.service import add_upload, process, confirm_attachment_identity
    from referral_bot.models import CaseReview
    store = Store(tmp_path); cid = store.new_case()
    add_upload(store, cid, 'ed_assessment.txt', ED_NOTE.encode()); process(store, cid, engine='baseline')
    before = CaseReview.model_validate_json(store.get(cid)['result'])
    held = next(i for i in before.issues if i.code == 'attachment_identity')
    assert before.facts.values['allergies'] is None
    assert any(item_key(i) == item_key(held) for i in plan(before)['here'])
    after = confirm_attachment_identity(store, cid, held.field, expected_revision=store.get(cid)['revision'])
    assert after.facts.values['allergies'] == 'Aspirin (asthma)'
    assert not any(i.code == 'attachment_identity' for i in after.issues)
    saved = json.loads(store.get(cid)['resolutions'])
    assert saved['attachment_identity:' + held.field].startswith('Staff confirmed ed_assessment.txt belongs to')
    with pytest.raises(ValueError):  # a stale revision is refused
        confirm_attachment_identity(store, cid, held.field, expected_revision=0)


def test_confirm_patient_button_in_the_card(tmp_path, monkeypatch):
    app = open_pasted(tmp_path, monkeypatch, ED_NOTE)
    next(b for b in app.button if b.label == 'Confirm patient').click().run()
    assert not app.exception
    app.run()  # the browser redraws after the save; the test harness needs an explicit run
    assert not any(b.label == 'Confirm patient' for b in app.button)
    assert any('Aspirin (asthma)' in str(x.value) for x in list(app.text_area) + list(app.text_input))
