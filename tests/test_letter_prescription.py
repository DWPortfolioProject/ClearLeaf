import json
from referral_bot.documents import read_document
from referral_bot.extraction import baseline,Ollama,REFINED_MODEL,reconcile,validate_evidence
from referral_bot.models import Page
from referral_bot.rules import review
from referral_bot.service import validate_coverage

LETTER='''Fictional Sample Practice
Referral Letter
Suite 2, 10 Example Road, Fictional NSW 2000
Tel: (02) 4000 1000 | Fax: (02) 4000 1001 | ABN: 00 000 000 000
13 April 2026
Dr Fictional Recipient
Consultant, Cardiology
Fictional Hospital Department
RE:
Jamie Example
DOB:
23/10/1982 (Age 43)
Address:
28 Example Street
Fictional NSW 2000
MRN:
SYN-LETTER-22
Phone:
0400 111 222
Dear Dr Recipient,
Thank you for seeing Jamie, whom I am referring for assessment.
Presenting complaint
Intermittent palpitations were documented.
No syncope was reported.
Relevant history
Mother has diabetes. No personal diabetes documented.
Examination
No abnormality documented.
Investigations to date
Bloods: Haemoglobin 132 g/L.
Imaging: No acute abnormality documented.
Summary and request
Please review the documented palpitations.
I would be grateful if you could assess and consider:
1. Reviewing the supplied results
2. Advising on the documented question
'''
FOOTER='''Fictional Sample Practice
Referral: Jamie Example | DOB: 23/10/1982 | MRN: SYN-LETTER-22
Page 2 of 2
Jamie is aware of the referral and is keen to proceed.
Results have been forwarded.
Yours sincerely,
Dr Fictional Sender
MBBS FRACGP
Fictional Sample Practice
Provider No.: TRAIN-42
Dictated and electronically signed 13/04/2026
cc:
Patient (Jamie Example)'''


def letter():
    doc=read_document('letter.txt',LETTER.encode(),'letter')
    doc.pages.append(Page(number=2,text=FOOTER,method='pdf_text'))
    return doc


def test_letter_roles_full_sections_and_continuation_identity_need_no_model_guess():
    doc=letter();client=Ollama(REFINED_MODEL);client.complete=lambda *a:(_ for _ in ()).throw(AssertionError('All supplied blocks are explicit'))
    extracted=client.extract(doc);validate_evidence(extracted,[doc]);validate_coverage(extracted,doc)
    result=review(reconcile({'letter':extracted}),[doc]);v=result.facts.values
    assert v['patient_name']=='Jamie Example' and v['patient_local_id']=='SYN-LETTER-22'
    assert v['patient_dob']=='1982-10-23'
    assert v['referring_clinician']=='Dr Fictional Sender' and v['receiving_clinician']=='Dr Fictional Recipient'
    assert v['referring_organization']=='Fictional Sample Practice'
    assert 'No syncope was reported.' in v['presenting_complaint']
    assert 'Advising on the documented question' in v['requested_service']
    assert v['laboratory_results']=='Haemoglobin 132 g/L.' and v['imaging_results']=='No acute abnormality documented.'
    # The sender's letterhead phone is the referrer's contact; the addressee's role names the specialty.
    assert v['referrer_contact']=='(02) 4000 1000' and v['requested_specialty']=='Cardiology'
    assert not any(i.code in ('mixed_patient_packet','conflict') for i in result.issues)
    assert 'keen to proceed' in v['patient_expectations']


def test_different_continuation_patient_is_never_merged():
    doc=letter();doc.pages[1].text=FOOTER.replace('Jamie Example | DOB: 23/10/1982 | MRN: SYN-LETTER-22','Different Patient | DOB: 1980-02-23 | MRN: WRONG-ID')
    result=review(reconcile({'letter':baseline(doc)}),[doc])
    assert result.status!='ready_for_staff_review' and result.facts.values['medical_history'] is None
    assert any(i.code=='mixed_patient_packet' for i in result.issues)


def test_sender_doctor_and_clinic_before_header_date_are_not_recipients():
    doc=letter();doc.pages[0].text='Dr Fictional Sender\nFictional Sender Clinic\n'+doc.pages[0].text
    extracted=baseline(doc)
    assert not any(c.field in ('receiving_clinician','receiving_clinic') and 'Sender' in c.value for c in extracted.candidates)
    assert any(c.field=='receiving_clinician' and c.value=='Dr Fictional Recipient' for c in extracted.candidates)


def test_letter_and_prescription_rules_do_not_consume_other_document_sections():
    doc=letter();doc.pages.append(Page(number=3,text='ECG REPORT\nPatient name: Jamie Example\nPatient local ID: SYN-LETTER-22\nExamination\nElectrocardiogram\nFindings\nSinus rhythm at 72 bpm',method='pdf_text'))
    result=baseline(doc)
    assert any(c.field=='diagnostic_results' and 'Sinus rhythm' in c.value and c.source_kind=='supplement' for c in result.candidates)
    assert not any(c.field=='examination_findings' and 'Electrocardiogram' in c.value for c in result.candidates)
    doc=read_document('mixed.txt',b'Prescription\nPatient name: Fictional Reader\nPatient local ID: MIXED\nPrescribed medications\nTest drug 0.25 mg','rx')
    doc.pages.append(Page(number=2,text='ECG REPORT\nPatient name: Fictional Reader\nPatient local ID: MIXED\nFindings\nSinus rhythm',method='pdf_text'))
    result=baseline(doc)
    assert any(c.field=='diagnostic_results' and c.value=='Sinus rhythm' for c in result.candidates)


def test_report_after_letter_signature_on_same_page_keeps_its_own_role():
    doc=letter();doc.pages[1].text+='\nECG REPORT\nPatient name: Jamie Example\nPatient local ID: SYN-LETTER-22\nFindings\nSinus rhythm at 72 bpm'
    extracted=baseline(doc)
    assert any(c.field=='diagnostic_results' and c.value=='Sinus rhythm at 72 bpm' and c.source_kind=='supplement' for c in extracted.candidates)


def test_prescription_table_is_complete_and_never_a_referral_or_reconciled_list():
    text='''Fictional Medical
Prescription
Suite 2, 10 Example Road, Fictional NSW 2000
Tel: (02) 4000 1000 | Fax: (02) 4000 1001
Patient Name
Fictional Tablet Reader
Date of Birth
23/10/1982
Medical Record No.
RX-TEST-22
Date
18/11/2026
PRESCRIBED MEDICATIONS
Drug / Form / Strength
Dose / Route / Frequency
Quantity
Repeats
PBS
Example medicine A
0.25 mg PO daily
30
1
PBS Authority
Example medicine B
2.5 mg PO BD
60
0
Private
INDICATION
Documented indication only
INSTRUCTIONS TO PHARMACIST
Brand substitution NOT permitted.
INSTRUCTIONS TO PATIENT
Follow the written instructions.
PRESCRIBER
Dr Fictional Author
Prescriber No.: 1234567
Signed (electronic): Dr Fictional Author'''
    doc=read_document('rx.txt',text.encode(),'rx');client=Ollama(REFINED_MODEL)
    client.complete=lambda *a:(_ for _ in ()).throw(AssertionError('No model generation needed'))
    result=review(reconcile({'rx':client.extract(doc)}),[doc])
    assert result.status=='supporting_documents_only'
    assert '0.25 mg PO daily' in result.facts.values['medications'] and '2.5 mg PO BD' in result.facts.values['medications']
    assert all(result.facts.values[f] is None for f in ('referral_date','medication_reconciliation_date','referring_clinician','referrer_phone','allergies','active_problems'))
    assert result.facts.document_types['rx']=='supplement'
    assert any(x['key']=='provider_identifier' and x['value']=='1234567' for x in result.metadata['document_details']['rx']['facts'])
