"""Scanned forms are read row by row with each label beside its value. All people are fictional."""
from referral_bot.extraction import baseline
from referral_bot.models import Document, Page
from referral_bot.ocr import is_label, reading_order


def region(text, left, top, width=300, height=58):
    return {'text': text, 'box': [left, top, left + width, top + height], 'score': .99}


def texts(regions):
    return [r['text'] for r in reading_order(regions)]


def test_tilted_four_column_form_pairs_each_label_with_its_own_value():
    # label | value | label | value, with the right-hand side of the scan sitting higher on the page.
    regions = [region('673539', 1625, 440), region('Andrew Foster', 629, 458), region('Medical Record No.', 1208, 444),
               region('Patient Name', 217, 472), region('4031 05729 7', 1627, 511), region('MedicareNo.', 1208, 522),
               region('Date of Birth', 217, 545), region('25/07/1981 (Age 44)', 635, 534)]
    assert texts(regions) == ['Patient Name', 'Andrew Foster', 'Medical Record No.', '673539',
                              'Date of Birth', '25/07/1981 (Age 44)', 'MedicareNo.', '4031 05729 7']


def test_wrapped_address_stays_with_its_first_line():
    regions = [region('Address', 220, 626), region('84 Sydney Ave, Leichhardt', 635, 601, 490), region('Requesting Clinician', 1213, 596, 380),
               region('Dr S. Williams', 1627, 587), region('NSW 2040', 635, 660, 210), region('Facility', 1208, 672, 150),
               region('Illawarra Coast Hospital', 1631, 660, 440)]
    assert texts(regions) == ['Address', '84 Sydney Ave, Leichhardt', 'NSW 2040', 'Requesting Clinician', 'Dr S. Williams',
                              'Facility', 'Illawarra Coast Hospital']


def test_value_under_an_unknown_label_is_not_pulled_into_the_address():
    regions = [region('Address', 220, 600), region('136 Anzac Tce, Castle Hill', 635, 600, 480),
               region('NSW 2154', 635, 665, 210),
               region('Emergency person', 220, 730), region('Stephen Henderson (Partner)', 635, 730, 520)]
    assert texts(regions) == ['Address', '136 Anzac Tce, Castle Hill', 'NSW 2154', 'Emergency person', 'Stephen Henderson (Partner)']


def test_labels_stacked_over_values_are_paired_downwards():
    regions = [region('Patient Name', 200, 100), region('Date of Birth', 900, 100),
               region('Jane Citizen', 200, 170), region('04/03/1960', 900, 170)]
    assert texts(regions) == ['Patient Name', 'Jane Citizen', 'Date of Birth', '04/03/1960']


def test_plain_paragraphs_keep_their_order_and_nothing_is_lost():
    regions = [region('REFERRAL REQUEST', 200, 100, 600), region('She has had chest pain for three weeks and', 200, 200, 1800),
               region('it is worse on exertion.', 200, 270, 900), region('Kind regards', 200, 400)]
    assert texts(regions) == [r['text'] for r in regions]
    assert texts([region('only one', 10, 10)]) == ['only one']


def test_label_detection():
    assert all(is_label(text) for text in ('Patient Name', 'MedicareNo.', 'Medical Record No.', 'Date of Birth', 'Address', 'Ward:', 'Bed No.'))
    assert not any(is_label(text) for text in ('Andrew Foster', '673539', '84 Sydney Ave, Leichhardt', 'Mr Foster was brought in by ambulance.', 'Routine'))


def test_rules_read_a_correctly_ordered_scan_form():
    lines = ['IMAGING REPORT', 'Patient Name', 'Andrew Foster', 'Medical Record No.', '673539', 'Date of Birth', '25/07/1981 (Age 44)',
             'MedicareNo.', '4031 05729 7', 'Address', '84 Sydney Ave, Leichhardt', 'NSW 2040', 'Requesting Clinician', 'Dr S. Williams']
    result = baseline(Document(document_id='d', filename='scan.pdf', sha256='x', pages=[Page(number=1, text='\n'.join(lines))]))
    values = {c.field: c.value for c in result.candidates}
    assert values['patient_name'] == 'Andrew Foster' and values['patient_local_id'] == '673539'
    assert values['insurance_member_id'] == '4031 05729 7'
    assert values['patient_address'] == '84 Sydney Ave, Leichhardt NSW 2040'
