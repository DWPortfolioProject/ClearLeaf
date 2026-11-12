"""Native Streamlit editor for the local office checklist."""
import copy
import uuid
import streamlit as st
from .models import FIELDS
from .policy import (load_policy, save_policy, policy_digest, BASE_REQUIRED_FIELDS, FRESHNESS_FIELDS,
                     AUTOMATIC_SCREENING, CONDITIONAL_SCREENING)
from .workbench import field_label

KINDS = {'Laboratory report':'laboratory_results', 'Imaging report':'imaging_results', 'Other diagnostic report':'diagnostic_results',
         'Pathology report':'pathology_results', 'Procedure note':'procedure_notes', 'Clinic note':'clinic_note'}
FLAGS = {
 'require_group_number':'Require group numbers when coverage is documented',
 'require_authorization':'Require authorization for this office',
 'require_authorization_number':'Require authorization number when authorization applies',
 'require_authorization_expiry':'Require expiration date when authorization applies',
 'require_authorization_signoff':'Require documented sign-off when authorization applies',
 'require_contact_verification':'Require staff confirmation of patient/provider contact accuracy',
 'require_medication_verification':'Require staff confirmation of medication-list currentness',
 'require_allergy_verification':'Require staff confirmation of allergy-list currentness',
 'require_problem_verification':'Require staff confirmation of active problem-list currentness',
}


def add_report():
    st.session_state.policy_report_rows.append({'id':uuid.uuid4().hex})


def reload_checklist():
    for key in list(st.session_state):
        if key.startswith('policy_'):
            del st.session_state[key]


def render_office_checklist():
    st.title('Office checklist', anchor='workspace-start')
    st.write('Choose what this office requires. Nothing is sent or processed when you save.')
    if 'policy_editor_base' not in st.session_state:
        st.session_state.policy_editor_base = load_policy()
    original = st.session_state.policy_editor_base
    policy = copy.deepcopy(original)
    config = policy['completeness']
    st.header('Standard outpatient screening')
    st.caption('These checks are already selected and always active. A missing item is flagged for review; it is mandatory only under the core, conditional or office requirements below.')
    with st.container(key='screening_defaults'):
        st.markdown('**Always check**')
        for index,label in enumerate(AUTOMATIC_SCREENING):
            st.checkbox(label,value=True,disabled=True,key='screening_always_'+str(index))
        st.markdown('**Required when applicable — automatic**')
        for index,label in enumerate(CONDITIONAL_SCREENING):
            st.checkbox(label,value=True,disabled=True,key='screening_conditional_'+str(index))
    st.caption('Documented “none” is retained; unknown stays unknown. Staff confirmations start blank and are never selected by the model.')
    st.header('Core required information')
    st.caption('Patient identity, phone, referring clinician/practice/contact, specialty, consultation question and referral date remain required.')
    policy['required_referral_fields'] = list(BASE_REQUIRED_FIELDS) + st.multiselect('Additional fields required for every referral', [f for f in FIELDS if f not in BASE_REQUIRED_FIELDS],
        default=[f for f in policy['required_referral_fields'] if f not in BASE_REQUIRED_FIELDS], format_func=field_label, key='policy_required',
        help='Use conditional controls for coverage and authorization that apply only to some referrals.')
    st.header('Office-specific requirements (optional)')
    st.caption('These switches add mandatory requirements. Leaving them unchecked does not disable automatic screening. Group numbers, signatures, separate notes and age limits depend on the office or payer; your existing choices are preserved.')
    for key, label in FLAGS.items():
        config[key] = st.checkbox(label, value=config[key], key='policy_' + key)
    policy['require_matching_note'] = st.checkbox('Require a patient-matched supporting clinic note', value=policy.get('require_matching_note', False), key='policy_note')
    st.header('Specialty records')
    st.caption('No specialty requirements are assumed. Add one entry per required record. Leave maximum age blank when the office has no freshness requirement.')
    if 'policy_report_rows' not in st.session_state:
        st.session_state.policy_report_rows = [dict(r, specialty=name, id=uuid.uuid4().hex) for name, reports in config['specialty_reports'].items() for r in reports]
    reports, errors = [], []
    specialties = [s['specialty'] for s in policy['specialty_directory']]
    for n, row in enumerate(st.session_state.policy_report_rows, 1):
        prefix = 'policy_record_' + row['id']
        with st.container(border=True):
            st.markdown('**Required record ' + str(n) + '**')
            selected = st.selectbox('Specialty', [None] + specialties, index=specialties.index(row['specialty'])+1 if row.get('specialty') in specialties else 0,
                format_func=lambda x:x or 'Choose a specialty', key=prefix+'_specialty')
            name = st.text_input('Required record name',value=row.get('name',''),key=prefix+'_name',help='For example, the exact report title used by this office.')
            kind = st.selectbox('Record type', [None]+list(KINDS), index=list(KINDS.values()).index(row['kind'])+1 if row.get('kind') in KINDS.values() else 0,
                format_func=lambda x:x or 'Choose a record type',key=prefix+'_kind')
            aliases = st.text_input('Accepted report-name aliases',value=', '.join(row.get('aliases',[])),key=prefix+'_aliases',help='Optional, separated by commas. These are title matches, not clinical substitutions.')
            age = st.number_input('Maximum report age in days',min_value=1,max_value=36500,value=row.get('max_age_days'),step=1,key=prefix+'_age',placeholder='No age limit')
            if st.button('Remove this requirement',key=prefix+'_remove'):
                st.session_state.policy_report_rows = [r for r in st.session_state.policy_report_rows if r['id'] != row['id']]
                st.rerun()
            error = st.empty()
            if not selected or not name.strip() or kind not in KINDS:
                errors.append((error,'Choose a specialty and record type, and enter a record name.'))
            else:
                reports.append((selected,{'name':name.strip(),'kind':KINDS[kind],'aliases':[x.strip() for x in aliases.split(',') if x.strip()],'max_age_days':age}))
    st.button('Add required record',on_click=add_report)
    st.header('Clinical freshness')
    st.caption('Only explicit reconciliation/review dates or dated staff confirmations satisfy these limits. Blank means no configured age limit.')
    config['freshness_days'] = {}
    for field in FRESHNESS_FIELDS:
        days = st.number_input(field_label(field)+' maximum age in days',min_value=1,max_value=36500,value=original['completeness']['freshness_days'].get(field),
            step=1,key='policy_freshness_'+field,placeholder='No age limit')
        if days is not None:
            config['freshness_days'][field] = days
    if st.button('Save checklist',type='primary'):
        if errors:
            for error,message in errors:
                error.error(message)
            st.error('Complete or remove the highlighted record requirements before saving.')
        else:
            try:
                config['specialty_reports'] = {}
                for specialty,report in reports:
                    config['specialty_reports'].setdefault(specialty,[]).append(report)
                saved = save_policy(policy,policy_digest(original))
                st.session_state.policy_editor_base = saved
                st.success('Office checklist saved. Saved referrals are unchanged; recheck them to apply these requirements.')
            except (ValueError,OSError) as exc:
                st.error(str(exc))
    st.button('Reload saved checklist',on_click=reload_checklist,help='Discard unsaved settings and reload the current checklist file.')
