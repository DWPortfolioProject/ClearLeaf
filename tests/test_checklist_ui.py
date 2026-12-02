import json
from pathlib import Path
from streamlit.testing.v1 import AppTest
from referral_bot.storage import Store
from referral_bot.policy import load_policy, policy_digest
from referral_bot.service import process, add_upload
from referral_bot.models import CaseReview, NEW_FIELDS
from tests.test_workflow import docs

ROOT=Path(__file__).resolve().parents[1]


def setup(tmp_path,monkeypatch,legacy=False):
    path=tmp_path/'policy.json'
    path.write_text(json.dumps(load_policy()),encoding='utf-8')
    monkeypatch.setenv('REFERRAL_POLICY_PATH',str(path))
    monkeypatch.setenv('REFERRAL_DATA_DIR',str(tmp_path/'storage'))
    store=Store(tmp_path/'storage');cid=store.new_case()
    for doc in docs():add_upload(store,cid,doc.filename,doc.pages[0].text.encode())
    result=process(store,cid,'baseline')
    if legacy:
        result.schema_version=2
        for field in NEW_FIELDS:result.facts.values.pop(field,None);result.facts.states.pop(field,None)
    store.save_review(cid,result,{}, {},'Synthetic saved review',result.draft,expected_revision=store.get(cid)['revision'])
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=20)
    app.session_state['case_id']=cid
    app.run()
    return app,store,cid,path


def test_setup_saves_policy_without_processing_or_rewriting_case(tmp_path,monkeypatch):
    app,store,cid,path=setup(tmp_path,monkeypatch)
    before=store.get(cid)
    app.button('nav_setup').click().run()
    assert not app.exception and any(h.value=='Setup' for h in app.title)
    app.checkbox('policy_require_group_number').check().run()
    next(b for b in app.button if b.label=='Save checklist').click().run()
    assert not app.exception
    assert load_policy(path)['completeness']['require_group_number'] is True
    assert store.get(cid)==before
    next(b for b in app.button if b.label=='Back to referral').click().run()
    assert app.button('save_reviewed').disabled
    assert any('needs updating' in x.value for x in app.markdown)


def test_legacy_review_remains_viewable_and_unmodified(tmp_path,monkeypatch):
    app,store,cid,_=setup(tmp_path,monkeypatch,True)
    before=store.get(cid)
    assert not app.exception and app.button('save_reviewed').disabled
    assert next(w for w in app.text_input if w.label=='Patient name').value
    assert app.button('source_patient_dob')
    assert store.get(cid)==before
    assert any('needs updating' in x.value for x in app.markdown)


def test_dated_confirmation_requires_note_and_survives_save(tmp_path,monkeypatch):
    app,store,cid,_=setup(tmp_path,monkeypatch)
    next(w for w in app.selectbox if w.label=='Medications').set_value('confirmed').run()
    app.button('save_changes').click().run()
    assert any('review note' in x.value.lower() for x in app.error)
    next(w for w in app.text_area if w.label=='Review note').set_value('Synthetic staff checked the current list.').run()
    app.button('save_changes').click().run()
    assert not app.exception
    record=json.loads(store.get(cid)['resolutions'])['staff_verifications']['medications']
    assert record['value']=='confirmed' and record['confirmed_at'] and record['scope']
    result=CaseReview.model_validate_json(store.get(cid)['result'])
    assert result.metadata['staff_verifications']['medications']==record


def test_office_record_validation_and_draft_survive_navigation(tmp_path,monkeypatch):
    app,store,cid,path=setup(tmp_path,monkeypatch)
    original=path.read_bytes()
    app.button('nav_setup').click().run()
    next(b for b in app.button if b.label=='Add required record').click().run()
    next(b for b in app.button if b.label=='Save checklist').click().run()
    assert app.error and path.read_bytes()==original
    next(w for w in app.selectbox if w.label=='Specialty').set_value('Cardiology').run()
    next(w for w in app.text_input if w.label=='Required record name').set_value('ECG report').run()
    next(w for w in app.selectbox if w.label=='Record type').set_value('Other diagnostic report').run()
    next(w for w in app.number_input if w.label=='Maximum report age in days').set_value(60).run()
    next(b for b in app.button if b.label=='Back to referral').click().run()
    app.button('nav_setup').click().run()
    assert next(w for w in app.text_input if w.label=='Required record name').value=='ECG report'
    next(b for b in app.button if b.label=='Save checklist').click().run()
    assert not app.exception
    report=load_policy(path)['completeness']['specialty_reports']['Cardiology'][0]
    assert report['name']=='ECG report' and report['max_age_days']==60


def test_collapsed_setup_roundtrips_saved_rules_and_reload_discards_draft(tmp_path,monkeypatch):
    from referral_bot.checklist_ui import FLAGS
    app,store,cid,path=setup(tmp_path,monkeypatch)
    policy=load_policy(path)
    policy['date_order']='DMY';policy['require_matching_note']=True
    policy['required_referral_fields'].append('clinical_question')
    policy['completeness'].update({flag:True for flag in FLAGS})
    policy['completeness']['freshness_days']={'medications':90,'allergies':60,'active_problems':30}
    policy['completeness']['specialty_reports']={'Cardiology':[dict(name='ECG report',kind='diagnostic_results',aliases=['EKG'],max_age_days=60,require_final=True)]}
    path.write_text(json.dumps(policy),encoding='utf-8')
    before=store.get(cid)
    app.button('nav_setup').click().run()
    next(b for b in app.button if b.label=='Save checklist').click().run()
    saved=load_policy(path)
    assert saved['policy_version'].startswith('office-v3-')
    saved['policy_version']=policy['policy_version']
    assert not app.exception and saved==policy and store.get(cid)==before
    saved_bytes=path.read_bytes()
    app.selectbox('policy_date_order').set_value('MDY').run()
    next(b for b in app.button if b.label=='Reload saved checklist').click().run()
    assert app.selectbox('policy_date_order').value=='DMY'
    assert path.read_bytes()==saved_bytes and store.get(cid)==before
