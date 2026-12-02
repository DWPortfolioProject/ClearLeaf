from scripts.test_desktop_referrals import score, normalized, summarize


def test_scoring_counts_failures_as_missed_facts_and_wrong_values_as_both():
    key = {'values': {'patient_name': 'Synthetic Example', 'patient_dob': '1980-01-23'}, 'must_block_complete': False}
    success = {'error': None, 'result': {'facts': {'values': {'patient_name': 'Synthetic Example', 'patient_dob': '23 Jan 1980'}}}}
    assert {k: score(success, key)[k] for k in ('tp', 'fp', 'fn')} == {'tp': 2, 'fp': 0, 'fn': 0}
    assert {k: score({'error': 'timeout', 'result': None}, key)[k] for k in ('tp', 'fp', 'fn')} == {'tp': 0, 'fp': 0, 'fn': 2}
    success['result']['facts']['values']['patient_dob'] = '1970-01-23'
    assert {k: score(success, key)[k] for k in ('tp', 'fp', 'fn')} == {'tp': 1, 'fp': 1, 'fn': 1}
    assert normalized('allergies', 'None reported') == 'none reported'
    assert normalized('authorization', 'Not documented') == ''
    assert normalized('referrer_email', 'intake8@example. invalid') != normalized('referrer_email', 'intake8@example.invalid')


def test_summary_does_not_hide_timeouts_from_recall_or_timing():
    rows = [
        {'error': None, 'format': 'Searchable', 'seconds': 10, 'score': {'tp': 2, 'fp': 0, 'fn': 0, 'false_complete': False}},
        {'error': 'timeout', 'timeout': True, 'format': 'Scanned', 'seconds': 180, 'score': {'tp': 0, 'fp': 0, 'fn': 2, 'false_complete': False}},
    ]
    summary = summarize(rows, {'selected': [0, 1]})
    assert summary['completed'] == summary['failed'] == summary['timeouts'] == 1
    assert summary['fact_recall_including_failed_cases'] == .5
    assert summary['median_attempt_seconds'] == 95 and summary['median_success_seconds'] == 10
