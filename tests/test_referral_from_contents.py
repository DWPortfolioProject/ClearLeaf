"""A referral is recognised from what it says, not only from its heading. All people are fictional."""
import pytest
from referral_bot.extraction import baseline, reconcile, validate_evidence
from referral_bot.models import Document, Page
from referral_bot.rules import review

NOTE = ('Subject: Referral - Ruth Eisenberg - Dermatology\n'
        'To: Sydney Skin and Mole Clinic\n'
        'Sent: 20 November 2026\n'
        '\n'
        'Hi team,\n'
        '\n'
        'Could you please see Ruth Eisenberg (DOB 20 May 2019) for review of severe eczema not controlled\n'
        'with topical steroids. She lives at 12 Sale Street, Orange NSW 2800. Best contact is Naomi Eisenberg\n'
        '(mother) on 0491 578 888.\n'
        '\n'
        'Background: Widespread eczema since infancy, flaring for three months.\n'
        '\n'
        'Past history: Asthma. Egg allergy (hives), confirmed by paediatrician.\n'
        'Allergies: Egg (hives).\n'
        '\n'
        'Thanks,\n'
        'Dr Samuel Okoro\n'
        'Wattle Lane Doctors\n'
        'Ph (02) 5550 0119 | Fax (02) 5550 0120\n'
        'office@wattlelane.example\n'
        '\n'
        'All patient data is fictional. Test document; not for clinical use.\n')


def read(text):
    doc = Document(document_id='d', filename='note.txt', sha256='x', pages=[Page(number=1, text=text)])
    result = baseline(doc)
    validate_evidence(result, [doc])     # every rule value must be on the line it cites
    return doc, result, {f: [c.value for c in result.candidates if c.field == f] for f in {c.field for c in result.candidates}}


def test_email_style_note_is_recognised_and_read():
    doc, result, found = read(NOTE)
    assert result.document_type == 'referral_request'
    assert found['requested_specialty'] == ['Dermatology'] and found['receiving_clinic'] == ['Sydney Skin and Mole Clinic']
    assert found['referral_date'] == ['20 November 2026']
    assert found['referring_clinician'] == ['Dr Samuel Okoro'] and found['referring_organization'] == ['Wattle Lane Doctors']
    assert found['referrer_phone'] == ['(02) 5550 0119'] and found['referrer_fax'] == ['(02) 5550 0120']
    assert found['referrer_email'] == ['office@wattlelane.example']
    assert found['presenting_complaint'] == ['Widespread eczema since infancy, flaring for three months.']
    assert found['medical_history'] == ['Asthma. Egg allergy (hives), confirmed by paediatrician.']
    # The parent's number is how to reach the patient, and is recorded as the parent's.
    assert found['patient_phone'] == ['0491 578 888']
    facts = {f['key']: f['value'] for f in result.document_details['facts']}
    assert facts['patient_contact_person'] == 'Naomi Eisenberg (mother)'
    assert 'request to see the patient' in facts['recognised_as_referral']
    outcome = review(reconcile({'d': result}), [doc])
    assert not outcome.metadata['supporting_documents_only']
    assert any(i.code == 'recognised_from_content' and i.severity == 'informational' for i in outcome.issues)
    assert outcome.facts.values['referring_clinician'] == 'Dr Samuel Okoro'


def test_reason_for_referral_is_read_from_the_request_sentence():
    from referral_bot.extraction import cross_check
    from referral_bot.models import Candidate, Evidence, Extraction
    doc, result, found = read(NOTE)
    assert found['requested_service'] == ['review of severe eczema not controlled with topical steroids']
    reason = next(c for c in result.candidates if c.field == 'requested_service')
    assert (reason.evidence.line, reason.evidence.end_line) == (7, 8)
    # The AI offering part of that same sentence as a presenting complaint is not a second complaint.
    lines = NOTE.splitlines()
    echoed = Candidate(field='presenting_complaint', value='severe eczema not controlled', evidence=Evidence(document_id='d', page=1, line=7, quote=lines[6]))
    merged = cross_check(doc, Extraction(document_type='other', candidates=[echoed]), withhold_unsupported=True)
    assert [c.value for c in merged.candidates if c.field == 'presenting_complaint'] == ['Widespread eczema since infancy, flaring for three months.']
    outcome = review(reconcile({'d': merged}), [doc])
    assert outcome.facts.values['requested_service'] == 'review of severe eczema not controlled with topical steroids'
    assert not any(i.code in ('conflict', 'missing') and i.field in ('presenting_complaint', 'requested_service') for i in outcome.issues)


def test_reason_is_read_from_a_letters_opening_sentence():
    _, _, found = read('Referral Letter\n\nDear Dr Whitcombe,\n\nRE: Ms Harriet Lindqvist, DOB 23/08/1958\n\n'
                       'Thank you for seeing Harriet, aged 68, for assessment of exertional chest tightness.\n\n'
                       'Yours sincerely,\n\nDr Priya Raman\n')
    assert found['requested_service'] == ['assessment of exertional chest tightness']


def test_a_labelled_reason_is_not_replaced_by_the_sentence():
    _, _, found = read('GP REFERRAL\nPatient name: Jane Citizen\nReason for referral: Colonoscopy\n\nPlease see Jane for the bowel symptoms described above.\n')
    assert found['requested_service'] == ['Colonoscopy']


@pytest.mark.parametrize('blanks_only,refused', [('1', 1), ('0', 2)])
def test_family_members_number_is_never_the_referrers(monkeypatch, blanks_only, refused):
    from referral_bot.extraction import cross_check
    from referral_bot.models import Candidate, Evidence, Extraction
    monkeypatch.setenv('REFERRAL_AI_BLANKS_ONLY', blanks_only)
    doc, _, _ = read(NOTE)
    lines = NOTE.splitlines()
    proposed = [Candidate(field='referrer_phone', value='0491 578 888', evidence=Evidence(document_id='d', page=1, line=9, quote=lines[8])),
                Candidate(field='referrer_contact', value='Naomi Eisenberg (mother) on 0491 578 888', evidence=Evidence(
                    document_id='d', page=1, line=8, end_line=9, quote='\n'.join(lines[7:9])))]
    result = cross_check(doc, Extraction(document_type='other', candidates=proposed), withhold_unsupported=True)
    assert [c.value for c in result.candidates if c.field == 'referrer_phone'] == ['(02) 5550 0119']
    assert not [c for c in result.candidates if c.field == 'referrer_contact']
    # With the AI limited to blanks, its phone number is not even considered: the rules already read one.
    assert sum('family member or carer' in r['reason'] for r in result.rejected_candidates) == refused


def test_untitled_letter_is_read_as_a_letter():
    _, result, found = read('Harbour View Family Practice\n12 Wharf Road, Balmain NSW 2041\n\n20 November 2026\n\nDr Alan Whitcombe\nInner West Cardiology Clinic\n\n'
                            'Dear Dr Alan Whitcombe,\n\nRE: Mr Rajesh Venkataraman, DOB 19/09/1966\n\n'
                            'Thank you for seeing Rajesh for assessment of newly found atrial fibrillation.\n\n'
                            'Yours sincerely,\n\nDr Priya Raman\nHarbour View Family Practice\n')
    assert result.document_type == 'referral_request'
    assert found['patient_name'] == ['Rajesh Venkataraman'] and found['patient_dob'] == ['19/09/1966']
    assert found['referring_clinician'] == ['Dr Priya Raman'] and found['receiving_clinician'] == ['Dr Alan Whitcombe']


def test_one_sign_is_not_enough_and_a_reply_is_never_a_referral():
    assert read('Hi team,\nCould you please see the attached roster for next week.\nThanks,\nSam\n')[1].document_type == 'other'
    reply = ('Dear Dr Raman,\n\nRE: Mr Rajesh Venkataraman\n\nThank you for referring Rajesh, whom I saw today.\n'
             'I would be grateful if you could repeat his bloods in a month.\n\nYours sincerely,\n\nDr Alan Whitcombe\nInner West Cardiology Clinic\n')
    assert read(reply)[1].document_type == 'other'


def test_reports_stay_supporting_documents():
    report = ('HISTOPATHOLOGY REPORT\nPatient Name\nBrenda Amelia Kaminski\nRequesting Clinician\nDr J. Hossain\n'
              'Reason for referral: biopsy of pancreatic mass\nCould you please see the attached images.\nRegards,\nDr Anish Brown\n')
    _, result, found = read(report)
    assert result.document_type == 'supplement' and 'referring_clinician' not in found


FAX_COVER = ('FAX COVER SHEET\n\nTO: Southside Rheumatology Clinic\nFROM: Dr Anton Whitby, Greenfields GP Clinic\n'
             'FAX: (02) 5550 6463   PHONE: (02) 5550 7997\nDATE: 24 Jun 2026   PAGES: 5\n\nMESSAGE\n'
             'Miss Yasmin Ivanov (date of birth 9 August 1948) needs an opinion on inflammatory\nback pain.\n'
             'This is a referral to Rheumatology at the Southside Rheumatology Clinic. Routine\nreview is requested.\n')


def test_fax_cover_sheet_from_a_doctor_with_a_request_is_a_referral():
    _, result, found = read(FAX_COVER)
    assert result.document_type == 'referral_request'
    assert found['referring_clinician'] == ['Dr Anton Whitby'] and found['referring_organization'] == ['Greenfields GP Clinic']
    assert not [r for r in result.rejected_candidates if 'not a referral' in r['reason']]


def test_fax_cover_sheet_with_no_request_is_not_a_referral():
    results = ('FAX COVER SHEET\n\nTO: Greenfields GP Clinic\nFROM: Dr Lena Marsh, City Pathology\nDATE: 24 Jun 2026   PAGES: 2\n\n'
               'MESSAGE\nResults for Miss Yasmin Ivanov attached. CRP was 22 mg/L.\n')
    assert read(results)[1].document_type == 'other'


@pytest.mark.parametrize('opening', [
    'I would be grateful for assessment of recurrent urinary tract infections.',
    'Mrs Leilani Moreau needs further investigation of recurrent urinary tract infections.',
    'She needs to be seen in Urology. Semi-urgent review is requested.',
    'I would appreciate your opinion on her recurrent urinary tract infections.'])
def test_letter_to_a_doctor_is_recognised_whatever_words_ask_for_the_review(opening):
    letter = ('Canal Street Medical\n292 Mill Road, Toowong\n\n18 December 2026\n\nRiverside Urology Centre\n\nDear Doctor,\n\n'
              'Re: Miss Leilani Moreau, DOB 11 January 1947\n\n' + opening + '\n\nWith thanks,\n\nDr Hamid Prentice\n')
    assert read(letter)[1].document_type == 'referral_request'


def test_ereferral_printout_heading_is_a_referral_heading():
    printout = ('eReferral\nReferral ID: ER-482689   Printed: 13 September 2026\n\nPatient: Siobhan Hartigan\n'
                'Sender: Dr Oluwaseun Rossi (Old Mill Family Clinic)\nRecipient: Riverside Orthopaedics Centre\nUrgency: Urgent\n')
    assert read(printout)[1].document_type == 'referral_request'


def test_two_different_referral_labels_are_enough_without_a_heading():
    form = 'Patient name: Morgan Sample\nReferring clinician: Dr Robin Example\nRequested specialty: Cardiology\n'
    assert read(form)[1].document_type == 'referral_request'
    assert read('Patient name: Morgan Sample\nReferring clinician: Dr Robin Example\n')[1].document_type == 'other'


def test_generated_referrals_of_every_layout_are_recognised():
    """A guard for the future: almost every referral the training generator can write must be read as a referral."""
    import os, random
    before = dict(os.environ)
    import pytest
    pytest.importorskip('evaluation.small_model_data')  # the training generator is not part of every copy
    from evaluation.small_model_data import LAYOUTS, Case
    os.environ.clear(); os.environ.update(before)  # that module sets training settings when imported
    rng = random.Random(77)
    missed = []
    for layout in LAYOUTS:
        for _ in range(40):
            lines, _facts = LAYOUTS[layout](Case(rng), rng).render()
            if read('\n'.join(lines))[1].document_type != 'referral_request':
                missed.append(layout)
    assert len(missed) <= 2, missed


def test_fax_header_date_beside_the_page_count_is_the_referral_date():
    _, result, found = read(FAX_COVER)
    assert found['referral_date'] == ['24 Jun 2026']
    assert found['referrer_phone'] == ['(02) 5550 7997'] and found['referrer_fax'] == ['(02) 5550 6463']
    # A date beside something else is still left alone.
    other = FAX_COVER.replace('DATE: 24 Jun 2026   PAGES: 5', 'DATE: 24 Jun 2026   DOB: 9 August 1948')
    assert 'referral_date' not in read(other)[2]
