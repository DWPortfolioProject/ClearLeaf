"""Evidence-bound administrative checks; no payer or clinical decisions."""
import hashlib
import json
import re
from datetime import date, datetime, timezone
from .models import Evidence, ReviewIssue
from .policy import policy_digest, SCREENING_PRESET
from .intake_bundle import review_digest
from .intake_bundle.scripts.review_details import report_details, report_context, report_context_for_page
from .dates import parse_date

VERIFICATION_FIELDS = {
    'patient_contact': ('patient_name', 'patient_dob', 'patient_phone', 'patient_address'),
    'provider_contact': ('referring_clinician', 'referring_organization', 'referrer_contact', 'referrer_phone', 'referrer_fax', 'referrer_email', 'referring_npi'),
    'medications': ('medications', 'otc_medications', 'medication_reconciliation_date'),
    'allergies': ('allergies', 'adverse_reactions', 'allergy_review_date'),
    'active_problems': ('active_problems', 'diagnosis_codes', 'problem_list_review_date'),
    'authorization_required': ('authorization_required', 'authorization', 'authorization_status'),
}
REPORT_FIELDS = ('laboratory_results', 'imaging_results', 'diagnostic_results', 'pathology_results', 'procedure_notes')


def entry_date(value):
    match = re.match(r'\s*(\d{4}-\d{2}-\d{2})\b', value or '')
    return parse_date(match[1]) if match else None


def yes_no(value):
    value = re.sub(r'[.\s]+$', '', (value or '').casefold()).strip()
    if value in ('no', 'none', 'not required', 'no authorization required', 'not applicable', 'no secondary coverage'):
        return False
    if value in ('yes', 'required', 'authorization required', 'secondary coverage present'):
        return True
    return None


def valid_npi(value):
    if not re.fullmatch(r'\d{10}', value or ''):
        return False
    digits = [int(n) for n in '80840' + value]
    return sum((n * 2 // 10 + n * 2 % 10) if i % 2 else n for i, n in enumerate(reversed(digits))) % 10 == 0


def valid_phone(value):
    # Accept ordinary domestic/international formatting; do not claim reachability.
    number = re.split(r'\s*(?:ext\.?|extension|x|#)\s*\d+\s*$', value, flags=re.I)[0].strip()
    digits = re.sub(r'\D', '', number)
    return bool(re.fullmatch(r'\+?[\d\s()./-]+', number)) and (7 <= len(digits) <= 15 if number.startswith('+') else len(digits) == 10 or len(digits) == 11 and digits.startswith('1'))


def verification_scope(check, facts, documents, policy):
    fields = VERIFICATION_FIELDS.get(check, REPORT_FIELDS + ('report_inventory', 'required_reports'))
    payload = {'packet': [(d.document_id, d.sha256, d.status, d.date_order) for d in documents if d.status != 'excluded'],
               'values': {f: facts.values.get(f) for f in fields}, 'policy': policy_digest(policy), 'review': review_digest()}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def make_verification(check, value, note, facts, documents, policy, document_id=None, page=1, final=False):
    allowed = ('required', 'not_required') if check == 'authorization_required' else ('present', 'absent') if check.startswith('report:') else ('confirmed', 'not_confirmed')
    if check not in VERIFICATION_FIELDS and not check.startswith('report:') or value not in allowed or not note.strip():
        raise ValueError('Choose a verification result and explain it in the review note.')
    if check.startswith('report:') and value == 'present':
        doc = next((d for d in documents if d.document_id == document_id and d.status == 'complete'), None)
        if doc is None or not 1 <= page <= len(doc.pages):
            raise ValueError('Select the actual report document and page you checked.')
    return {'value': value, 'final': bool(final and check.startswith('report:') and value=='present'), 'note': note.strip(), 'confirmed_at': datetime.now(timezone.utc).isoformat(),
            'scope': verification_scope(check, facts, documents, policy), 'document_id': document_id, 'page': page}


def current_verifications(resolutions, facts, documents, policy):
    return {key: record for key, record in (resolutions or {}).get('staff_verifications', {}).items()
            if isinstance(record, dict) and record.get('note') and record.get('confirmed_at')
            and record.get('scope') == verification_scope(key, facts, documents, policy)}


def report_requirements(facts, policy):
    requirements = list(policy.get('required_reports', []))
    requirements += [x.strip() for x in re.split(r'[,;\n]', facts.values.get('required_reports') or '') if x.strip()]
    output = [{'name': name, 'kind': None, 'aliases': [], 'max_age_days': None, 'require_final': False} for name in dict.fromkeys(requirements)]
    specialty = (facts.values.get('requested_specialty') or '').casefold()
    for name, reports in policy['completeness']['specialty_reports'].items():
        if name.casefold() == specialty:
            output += reports
    return output


def report_key(requirement):
    return 'report:' + hashlib.sha256(json.dumps(dict(requirement,require_final=requirement.get('require_final',False)), sort_keys=True).encode()).hexdigest()[:16]


def _report_matches(requirement, facts, documents, safe_ids):
    return [(Evidence.model_validate(row['evidence']),parse_date(row['study_date']))
            for row in report_details(requirement,facts,documents,safe_ids)
            if row['content_present'] and row['patient_matched'] and not row['withdrawn']]


def procedure_codes(value):
    """Compare explicitly written code tokens, not descriptions or codebook validity."""
    pattern = r'(?<![A-Z0-9])(?:\d{5}|\d{4}[A-Z]|[A-Z]\d{4})(?:-[A-Z0-9]{2})*(?![A-Z0-9])'
    text = (value or '').upper().strip()
    codes = set(re.findall(pattern, text))
    remainder = re.sub(pattern, '', text)
    remainder = re.sub(r'\b(?:CPT|HCPCS|CODES?|AND|APPROVED|AUTHORIZED|REQUESTED|PROCEDURES?|ONLY|IS|ARE|THE)\b','',remainder)
    uncertain = not codes or bool(remainder.strip(' ,;/&:.()[]\n\t'))
    return codes, uncertain


def visit_count(value):
    match = re.fullmatch(r'\s*(\d+)(?:\s+(?:total\s+)?visits?(?:\s+(?:total|authorized|approved|requested))?)?\s*',value or '',re.I)
    return int(match[1]) if match else None


def check_authorization_scope(values, states, auth_required, as_of, add, required_fields=()):
    fields = ('authorization_number','authorization_approved_codes','authorization_visit_limit','authorization_start_date','authorization_expiry_date')
    if auth_required:
        missing = [f for f in fields if not values.get(f)]
        if missing:
            add('authorization_details_unverified',missing[0], 'Authorization details not established: ' + ', '.join(f.replace('authorization_','').replace('_',' ') for f in missing) + '. Verify the applicable payer requirements.',False)
    approved, approved_uncertain = procedure_codes(values.get('authorization_approved_codes'))
    requested, requested_uncertain = procedure_codes(values.get('requested_procedure_codes'))
    if auth_required and values.get('requested_procedure_codes'):
        if requested_uncertain or approved_uncertain or states.get('authorization_approved_codes') == 'conflicting' or states.get('requested_procedure_codes') == 'conflicting':
            add('authorization_scope_unverified','authorization_approved_codes','Authorization is required, but approved procedure codes cannot be reliably compared with the documented requested codes. Verify the actual approval.')
        elif not requested.issubset(approved):
            add('authorization_code_mismatch','authorization_approved_codes','Documented requested code(s) are not in the approved code list: '+', '.join(sorted(requested-approved))+'. Modifiers are compared literally; no code is inferred from a diagnosis.')
    elif values.get('authorization_approved_codes') and approved_uncertain:
        add('authorization_scope_unverified','authorization_approved_codes','The approved code list contains ambiguous wording or ranges. Verify its exact scope.',auth_required or 'authorization_approved_codes' in required_fields)
    limit = visit_count(values.get('authorization_visit_limit'))
    count = visit_count(values.get('requested_visits'))
    unlimited = (values.get('authorization_visit_limit') or '').casefold().strip(' .') in ('unlimited','unlimited visits','no visit limit','no limit')
    for field, number in (('authorization_visit_limit',limit),('requested_visits',count)):
        if values.get(field) and (number is None or number < 1) and not (field == 'authorization_visit_limit' and unlimited):
            add('authorization_visits_unverified',field,'The '+field.replace('_',' ')+' is not an unambiguous positive visit count. Remaining/used visits are not treated as a total.',auth_required or field in required_fields)
    if auth_required and count and count > 0 and not unlimited:
        if limit is None or states.get('authorization_visit_limit') == 'conflicting' or states.get('requested_visits') == 'conflicting':
            add('authorization_visits_unverified','authorization_visit_limit','Authorization is required, but the authorized visit limit cannot be compared with the requested visits.')
        elif count > limit:
            add('authorization_visit_limit_exceeded','requested_visits',f'The request documents {count} visits; the approval documents a limit of {limit}. Verify or obtain the appropriate authorization.')
    start = parse_date(values.get('authorization_start_date'))
    end = parse_date(values.get('authorization_expiry_date'))
    service = parse_date(values.get('requested_service_date'))
    for field, parsed in (('authorization_start_date',start),('requested_service_date',service)):
        if values.get(field) and not parsed:
            add('date_unverified',field,'The '+field.replace('_',' ')+' cannot be verified from the supplied value.',auth_required or field in required_fields)
    if start and end and start > end:
        add('authorization_invalid_window','authorization_start_date','Authorization start date is after its expiration date. Resolve the conflicting validity window.',auth_required)
    if auth_required and service:
        if (start and service < start) or (end and service > end):
            add('authorization_date_mismatch','requested_service_date','The documented service date is outside the supplied authorization validity window.')
        elif not start or not end or any(states.get(f) == 'conflicting' for f in ('authorization_start_date','authorization_expiry_date','requested_service_date')):
            add('authorization_window_unverified','authorization_start_date','Authorization is required, but a complete, unambiguous validity window is not available for the documented service date.')
    elif auth_required and start and start > as_of:
        add('authorization_future_start','authorization_start_date','Authorization begins on '+start.isoformat()+'. A service date has not been documented; verify scheduling against the validity window.',False)
    unknown_requests = [field for field, available in (
        ('requested_procedure_codes', bool(approved)), ('requested_visits', limit is not None),
        ('requested_service_date', bool(start or end))) if available and not values.get(field)]
    if auth_required and unknown_requests:
        add('authorization_request_unverified',unknown_requests[0],
            'Approval scope cannot be fully compared: '+', '.join(f.replace('_',' ') for f in unknown_requests)+' not documented. Verify applicability before relying on the approval.',False)


def apply_checks(result, documents, safe_ids, policy, resolutions, as_of=None):
    as_of = as_of or date.today()
    facts, v, config = result.facts, result.facts.values, policy['completeness']
    verified = current_verifications(resolutions, facts, documents, policy)
    result.metadata.update(policy_digest=policy_digest(policy), assessed_on=as_of.isoformat(),
                           staff_verifications=verified, verification_needed=[], report_checks={},screening_preset=SCREENING_PRESET)
    def add(code, field, message, required=True, evidence=None):
        evidence = evidence or [c.evidence for c in facts.candidates if c.field == field and c.evidence.document_id in safe_ids]
        result.issues.append(ReviewIssue(code=code, field=field, message=message, evidence=evidence,
                                        severity='required' if required else 'informational'))
    def need(check, field, message, required):
        if not v.get(field):
            message = field.replace('_',' ').capitalize() + ': not found in supplied documents. ' + message
        result.metadata['verification_needed'].append({'check': check, 'field': field, 'message': message})
        if required:
            add('verification_needed', field, message, required)
    def require(fields, reason):
        absent = [f for f in fields if not v.get(f) or facts.states.get(f) in ('conflicting', 'unreadable', 'explicitly_none')
                  or re.match(r'^(?:none|no|not|unsigned|pending|awaiting|unknown|uninitiated)\b', v[f].strip(), re.I)]
        if absent:
            context = [c.evidence for c in facts.candidates if c.field in fields and c.evidence.document_id in safe_ids]
            add('conditional_missing', absent[0], reason + ' Missing or unresolved: ' + ', '.join(f.replace('_',' ') for f in absent) + '.', evidence=context)

    disposition = (v.get('coverage_status') or '').casefold().strip()
    no_insurance = disposition in ('self-pay', 'self pay', 'uninsured', 'no insurance') or (v.get('insurance') or '').casefold() in ('self-pay', 'self pay', 'uninsured', 'no insurance', 'none')
    insured = bool(v.get('insurance')) and (v['insurance'].casefold() not in ('self-pay', 'self pay', 'uninsured', 'no insurance', 'none')) or disposition in ('insured', 'insurance', 'covered')
    if no_insurance and insured:
        add('coverage_conflict', 'coverage_status', 'Coverage disposition conflicts with the documented insurer. Confirm the applicable coverage.')
    elif insured:
        require(('insurance', 'insurance_member_id') + (('insurance_group_number',) if config['require_group_number'] else ()), 'Member details required because insurance coverage is documented.')
    elif not no_insurance:
        add('coverage_unverified', 'coverage_status', 'Coverage disposition is not documented. Confirm insured, self-pay or uninsured status.', False)
    secondary = yes_no(v.get('secondary_coverage'))
    if secondary is False and v.get('secondary_insurance'):
        add('coverage_conflict', 'secondary_coverage', 'Secondary coverage conflicts with the documented secondary insurer.')
    elif secondary is True or v.get('secondary_insurance') and yes_no(v['secondary_insurance']) is not False:
        require(('secondary_insurance', 'secondary_insurance_member_id') + (('secondary_insurance_group_number',) if config['require_group_number'] else ()), 'Secondary member details required because secondary coverage is documented.')
    elif secondary is None and insured:
        add('coverage_unverified', 'secondary_coverage', 'Secondary coverage (for example private health insurance) is not documented. Confirm only if it affects billing for this service.', False)

    stated = yes_no(v.get('authorization_required'))
    if stated is None:
        stated = yes_no(v.get('authorization'))
    decision = verified.get('authorization_required', {}).get('value')
    auth_required = config['require_authorization'] or stated is True or decision == 'required'
    if stated is False and config['require_authorization'] or stated is True and decision == 'not_required' or stated is False and decision == 'required':
        add('authorization_conflict', 'authorization_required', 'Authorization applicability conflicts with the office checklist or staff confirmation. Resolve the source/decision conflict.')
    if stated is None and decision is None and not config['require_authorization']:
        need('authorization_required', 'authorization_required', 'Confirm whether prior authorization is required; it has not been established.', False)
    if auth_required:
        status = (v.get('authorization_status') or v.get('authorization') or '').strip().casefold()
        approved = bool(re.search(r'\b(approved|authorized)\b', status)) and not re.search(r'\b(no|not|pending|denied|requested|awaiting|expired|uninitiated)\b', status)
        if not approved or facts.states.get('authorization_status') == 'conflicting':
            add('authorization_approval', 'authorization_status', 'Authorization is required, but current approval evidence is missing, pending, denied or conflicting.')
        require(tuple(f for f, flag in [('authorization_number', 'require_authorization_number'), ('authorization_expiry_date', 'require_authorization_expiry'), ('authorization_signoff', 'require_authorization_signoff')] if config[flag]), 'The office checklist requires authorization details.')
    expiry = parse_date(v.get('authorization_expiry_date'))
    if v.get('authorization_expiry_date') and (not expiry or expiry < as_of):
        add('authorization_expired' if expiry else 'date_unverified', 'authorization_expiry_date',
            'Authorization has expired.' if expiry else 'Authorization expiry date could not be verified.', auth_required)
    check_authorization_scope(v,facts.states,auth_required,as_of,add,policy['required_referral_fields'])

    question = re.sub(r'[^\w\s]', '', (v.get('requested_service') or '').casefold()).strip()
    generic = {'evaluate', 'evaluate patient', 'please evaluate', 'please evaluate patient', 'consult', 'consultation', 'assessment', 'please assess', 'specialist opinion'}
    if question and (question in generic or question == (v.get('requested_specialty') or '').casefold()):
        add('vague_question', 'requested_service', 'Clarify the specific consultation question; the supplied request is too general.')
    for field in ('interpreter_needed',):
        if not v.get(field) and facts.states.get(field)!='not_applicable' and field not in policy['required_referral_fields']:
            add('not_found',field,'Interpreter need: not documented. Confirm with the patient or referrer if language support may be needed.',False)
    for field in ('patient_dob', 'referral_date'):
        if v.get(field) and (not parse_date(v[field]) or parse_date(v[field]) > as_of):
            add('date_unverified', field, field.replace('_',' ').capitalize() + ' is not a valid past/present date. Verify the source.')
    for field in ('patient_phone', 'referrer_phone', 'referrer_fax'):
        if v.get(field) and not valid_phone(v[field]):
            add('invalid_format', field, field.replace('_', ' ').capitalize() + ' has an unverified phone/fax format.', field in policy['required_referral_fields'])
    if v.get('referrer_email') and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', v['referrer_email']):
        add('invalid_format', 'referrer_email', 'Referrer email has an unverified format.', 'referrer_email' in policy['required_referral_fields'])
    contact = v.get('referrer_contact') or ''
    emails = re.findall(r'[^\s<>;,]+@[^\s<>;,]+\.[^\s<>;,]+', contact)
    phones = re.findall(r'\+?\d[\d\s().-]{6,}\d', contact)
    if contact and not emails and not any(valid_phone(phone) for phone in phones):
        add('invalid_format', 'referrer_contact', 'Direct referral contact does not contain a usable email or phone format. Verify the contact route.', 'referrer_contact' in policy['required_referral_fields'])
    if v.get('referring_npi') and not valid_npi(v['referring_npi']):
        add('invalid_format', 'referring_npi', 'Referring NPI fails the 10-digit/check-digit check; verify the source.', 'referring_npi' in policy['required_referral_fields'])
    for check, field, flag in [('patient_contact', 'patient_phone', 'require_contact_verification'), ('provider_contact', 'referrer_contact', 'require_contact_verification'), ('medications', 'medications', 'require_medication_verification'), ('allergies', 'allergies', 'require_allergy_verification'), ('active_problems', 'active_problems', 'require_problem_verification')]:
        if verified.get(check, {}).get('value') != 'confirmed':
            need(check, field, 'Staff confirmation needed for ' + check.replace('_', ' ') + (' accuracy.' if 'contact' in check else ' currentness.'), config[flag])
    for field, days in config['freshness_days'].items():
        date_field = {'medications': 'medication_reconciliation_date', 'allergies': 'allergy_review_date', 'active_problems': 'problem_list_review_date'}.get(field, field)
        dated = parse_date(v.get(date_field)) if date_field != field or field.endswith('_date') else None
        confirmed = verified.get(field)
        if confirmed and confirmed['value'] == 'confirmed':
            dated = datetime.fromisoformat(confirmed['confirmed_at']).astimezone(timezone.utc).date()
        if dated is None or dated > as_of or (as_of - dated).days > days:
            add('freshness_unverified', date_field, f'{field.replace("_", " ").capitalize()}: currentness within {days} days is not established by a usable date.')
    medication_entries = [c for c in facts.clinical_entries if c.field == 'medications']
    for current in medication_entries:
        if not re.search(r'\bcurrent\b', current.value, re.I):
            continue
        def key(value):
            return re.sub(r'[\s:]+', '', re.sub(r'\b(current|discontinued|stopped)\b|\d{4}-\d{2}-\d{2}', '', value, flags=re.I)).casefold().strip(' .;')
        if any(re.search(r'\b(discontinued|stopped)\b', c.value, re.I) and key(c.value) == key(current.value) and entry_date(c.value) == entry_date(current.value) for c in medication_entries):
            add('clinical_currentness_conflict', 'medications', 'The same dated/undated medication entry is listed as both current and discontinued. Confirm the current list.')
            break

    requirements = report_requirements(facts, policy)
    result.metadata['specialty_requirements_configured'] = any(name.casefold() == (v.get('requested_specialty') or '').casefold() for name in config['specialty_reports'])
    for req in requirements:
        key = report_key(req)
        matches = report_details(req, facts, documents, safe_ids)
        confirmation = verified.get(key, {})
        if confirmation.get('value') == 'present' and confirmation.get('document_id') in safe_ids:
            doc = next(d for d in documents if d.document_id == confirmation['document_id'])
            if doc.status == 'complete' and 1 <= confirmation.get('page', 0) <= len(doc.pages):
                page = doc.pages[confirmation['page'] - 1]
                if page.text.splitlines():
                    matching = [row for row in matches if row['document_id']==doc.document_id and page.number in row.get('pages',[row['page']])]
                    if not matching:
                        row = report_context_for_page(doc,facts,page.number)
                        row.update(document_id=doc.document_id,page=page.number,patient_matched=True,content_present=True,
                                   evidence=Evidence(document_id=doc.document_id,page=page.number,line=1,quote=page.text.splitlines()[0]).model_dump(),content_evidence=[])
                        matches.append(row); matching=[row]
                    for row in matching:
                        row['content_present']=True
                        row['staff_confirmed']=True
                        row['final_confirmed']=confirmation.get('final',False)
        if confirmation.get('value') == 'absent':
            matches = []
        age = req.get('max_age_days')
        adequate = [row for row in matches if row['patient_matched'] and row['content_present'] and not row['withdrawn']
                    and (not req.get('require_final') or row['status']=='final' or row.get('final_confirmed'))
                    and (not age or (dated:=parse_date(row['study_date'])) and 0<=(as_of-dated).days<=age)]
        result.metadata['report_checks'][key] = {'requirement': req, 'satisfied': bool(adequate), 'matches':matches}
        for row in matches:
            if row['status'] in ('preliminary','partial','corrected','amended','appended','unverified'):
                add('report_status_review','report_inventory',req['name']+': report status '+row['status']+'. Inspect the supplied version.',False,[Evidence.model_validate(row['evidence'])])
        if not adequate:
            facts.states['report_inventory'] = 'report_absent'
            add('missing_report', 'report_inventory', 'Required report not attached, not patient-matched, withdrawn, or not verified' + (f' within {age} days of the investigation' if age else '') + (' as final' if req.get('require_final') else '') + ': ' + req['name'] + '.', evidence=[Evidence.model_validate(row['evidence']) for row in matches])
            result.metadata['verification_needed'].append({'check': key, 'field': 'report_inventory', 'message': 'Verify actual report: ' + req['name']})
