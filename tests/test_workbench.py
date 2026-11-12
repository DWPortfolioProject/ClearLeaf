import json
from pathlib import Path
from streamlit.testing.v1 import AppTest
from referral_bot.models import CaseReview, ReferralFacts, Evidence, Page, FIELDS
from referral_bot.workbench import (GROUP_LABELS, field_label, group_for, make_draft,
                                    draft_changed, apply_draft_change, queue_status, source_text)

ROOT = Path(__file__).resolve().parents[1]


def test_source_context_preserves_wrapped_evidence_and_escapes_html():
    page = Page(number=1, text='\n'.join(f'Line {i}' for i in range(1, 61)))
    page.text = page.text.replace('Line 48', '<script>unsafe()</script>')
    anchor = Evidence(document_id='example', page=1, line=48, end_line=49, quote='<script>unsafe()</script>\nLine 49')
    html = source_text(page, anchor)
    assert '<script>' not in html and '&lt;script&gt;' in html
    assert html.count('source-line selected') == 2
    assert 'Lines 45–52 of 60' in html and '>Line 1<' not in html
    assert '>Line 1<' in source_text(page, anchor, full=True)


def test_all_fields_remain_reachable_and_drafts_keep_empty_and_explicit_none_distinct():
    assert {group_for(f) for f in FIELDS} == set(GROUP_LABELS)
    result = CaseReview(facts=ReferralFacts())
    result.facts.values['allergies'] = 'No known allergies'
    case = {'resolutions': json.dumps({'not_applicable:family_history': 'Reviewed'})}
    draft = make_draft(case, result)
    assert draft['values']['patient_phone'] == ''
    assert draft['values']['allergies'] == 'No known allergies'
    assert not draft_changed(draft, case, result)
    draft['values']['patient_phone'] = '202-555-0181'
    assert draft_changed(draft, case, result)
    assert field_label('patient_dob') == 'Date of birth'


def test_reviewed_queue_status_does_not_infer_signoff_from_completeness():
    case = {'revision': 4, 'approved_revision': None, 'status': 'ready_for_staff_review'}
    assert queue_status(case) == 'Ready for review'
    case['approved_revision'] = 4
    assert queue_status(case) == 'Reviewed'
    case['revision'] = 5
    assert queue_status(case) == 'Ready for review'


def test_late_callback_cannot_change_a_newer_saved_revision():
    drafts = {'case_5': {'values': {'patient_phone': '202-555-0181'}, 'note': ''}}
    assert not apply_draft_change(drafts, 'case_4', 'values', 'wrong', 'patient_phone')
    assert drafts['case_5']['values']['patient_phone'] == '202-555-0181'
    assert not apply_draft_change(drafts, 'case_5', 'values', None, 'patient_phone')
    assert drafts['case_5']['values']['patient_phone'] == '202-555-0181'
    assert apply_draft_change(drafts, 'case_5', 'values', '202-555-0123', 'patient_phone')
    assert drafts['case_5']['values']['patient_phone'] == '202-555-0123'


def test_ui_keeps_unsaved_correction_across_source_and_case_navigation(tmp_path, monkeypatch):
    monkeypatch.setenv('REFERRAL_DATA_DIR', str(tmp_path / 'data'))
    app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=20).run()
    app.radio[0].set_value('Deterministic baseline').run()
    next(b for b in app.button if b.label == 'Open example referral').click().run()
    assert not app.exception
    cid = app.session_state['case_id']
    next(w for w in app.text_input if w.label == 'Patient phone').set_value('202-555-0123').run()
    next(b for b in app.button if b.key == 'source_patient_dob').click().run()
    assert not app.exception
    assert next(w for w in app.text_input if w.label == 'Patient phone').value == '202-555-0123'
    assert next(w for w in app.selectbox if w.label == 'Find evidence for').value == 'patient_dob'
    assert any('Unsaved changes' in c.value for c in app.caption)
    app.button_group[0].set_value('Clinical').run()
    next(w for w in app.text_area if w.label == 'OTC medications').set_value('Synthetic supplement 2 mg daily.').run()
    app.button_group[0].set_value('Patient').run()
    assert next(w for w in app.text_input if w.label == 'Patient phone').value == '202-555-0123'
    next(b for b in app.button if b.key == 'nav_new').click().run()
    next(b for b in app.button if b.key == 'case_' + cid).click().run()
    assert not app.exception
    assert app.session_state['source_open_' + cid] is False
    assert next(w for w in app.text_input if w.label == 'Patient phone').value == '202-555-0123'
    app.button_group[0].set_value('Clinical').run()
    assert next(w for w in app.text_area if w.label == 'OTC medications').value == 'Synthetic supplement 2 mg daily.'
    next(b for b in app.button if b.label == 'Save changes').click().run()
    assert any('Explain your corrections' in e.value for e in app.error)
    next(w for w in app.text_area if w.label == 'Review note').set_value('Verified corrected phone against the packet.').run()
    next(b for b in app.button if b.label == 'Save changes').click().run()
    assert not app.exception
    assert any('Review needed' in c.value for c in app.caption)
    assert next(w for w in app.text_area if w.label == 'OTC medications').value == 'Synthetic supplement 2 mg daily.'
    app.button_group[0].set_value('Patient').run()
    assert next(w for w in app.text_input if w.label == 'Patient phone').value == '202-555-0123'
    next(w for w in app.text_input if w.label == 'Patient phone').set_value('202-555-0199').run()
    next(b for b in app.button if b.label == 'Discard unsaved changes').click().run()
    assert not app.exception
    assert next(w for w in app.text_input if w.label == 'Patient phone').value == '202-555-0123'


def test_lazy_source_retains_document_page_and_evidence_when_closed(tmp_path, monkeypatch):
    from referral_bot.storage import Store
    from referral_bot.service import add_upload, process

    store = Store(tmp_path)
    cid = store.new_case('Synthetic source selection')
    text = 'SYNTHETIC REFERRAL\nPatient name: Synthetic source\nPatient dob: 1980-01-23\n' + 'Synthetic continuation only.\n' * 240
    add_upload(store, cid, 'synthetic.txt', text.encode('utf-8'))
    process(store, cid, 'baseline')
    monkeypatch.setenv('REFERRAL_DATA_DIR', str(tmp_path))
    app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=20)
    app.session_state['case_id'] = cid
    app.run()
    assert not any(w.label == 'Find evidence for' for w in app.selectbox)
    app.button('source_patient_dob').click().run()
    next(w for w in app.number_input if w.label == 'Page').set_value(2).run()
    app.session_state['source_open_' + cid] = False
    app.run()
    assert not any(w.label == 'Find evidence for' for w in app.selectbox)
    app.session_state['source_open_' + cid] = True
    app.run()
    assert not app.exception
    assert next(w for w in app.selectbox if w.label == 'Find evidence for').value == 'patient_dob'
    assert next(w for w in app.number_input if w.label == 'Page').value == 2
