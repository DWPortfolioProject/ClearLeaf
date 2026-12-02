"""Each processing run leaves a readable record. All people and organisations are fictional."""
import json
from referral_bot.run_log import results_dir, ROOT
from referral_bot.service import add_upload, process
from referral_bot.storage import Store

REFERRAL = ('REFERRAL REQUEST\n'
            'Patient name: Jane Citizen\n'
            'Date of birth: 1960-03-04\n'
            'Referring clinician: Dr Alan Brown\n'
            'Requested specialty: Cardiology\n'
            'Phone: 12345\n')


def test_processing_writes_a_run_record(tmp_path):
    store = Store(tmp_path); case = store.new_case()
    add_upload(store, case, 'referral.txt', REFERRAL.encode())
    process(store, case, engine='baseline')
    runs = list((tmp_path / 'run-results' / 'app-runs').iterdir())
    assert len(runs) == 1 and case[:8] in runs[0].name
    details = json.loads((runs[0] / 'details.json').read_text(encoding='utf-8'))
    assert details['accepted_values']['patient_name'] == 'Jane Citizen'
    assert details['documents'][0]['type'] == 'referral_request' and details['documents'][0]['lines'] == 6
    assert any(row['field'] == 'referrer_phone' for row in details['values_held_back'])
    assert details['items_for_staff']
    summary = (runs[0] / 'summary.txt').read_text(encoding='utf-8')
    assert 'referral.txt: referral, 1 page(s), read as typed text' in summary
    assert 'patient name: Jane Citizen' in summary and 'VALUES HELD BACK' in summary


def test_each_run_gets_its_own_record(tmp_path):
    store = Store(tmp_path); case = store.new_case()
    add_upload(store, case, 'referral.txt', REFERRAL.encode())
    process(store, case, engine='baseline'); process(store, case, engine='baseline')
    assert len(list((tmp_path / 'run-results' / 'app-runs').iterdir())) == 2


def test_a_record_that_cannot_be_written_does_not_fail_the_review(tmp_path, monkeypatch):
    blocker = tmp_path / 'blocked'; blocker.write_text('a file where the folder should be')
    monkeypatch.setenv('REFERRAL_RESULTS_DIR', str(blocker))
    store = Store(tmp_path / 'data'); case = store.new_case()
    add_upload(store, case, 'referral.txt', REFERRAL.encode())
    assert process(store, case, engine='baseline').status


def test_real_data_folder_uses_the_visible_results_folder(tmp_path, monkeypatch):
    monkeypatch.delenv('REFERRAL_RESULTS_DIR', raising=False)
    assert results_dir(ROOT / 'data') == ROOT / 'run-results'
    assert results_dir(tmp_path) == tmp_path.resolve() / 'run-results'
