"""A bare street address on the line under a letter's "RE:" line is the patient's address.
All people and addresses are fictional."""
from referral_bot.extraction import baseline
from referral_bot.models import Document, Page

LETTER = '''Cedar Hill Medical Centre
40 Ridge Road, Armidale NSW 2350
Tel: (02) 5550 0161 | Fax: (02) 5550 0162

4 November 2026

Dr Priya Anand
New England Respiratory Clinic

Dear Dr Priya Anand,

RE: Mr Tobias Okonkwo, DOB 02/05/1971
{under}
Mobile: 0491 570 333   Medicare: 2111 22333 4

Thank you for seeing Tobias, aged 55, for assessment of chronic cough.

Yours sincerely,
Dr Miriam Halloran
Cedar Hill Medical Centre
'''


def addresses(under):
    text = LETTER.format(under=under)
    doc = Document(document_id='d', filename='letter.txt', sha256='x', pages=[Page(number=1, text=text)])
    return [(c.value, c.evidence.line) for c in baseline(doc).candidates if c.field == 'patient_address']


def test_address_under_the_subject_line_is_the_patients():
    assert addresses('9 Faulkner Street, Armidale NSW 2350') == [('9 Faulkner Street, Armidale NSW 2350', 13)]


def test_unit_numbers_are_accepted():
    assert addresses('Unit 3, 12-14 Dangar Street, Armidale NSW 2350') == [('Unit 3, 12-14 Dangar Street, Armidale NSW 2350', 13)]
    assert addresses('2/9 Faulkner Street, Armidale NSW 2350') == [('2/9 Faulkner Street, Armidale NSW 2350', 13)]


def test_letterhead_address_is_never_the_patients():
    found = addresses('9 Faulkner Street, Armidale NSW 2350')
    assert all('Ridge Road' not in value for value, _ in found)
    assert addresses('') == []


def test_other_lines_under_the_subject_line_are_not_addresses():
    assert addresses('WorkCover claim: WC-2026-10001') == []
    assert addresses('Interpreter required') == []
    assert addresses('Aged 55, lives with his wife in Armidale') == []
