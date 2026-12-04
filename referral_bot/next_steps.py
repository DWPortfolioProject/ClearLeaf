"""At-a-glance next step for a referral: what to ask the referrer for, what staff can settle here.

Only information the referring clinician must supply goes into the request to them. Questions
staff can answer from the documents (an ambiguous date, competing values, an OCR check) stay
in the office unless staff explicitly choose to ask the referrer instead.
"""
from .models import FIELDS

# Issues only the referrer can fix: the information is absent or unusable in what they sent.
ASK_REFERRER = {
    'missing', 'missing_referral_request', 'missing_report', 'mentioned_report', 'conditional_missing',
    'incomplete_document', 'vague_question', 'missing_attachment', 'invalid_format',
}
# Never sent to the referrer: these concern this office's records, not the referral.
OFFICE_ONLY = {'possible_duplicate', 'outside_directory', 'processing_error'}

TITLES = {
    'missing_referral_request': 'Referral letter or form',
    'incomplete_document': 'Complete copy of the referral',
    'missing_attachment': 'Supporting clinic note',
    'date_ambiguous': 'Unclear date',
    'date_invalid': 'Unreadable date',
    'date_future': 'Date in the future',
    'conflict': 'Two different values',
    'ocr_review': 'Check scanned text',
    'source_review': 'Check the original',
    'documented_unverified': 'Value needs checking',
    'extraction_value_review': 'Value needs checking',
    'attachment_identity': 'Confirm this document is for this patient',
    'attachment_patient_mismatch': 'Attachment for a different patient',
    'mixed_patient_packet': 'Files are for different patients',
    'provisional_identity_unverified': 'Patient not confirmed',
    'possible_duplicate': 'Possible duplicate referral',
    'outside_directory': 'Specialty not in directory',
    'processing_error': 'File could not be read',
}
FRIENDLY = {'patient_dob': 'Date of birth', 'patient_local_id': 'Local patient ID',
            'medical_history': 'Relevant medical history', 'medications': 'Current medication list',
            'allergies': 'Allergies (or "no known allergies")', 'requested_service': 'Reason for referral'}


def field_title(field):
    return FRIENDLY.get(field, field.replace('_', ' ').capitalize())


def title(issue):
    if issue.field in FIELDS and issue.code not in ('missing_referral_request',):
        name = field_title(issue.field)
        return name if issue.code in ASK_REFERRER else f'{name} · {TITLES.get(issue.code, issue.code.replace("_", " "))}'
    return TITLES.get(issue.code, issue.code.replace('_', ' ').capitalize())


def item_key(issue):
    return issue.code + ':' + issue.field


def grouped(issues):
    """One row per check: the same check found in several places (e.g. a date of birth on two pages)."""
    groups = {}
    for issue in issues:
        groups.setdefault(item_key(issue), []).append(issue)
    return list(groups.values())


def plan(result):
    """Split unresolved required issues into ask-the-referrer and resolve-here, with a one-line verdict."""
    open_issues = [i for i in result.issues if i.severity == 'required' and not i.resolved]
    # Merge repeats into the first one, keeping every source location.
    active = [g[0].model_copy(update={'evidence': [e for i in g for e in i.evidence]}) for g in grouped(open_issues)]
    ask = [i for i in active if i.code in ASK_REFERRER]
    here = [i for i in active if i.code not in ASK_REFERRER]
    v = result.facts.values
    who = v.get('referring_clinician') or v.get('referring_organization')
    if not active:
        verdict, headline = 'ready', 'Ready to process — nothing missing from this referral'
    elif ask:
        count = len(ask)
        headline = f'{count} item{"s" if count != 1 else ""} missing from this referral'
        if here:
            headline += f' · {len(here)} to check here'
        verdict = 'ask'
    else:
        verdict, headline = 'check', f'Nothing to request from the referrer · {len(here)} to check here'
    return {'verdict': verdict, 'headline': headline, 'ask': ask, 'here': here,
            'referrer': who, 'contact': v.get('referrer_contact'), 'patient': v.get('patient_name')}


def request_line(issue):
    if issue.code == 'missing':
        return field_title(issue.field)
    if issue.code == 'missing_referral_request':
        return ('The referral letter or form for this patient. We received supporting documents only; please send the '
                'referral stating the referring clinician, a contact, the specialty and service requested, and the referral date.')
    if issue.code == 'date_ambiguous':
        return f'Please confirm the {field_title(issue.field).lower()} (the date as written can be read two ways).'
    if issue.code == 'conflict':
        return f'Please confirm the correct {field_title(issue.field).lower()}: ' + issue.message.split(' — ', 1)[-1]
    return issue.message


def request_text(result, issues):
    """Information request for the referrer, built only from the chosen issues. Never sent automatically."""
    issues = [i for i in issues if i.code not in OFFICE_ONLY]
    if not issues:
        return None
    v = result.facts.values
    lines = ['DRAFT — staff review required; not sent.', '']
    lines.append('To: ' + (v.get('referrer_contact') or 'referrer contact to be established'))
    if v.get('referring_clinician') or v.get('referring_organization'):
        lines.append('Attention: ' + ', '.join(x for x in (v.get('referring_clinician'), v.get('referring_organization')) if x))
    lines.append('Regarding: ' + (v.get('patient_name') or 'patient identity to be confirmed')
                 + (f' (DOB {v["patient_dob"]})' if v.get('patient_dob') else ''))
    lines += ['', 'Thank you for this referral. To continue processing it, please provide:']
    unique = {item_key(i): i for i in issues}
    lines += ['- ' + request_line(i) for i in unique.values()]
    lines += ['', 'Thank you. This request concerns administrative completeness only.']
    return '\n'.join(lines)
