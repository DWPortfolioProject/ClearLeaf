import json
import re
from pathlib import Path
from .models import CaseReview, ReviewIssue, FIELDS, CORE_FIELDS, REPEATED_FIELDS, SCHEMA_VERSION, NEW_FIELDS, AUTHORIZATION_FIELDS
from .extraction import comparison

from .policy import load_policy, validate_policy
from .completeness import apply_checks

def review(facts, documents, existing=(), corrections=None, resolutions=None, policy=None, as_of=None):
    policy = validate_policy(policy or load_policy())
    documents = [d for d in documents if d.status != 'excluded']
    facts = facts.model_copy(deep=True)
    for field in FIELDS:
        facts.values.setdefault(field, None)
    corrections = corrections or {}
    for field, value in corrections.items():
        if field not in facts.values:
            raise ValueError(f'Unknown field {field}')
        facts.values[field] = value or None
    result = CaseReview(schema_version=SCHEMA_VERSION, facts=facts, metadata={'policy_version': policy['policy_version']})
    v = facts.values
    def add(code, field, message, evidence=None, severity='required'):
        result.issues.append(ReviewIssue(code=code, field=field, message=message, evidence=evidence or [], severity=severity))
    for doc in documents:
        if doc.status != 'complete':
            add('processing_error', '', f'{doc.filename}: {doc.error}')
    for field in facts.values:
        candidates = [c for c in facts.candidates if c.field == field and facts.document_types.get(c.evidence.document_id) != 'clinic_note']
        if field not in REPEATED_FIELDS and len({comparison(field, c.value) for c in candidates}) > 1 and field not in corrections:
            add('conflict', field, f'Conflicting {field.replace("_", " ")}; explicitly resolve before proceeding.', [c.evidence for c in candidates])
    # A note must match both name and local ID under this fictional policy.
    matching_note = False
    safe_ids = {key for key, kind in facts.document_types.items() if kind == 'referral_request'}
    mixed_ids = set()
    for doc in documents:
        for field in ('patient_name', 'patient_dob', 'patient_local_id'):
            observed = [c for c in facts.candidates if c.field == field and c.evidence.document_id == doc.document_id]
            if len({c.evidence.page for c in observed}) > 1 and len({comparison(field, c.value) for c in observed}) > 1:
                mixed_ids.add(doc.document_id)
                break
        if doc.document_id in mixed_ids:
            safe_ids.discard(doc.document_id)
            add('mixed_patient_packet', '', f'{doc.filename}: different patient identifiers across pages. Split or replace the packet before using clinical information.')
    for doc_id, kind in facts.document_types.items():
        if kind == 'referral_request':
            continue
        identity = {f: {comparison(f, c.value) for c in facts.candidates if c.field == f and c.evidence.document_id == doc_id}
                    for f in ('patient_name', 'patient_local_id', 'patient_dob')}
        mismatches = [f for f, values in identity.items() if v.get(f) and values and values != {comparison(f, v[f])}]
        if mismatches:
            add('attachment_patient_mismatch', '', f'Clinic note {doc_id} has different patient identifiers.',
                [c.evidence for c in facts.candidates if c.evidence.document_id == doc_id and c.field in mismatches])
            facts.excluded_document_ids.append(doc_id)
        elif identity['patient_name'] == {comparison('patient_name', v.get('patient_name'))} and any(v.get(f) and identity[f] == {comparison(f, v[f])} for f in ('patient_local_id', 'patient_dob')):
            if doc_id not in mixed_ids:
                safe_ids.add(doc_id)
            matching_note |= kind == 'clinic_note'
        elif any(c.field in REPEATED_FIELDS | AUTHORIZATION_FIELDS for c in facts.candidates if c.evidence.document_id == doc_id):
            confirmed = (resolutions or {}).get('attachment_identity:' + doc_id)
            if confirmed:
                safe_ids.add(doc_id)
            else:
                add('attachment_identity', doc_id, f'Confirm patient identity for attachment {doc_id} before using its clinical or authorization information.')
    for field in REPEATED_FIELDS:
        candidates = [c for c in facts.candidates if c.field == field and c.evidence.document_id in safe_ids]
        if field not in corrections:
            v[field] = '\n'.join(dict.fromkeys(c.value for c in candidates)) or None
    facts.clinical_entries = [c for c in facts.candidates if c.field in REPEATED_FIELDS and c.evidence.document_id in safe_ids]
    facts.excluded_document_ids = sorted({c.evidence.document_id for c in facts.candidates if c.field in REPEATED_FIELDS and c.evidence.document_id not in safe_ids})
    source_only = {'patient_name', 'patient_dob', 'patient_local_id', 'requested_specialty', 'requested_service', 'referral_date', 'requested_priority'}
    for field in set(FIELDS) - REPEATED_FIELDS - source_only:
        if field in corrections:
            continue
        candidates = [c for c in facts.candidates if c.field == field and c.evidence.document_id in safe_ids]
        options = {comparison(field, c.value): c.value for c in candidates}
        if len(options) > 1:
            v[field] = None
            if not any(i.code == 'conflict' and i.field == field for i in result.issues):
                add('conflict', field, f'Conflicting {field.replace("_", " ")}; explicitly resolve before proceeding.', [c.evidence for c in candidates])
        elif options:
            v[field] = next(iter(options.values()))
        elif field in AUTHORIZATION_FIELDS:
            v[field] = None
    for field in policy['required_referral_fields']:
        if not v.get(field) or field in CORE_FIELDS and v[field].casefold().strip(' .[]') in ('none','no','not applicable'):
            add('missing', field, f'Missing or unresolved {field.replace("_", " ")}.')
    if not matching_note:
        add('missing_attachment', '', 'No patient-matched supporting clinic note found.', severity='required' if policy.get('require_matching_note', True) else 'informational')
    # Preserve unknown as unknown; absence is never a negative clinical finding.
    unreadable = any(d.status != 'complete' for d in documents)
    for field in FIELDS:
        value = v.get(field)
        state = 'found' if value else 'unreadable' if unreadable else 'not_found'
        if value and re.fullmatch(r'(none|no known allergies|no known drug allergies|nkda|no medications|no allergies|no active problems|no secondary coverage|none reported|denies).*', value.strip(), re.I):
            state = 'explicitly_none'
        if any(i.code == 'conflict' and i.field == field for i in result.issues):
            state = 'conflicting'
        if value and field in ('laboratory_results', 'imaging_results', 'diagnostic_results', 'pathology_results', 'procedure_notes', 'report_inventory') and re.search(r'(?:report|result)s?.*(?:not supplied|not attached|not available|pending)|(?:awaiting|pending).*(?:report|result)', value, re.I):
            state = 'report_absent'
            add('mentioned_report', field, f'{field.replace("_", " ").capitalize()}: a report/result is mentioned but unavailable in the supplied packet.', severity='required' if field in policy['required_referral_fields'] else 'informational')
        if (resolutions or {}).get('not_applicable:' + field):
            if field in policy['required_referral_fields']:
                raise ValueError('Core required fields cannot be marked not applicable.')
            state = 'not_applicable'
        facts.states[field] = state
        if state in ('not_found', 'unreadable') and field not in policy['required_referral_fields'] and field not in NEW_FIELDS:
            add('not_found', field, f'{field.replace("_", " ").capitalize()}: ' + ('could not verify because a document is unreadable.' if unreadable else 'not found in supplied documents.'), severity='informational')
    apply_checks(result, documents, safe_ids, policy, resolutions, as_of)
    covered = {i.field for i in result.issues if i.severity == 'required' or i.code == 'verification_needed'}
    result.issues = [i for i in result.issues if not (i.code == 'not_found' and i.severity == 'informational' and i.field in covered)]
    if facts.incomplete:
        add('incomplete_document', '', 'The supplied document appears cut off; obtain a complete copy.')
    specialty = v.get('requested_specialty')
    directory = {x['specialty'].casefold(): x for x in policy['specialty_directory']}
    if specialty:
        clinic = directory.get(specialty.casefold())
        if clinic:
            result.target_clinic_id = clinic['clinic_id']
        else:
            add('outside_directory', 'requested_specialty', 'Requested specialty is outside the configured directory; staff must review routing.')
    keys = ('patient_name', 'patient_dob', 'requested_specialty', 'referral_date', 'requested_service')
    for prior in existing:
        prior_values = prior.get('fields', prior)
        if prior.get('status', 'active') not in ('active', 'pending', 'open', 'awaiting_staff_review'):
            continue
        if all(v.get(k) and comparison(k, v[k]) == comparison(k, prior_values.get(k)) for k in keys):
            add('possible_duplicate', '', f'Possible active duplicate: {prior.get("case_id", prior.get("existing_referral_id", "prior record"))}. Keep both until reviewed.')
    # Non-field issues require explicit human resolution with a reason; processing failures cannot be waived.
    for issue in result.issues:
        key = issue.code + ':' + issue.field
        if resolutions and resolutions.get(key) and issue.code in ('outside_directory', 'possible_duplicate', 'attachment_identity'):
            issue.resolved = True
    active = [i for i in result.issues if not i.resolved and i.severity == 'required']
    codes = {i.code for i in active}
    conflicts = {i.field for i in active if i.code == 'conflict'}
    if codes & {'processing_error', 'attachment_patient_mismatch', 'mixed_patient_packet', 'attachment_identity'} or conflicts - {'requested_priority'}:
        result.status = 'needs_manual_review'
    elif 'incomplete_document' in codes:
        result.status = 'request_clearer_or_complete_document'
    elif 'possible_duplicate' in codes:
        result.status = 'review_possible_duplicate'
    elif 'requested_priority' in conflicts:
        result.status = 'needs_priority_clarification'
    elif 'outside_directory' in codes:
        result.status = 'needs_routing_review'
    elif active:
        if not v.get('referrer_contact'):
            result.status = 'needs_contact_lookup' if len(active) == 1 else 'needs_manual_review'
        else:
            result.status = 'draft_missing_information_request'
    else:
        result.status = 'ready_for_staff_review'
    result.summary = f'{v.get("patient_name") or "Patient identity unresolved"} — {v.get("requested_specialty") or "Specialty unresolved"}. {len(active)} unresolved administrative issue(s).'
    missing = [i.message for i in active if i.code not in ('possible_duplicate', 'outside_directory')]
    if missing:
        result.draft = ('DRAFT — staff review required; not sent.\n\n'
                        + ('To: ' + v['referrer_contact'] + '\n' if v.get('referrer_contact') else 'Recipient contact must be established.\n')
                        + f'Regarding: {v.get("patient_name") or "patient identity to be confirmed"}\n\n'
                        + 'Please clarify or provide the following referral information:\n'
                        + '\n'.join('- ' + item for item in missing)
                        + '\n\nThank you. This request concerns administrative completeness only.')
    return result

def intake_summary(result):
    label = 'STAFF REVIEWED' if result.metadata.get('staff_reviewed') else 'DRAFT — staff review required'
    lines = [label, 'Administrative status: ' + result.status.replace('_', ' ')]
    absent = []
    for field, value in result.facts.values.items():
        if value or result.facts.states.get(field) in ('conflicting', 'unreadable', 'not_applicable', 'report_absent'):
            lines.append(f'{field.replace("_", " ").capitalize()}: {value or result.facts.states[field].replace("_", " ")}')
        else:
            absent.append(field.replace('_', ' '))
    if absent:
        lines.append('Not found in supplied packet: ' + ', '.join(absent))
    lines += ['Unresolved required items:'] + [i.message for i in result.issues if not i.resolved and i.severity == 'required']
    return '\n'.join(lines)
