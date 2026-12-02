"""The shared label file: variations the rules and the layout step recognise. All people are fictional."""
import json
import pytest
from referral_bot.extraction import ALIASES, baseline
from referral_bot.labels import LABEL_FILE, load_labels
from referral_bot.models import Document, Page
from referral_bot.ocr import is_label
from referral_bot.source_layout import heading_kind, key, tidy_person


def values(text):
    result = baseline(Document(document_id='d', filename='t.txt', sha256='x', pages=[Page(number=1, text=text)]))
    return {field: [c.value for c in result.candidates if c.field == field] for field in {c.field for c in result.candidates}}, result


def test_no_label_points_at_two_fields():
    seen = {}
    for field, names in ALIASES.items():
        for name in names:
            assert seen.setdefault(key(name), field) == field, name


def test_a_mistake_in_the_label_file_is_reported(tmp_path):
    bad = json.loads(LABEL_FILE.read_text(encoding='utf-8'))
    bad['fields']['patient_shoe_size'] = ['shoe size']
    path = tmp_path / 'labels.json'; path.write_text(json.dumps(bad), encoding='utf-8')
    with pytest.raises(ValueError, match='unknown field "patient_shoe_size"'):
        load_labels(str(path))


def test_everyday_form_labels_are_read():
    found, result = values('GP REFERRAL\n'
                           'Date of referral: 2026-11-13\n'
                           'Urgency: Routine\n'
                           'PATIENT DETAILS\n'
                           'Patient name: Jane Citizen\n'
                           'DOB: 1960-03-04\n'
                           'Mobile: 0491 570 156\n'
                           'Residential address: 4 Wattle St, Newtown NSW 2042\n'
                           'REFERRING DOCTOR\n'
                           'Name: Dr Alan Brown\n'
                           'Organisation: Parramatta Family Practice\n'
                           'Mobile: 0491 570 157\n'
                           'Practice fax: (02) 5550 0142\n'
                           'REFERRAL DETAILS\n'
                           'Speciality: Cardiology\n'
                           'Service requested: Assessment of chest pain\n'
                           'Presenting problem: Exertional chest tightness for six weeks\n'
                           'Past history: Hypertension\n'
                           'Meds: Perindopril 5 mg daily\n'
                           'Known allergies: Penicillin (rash)\n'
                           'O/E: BP 148/86\n'
                           'Investigations: ECG sinus rhythm')
    assert result.document_type == 'referral_request'
    assert found['patient_phone'] == ['0491 570 156'] and found['referrer_phone'] == ['0491 570 157']
    assert found['patient_address'] == ['4 Wattle St, Newtown NSW 2042']
    assert found['referring_clinician'] == ['Dr Alan Brown'] and found['referring_organization'] == ['Parramatta Family Practice']
    assert found['referrer_fax'] == ['(02) 5550 0142'] and found['requested_priority'] == ['Routine']
    assert found['requested_specialty'] == ['Cardiology'] and found['requested_service'] == ['Assessment of chest pain']
    assert found['presenting_complaint'] == ['Exertional chest tightness for six weeks'] and found['medical_history'] == ['Hypertension']
    assert found['medications'] == ['Perindopril 5 mg daily'] and found['allergies'] == ['Penicillin (rash)']
    assert found['examination_findings'] == ['BP 148/86'] and found['diagnostic_results'] == ['ECG sinus rhythm']


def test_names_lose_what_forms_attach_to_them():
    assert tidy_person('patient_name', 'Ms Harriet Lindqvist, DOB 23/08/1958') == 'Harriet Lindqvist'
    assert tidy_person('patient_name', 'Mei Ling Zhao (F, 76y)') == 'Mei Ling Zhao'
    assert tidy_person('referring_clinician', 'Dr Marcus Feld (Provider 3320914B)') == 'Dr Marcus Feld'
    assert tidy_person('patient_address', '4 Wattle St (rear)') == '4 Wattle St (rear)'
    found, _ = values('Referral Letter\nRE: Ms Harriet Lindqvist, DOB 23/08/1958\nYours sincerely,\nDr Priya Raman')
    assert found['patient_name'] == ['Harriet Lindqvist'] and found['patient_dob'] == ['23/08/1958']
    found, _ = values('SPECIALIST REFERRAL\nPatient: Mei Ling Zhao (F, 76y)\nReferred by: Dr Marcus Feld (Provider 3320914B)')
    assert found['patient_name'] == ['Mei Ling Zhao'] and found['referring_clinician'] == ['Dr Marcus Feld']


@pytest.mark.parametrize('line', ['RE: Ms Bronwyn Castellano, DOB 28/06/1985', 'RE: Mr Tomasz Bielawski, DOB 05/02/1971', 'RE: Jane Citizen, DOB 1960-03-04'])
def test_date_of_birth_from_a_re_line_passes_the_source_check(line):
    from referral_bot.extraction import validate_evidence
    text = 'Referral Letter\n' + line + '\nYours sincerely,\nDr Priya Raman'
    doc = Document(document_id='d', filename='t.txt', sha256='x', pages=[Page(number=1, text=text)])
    result = baseline(doc)
    assert [c.field for c in result.candidates if c.field == 'patient_dob']
    validate_evidence(result, [doc])


def test_fax_referral_is_a_referral_and_layout_step_knows_the_labels():
    assert heading_kind('FAX REFERRAL') == 'referral_request'
    assert all(is_label(text) for text in ('Mobile', 'DOB', 'Urgency', 'Organisation', 'Practice phone', 'Known allergies'))


def test_address_stops_at_a_line_that_opens_with_another_detail():
    found, _ = values('FAX REFERRAL\nPatient name: Jane Citizen\nAddr: 118 Parry Street,\nNewcastle West NSW 2302\nMedicare 5067 43129 3\nPh 0491 570 110')
    assert found['patient_address'] == ['118 Parry Street, Newcastle West NSW 2302']


def test_a_label_word_ending_a_wrapped_sentence_is_not_a_label():
    found, _ = values('REFERRAL REQUEST\nRequested service: Assess the primary care\nexamination.\nPriority: Routine')
    assert found['requested_service'] == ['Assess the primary care examination.']
