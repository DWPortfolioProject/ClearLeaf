"""Regression tests for rule-parser defects where a value was assigned to the wrong field or
silently dropped. All people and organisations are fictional."""
import pytest
from referral_bot.extraction import baseline
from referral_bot.models import Document, Page
from referral_bot.source_layout import heading_kind


def parse(*pages):
    doc = Document(document_id='d1', filename='t.txt', sha256='x',
                   pages=[Page(number=n, text=text) for n, text in enumerate(pages, 1)])
    return baseline(doc)


def values(result, field):
    return [c.value for c in result.candidates if c.field == field]


def covered(result, page, line):
    return any(b['page'] == page and b['start'] <= line <= b['end'] for b in result.document_details['blocks'])


def test_prose_sentences_are_not_labelled_fields():
    result = parse('REFERRAL REQUEST\n'
                   'Patient name: Jane Citizen\n'
                   'The patient is a 64-year-old retired teacher with exertional chest pain.\n'
                   'Patient is aware of the diagnosis.\n'
                   'Medications are listed in the attached summary.\n'
                   'Priority is given to her cardiac symptoms.')
    assert values(result, 'patient_name') == ['Jane Citizen']
    assert not values(result, 'medications') and not values(result, 'requested_priority')
    # The sentences stay unclaimed so the model still reads them.
    assert not any(covered(result, 1, line) for line in (3, 4, 5, 6))


def test_multi_word_narrative_labels_still_parse():
    result = parse('REFERRAL REQUEST\nThe requested specialty is Cardiology.\nPatient is recorded as Jane Citizen.')
    assert values(result, 'requested_specialty') == ['Cardiology']
    assert values(result, 'patient_name') == ['Jane Citizen']


def test_narrative_sentence_does_not_swallow_the_sentences_after_it():
    from referral_bot.extraction import validate_evidence
    from referral_bot.models import Document, Page
    text = ('REFERRAL REQUEST\n'
            'Patient name: Jane Citizen\n'
            'The active problem list says No active problems reported.\n'
            'The explicitly documented ICD-10 codes are R00.2.\n'
            'The medication list states No medications.\n'
            'The allergy list states No known drug allergies.')
    doc = Document(document_id='d1', filename='t.txt', sha256='x', pages=[Page(number=1, text=text)])
    result = baseline(doc)
    assert values(result, 'active_problems') == ['No active problems reported']
    assert values(result, 'medications') == ['No medications']
    assert values(result, 'allergies') == ['No known drug allergies']
    assert values(result, 'diagnosis_codes') == ['R00.2']
    validate_evidence(result, [doc])   # every rule value must be on its own cited line


@pytest.mark.parametrize('title', ['GP REFERRAL', 'OUTPATIENT REFERRAL', 'URGENT REFERRAL', 'Referral to Cardiology',
                                   'Request for Consultation', 'Outpatient Referral Form', 'REFERRAL REQUEST'])
def test_common_referral_titles_are_recognised(title):
    assert heading_kind(title) == 'referral_request'


@pytest.mark.parametrize('line', ['Referral to cardiology was made last year', 'She brought her most recent echo report',
                                  'Thank you for your report', 'Results in pathology report', 'see enclosed clinic note'])
def test_prose_is_not_a_document_title(line):
    assert heading_kind(line) is None


@pytest.mark.parametrize('title', ['Vascular ultrasound report', '12-lead ECG report', 'Cardiology Clinic Note'])
def test_sentence_case_titles_still_recognised(title):
    assert heading_kind(title)


def test_unlisted_referral_title_keeps_referral_fields():
    result = parse('OUTPATIENT REFERRAL\n'
                   'Patient name: Jane Citizen\n'
                   'Referring clinician: Dr Alan Brown\n'
                   'Requested specialty: Cardiology\n'
                   'Referral date: 2026-11-02')
    assert result.document_type == 'referral_request'
    assert values(result, 'referring_clinician') == ['Dr Alan Brown']
    assert values(result, 'requested_specialty') == ['Cardiology']
    assert not result.rejected_candidates


def test_prose_ending_in_report_does_not_demote_referral_fields():
    result = parse('REFERRAL REQUEST\n'
                   'Patient name: Jane Citizen\n'
                   'She brought her most recent echo report\n'
                   'Requested specialty: Cardiology\n'
                   'Referral date: 2026-11-02')
    assert values(result, 'requested_specialty') == ['Cardiology']
    assert values(result, 'referral_date') == ['2026-11-02']


def test_referral_fields_above_a_report_heading_on_a_later_page_are_kept():
    result = parse('REFERRAL REQUEST\nPatient name: Jane Citizen\nReferring clinician: Dr Alan Brown',
                   'Requested specialty: Cardiology\n'
                   'Referral date: 2026-11-02\n'
                   '\n'
                   'PATHOLOGY REPORT\n'
                   'Patient name: Jane Citizen\n'
                   'FINDINGS\n'
                   'Troponin normal.')
    assert values(result, 'requested_specialty') == ['Cardiology']
    assert values(result, 'referral_date') == ['2026-11-02']
    assert values(result, 'pathology_results') == ['Troponin normal.']


def test_letterhead_above_a_report_title_on_a_later_page_belongs_to_the_report():
    result = parse('REFERRAL REQUEST\nPatient name: Jane Citizen\nReferring clinician: Dr Alan Brown',
                   'Westside Radiology\nPhone: 02 9555 7777\nIMAGING REPORT\nPatient name: Jane Citizen\nFINDINGS\nNo acute abnormality.')
    assert not values(result, 'patient_phone')
    assert values(result, 'imaging_results') == ['No acute abnormality.']


def test_referrer_address_is_not_a_patient_address():
    result = parse('REFERRAL FORM\n'
                   'PATIENT DETAILS\n'
                   'Name: Jane Citizen\n'
                   'Address: 4 Wattle St, Newtown NSW 2042\n'
                   'REFERRING PROVIDER\n'
                   'Name: Dr Alan Brown\n'
                   'Address: 12 High St, Parramatta NSW 2150\n'
                   'Phone: 02 9555 0101')
    assert values(result, 'patient_address') == ['4 Wattle St, Newtown NSW 2042']
    assert values(result, 'referrer_phone') == ['02 9555 0101']
    facts = {f['key']: f['value'] for f in result.document_details['facts']}
    assert facts['referrer_address'] == '12 High St, Parramatta NSW 2150'


def test_report_letterhead_contacts_are_the_facility_not_the_patient():
    result = parse('IMAGING REPORT\n'
                   'Westside Radiology\n'
                   'Address: 99 King St, Sydney NSW 2000\n'
                   'Phone: 02 9555 7777\n'
                   'Patient name: Jane Citizen\n'
                   'Address: 4 Wattle St, Newtown NSW 2042\n'
                   'Phone: 0412 345 678\n'
                   'FINDINGS\n'
                   'No acute abnormality.')
    assert values(result, 'patient_address') == ['4 Wattle St, Newtown NSW 2042']
    assert values(result, 'patient_phone') == ['0412 345 678']
    facts = {f['key']: f['value'] for f in result.document_details['facts']}
    assert facts['facility_address'] == '99 King St, Sydney NSW 2000'
    assert facts['facility_phone'] == '02 9555 7777'


def test_discharge_summary_findings_are_not_filed_as_imaging():
    result = parse('DISCHARGE SUMMARY\n'
                   'Patient name: Jane Citizen\n'
                   'FINDINGS\n'
                   'Community acquired pneumonia, right lower lobe.\n'
                   'Follow up chest x-ray in 6 weeks.')
    assert not values(result, 'imaging_results')
    # Left unclaimed for the model instead of being covered with no field.
    assert not covered(result, 1, 4) and not covered(result, 1, 5)


def test_letterhead_listed_below_the_title_still_sets_the_report_type():
    result = parse('IMG Report\nHunter Diagnostic Radiology\nBuilding B, 300 Vineyard Drive\nFINDINGS\nRight rib fractures 4-7.')
    assert values(result, 'imaging_results') == ['Right rib fractures 4-7.']
    result = parse('Final Report\nHunter Diagnostic Radiology\nFINDINGS\nRight rib fractures 4-7.')
    assert values(result, 'imaging_results') == ['Right rib fractures 4-7.']


def test_a_number_is_never_accepted_as_the_patient_name():
    result = parse('IMAGING REPORT\nPatient Name\n4031 05729 7\nMedicare No.\nDate of Birth\n1981-07-25')
    assert not values(result, 'patient_name')
    assert any(r['candidate']['field'] == 'patient_name' and 'not a person' in r['reason'] for r in result.rejected_candidates)
    assert values(parse('IMAGING REPORT\nPatient Name\nAndrew Foster 2nd'), 'patient_name') == ['Andrew Foster 2nd']


def test_report_type_comes_from_title_or_letterhead():
    assert values(parse('Sydney Advanced Imaging\nVascular Ultrasound Report\nFINDINGS\nNo DVT.'), 'imaging_results') == ['No DVT.']
    assert values(parse('Sydney Advanced Imaging\nFinal Report\nFINDINGS\nNo DVT.'), 'imaging_results') == ['No DVT.']
    assert values(parse('ECG Report\nBlood pressure 120/80 at rest\nFINDINGS\nSinus rhythm.'), 'diagnostic_results') == ['Sinus rhythm.']
