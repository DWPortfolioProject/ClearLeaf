import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from referral_bot.models import CaseReview, FIELDS
from referral_bot.service import add_upload, process
from referral_bot.storage import Store
from referral_bot.workbench import make_draft, rebase_draft, field_sections
from scripts.backup import backup, restore

ROOT = Path(__file__).resolve().parents[1]


def setup_case(tmp_path, monkeypatch):
    monkeypatch.setenv('REFERRAL_DATA_DIR', str(tmp_path / 'data'))
    store = Store(tmp_path / 'data')
    cid = store.new_case()
    for path in (ROOT / 'examples/complete').glob('*.txt'):
        add_upload(store, cid, path.name, path.read_bytes())
    result = process(store, cid, 'baseline')
    return store, cid, result


def open_case(cid):
    app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=20)
    app.session_state['case_id'] = cid
    app.run()
    assert not app.exception
    return app


def phone(app):
    return next(w for w in app.text_input if w.label == 'Patient phone')


def note(app):
    return next(w for w in app.text_area if w.label == 'Review note')


def test_two_windows_retain_edits_and_merge_only_changed_fields(tmp_path, monkeypatch):
    store, cid, _ = setup_case(tmp_path, monkeypatch)
    first, second = open_case(cid), open_case(cid)
    phone(first).set_value('202-555-0101').run()
    note(first).set_value('Corrected phone from source.').run()
    next(w for w in second.text_input if w.label == 'Patient address').set_value('New saved address').run()
    note(second).set_value('Corrected address from source.').run()
    second.button('save_changes').click().run()
    first.run()
    assert not first.exception
    assert phone(first).value == '202-555-0101'
    assert first.button('save_changes').disabled
    assert any('changed in another window' in w.value for w in first.warning)
    next(b for b in first.button if b.label == 'Apply my edits to the latest referral').click().run()
    assert phone(first).value == '202-555-0101'
    assert next(w for w in first.text_input if w.label == 'Patient address').value == 'New saved address'
    first.button('save_changes').click().run()
    saved = CaseReview.model_validate_json(store.get(cid)['result'])
    assert saved.facts.values['patient_phone'] == '202-555-0101'
    assert saved.facts.values['patient_address'] == 'New saved address'
    assert not first.exception and not store.working_drafts(cid)


def test_recovery_survives_new_session_and_does_not_change_saved_result(tmp_path, monkeypatch):
    store, cid, _ = setup_case(tmp_path, monkeypatch)
    before = store.get(cid)
    app = open_case(cid)
    phone(app).set_value('202-555-0199').run()
    note(app).set_value('Pending source correction.').run()
    assert store.get(cid) == before
    reopened = open_case(cid)
    next(b for b in reopened.button if b.label == 'Recover draft').click().run()
    assert not reopened.exception
    assert phone(reopened).value == '202-555-0199'
    assert note(reopened).value == 'Pending source correction.'
    assert store.get(cid) == before
    assert len(store.working_drafts(cid)) == 1
    next(b for b in reopened.button if b.label == 'Discard unsaved changes').click().run()
    assert not store.working_drafts(cid)
    assert phone(reopened).value == '202-555-0181'


@pytest.mark.parametrize('reviewed', [False, True])
def test_storage_rejects_stale_saves_without_clearing_recovery(tmp_path, monkeypatch, reviewed):
    store, cid, result = setup_case(tmp_path, monkeypatch)
    old_revision = store.get(cid)['revision']
    pending = make_draft(store.get(cid), result)
    pending['values']['patient_phone'] = '202-555-0101'
    store.save_working_draft(cid, 'window-a', pending)
    store.save_draft(cid, result, {}, {}, 'Other window', expected_revision=old_revision)
    before = store.get(cid)
    with pytest.raises(ValueError, match='changed in another window'):
        if reviewed:
            store.save_review(cid, result, {}, {}, 'Stale', result.draft,
                              expected_revision=old_revision, working_draft_id='window-a')
        else:
            store.save_draft(cid, result, {}, {}, 'Stale', expected_revision=old_revision, working_draft_id='window-a')
    assert store.get(cid) == before
    assert len(store.working_drafts(cid)) == 1


def test_working_copies_are_independent_and_included_in_backup(tmp_path, monkeypatch):
    store, cid, result = setup_case(tmp_path, monkeypatch)
    draft = make_draft(store.get(cid), result)
    store.save_working_draft(cid, 'window-a', draft)
    draft['note'] = 'Second window'
    store.save_working_draft(cid, 'window-b', draft)
    store.save_draft(cid, result, {}, {}, 'Saved A', expected_revision=store.get(cid)['revision'], working_draft_id='window-a')
    assert [r['id'] for r in store.working_drafts(cid)] == ['window-b']
    backup(store.root, tmp_path / 'backup.zip')
    restore(tmp_path / 'backup.zip', tmp_path / 'restored')
    recovered = Store(tmp_path / 'restored').working_drafts(cid)
    assert json.loads(recovered[0]['payload'])['note'] == 'Second window'


def test_rebase_invalidates_old_source_confirmations(tmp_path, monkeypatch):
    store, cid, result = setup_case(tmp_path, monkeypatch)
    draft = make_draft(store.get(cid), result)
    draft.update(confirmed=True, identity={'old-doc': True}, verifications={'coverage': 'confirmed'})
    draft['values']['patient_phone'] = ''
    rebased = rebase_draft(draft, store.get(cid), result)
    assert rebased['values']['patient_phone'] == ''
    assert not rebased['confirmed'] and not rebased['identity'] and not rebased['verifications']


def test_form_sections_and_source_return_preserve_field_order(tmp_path, monkeypatch):
    all_fields = [f for group in ('Patient', 'Referral', 'Clinical', 'Reports') for fields in field_sections(group).values() for f in fields]
    assert len(all_fields) == len(FIELDS) and set(all_fields) == set(FIELDS)
    _, cid, _ = setup_case(tmp_path, monkeypatch)
    app = open_case(cid)
    assert {'Demographics', 'Coverage', 'Authorization'} <= {h.value for h in app.subheader}
    before = [w.label for w in app.text_input]
    app.button('source_patient_phone').click().run()
    app.button('return_to_field').click().run()
    assert [w.label for w in app.text_input] == before
    assert not app.exception
    additional = next(w for w in app.expander if w.label.startswith('Additional information to check'))
    assert additional.label and not app.session_state['additional_checks_' + cid]
