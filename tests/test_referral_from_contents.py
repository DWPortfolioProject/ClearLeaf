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
