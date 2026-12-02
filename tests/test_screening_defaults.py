import json
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from referral_bot.models import CaseReview, V3_FIELDS, V4_FIELDS, V5_FIELDS, unassessed_fields
from referral_bot.extraction import Ollama, REFINED_MODEL, baseline
from referral_bot.policy import load_policy, AUTOMATIC_SCREENING, CONDITIONAL_SCREENING
from referral_bot.rules import intake_summary
from referral_bot.storage import Store
from tests.test_completeness import calculate, active
from tests.test_checklist_ui import setup

ROOT=Path(__file__).resolve().parents[1]
APPROVAL='Authorization required: Yes\nAuthorization status: Approved\nAuthorization number: SYN-AUTH-04\n'
SCOPE='Approved CPT codes: 99213, 93000\nAuthorized visits: 6 visits\nAuthorization valid from: 2026-11-01\nAuthorization expiry date: 2026-12-31\n'


def test_preset_checks_are_selected_optional_requirements_and_confirmations_are_not(tmp_path,monkeypatch):
    app,store,cid,path=setup(tmp_path,monkeypatch)
    before=path.read_bytes()
    app.button('nav_setup').click().run()
    screening=[w for w in app.checkbox if str(w.key).startswith('screening_')]
    assert not screening
    guidance=' '.join(w.value for w in app.markdown)
    assert all(label in guidance for label in (*AUTOMATIC_SCREENING,*CONDITIONAL_SCREENING))
    assert not any(w.value for w in app.checkbox if str(w.key).startswith('policy_require_'))
    assert not next(w for w in app.checkbox if w.key=='policy_note').value
    assert path.read_bytes()==before
    next(b for b in app.button if b.label=='Back to referral').click().run()
    assert all(w.value=='' for w in app.selectbox if w.label in ('Patient contact','Provider contact','Medications','Allergies','Active problems','Authorization required'))


def test_office_specific_choices_are_preserved(tmp_path,monkeypatch):
    app,store,cid,path=setup(tmp_path,monkeypatch)
    policy=load_policy(path);policy['completeness']['require_group_number']=True
    path.write_text(json.dumps(policy),encoding='utf-8')
    app.button('nav_setup').click().run()
    assert app.checkbox('policy_require_group_number').value


def test_authorization_scope_preserves_fields_evidence_and_exports():
    result,documents=calculate(APPROVAL+SCOPE+'Requested CPT codes: 99213\nRequested visits: 3\nPlanned service date: 2026-12-02')
    assert not active(result)
    assert result.metadata['screening_preset']=='standard-outpatient-v1'
    assert result.facts.values['authorization_approved_codes']=='99213, 93000'
    assert result.facts.values['authorization_visit_limit']=='6 visits'
    assert result.facts.values['authorization_start_date']=='2026-11-01'
    assert 'Authorization approved codes: 99213, 93000' in intake_summary(result)
    extraction=baseline(documents[0])
    assert any(c.field=='requested_service_date' and 'Planned service date:' in c.evidence.quote for c in extraction.candidates)


@pytest.mark.parametrize('extra,code',[
    ('Requested CPT codes: 99214','authorization_code_mismatch'),
    ('Requested CPT codes: 99213-25','authorization_code_mismatch'),
    ('Requested visits: 7','authorization_visit_limit_exceeded'),
    ('Planned service date: 2026-10-31','authorization_date_mismatch'),
    ('Planned service date: 2027-01-01','authorization_date_mismatch'),
    ('Planned service date: next month','date_invalid'),
])
def test_known_authorization_scope_mismatches_are_required(extra,code):
    result,_=calculate(APPROVAL+SCOPE+extra)
    assert active(result,code)
    assert result.status!='ready_for_staff_review' and result.draft


def test_missing_comparison_information_is_not_invented():
    result,_=calculate(APPROVAL)
    issue=next(i for i in result.issues if i.code=='authorization_details_unverified')
    assert issue.severity=='informational'
    assert all(result.facts.values[f] is None for f in V4_FIELDS)
    with_request,_=calculate(APPROVAL+'Requested CPT codes: 99213\nRequested visits: 3\nPlanned service date: 2026-12-01')
    assert active(with_request,'authorization_scope_unverified')
    assert active(with_request,'authorization_visits_unverified')
    assert active(with_request,'authorization_window_unverified')


def test_missing_requested_scope_is_grouped_and_not_assumed_to_be_one_visit_today():
    result,_=calculate(APPROVAL+SCOPE)
    issues=[i for i in result.issues if i.code=='authorization_request_unverified']
    assert len(issues)==1 and issues[0].severity=='informational'
    assert all(f.replace('_',' ') in issues[0].message for f in ('requested_procedure_codes','requested_visits','requested_service_date'))
    assert result.facts.values['requested_visits'] is None and result.facts.values['requested_service_date'] is None


def test_nonrequired_authorization_does_not_block_on_scope():
    result,_=calculate('Authorization required: No\nApproved CPT codes: 93000\nRequested CPT codes: 99213\nAuthorized visits: 1\nRequested visits: 3')
    assert not active(result)


def test_office_required_comparison_fields_must_have_usable_values():
    policy=load_policy()
    policy['required_referral_fields'] += ['requested_service_date','requested_visits']
    result,_=calculate('Authorization required: No\nPlanned service date: next month\nRequested visits: 3 or 6',policy)
    assert active(result,'date_invalid') and active(result,'authorization_visits_unverified')


def test_ranges_ambiguous_counts_and_invalid_windows_require_review():
    result,_=calculate(APPROVAL+'Approved CPT codes: 99213-99215\nRequested CPT codes: 99213')
    assert active(result,'authorization_scope_unverified')
    result,_=calculate(APPROVAL+'Authorized visits: 6 total, 3 remaining\nRequested visits: 3')
    assert active(result,'authorization_visits_unverified')
    result,_=calculate(APPROVAL+'Authorization valid from: 2026-12-01\nAuthorization expiry date: 2026-11-30')
    assert active(result,'authorization_invalid_window')


def test_explicit_unlimited_and_hcpcs_codes_are_compared_literally():
    result,_=calculate(APPROVAL+'Approved HCPCS codes: J1234, 0001F\nRequested HCPCS codes: J1234\nAuthorized visits: Unlimited\nRequested visits: 9')
    assert not active(result)


def test_npi_absence_is_not_flagged_unless_the_office_requires_it():
    result,_=calculate()
    assert not any(i.field=='referring_npi' for i in result.issues)
    assert not active(result)
    policy=load_policy();policy['required_referral_fields'].append('referring_npi')
    required,_=calculate(policy=policy)
    assert any(i.field=='referring_npi' for i in active(required,'missing'))


def test_schema3_data_retains_v3_assessment_and_only_new_fields_are_unassessed(tmp_path,monkeypatch):
    app,store,cid,path=setup(tmp_path,monkeypatch)
    original=store.get(cid)
    result=CaseReview.model_validate_json(original['result']);result.schema_version=3
    result.facts.states['coverage_status']='found'
    for field in V4_FIELDS:
        result.facts.values.pop(field,None);result.facts.states.pop(field,None)
    with store.connect() as db:
        db.execute('UPDATE cases SET result=? WHERE id=?',(result.model_dump_json(),cid))
    stored=store.get(cid)
    app.run()
    assert not app.exception and app.button('save_reviewed').disabled
    assert unassessed_fields(3)==V4_FIELDS+V5_FIELDS
    assert set(V3_FIELDS).issubset(unassessed_fields(2))
    assert store.get(cid)==stored
    assert any('needs updating' in w.value for w in app.markdown)


def test_extended_prompt_keeps_model_settings_and_historical_contract():
    from referral_bot.refinement_contract import SYSTEM,SCHEMA
    client=Ollama(REFINED_MODEL)
    assert all(f in client.system for f in V4_FIELDS)
    assert client.prompt_version=='extract-refinement-v2-grounded-repair-v5-intake-v2'
    assert client.thinking is False and client.num_predict==4096
    assert not any(f in SYSTEM for f in V4_FIELDS)


def test_in_progress_draft_gains_new_fields_without_losing_staff_edits(tmp_path,monkeypatch):
    app,store,cid,path=setup(tmp_path,monkeypatch)
    next(w for w in app.text_input if w.label=='Patient phone').set_value('202-555-0199').run()
    next(w for w in app.text_area if w.label=='Review note').set_value('Pending synthetic staff correction.').run()
    drafts=app.session_state['review_drafts']
    draft=next(iter(drafts.values()))
    for field in V4_FIELDS:draft['values'].pop(field,None)
    app.session_state['review_drafts']=drafts
    app.run()
    assert not app.exception
    assert next(w for w in app.text_input if w.label=='Patient phone').value=='202-555-0199'
    assert next(w for w in app.text_area if w.label=='Review note').value=='Pending synthetic staff correction.'
    assert all(f in next(iter(app.session_state['review_drafts'].values()))['values'] for f in V4_FIELDS)


def test_unidentified_or_wrong_patient_approval_cannot_satisfy_authorization():
    from referral_bot.documents import read_document
    letter=read_document('SYNTHETIC-approval.txt',b'SYNTHETIC AUTHORIZATION APPROVAL\nAuthorization status: Approved\nApproved CPT codes: 99213','approval')
    result,_=calculate('Authorization required: Yes\nRequested CPT codes: 99213',additional=[letter])
    assert active(result,'attachment_identity') and active(result,'authorization_approval')
    assert result.facts.values['authorization_approved_codes'] is None
    letter.pages[0].text+='\nPatient name: Synthetic Different Patient\nPatient dob: 1982-03-17'
    result,_=calculate('Authorization required: Yes\nRequested CPT codes: 99213',additional=[letter])
    assert active(result,'attachment_patient_mismatch') and active(result,'authorization_approval')
    assert result.facts.values['authorization_status'] is None
