"""Presentation helpers for the local Clear Leaf workspace."""
import json
from html import escape
from .models import FIELDS, GROUPS

GROUP_LABELS = dict(zip(('Patient', 'Referral', 'Clinical', 'Reports'), GROUPS))
LONG_FIELDS = set(GROUPS['History and treatments'] + GROUPS['Findings and reports'])


def field_label(field):
    return {'patient_dob': 'Date of birth', 'patient_local_id': 'Patient identifier',
            'otc_medications': 'OTC medications', 'referring_npi':'Referring clinician NPI',
            'diagnosis_codes':'Documented ICD-10 codes', 'coverage_status':'Coverage disposition',
            'secondary_coverage':'Secondary coverage status','insurance_group_number':'Primary insurance group number',
            'secondary_insurance_member_id':'Secondary member ID','secondary_insurance_group_number':'Secondary group number',
            'authorization_approved_codes':'Approved procedure / CPT / HCPCS codes',
            'authorization_visit_limit':'Authorized visit limit','authorization_start_date':'Authorization valid from',
            'requested_procedure_codes':'Requested procedure / CPT / HCPCS codes',
            'requested_visits':'Requested visits','requested_service_date':'Planned service date'}.get(field, field.replace('_', ' ').capitalize())


def group_for(field):
    return next((short for short, full in GROUP_LABELS.items() if field in GROUPS[full]), 'Patient')


def make_draft(case, result):
    resolutions = json.loads(case['resolutions'])
    values = {f: result.facts.values.get(f) or '' for f in FIELDS}
    not_applicable = [f for f in FIELDS if 'not_applicable:' + f in resolutions]
    return {'values': values, 'not_applicable': not_applicable,
            'revision': case.get('revision', 0), 'base_values': values.copy(),
            'base_not_applicable': not_applicable[:],
            'identity': {}, 'verifications': {}, 'verification_documents': {}, 'verification_pages': {}, 'note': '', 'confirmed': False}


def draft_changed(draft, case=None, result=None):
    original = make_draft(case, result) if result else {}
    return (draft['values'] != draft.get('base_values', original.get('values'))
            or set(draft['not_applicable']) != set(draft.get('base_not_applicable', original.get('not_applicable', [])))
            or any(draft['identity'].values()) or any(draft.get('verifications', {}).values()) or bool(draft['note'].strip()))


def rebase_draft(draft, case, result):
    updated = make_draft(case, result)
    updated['values'].update({f: value for f, value in draft['values'].items()
                              if value != draft['base_values'].get(f, '')})
    added = set(draft['not_applicable']) - set(draft['base_not_applicable'])
    removed = set(draft['base_not_applicable']) - set(draft['not_applicable'])
    updated['not_applicable'] = sorted((set(updated['not_applicable']) | added) - removed)
    updated['note'] = draft['note']
    # Source confirmations belong to the old packet; staff must confirm them again.
    return updated


def field_sections(group):
    fields = list(GROUPS[GROUP_LABELS[group]])
    if group != 'Patient':
        return {'': fields}
    return {'Demographics': [f for f in fields if f.startswith('patient_') or f == 'accommodations'],
            'Coverage': [f for f in fields if f not in ('accommodations',) and not f.startswith(('patient_', 'authorization'))],
            'Authorization': [f for f in fields if f.startswith('authorization')]}


def apply_draft_change(drafts, draft_key, section, value, field=None):
    # A delayed widget event may arrive after its revision was saved or discarded.
    if draft_key not in drafts or (section in ('values', 'note') and not isinstance(value, str)):
        return False
    if field is None:
        drafts[draft_key][section] = value
    else:
        drafts[draft_key][section][field] = value
    return True


def queue_status(case):
    if case['approved_revision'] is not None and case['approved_revision'] == case['revision']:
        return 'Reviewed'
    return {'new': 'Not processed', 'pending': 'Waiting to process',
            'processing': 'Processing', 'processing_failed': 'Processing failed',
            'interrupted': 'Processing interrupted', 'needs_information': 'Needs information',
            'needs_manual_review': 'Needs review', 'ready_for_staff_review': 'Ready for review',
            'needs_reprocessing': 'Reprocess required'}.get(case['status'], case['status'].replace('_', ' ').capitalize())


def source_text(page, anchor=None, full=False):
    """Render escaped source lines; evidence context stays visible without scripts."""
    lines = page.text.splitlines()
    start, end = (anchor.line, anchor.end_line or anchor.line) if anchor else (0, 0)
    low, high = (max(1, start - 3), min(len(lines), end + 3)) if anchor and not full else (1, len(lines))
    rows = ''.join(f'<div class="source-line{" selected" if start <= n <= end else ""}">'
                   f'<span class="line-no">{n}</span><span>{escape(line) or "&nbsp;"}</span></div>'
                   for n, line in enumerate(lines, 1) if low <= n <= high)
    return (f'<article class="source-paper"><p class="source-method">Extracted text · Page {page.number}'
            f' · Lines {low}–{high} of {len(lines)}</p>{rows}</article>')
