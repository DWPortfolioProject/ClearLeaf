import json
import re
from pathlib import Path
from .models import CaseReview, ReviewIssue, FIELDS, CORE_FIELDS, REPEATED_FIELDS, SCHEMA_VERSION, NEW_FIELDS, AUTHORIZATION_FIELDS, V5_FIELDS
from .extraction import comparison
from .dates import prepare_dates, parse_date, is_date_field, assess_date
from .models import Evidence
from .source_layout import REFERRAL_FIELDS

from .policy import load_policy, validate_policy
from .completeness import apply_checks
from .intake_bundle.scripts.review_details import explicitly_none, build_review_details
from .extraction import ALIASES

KIND_LABELS = {'referral_request': 'referral request', 'clinic_note': 'clinic note',
               'supplement': 'supporting report', 'other': 'document the app could not identify'}
# Report details worth naming when a report arrives without its referral.
REPORT_CONTACTS = ('referring_clinician', 'requesting_clinician', 'facility', 'prescriber', 'reporting_clinician')


FRIENDLY_LABELS = {'patient_dob': 'date of birth', 'patient_local_id': 'local patient ID', 'requested_service': 'reason for referral',
                   'referrer_contact': 'referrer contact details', 'requested_priority': 'urgency', 'referring_organization': 'referring practice'}
# Labels staff would recognise on a form, shown when a required item is missing.
EXAMPLE_LABELS = {'requested_service': ['Reason for referral', 'Service requested'], 'referrer_contact': ['Phone', 'Email'],
                  'patient_phone': ['Mobile', 'Phone'], 'referring_organization': ['Practice', 'Organisation']}


def label(field):
    return FRIENDLY_LABELS.get(field, field.replace('_', ' '))


def where(evidence, names):
    return f'{names.get(evidence.document_id, "a supplied document")}, page {evidence.page}, line {evidence.line}'


def conflict_message(field, candidates, names):
    """Name every distinct value and where it was read, so staff can see why it is a conflict."""
    seen = {}
    for c in candidates:
        seen.setdefault(comparison(field, c.value), c)
    parts = [f'"{c.value}" ({where(c.evidence, names)})' for c in seen.values()]
    return (f'{label(field).capitalize()}: {len(parts)} different values were found — ' + '; '.join(parts)
            + '. Choose the correct one before proceeding.')


def missing_message(field, value, facts, names, safe_ids):
    """Say why a required field is missing: absent everywhere, or present somewhere it cannot be used."""
    name = label(field).capitalize()
    if value:
        return f'{name} is stated as "{value}"; a usable {label(field)} is required.'
    found = [c for c in facts.candidates if c.field == field]
    if found:
        c = found[0]
        kind = c.source_kind or facts.document_types.get(c.evidence.document_id, 'other')
        if kind != 'referral_request' and (field in REFERRAL_FIELDS or field in SOURCE_ONLY):
            return (f'{name}: "{c.value}" appears in {where(c.evidence, names)}, but that document is a '
                    f'{KIND_LABELS.get(kind, kind)}, not the referral request. The referral request itself must state the {label(field)}.')
        if c.evidence.document_id not in safe_ids:
            return (f'{name}: "{c.value}" appears in {where(c.evidence, names)}, but that document was not confirmed '
                    'to belong to this patient, so it was not used.')
        return f'{name}: "{c.value}" was read from {where(c.evidence, names)} but could not be used. Check the source.'
    examples = ' or '.join(f'"{alias}"' for alias in EXAMPLE_LABELS.get(field) or [a.capitalize() for a in list(dict.fromkeys(ALIASES.get(field, [label(field)])))[:2]])
    return f'{name}: not found in the supplied documents (looked for a label such as {examples}).'


def ambiguous_date_message(field, raw):
    from datetime import datetime
    text = re.sub(r'[.-]', '/', re.sub(r'\s*\(Age\s+\d{1,3}(?:\s+years?)?\)\s*$', '', raw, flags=re.I).strip())
    readings = []
    for fmt in ('%d/%m/%Y', '%m/%d/%Y'):
        try:
            readings.append(datetime.strptime(text, fmt).strftime('%d %B %Y').lstrip('0'))
        except ValueError:
            pass
    return (f'{label(field).capitalize()}: "{raw}" could mean ' + ' or '.join(readings)
            + '. Choose the document\'s date order (day/month or month/day) in the Documents panel, or correct the value.')


def supporting_only_message(documents, facts):
    """Explain a packet with no referral request: what each file is, what was read, what is still needed."""
    parts = []
    for doc in documents:
        details = facts.document_details.get(doc.document_id, {}).get('facts', [])
        title = next((d['value'] for d in details if d['key'] == 'title'), None)
        kind = KIND_LABELS.get(facts.document_types.get(doc.document_id, 'other'), 'document')
        read = sorted({label(c.field) for c in facts.candidates if c.evidence.document_id == doc.document_id})
        described = title or kind
        article = 'an' if re.match(r'(?:[aeiou]|ECG|EKG|MRI|X-ray|FBC|LFT|ENT)', described, re.I) else 'a'
        text = f'{doc.filename} is {article} {described}, not a referral request.'
        if read:
            text += ' Read from it: ' + ', '.join(read) + '.'
        people = list(dict.fromkeys(f'{d["value"].split(",")[0].strip()} as {label(d["key"])}'
                                    for d in details if d['key'] in REPORT_CONTACTS and d['key'] != 'facility'))
        facility = next((d['value'] for d in details if d['key'] == 'facility'), None)
        if people:
            text += (' It names ' + ' and '.join(people) + (f' ({facility})' if facility else '')
                     + '. These come from the report itself (see Report details), so they are not used as the '
                     'referral sender unless a referral request confirms them.')
        parts.append(text)
    return (' '.join(parts) + ' Still needed: the referral letter or form stating who is referring, a contact for them, '
            'the specialty and service requested, and the referral date.')


# Optional items commonly missing from referrals that a reviewer should notice (informational only).
BASELINE_NOTES = {
    'requested_priority': 'Urgency: no labelled priority (such as "Priority: routine" or "urgent") was found. If the letter mentions urgency in its text, confirm it; Clear Leaf never infers urgency.',
    'patient_address': 'Patient address: not found in the supplied documents.',
}
INVESTIGATION_FIELDS = ('laboratory_results', 'imaging_results', 'diagnostic_results', 'pathology_results', 'procedure_notes')

SOURCE_ONLY = {'patient_name', 'patient_dob', 'patient_local_id', 'requested_specialty', 'requested_service',
               'clinical_question', 'referral_date', 'requested_priority'}

def review(facts, documents, existing=(), corrections=None, resolutions=None, policy=None, as_of=None):
    policy = validate_policy(policy or load_policy())
    documents = [d for d in documents if d.status != 'excluded']
    names = {d.document_id: d.filename for d in documents}
    facts = facts.model_copy(deep=True)
    date_assessments = prepare_dates(facts, documents, policy['date_order'])
    for field in FIELDS:
        facts.values.setdefault(field, None)
    corrections = corrections or {}
    for field, value in corrections.items():
        if field not in facts.values:
            raise ValueError(f'Unknown field {field}')
        facts.values[field] = value or None
        if value and is_date_field(field):
            assessment=assess_date(value,policy['date_order'],field=='patient_dob')
            facts.values[field]=assessment['iso'] or value
            date_assessments.append(dict(assessment,field=field,evidence=None,staff_correction=True))
    result = CaseReview(schema_version=SCHEMA_VERSION, facts=facts, metadata={'policy_version': policy['policy_version']})
    v = facts.values
    def add(code, field, message, evidence=None, severity='required'):
        issue=ReviewIssue(code=code, field=field, message=message, evidence=evidence or [], severity=severity)
        if issue not in result.issues:
            result.issues.append(issue)
    result.metadata.update(date_assessments=date_assessments, document_details=facts.document_details,
                           rejected_candidates=facts.rejected_candidates)
    from datetime import date
    today=as_of or date.today()
    for item in date_assessments:
        state=item['status']
        evidence=[Evidence.model_validate(item['evidence'])] if item.get('evidence') else []
        correction=corrections.get(item['field'])
        if state!='ambiguous' and not item.get('staff_correction') and correction and assess_date(correction,policy['date_order'],item['field']=='patient_dob')['iso']:
            if state!='resolved' or item['iso']!=facts.values.get(item['field']):
                add('source_date_corrected',item['field'],'Staff corrected '+item['field'].replace('_',' ')+'. Original date evidence is retained for inspection.',evidence,severity='informational')
            continue
        if state=='ambiguous':
            add('date_ambiguous',item['field'],ambiguous_date_message(item['field'],item['raw']),evidence)
        elif state=='invalid':
            add('date_invalid',item['field'],label(item['field']).capitalize()+': "'+item['raw']+'" could not be read as a date. Type the correct date or check the document.',evidence)
        elif item['iso'] and item['field'] not in ('authorization_start_date','authorization_expiry_date','requested_service_date') and parse_date(item['iso'])>today:
            add('date_future',item['field'],label(item['field']).capitalize()+': this date is in the future. Check it against the document.',evidence)
    for doc in documents:
        if doc.status != 'complete':
            add('processing_error', '', f'{doc.filename}: {doc.error}')
        for fact in facts.document_details.get(doc.document_id,{}).get('facts',[]):
            if fact['key']=='recognised_as_referral':
                # Say why a document with no referral heading was treated as one, so staff can overrule it.
                add('recognised_from_content','',f'{doc.filename} has no referral heading. It was treated as a referral because it has {fact["value"]}. '
                    'If it is not a referral, exclude it from this case.',[Evidence.model_validate(fact['evidence'])],severity='informational')
        for warning in facts.document_details.get(doc.document_id,{}).get('warnings',[]):
            page=next(p for p in doc.pages if p.number==warning['page'])
            add('source_review','',warning['message'],[Evidence(document_id=doc.document_id,page=warning['page'],line=warning['line'],quote=page.text.splitlines()[warning['line']-1])])
    for field in facts.values:
        candidates = [c for c in facts.candidates if c.field == field and facts.document_types.get(c.evidence.document_id) != 'clinic_note']
        if field in REFERRAL_FIELDS: candidates=[c for c in candidates if (c.source_kind or facts.document_types.get(c.evidence.document_id))=='referral_request']
        if field not in REPEATED_FIELDS and len({comparison(field, c.value) for c in candidates}) > 1 and field not in corrections:
            add('conflict', field, conflict_message(field, candidates, names), [c.evidence for c in candidates])
    # A note must match both name and local ID under this fictional policy.
    matching_note = False
    safe_ids = {key for key, kind in facts.document_types.items() if kind == 'referral_request'}
    supporting_only = not safe_ids
    result.metadata['supporting_documents_only']=supporting_only
    mixed_ids = set()
    for doc in documents:
        for field in ('patient_name', 'patient_dob', 'patient_local_id'):
            observed = [c for c in facts.candidates if c.field == field and c.evidence.document_id == doc.document_id]
            if len({comparison(field, c.value) for c in observed}) > 1:
                mixed_ids.add(doc.document_id)
                break
        if doc.document_id in mixed_ids:
            safe_ids.discard(doc.document_id)
            add('mixed_patient_packet', '', f'{doc.filename}: different patient identifiers across pages. If these are separate referrals, delete this one and add the files again as separate referrals.')
    for doc_id, kind in facts.document_types.items():
        if kind == 'referral_request':
            continue
        identity = {f: {comparison(f, c.value) for c in facts.candidates if c.field == f and c.evidence.document_id == doc_id}
                    for f in ('patient_name', 'patient_local_id', 'patient_dob')}
        mismatches = [f for f, values in identity.items() if v.get(f) and values and values != {comparison(f, v[f])}]
        if mismatches:
            add('attachment_patient_mismatch', '', f'{names.get(doc_id, doc_id)} names a different patient (' + ', '.join(label(f) for f in mismatches) + ') from the referral request, so it was not used.',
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
                add('attachment_identity', doc_id, f'Confirm that {names.get(doc_id, doc_id)} belongs to this patient before using its clinical or authorization information.')
    for doc_id in safe_ids:
        sections=facts.document_details.get(doc_id,{}).get('sections',[])
        for index,section in enumerate(sections):
            if section['kind']!='clinic_note':continue
            start=(section['page'],section['line'])
            end=(sections[index+1]['page'],sections[index+1]['line']) if index+1<len(sections) else (float('inf'),1)
            identity={field:{comparison(field,c.value) for c in facts.candidates if c.field==field
                      and c.evidence.document_id==doc_id and start<(c.evidence.page,c.evidence.line)<end}
                      for field in ('patient_name','patient_dob','patient_local_id')}
            if identity['patient_name']=={comparison('patient_name',v.get('patient_name'))} and any(
                    v.get(field) and identity[field]=={comparison(field,v[field])} for field in ('patient_local_id','patient_dob')):
                matching_note=True
    for field in REPEATED_FIELDS:
        candidates = [c for c in facts.candidates if c.field == field and c.evidence.document_id in safe_ids]
        if field not in corrections:
            # Entries that differ only by case or punctuation ("no known drug allergies." / "No known
            # drug allergies") are one entry, so an explicit "none" is still recognised.
            same = lambda value: re.sub(r'[\s.;,]+', ' ', value.casefold()).strip()
            first = {}
            for c in candidates:
                first.setdefault(same(c.value), c.value)
            v[field] = '\n'.join(first.values()) or None
    facts.clinical_entries = [c for c in facts.candidates if c.field in REPEATED_FIELDS and c.evidence.document_id in safe_ids]
    facts.excluded_document_ids = sorted({c.evidence.document_id for c in facts.candidates if c.field in REPEATED_FIELDS and c.evidence.document_id not in safe_ids})
    source_only = SOURCE_ONLY
    for field in set(FIELDS) - REPEATED_FIELDS - source_only:
        if field in corrections:
            continue
        candidates = [c for c in facts.candidates if c.field == field and c.evidence.document_id in safe_ids]
        if field in REFERRAL_FIELDS: candidates=[c for c in candidates if (c.source_kind or facts.document_types.get(c.evidence.document_id))=='referral_request']
        options = {comparison(field, c.value): c.value for c in candidates}
        if len(options) > 1:
            v[field] = None
            if not any(i.code == 'conflict' and i.field == field for i in result.issues):
                add('conflict', field, conflict_message(field, candidates, names), [c.evidence for c in candidates])
        elif options:
            v[field] = next(iter(options.values()))
        elif field in AUTHORIZATION_FIELDS or field in V5_FIELDS:
            v[field] = None
    # Many forms give the referrer's phone or email under the provider details rather than a
    # separate "referral contact" line; that documented route is the contact.
    if ('referrer_contact' not in corrections and not v.get('referrer_contact')
            and not any(c.field == 'referrer_contact' for c in facts.candidates)):
        for alternative in ('referrer_email', 'referrer_phone'):
            routes = {comparison(alternative, c.value): c.value for c in facts.candidates if c.field == alternative
                      and (c.source_kind or facts.document_types.get(c.evidence.document_id)) == 'referral_request'}
            if len(routes) == 1:
                v['referrer_contact'] = next(iter(routes.values()))
                result.metadata['referrer_contact_source'] = alternative
                break
    explained = {(i.code, i.field) for i in result.issues}
    withheld = {r['candidate']['field'] for r in facts.rejected_candidates}
    for field in (() if supporting_only else policy['required_referral_fields']):
        # A conflict, an unclear date or a withheld candidate already has its own, more specific issue.
        if any((code, field) in explained for code in ('conflict', 'date_ambiguous', 'date_invalid')) or (field in withheld and not v.get(field)):
            continue
        if not v.get(field) or field in CORE_FIELDS and v[field].casefold().strip(' .[]') in ('none','no','not applicable'):
            add('missing', field, missing_message(field, v.get(field), facts, names, safe_ids))
    if not matching_note and policy.get('require_matching_note', True):
        add('missing_attachment', '', 'No patient-matched supporting clinic note found.')
    if supporting_only:
        add('missing_referral_request','',supporting_only_message([d for d in documents if d.status=='complete'],facts))
        if not v.get('patient_name') or not (v.get('patient_dob') or v.get('patient_local_id')):
            add('provisional_identity_unverified','','The patient could not be confirmed. The documents need to give the same patient name plus a date of birth or record number. Check the documents.')
    # Preserve unknown as unknown; absence is never a negative clinical finding.
    unreadable = any(d.status != 'complete' for d in documents)
    for field in FIELDS:
        value = v.get(field)
        state = 'found' if value else 'unreadable' if unreadable else 'not_found'
        if not value and any(r['candidate']['field']==field for r in facts.rejected_candidates):
            state='unverified'
        if value and explicitly_none(field, value):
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
        # Only baseline items worth a reviewer's attention get a "not found" note; absence of
        # every other optional field is normal and stays visible in the field list, not as an issue.
        if state in ('not_found', 'unreadable') and field in BASELINE_NOTES and field not in policy['required_referral_fields']:
            add('not_found', field, 'Could not verify because a document is unreadable.' if unreadable else BASELINE_NOTES[field], severity='informational')
    if not supporting_only and not unreadable and not any(v.get(f) for f in INVESTIGATION_FIELDS) \
            and not any(f in policy['required_referral_fields'] for f in INVESTIGATION_FIELDS):
        add('not_found', 'diagnostic_results', 'Investigations: no test results or reports are included. Ask the referrer only if results relevant to the question exist.', severity='informational')
    apply_checks(result, documents, safe_ids, policy, resolutions, as_of)
    if supporting_only:
        # Referral omissions belong to one requirement; source, identity and processing failures remain distinct.
        result.issues=[i for i in result.issues if i.code not in ('missing_attachment','consultation_question_unverified')
                       and not (i.code in ('not_found','verification_needed') and not v.get(i.field))]
        result.metadata['verification_needed']=[row for row in result.metadata.get('verification_needed',[]) if v.get(row['field'])]
    for item in facts.rejected_candidates:
        candidate=item['candidate']
        if item.get('category')=='unsupported_model_value':
            field=candidate['field']
            corrected=field in corrections or bool((resolutions or {}).get('not_applicable:'+field))
            add('extraction_value_review',field,field.replace('_',' ').capitalize()+': an AI-proposed value was withheld because its cited source does not contain it. Review the original and explicitly correct or discard this field.',
                [Evidence.model_validate(candidate['evidence'])],severity='informational' if corrected else 'required')
            continue
        if not v.get(candidate['field']) and not item['reason'].startswith('Date '):
            required=candidate['field'] in policy['required_referral_fields'] and not supporting_only
            ocr_review=item['reason'].startswith('OCR ')
            add('ocr_review' if ocr_review else 'invalid_format' if required and 'format' in item['reason'] else 'documented_unverified',candidate['field'],label(candidate['field']).capitalize()+': a value was read but not used. '+item['reason'],[Evidence.model_validate(candidate['evidence'])],severity='required' if required or ocr_review else 'informational')
    build_review_details(result, documents, safe_ids, corrections)
    covered = {i.field for i in result.issues if i.severity == 'required' or i.code == 'verification_needed'}
    result.issues = [i for i in result.issues if not (i.code == 'not_found' and i.severity == 'informational' and i.field in covered)]
    if facts.incomplete:
        add('incomplete_document', '', 'The supplied document appears cut off; obtain a complete copy.')
    specialty = v.get('requested_specialty')
    if supporting_only:
        result.status='supporting_documents_only'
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
    if codes & {'processing_error', 'attachment_patient_mismatch', 'mixed_patient_packet', 'attachment_identity', 'extraction_value_review'} or conflicts - {'requested_priority'}:
        result.status = 'needs_manual_review'
    elif 'incomplete_document' in codes:
        result.status = 'request_clearer_or_complete_document'
    elif 'possible_duplicate' in codes:
        result.status = 'review_possible_duplicate'
    elif 'requested_priority' in conflicts:
        result.status = 'needs_priority_clarification'
    elif 'outside_directory' in codes:
        result.status = 'needs_routing_review'
    elif supporting_only:
        result.status = 'supporting_documents_only'
    elif active:
        if not v.get('referrer_contact'):
            result.status = 'needs_contact_lookup' if len(active) == 1 else 'needs_manual_review'
        else:
            result.status = 'draft_missing_information_request'
    else:
        result.status = 'ready_for_staff_review'
    result.summary = f'{v.get("patient_name") or "Patient identity unresolved"} — {v.get("requested_specialty") or "Specialty unresolved"}. {len(active)} unresolved administrative issue(s).'
    # The saved draft keeps every open item; the summary card builds a referrer-only request.
    from .next_steps import request_text
    result.draft = request_text(result, [i for i in active if i.code != 'extraction_value_review']) or result.draft
    return result

def intake_summary(result):
    from .intake_bundle.scripts.render_summary import render_summary
    return render_summary(result)
