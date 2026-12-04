import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from referral_bot.models import Extraction
from referral_bot.service import add_upload, process
from referral_bot.storage import Store

ROOT = Path(__file__).resolve().parents[1]


def referral(store):
    cid = store.new_case('Synthetic retained referral')
    add_upload(store, cid, 'synthetic.txt', b'SYNTHETIC REFERRAL\nPatient name: Synthetic Test\nPatient dob: 1980-01-23')
    result = process(store, cid, 'baseline')
    store.save_review(cid, result, {'patient_phone': '202-555-0101'}, {}, 'Synthetic review note', result.draft, expected_revision=store.get(cid)['revision'])
    return cid, result


def test_trash_restore_retains_originals_review_cache_and_history(tmp_path):
    store = Store(tmp_path)
    cid, _ = referral(store)
    before = store.get(cid)
    document = store.documents(cid)[0]
    original = (store.root / document.original_path).read_bytes()
    store.cache_extraction('retained', Extraction(document_type='other'))
    store.message(cid, 'user', 'Synthetic saved question')
    store.trash_case(cid)
    assert store.list_cases() == []
    assert store.list_cases(trashed=True)[0]['id'] == cid
    assert store.prior_referrals('another-case') == []
    assert store.get(cid)['deleted_at']
    assert (store.root / document.original_path).read_bytes() == original
    assert store.cached_extraction('retained') is not None
    reopened = Store(tmp_path)
    reopened.restore_case(cid)
    reopened.restore_case(cid)
    after = reopened.get(cid)
    for key in ('result', 'raw_result', 'corrections', 'resolutions', 'revision', 'approved_revision', 'status'):
        assert after[key] == before[key]
    assert after['deleted_at'] is None and reopened.list_cases(trashed=True) == []
    assert reopened.prior_referrals('another-case')[0]['case_id'] == cid
    assert len(reopened.messages(cid)) == 1
    kinds = [e['kind'] for e in reopened.events(cid)]
    assert kinds.count('referral_trashed') == kinds.count('referral_restored') == 1
    assert 'staff_review' in kinds


def test_v2_migration_is_idempotent_and_does_not_invalidate_review(tmp_path):
    store = Store(tmp_path)
    cid, _ = referral(store)
    before = store.get(cid)
    with store.connect() as db:
        db.execute('ALTER TABLE cases DROP COLUMN deleted_at')
        db.execute('PRAGMA user_version=2')
    for _ in range(2):
        migrated = Store(tmp_path)
        after = migrated.get(cid)
        assert after['deleted_at'] is None
        for key in ('result', 'approved_revision', 'revision', 'status'):
            assert after[key] == before[key]
    with migrated.connect() as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == 4


def test_processing_cannot_be_trashed_and_late_result_cannot_reactivate(tmp_path):
    store = Store(tmp_path)
    cid, result = referral(store)
    job = store.start_job(cid)
    with pytest.raises(ValueError, match='processing'):
        store.trash_case(cid)
    store.finish_job(job, error='Synthetic stopped job')
    store.trash_case(cid)
    with store.connect() as db:
        db.execute("UPDATE jobs SET status='running' WHERE id=?", (job,))
    assert not store.finish_job(job, result=result)
    assert store.get(cid)['deleted_at'] and store.list_cases() == []
    store.recover_jobs()
    assert store.get(cid)['deleted_at']


def test_trashed_case_rejects_stale_writes(tmp_path):
    store = Store(tmp_path)
    cid, result = referral(store)
    doc = store.documents(cid)[0]
    store.trash_case(cid)
    actions = [lambda: store.start_job(cid),
               lambda: store.add_document(cid, doc, b'new bytes'),
               lambda: store.update_document(doc),
               lambda: store.set_document_excluded(cid, doc.document_id, True, 'Synthetic exclusion'),
               lambda: store.save_draft(cid, result, {}, {}, 'Synthetic note', expected_revision=store.get(cid)['revision']),
               lambda: store.save_review(cid, result, {}, {}, 'Synthetic note', '', expected_revision=store.get(cid)['revision']),
               lambda: store.message(cid, 'user', 'Stale question')]
    for action in actions:
        with pytest.raises(ValueError, match='Trash'):
            action()
    assert store.get(cid)['deleted_at']


def app_for(tmp_path, monkeypatch, cid):
    monkeypatch.setenv('REFERRAL_DATA_DIR', str(tmp_path))
    app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=20)
    app.session_state['case_id'] = cid
    app.run()
    assert not app.exception
    return app


def test_delete_dialog_cancel_move_undo_and_trash_restore(tmp_path, monkeypatch):
    store = Store(tmp_path)
    cid, _ = referral(store)
    app = app_for(tmp_path, monkeypatch, cid)
    app.button('delete_referral').click().run()
    next(b for b in app.button if b.label == 'Cancel').click().run()
    assert store.get(cid)['deleted_at'] is None
    app.button('delete_referral').click().run()
    next(b for b in app.button if b.label == 'Move to Trash').click().run()
    assert not app.exception and store.get(cid)['deleted_at']
    assert app.session_state['case_id'] is None
    next(b for b in app.button if b.label == 'Undo').click().run()
    assert not app.exception and store.get(cid)['deleted_at'] is None
    app.button('delete_referral').click().run()
    next(b for b in app.button if b.label == 'Move to Trash').click().run()
    app.button('nav_trash').click().run()
    assert any(h.value == 'Trash' for h in app.title)
    app.checkbox('trash_tick_all').check().run()
    next(b for b in app.button if b.label == 'Put back 1').click().run()
    assert not app.exception and store.get(cid)['deleted_at'] is None
    assert store.get(cid)['approved_revision'] == store.get(cid)['revision']


def test_purge_erases_a_trashed_referral_and_refuses_an_active_one(tmp_path):
    store = Store(tmp_path)
    cid, _ = referral(store)
    keep, _ = referral(store)
    original = store.root / store.documents(cid)[0].original_path
    with pytest.raises(ValueError):
        store.purge_case(cid)          # not in Trash yet
    store.trash_case(cid)
    store.purge_case(cid)
    store.purge_case(cid)              # already gone: nothing to do
    assert not original.exists()
    assert [c['id'] for c in store.list_cases()] == [keep] and store.list_cases(trashed=True) == []
    with store.connect() as db:
        for table in ('documents', 'jobs', 'events', 'messages', 'working_drafts'):
            assert db.execute(f'SELECT COUNT(*) FROM {table} WHERE case_id=?', (cid,)).fetchone()[0] == 0
    assert store.documents(keep) and store.get(keep)['result']


def test_select_several_moves_them_to_trash_then_deletes_for_good(tmp_path, monkeypatch):
    store = Store(tmp_path)
    ids = [referral(store)[0] for _ in range(3)]
    app = app_for(tmp_path, monkeypatch, ids[0])
    app.button('nav_manage').click().run()
    assert any(h.value == 'Select several referrals' for h in app.title)
    assert next(b for b in app.button if b.label == 'Move to Trash').disabled     # nothing ticked yet
    app.checkbox('manage_tick_all_All').check().run()
    next(b for b in app.button if b.label == 'Move 3 to Trash').click().run()
    app.button('bulk_cancel').click().run()
    assert len(store.list_cases()) == 3                                            # cancel changes nothing
    next(b for b in app.button if b.label == 'Move 3 to Trash').click().run()
    app.button('bulk_confirm').click().run()
    assert not app.exception and len(store.list_cases(trashed=True)) == 3 and store.list_cases() == []
    app.button('nav_trash').click().run()
    app.checkbox('trash_tick_all').check().run()
    next(b for b in app.button if b.label == 'Delete 3 for good').click().run()
    assert app.button('bulk_confirm').disabled                                     # needs the tick first
    next(c for c in app.checkbox if 'cannot be brought back' in c.label).check().run()
    app.button('bulk_confirm').click().run()
    assert not app.exception and store.list_cases(trashed=True) == []


def test_dirty_processing_failed_unprocessed_and_stale_window(tmp_path, monkeypatch):
    store = Store(tmp_path)
    cid, _ = referral(store)
    app = app_for(tmp_path, monkeypatch, cid)
    next(w for w in app.text_input if w.label == 'Patient phone').set_value('202-555-0112').run()
    assert app.button('delete_referral').disabled
    store.trash_case(cid)
    app.run()
    assert not app.exception and app.session_state['case_id'] is None
    assert any('Trash' in x.value for x in app.info)
    for status in ('new', 'processing_failed', 'processing'):
        target = store.new_case('Synthetic ' + status)
        with store.connect() as db:
            db.execute('UPDATE cases SET status=? WHERE id=?', (status, target))
        app.session_state['case_id'] = target
        app.run()
        assert not app.exception
        assert app.button('delete_referral').disabled == (status == 'processing')


class FakeUpload:
    def __init__(self, name, text):
        self.name, self.data, self.size = name, text.encode(), len(text.encode())

    def getvalue(self):
        return self.data


def two_referrals():
    letter = ('REFERRAL LETTER\nPatient name: {name}\nDate of birth: 1980-01-23\nReferring clinician: Dr Robin Example\n'
              'Requested specialty: Cardiology\nReferral date: 2026-11-02\n')
    return [FakeUpload('first.txt', letter.format(name='Morgan Sample')), FakeUpload('second.txt', letter.format(name='Jordan Example'))]


@pytest.mark.parametrize('button,referrals', [('file_separate', 2), ('file_together', 1)])
def test_several_files_are_filed_only_after_the_user_says_how(tmp_path, monkeypatch, button, referrals):
    import streamlit
    store = Store(tmp_path)
    app = app_for(tmp_path, monkeypatch, None)
    next(r for r in app.radio if r.label == 'How documents are read').set_value('Rules only, no AI').run()
    monkeypatch.setattr(streamlit, 'file_uploader', lambda *args, **kwargs: two_referrals())
    app.run()
    assert not app.exception and store.list_cases() == []          # nothing is read until the user chooses
    assert any('2 different patients' in c.value for c in app.caption)
    app.button(button).click().run()
    assert not app.exception
    cases = store.list_cases()
    assert len(cases) == referrals and sum(len(store.documents(c['id'])) for c in cases) == 2
    if referrals == 2:
        assert {c['title'] for c in cases} == {'Morgan Sample', 'Jordan Example'}
        assert app.session_state['case_id'] is None and len(app.session_state['just_added']) == 2
