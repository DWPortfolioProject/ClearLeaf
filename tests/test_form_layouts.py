"""Forms where the label sits on its own line, section-dependent labels, and the
explanations given for missing items. All people and organisations are fictional."""
from referral_bot.extraction import baseline, reconcile
from referral_bot.models import Document, Page
from referral_bot.rules import review

SECTIONED_FORM = """REFERRAL FORM
Date: 03/14/2026

PATIENT INFORMATION
Name: Jordan Avery
DOB: 1971-05-02
Phone: (555) 201-3344
Address: 12 Elm St, Springfield

REFERRING PROVIDER
Referring Physician: Dr. Casey Lin
Practice: Springfield Family Medicine
Phone: (555) 900-1200
Fax: (555) 900-1201

REFERRAL DETAILS
Specialty: Cardiology
Reason for Referral: Evaluate palpitations
Medical history: Hypertension
Current medications: Amlodipine 5 mg daily
Allergies: No known drug allergies
"""

ECG_REPORT = """Coastal District Hospital Cardiac Diagnostic Service
ECG Report
Tel: (02) 9665 7000 | Fax: (02) 9665 7001
SYNTHETIC TRAINING DOCUMENT
Patient Name
Ruth Scarlett Jenkins
Date of Birth
22/12/1944 (Age 81)
Address
289 Castlereagh Rd,
Willoughby NSW 2068
Medical Record No.
507312
Requesting Clinician
Dr P. Nguyen
Facility
Coastal District Hospital
FINDINGS
 Rate: 88 bpm
IMPRESSION
1. Normal sinus rhythm.
REPORTED BY
A/Prof Andrew Goldstein, FRACP
"""

PRESCRIPTION = """Mountain View Medical
Prescription
Suite 5, 180 Kanangra Road, Mountain View NSW 2782
Patient Name
Gerald Michael MacDonald
Date of Birth
21/06/1954 (Age 71)
Medical Record No.
925176
PRESCRIBED MEDICATIONS
Drug / Form / Strength
Dose / Route / Frequency
Quantity
Repeats
PBS
Apixaban
10mg PO BD
1 pack
INDICATION
Acute bilateral pulmonary embolism
PRESCRIBER
Dr Daniel Khan, FRACGP
"""


def document(text, filename='synthetic.txt'):
    return Document(document_id='d1', filename=filename, sha256='0' * 64, pages=[Page(number=1, text=text)])


def run(text, filename='synthetic.txt'):
    doc = document(text, filename)
    extraction = baseline(doc)
    return extraction, review(reconcile({'d1': extraction}), [doc])


def values(extraction):
    return {c.field: c.value for c in extraction.candidates}


def required(result):
    return {(i.code, i.field): i.message for i in result.issues if i.severity == 'required' and not i.resolved}


def test_section_decides_what_a_generic_phone_name_or_date_label_means():
    extraction, result = run(SECTIONED_FORM)
    found = values(extraction)
    assert found['patient_name'] == 'Jordan Avery'
    assert found['patient_phone'] == '(555) 201-3344'
    assert found['referrer_phone'] == '(555) 900-1200'
    assert found['referrer_fax'] == '(555) 900-1201'
    assert found['referring_clinician'] == 'Dr. Casey Lin'
    assert found['referral_date'] == '03/14/2026'
    # The referrer's phone no longer collides with the patient's phone, and serves as the contact.
    assert required(result) == {}
    assert result.facts.values['referrer_contact'] == '(555) 900-1200'
    assert result.metadata['referrer_contact_source'] == 'referrer_phone'


def test_ambiguous_date_is_explained_once_with_both_readings():
    _, result = run(SECTIONED_FORM.replace('DOB: 1971-05-02', 'DOB: 05/02/1971'))
    issues = required(result)
    assert issues[('date_ambiguous', 'patient_dob')].startswith(
        'Date of birth: "05/02/1971" could mean 5 February 1971 or 2 May 1971.')
    # No second, vaguer "missing" entry for the same field.
    assert ('missing', 'patient_dob') not in issues
    assert 'Please confirm the date of birth' in result.draft


def test_missing_field_says_what_was_looked_for():
    _, result = run(SECTIONED_FORM.replace('Specialty: Cardiology\n', ''))
    assert required(result)[('missing', 'requested_specialty')] == (
        'Requested specialty: not found in the supplied documents (looked for a label such as '
        '"Requested specialty" or "Specialty").')
    # The draft to the referrer lists the item plainly.
    assert '- Requested specialty\n' in result.draft


def test_conflict_names_each_value_and_where_it_was_read():
    _, result = run(SECTIONED_FORM.replace('REFERRAL DETAILS', 'REFERRAL DETAILS\nRequested specialty: Neurology'))
    message = required(result)[('conflict', 'requested_specialty')]
    assert '"Neurology" (synthetic.txt, page 1, line 17)' in message
    assert '"Cardiology" (synthetic.txt, page 1, line 18)' in message
    assert ('missing', 'requested_specialty') not in required(result)


def test_report_without_referral_explains_what_it_is_and_what_it_names():
    extraction, result = run(ECG_REPORT, 'ecg_report.pdf')
    assert extraction.document_type == 'supplement'
    assert 'patient_phone' not in values(extraction)  # the hospital's letterhead number
    message = required(result)[('missing_referral_request', '')]
    assert message.startswith('ecg_report.pdf is an ECG Report, not a referral request.')
    assert 'patient name' in message and 'date of birth' in message
    assert 'It names Dr P. Nguyen as requesting clinician and A/Prof Andrew Goldstein as reporting clinician' in message
    assert 'Still needed: the referral letter or form' in message
    assert 'The referral letter or form for this patient' in result.draft


def test_prescription_medicines_exclude_the_table_column_headings():
    extraction, result = run(PRESCRIPTION, 'prescription.pdf')
    medications = values(extraction)['medications']
    assert medications.startswith('Apixaban 10mg PO BD')
    assert 'Drug / Form' not in medications
    assert 'It names Dr Daniel Khan as prescriber' in required(result)[('missing_referral_request', '')]


REFERRAL_LETTER = """Eastside General Practice
Referral Letter
Suite 3, 215 Example Parade, Kingsford NSW 2032
Tel: (02) 9663 3300 | Fax: (02) 9663 3301 | ABN: 00 000 000 000
13 April 2026
Dr Rebecca O'Brien
Consultant, General Surgery
Northbridge District Hospital General Surgery Department
RE:
Chloe Powell
DOB:
1967-12-11
Phone:
0443 174 231
Dear Dr O'Brien,
Thank you for seeing Chloe, whom I am referring for colorectal surgical assessment.
Summary and request
I would be grateful if you could assess and consider surgical management.
Yours sincerely,
Dr Yasmin Karras
Eastside General Practice
"""


def test_referral_letter_letterhead_contact_and_addressee_specialty():
    extraction, result = run(REFERRAL_LETTER, 'referral_letter.pdf')
    found = values(extraction)
    assert found['referrer_phone'] == '(02) 9663 3300'
    assert found['referrer_fax'] == '(02) 9663 3301'
    assert found['requested_specialty'] == 'General Surgery'
    assert found['referring_clinician'] == 'Dr Yasmin Karras'
    assert result.facts.values['referrer_contact'] == '(02) 9663 3300'
    issues = required(result)
    assert ('missing', 'referrer_contact') not in issues and ('missing', 'requested_specialty') not in issues


def test_medicare_number_is_the_patients_insurance():
    letter = REFERRAL_LETTER.replace('Phone:\n0443 174 231\n', 'Medicare:\n5094 51944 6\nPhone:\n0443 174 231\n')
    extraction, result = run(letter, 'referral_letter.pdf')
    found = values(extraction)
    assert found['insurance'] == 'Medicare' and found['insurance_member_id'] == '5094 51944 6'
    assert result.facts.values['insurance'] == 'Medicare'
    assert not any(i.code == 'coverage_unverified' and i.field == 'coverage_status' for i in result.issues)
    # A one-line label works too.
    extraction, _ = run(SECTIONED_FORM.replace('Address: 12 Elm St, Springfield', 'Address: 12 Elm St, Springfield\nMedicare No.: 2468 35128 2'))
    assert values(extraction)['insurance_member_id'] == '2468 35128 2'


ED_ASSESSMENT = """Parramatta South Hospital
ED Assessment
Patient Name:
Mia Stewart
Allergies:
Aspirin (asthma)
ED PRESENTATION DETAILS
Arrival Mode:
Self / family transport
"""


def test_ed_assessment_is_a_supporting_document_and_values_stop_at_headings():
    extraction, result = run(ED_ASSESSMENT, 'ed_assessment.pdf')
    assert extraction.document_type == 'supplement'
    assert values(extraction)['allergies'] == 'Aspirin (asthma)'
    assert 'is an ED Assessment, not a referral request' in required(result)[('missing_referral_request', '')]


def test_headings_and_sign_off_timestamps_are_not_clinical_findings():
    from referral_bot.models import Candidate, Evidence, Extraction
    from referral_bot.source_layout import validate_roles
    doc = document('WORKING DIAGNOSIS\nDocumented: 14/04/2026 03:03\nDocumented entry 4 reviewed\n')
    made = lambda line, text: Candidate(field='examination_findings', value=text, evidence=Evidence(document_id='d1', page=1, line=line, quote=text))
    checked = validate_roles(Extraction(document_type='supplement', candidates=[
        made(1, 'WORKING DIAGNOSIS'), made(2, 'Documented: 14/04/2026 03:03'), made(3, 'Documented entry 4 reviewed')]), doc)
    assert [c.value for c in checked.candidates] == ['Documented entry 4 reviewed']
