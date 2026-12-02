"""Lines that pack several details together, and the scan double-check for identity values.
All people and numbers are fictional."""
from referral_bot.extraction import baseline
from referral_bot.models import Document, Page
from referral_bot.ocr import critical_review_lines
from referral_bot.source_layout import packed_parts


def read(text, **page):
    doc = Document(document_id='d', filename='file.txt', sha256='x', pages=[Page(number=1, text=text, **page)])
    result = baseline(doc)
    found = {}
    for c in result.candidates:
        found.setdefault(c.field, []).append(c.value)
    return result, found


FAX = '''FAX REFERRAL
To: Hunter Diabetes and Endocrine Centre (Endocrinology)
From: Dr Helena Voss, Stonebridge General Practice
Ph (02) 5550 0187  Fax (02) 5550 0188
Date: 17.11.2026

Pt: ACHEBE, Desmond   DOB 21.07.1963   Ph 0491 570 110
Addr: 118 Parry Street, Newcastle West NSW 2302
Medicare 5067 43129 3
'''


def test_packed_fax_lines_are_split_into_their_details():
    result, found = read(FAX)
    assert found['patient_name'] == ['ACHEBE, Desmond'] and found['patient_dob'] == ['21.07.1963'] and found['patient_phone'] == ['0491 570 110']
    assert found['referring_clinician'] == ['Dr Helena Voss'] and found['referring_organization'] == ['Stonebridge General Practice']
    assert found['referrer_phone'] == ['(02) 5550 0187'] and found['referrer_fax'] == ['(02) 5550 0188']
    assert found['insurance_member_id'] == ['5067 43129 3'] and found['insurance'] == ['Medicare']
    assert found['referral_date'] == ['17.11.2026']
    assert not result.document_details['warnings']


def test_two_labelled_values_on_one_line_are_no_longer_called_ambiguous():
    text = 'REFERRAL LETTER\nDear Dr Alan Whitcombe,\nRE: Ms Harriet Lindqvist, DOB 23/08/1958\nMobile: 0491 570 156   Medicare: 2953 81746 1\n'
    result, found = read(text)
    assert found['patient_phone'] == ['0491 570 156'] and found['insurance_member_id'] == ['2953 81746 1']
    assert not result.document_details['warnings']


def test_labels_in_one_column_and_values_in_another_are_still_refused():
    result, found = read('REFERRAL\nPatient name:   Date of birth:   Phone:\nJane Citizen   21/07/1963   0491 570 110\n')
    assert 'patient_phone' not in found
    assert any('Ambiguous column reading order' in w['message'] for w in result.document_details['warnings'])


def test_a_phone_and_fax_pair_with_no_owner_is_left_alone():
    # Under the "To:" line it would be the receiving clinic's, so it is never taken as the referrer's.
    _, found = read('FAX REFERRAL\nTo: Hunter Diabetes and Endocrine Centre\nPh (02) 5550 0199  Fax (02) 5550 0198\nPt: ACHEBE, Desmond   DOB 21.07.1963\n')
    assert 'referrer_phone' not in found and 'referrer_fax' not in found
    assert found['patient_name'] == ['ACHEBE, Desmond']


def test_packed_parts_needs_two_labels_each_with_its_own_value():
    assert packed_parts('Pt: ACHEBE, Desmond   DOB 21.07.1963   Ph 0491 570 110') == [
        ('patient_name', 'ACHEBE, Desmond'), ('patient_dob', '21.07.1963'), ('phone', '0491 570 110')]
    assert packed_parts('Ph 0491 570 110') == []
    assert packed_parts('The patient was seen by phone and fax was sent') == []
    assert packed_parts('Pt:   DOB:   Ph:') == []


def scan(lines, references):
    regions = [{'line': n, 'box': [0, n * 20, 200, n * 20 + 10], 'score': 1.0, 'text': t} for n, t in enumerate(lines, 1)]
    seconds = [{'box': [0, n * 20, 200, n * 20 + 10], 'text': t} for n, t in enumerate(references, 1)]
    return critical_review_lines(lines, regions, 'rapidocr', seconds), regions


def test_full_stop_after_no_is_part_of_the_label_so_the_number_under_it_is_checked():
    review, regions = scan(['Medical Record No.', '933103', 'Date of Birth:', '18/07/1958 (Age 67)'],
                           ['Medical Record No.', '933103.', 'Date of Birth:', '—18/07/1958(Age'])
    assert regions[1]['corroborated'] is True and regions[3]['corroborated'] is True
    assert 2 not in review and 4 not in review


def test_a_space_inside_the_second_reading_is_not_a_disagreement_but_a_different_digit_is():
    review, regions = scan(['Date of Birth', '25/03/1946 (Age 80)'], ['Date of Birth', '25/03/1 946 (Age 80)'])
    assert regions[1]['corroborated'] is True and 2 not in review
    review, regions = scan(['Date of Birth', '17/06/1983 (Age 42)'], ['Date of Birth', '17/06/1989 (Age 42).'])
    assert regions[1]['corroborated'] is False and 2 in review


def test_a_decimal_that_continues_is_still_a_different_reading():
    review, regions = scan(['Medical Record No.', '933103'], ['Medical Record No.', '933103.5'])
    assert regions[1]['corroborated'] is False and 2 in review
