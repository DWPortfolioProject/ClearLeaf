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
    st.title('Setup', anchor='workspace-start')
    st.write('Set the requirements for this office. Automatic checks stay on.')
    if st.session_state.get('policy_saved_notice'):
        st.success(st.session_state.pop('policy_saved_notice'))
    if 'policy_editor_base' not in st.session_state:
        st.session_state.policy_editor_base = load_policy()
    original = st.session_state.policy_editor_base
    policy = copy.deepcopy(st.session_state.get('policy_editor_draft', original))
    config = policy['completeness']
    extras = [f for f in original['required_referral_fields'] if f not in BASE_REQUIRED_FIELDS]
    st.caption(f"Saved: {len(BASE_REQUIRED_FIELDS)} core fields · {len(extras)} additional required fields · {sum(len(r) for r in original['completeness']['specialty_reports'].values())} specialty record rules")
    st.subheader('Office requirements')
    st.caption('Always required: patient name, birth date, phone, referring clinician, practice, contact route, specialty, '
               'requested service and referral date. The baseline also requires relevant history, current medications and '
               'allergies, the items most often missing from referrals; remove them below if your office does not need them.')
    policy['required_referral_fields'] = list(BASE_REQUIRED_FIELDS) + st.multiselect('Additional fields required for every referral', [f for f in FIELDS if f not in BASE_REQUIRED_FIELDS],
        default=[f for f in policy['required_referral_fields'] if f not in BASE_REQUIRED_FIELDS], format_func=field_label, key='policy_required',
        help='Use conditional controls for coverage and authorization that apply only to some referrals.')
    policy['date_order']=st.selectbox('Default numeric date order', ['auto','DMY','MDY'],
        index=['auto','DMY','MDY'].index(policy['date_order']),key='policy_date_order',
        format_func=lambda value: {'auto':'Ask when ambiguous','DMY':'Day / month / year','MDY':'Month / day / year'}[value],
        help='A document can override this setting. Ambiguous dates are never guessed.')
    with st.expander('Supporting records and freshness'):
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
                final = st.checkbox('Require an explicitly final report',value=row.get('require_final',False),key=prefix+'_final',
                                    help='A preliminary report does not satisfy this requirement. Staff may confirm finality against the original.')
                row.update(specialty=selected,name=name,kind=KINDS.get(kind),aliases=[x.strip() for x in aliases.split(',') if x.strip()],max_age_days=age,require_final=final)
                if st.button('Remove this requirement',key=prefix+'_remove'):
                    st.session_state.policy_report_rows = [r for r in st.session_state.policy_report_rows if r['id'] != row['id']]
                    st.rerun()
                error = st.empty()
                if not selected or not name.strip() or kind not in KINDS:
                    errors.append((error,'Choose a specialty and record type, and enter a record name.'))
                else:
                    reports.append((selected,{'name':name.strip(),'kind':KINDS[kind],'aliases':[x.strip() for x in aliases.split(',') if x.strip()],'max_age_days':age,'require_final':final}))
        st.button('Add required record',on_click=add_report)
        st.header('Clinical freshness')
        st.caption('Only explicit reconciliation/review dates or dated staff confirmations satisfy these limits. Blank means no configured age limit.')
        previous_freshness = dict(config['freshness_days'])
        config['freshness_days'] = {}
        for field in FRESHNESS_FIELDS:
            days = st.number_input(field_label(field)+' maximum age in days',min_value=1,max_value=36500,value=previous_freshness.get(field),
                step=1,key='policy_freshness_'+field,placeholder='No age limit')
            if days is not None:
                config['freshness_days'][field] = days
    with st.expander('Coverage, authorization and staff checks'):
        st.caption('Optional office requirements. These add mandatory checks; leaving them off does not disable screening.')
        for heading, keys in (
            ('Coverage', ['require_group_number']),
            ('Authorization', ['require_authorization','require_authorization_number','require_authorization_expiry','require_authorization_signoff']),
            ('Staff confirmations', ['require_contact_verification','require_medication_verification','require_allergy_verification','require_problem_verification'])):
            st.subheader(heading)
            for key in keys:
                config[key] = st.checkbox(FLAGS[key],value=config[key],key='policy_'+key)
    with st.expander('What ClearLeaf checks automatically'):
        st.caption('Always active. A check is mandatory only when the source, core requirements or office policy makes it applicable.')
        st.markdown('**Every packet**\n\n'+'\n'.join('- '+label for label in AUTOMATIC_SCREENING))
        st.markdown('**When applicable**\n\n'+'\n'.join('- '+label for label in CONDITIONAL_SCREENING))
        st.caption('Unknown stays unknown. Staff confirmations are never selected by the AI. Processing finished does not mean referral ready.')
    config['specialty_reports'] = {}
    for specialty, report in reports:
        config['specialty_reports'].setdefault(specialty, []).append(report)
    st.session_state.policy_editor_draft = copy.deepcopy(policy)
    dirty = bool(errors) or policy_digest(policy) != policy_digest(original)
    with st.container(key='setup_actions'):
        state, save, reload = st.columns([2,1,1.3],vertical_alignment='center')
        state.caption('Unsaved settings · Save to apply' if dirty else 'Saved settings · Automatic checks stay on')
        if save.button('Save checklist',type='primary',width='stretch'):
            if errors:
                for error, message in errors:
                    error.error(message)
                st.error('Complete or remove the highlighted record requirements before saving.')
            else:
                try:
                    saved = save_policy(policy,policy_digest(original))
                    st.session_state.policy_editor_base = saved
                    st.session_state.policy_editor_draft = copy.deepcopy(saved)
                    st.session_state.policy_saved_notice = 'Office checklist saved. Saved referrals are unchanged; recheck them to apply these requirements.'
                    st.rerun()
                except (ValueError,OSError) as exc:
                    st.error(str(exc))
        reload.button('Reload saved checklist',on_click=reload_checklist,width='stretch',help='Discard unsaved settings and reload the current checklist file.')
