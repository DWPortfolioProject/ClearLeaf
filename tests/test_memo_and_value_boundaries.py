"""Rule fixes found by running the rules alone on memo-style referrals, stacked hospital forms and
hospital records. All people, hospitals and numbers are fictional."""
from referral_bot.extraction import baseline
from referral_bot.models import Document, Page


def read(*pages):
    doc = Document(document_id='d', filename='file.txt', sha256='x', pages=[Page(number=n, text=text) for n, text in enumerate(pages, 1)])
    result = baseline(doc)
    found = {}
    for c in result.candidates:
        found.setdefault(c.field, [])
        if c.value not in found[c.field]: found[c.field].append(c.value)
    return result, found


CHECKLIST = '''Riverbend Hospital
Patient Safety Checklist
Patient Name
Tomas Okafor
Date of Birth
11/05/2005 (Age 20)
Allergies
Sulfa drugs (rash)
Date / Shift
20/01/2026 / PM
Medical Record No.
342463
Reviewing Nurse
RN Hana Whitlock
'''

MEMO = '''Lakeview Base Hospital
Internal Correspondence
300 Orchard Drive, Lakeview NSW 2330
Tel: (02) 5550 2000 | Fax: (02) 5550 2001
Internal Correspondence (Memo)
Memo Reference
MEMO-2026-40539
Date
27/12/2026
Hospital
Lakeview Base Hospital
From
Dr A. Farrow
To
Dr M. Kapel
Priority
Routine
Subject
Specialist consultation request
— Benign palpitations (sinus
tachycardia related to anxiety)
Patient (MRN)
Joanna Isabel Colbeck
(959704)
MEMO HEADER
From
Dr Anish Farrow, PGY4 Registrar, Cardiology
To
Dr Mohan Kapel, Consultant, Renal Medicine
Subject
Specialist consultation request — Benign palpitations (sinus tachycardia related to anxiety)
Patient
Joanna Isabel Colbeck (MRN: 959704)
MESSAGE
Dear Dr M. Kapel,
I am writing regarding Joanna Isabel Colbeck (MRN 959704, DOB 23/10/1962) currently under our care.
Working diagnosis: Benign palpitations (sinus tachycardia related to anxiety) (ICD-10-AM: R00.2).
I would appreciate your assessment and management input given the presenting features.
Kind regards,
Dr Anish Farrow
REQUESTED ACTIONS
1. Review of medications and adjustments as indicated
2. Review of investigation results and provide written recommendation
SENDER
Dr Anish Farrow, FRACP
'''
MEMO_PAGE_2 = '''MRN: 959704 | Colbeck, J. | MEMO-2026-40539
Lakeview Base Hospital  Internal Correspondence (continued)
PGY4 Registrar, Cardiology
'''

ED = '''Stonehaven Hospital
ED Assessment
Patient Name:
Olive Marguerite Hartnell
Date of Birth:
20/02/1996 (Age 30)
Allergies:
NSAIDs (gastric ulcer)
PRESENTING COMPLAINT
Ms Hartnell presented with a 3-day history of pleuritic chest pain relieved by sitting forward.
EXAMINATION
Mildly distressed. HR 92, BP 118/74. Pericardial friction rub audible at left sternal edge. Lungs clear.
INVESTIGATIONS
Bloods: Troponin I 8 ng/L, CRP 84 mg/L (H), WCC 9.2 x10^9/L.
Imaging: ECG: diffuse ST-elevation with PR depression in lead II. TTE: small pericardial effusion (5mm), no
tamponade, normal LV function.
WORKING DIAGNOSIS
Acute viral pericarditis (ICD-10-AM: I30.1)
ED MANAGEMENT
Standard ED workup completed.
'''

ECG = '''Harbourside Cardiac Diagnostic Service
ECG Report
Patient Name
Ruth Selina Jardine
Examination Date
29/04/2026
EXAMINATION
12-lead Electrocardiogram
FINDINGS
Rate: 88 bpm
IMPRESSION
1. Normal sinus rhythm.
'''

PATHOLOGY = '''Northgate Pathology
Histopathology Report
Patient Name
Lucan Andre Mehra
DIAGNOSIS
Long-segment Barrett oesophagus with low-grade dysplasia
Tissue specimen
COMMENT
Findings as described. Clinical correlation suggested.
'''

LETTER = '''Eastfield General Practice
Referral Letter
Suite 3, 215 Marsh Parade, Kingsmead NSW 2032
Tel: (02) 5550 3300 | Fax: (02) 5550 3301
13 April 2026
Dr Rebecca Oberon
Consultant, General Surgery
Northbridge District Hospital General Surgery Department
RE:
Chloe Pargeter
DOB:
11/12/1967 (Age 58)
Dear Dr Oberon,
Thank you for seeing Chloe, a 58-year-old cafe owner, whom I am referring for urgent colorectal surgical
assessment of newly diagnosed colon cancer.
Summary and request
I would be grateful if you could assess and consider:
1. Urgent specialist colorectal surgical review
Chloe is aware of the referral and is keen to proceed. Results have been forwarded. Please do not hesitate to
contact me if you require any further information.
Yours sincerely,
Dr Yasmin Karlsen
Eastfield General Practice
'''


def test_a_value_stops_at_the_next_label_of_a_stacked_form_even_an_unknown_one():
    _, found = read(CHECKLIST)
    assert found['allergies'] == ['Sulfa drugs (rash)']
    assert found['patient_local_id'] == ['342463']


def test_memo_header_words_are_read_as_labels():
    result, found = read(MEMO, MEMO_PAGE_2)
    assert result.document_type == 'referral_request'
    assert found['referring_clinician'] == ['Dr Anish Farrow']
    assert found['receiving_clinician'] == ['Dr Mohan Kapel']
    assert found['requested_specialty'] == ['Renal Medicine']
    assert found['referring_organization'] == ['Lakeview Base Hospital']
    assert found['referrer_phone'] == ['(02) 5550 2000'] and found['referrer_fax'] == ['(02) 5550 2001']
    assert found['requested_service'] == ['Specialist consultation request — Benign palpitations (sinus tachycardia related to anxiety)']
    assert found['clinical_question'][0].startswith('1. Review of medications') and 'SENDER' not in found['clinical_question'][0]
    # The short forms in the summary table are the same two doctors, not second opinions.
    assert {f['value'] for f in result.document_details['facts'] if f['key'].endswith('_short_form')} == {'Dr A. Farrow', 'Dr M. Kapel'}


def test_a_heading_under_the_signature_is_never_the_practice():
    _, found = read(MEMO)
    assert 'REQUESTED ACTIONS' not in found['referring_organization']


def test_details_in_brackets_after_the_patients_name_are_read_and_confirm_the_page_two_header():
    _, found = read(MEMO, MEMO_PAGE_2)
    assert found['patient_name'] == ['Joanna Isabel Colbeck']
    assert found['patient_local_id'] == ['959704']
    assert found['patient_dob'] == ['23/10/1962']


def test_diagnosis_is_read_from_a_paragraph_and_from_under_its_heading():
    _, memo = read(MEMO)
    assert memo['active_problems'] == ['Benign palpitations (sinus tachycardia related to anxiety) (ICD-10-AM: R00.2).']
    assert memo['diagnosis_codes'] == ['R00.2']
    _, ed = read(ED)
    assert ed['active_problems'] == ['Acute viral pericarditis (ICD-10-AM: I30.1)'] and ed['diagnosis_codes'] == ['I30.1']
    _, pathology = read(PATHOLOGY)
    assert pathology['active_problems'] == ['Long-segment Barrett oesophagus with low-grade dysplasia']


def test_hospital_record_sections_fill_the_report_boxes():
    result, found = read(ED)
    assert result.document_type == 'supplement'
    assert found['examination_findings'] == ['Mildly distressed. HR 92, BP 118/74. Pericardial friction rub audible at left sternal edge. Lungs clear.']
    assert found['laboratory_results'] == ['Troponin I 8 ng/L, CRP 84 mg/L (H), WCC 9.2 x10^9/L.']
    assert found['imaging_results'][0].startswith('ECG: diffuse ST-elevation') and found['imaging_results'][0].endswith('normal LV function.')


def test_examination_on_a_test_report_still_names_the_test():
    result, found = read(ECG)
    assert 'examination_findings' not in found
    assert any(f['key'] == 'examination' and f['value'] == '12-lead Electrocardiogram' for f in result.document_details['facts'])


def test_letter_gives_the_priority_asked_for_and_only_the_patients_own_expectations():
    _, found = read(LETTER)
    assert found['requested_priority'] == ['urgent']
    assert found['patient_expectations'] == ['Chloe is aware of the referral and is keen to proceed.']
    assert found['referring_clinician'] == ['Dr Yasmin Karlsen']
