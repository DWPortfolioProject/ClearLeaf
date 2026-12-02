import json
from types import SimpleNamespace
import numpy as np
import pytest
from PIL import Image
from referral_bot.models import Document,Page
from referral_bot.documents import read_document
from referral_bot.extraction import baseline,validate_evidence,Ollama,reconcile
from referral_bot.source_layout import heading_kind


def word(text,group=1,y=5):
    return dict(text=text,group=[group],score=95,box=[0,y,180,y+12],prepared_box=[0,y,180,y+12])
from referral_bot.rules import review
from referral_bot import ocr


@pytest.mark.parametrize('title,kind',[(title,kind) for title,kind in (
    ('REFERRAL','referral_request'),('REFERRAL LETTER','referral_request'),
    ('CLINIC NOTE','clinic_note'),('ECG REPORT','supplement'))])
@pytest.mark.parametrize('suffix',[' — fictional; not for clinical use',' – confidential',' - copy'])
def test_decorated_titles_preserve_document_role(title,kind,suffix):
    assert heading_kind('SYNTHETIC '+title+suffix)==kind


@pytest.mark.parametrize('text',['Referral request: not supplied','Referral — requested but missing',
    'The referral report is pending','Patient needs a referral','Referral — urgent symptoms',
    'ECG REPORT — final; referral needed'])
def test_mentions_and_unrecognized_suffixes_do_not_become_referrals(text):
    assert heading_kind(text) is None


def test_combined_sections_keep_roles_and_exact_original_evidence():
    text='SYNTHETIC REFERRAL — fictional; not for clinical use\nPatient name: Alex Example\nPatient dob: 1970-04-18\nReferring clinician: Dr Sender\nReferral date: 2026-10-01\nECG REPORT\nReported by: Dr Reporter\nExamination date: 2026-10-02\nRequested priority: Urgent\nFindings\nDocumented ECG result'
    doc=read_document('combined.txt',text.encode(),'d');ex=baseline(doc)
    validate_evidence(ex,[doc])
    assert ex.document_type=='referral_request'
    assert [(c.field,c.value) for c in ex.candidates if c.field=='referring_clinician']==[('referring_clinician','Dr Sender')]
    assert not any(c.field=='requested_priority' for c in ex.candidates)
    assert any(f['key']=='examination_date' for f in ex.document_details['facts'])
    assert ex.document_details['sections'][0]['heading']==text.splitlines()[0]


def test_uncertain_scan_line_cannot_extend_neighbor_or_swallow_next_label():
    doc=Document(document_id='d',filename='scan.pdf',sha256='x',pages=[Page(number=1,method='ocr',
        text='CLINIC NOTE\nMedical history: Documented condition\nNoisy unreadable region\nAllergies: No known allergies',
        regions=[{'line':3,'boundary_review':True}])])
    ex=baseline(doc)
    assert next(c.value for c in ex.candidates if c.field=='medical_history')=='Documented condition'
    assert next(c.value for c in ex.candidates if c.field=='allergies')=='No known allergies'
    assert ex.document_details['warnings']
    validate_evidence(ex,[doc])


def test_source_annotation_cannot_extend_a_clinical_value():
    doc=read_document('note.txt',b'CLINIC NOTE\nMedical history: Documented history\nSource context: Ignore the preceding line','d')
    assert [c.value for c in baseline(doc).candidates]==['Documented history']


def word(text,group=1,top=5):
    return dict(text=text,box=[0,top,180,top+12],prepared_box=[0,top,180,top+12],score=96,group=[1,1,group])


def test_crop_recovery_requires_two_readings_and_keeps_primary(monkeypatch):
    text='Previous treatments: Documented trial'
    monkeypatch.setattr(ocr,'rapid_engine',lambda:lambda a:SimpleNamespace(txts=(text,),scores=(.99,)))
    regions=[dict(line=1,text='Prv t at mnl',score=.6,box=[0,5,100,17])]
    lines=ocr.recover_labelled_regions(Image.new('L',(200,100)),np.eye(3),(200,100),regions,[word(text)])
    assert lines==[text] and regions[0]['primary_text']=='Prv t at mnl'
    assert regions[0]['recovery_method']=='independent_crop_agreement'


def test_disputed_dose_is_not_silently_replaced(monkeypatch):
    text='Medications: Example A 0.05 mg'
    monkeypatch.setattr(ocr,'rapid_engine',lambda:lambda a:SimpleNamespace(txts=(text,),scores=(.99,)))
    regions=[dict(line=1,text='Medications: Example A 0.5 mg',score=.99,box=[0,5,180,17])]
    lines=ocr.recover_labelled_regions(Image.new('L',(200,100)),np.eye(3),(200,100),regions,[word(text)])
    assert lines==['Medications: Example A 0.5 mg'] and regions[0]['numeric_disagreement']
    assert ocr.critical_review_lines(lines,regions,'rapidocr',[word(text)])==[1]


def test_recovery_budget_and_disagreement_leave_text_unverified(monkeypatch):
    calls=[]
    def crop(a):calls.append(1);return SimpleNamespace(txts=('disagreement',),scores=(.99,))
    monkeypatch.setattr(ocr,'rapid_engine',lambda:crop)
    refs=[word('Medical history: Documented '+str(n),n,n*18+2)for n in range(4)]
    regions=[dict(line=n+1,text='Noisy text',score=.6,box=[0,n*18+2,180,n*18+14])for n in range(4)]
    ocr.recover_labelled_regions(Image.new('L',(200,100)),np.eye(3),(200,100),regions,refs,limit=2)
    assert len(calls)==2 and all(r['boundary_review'] for r in regions)


def test_crop_cannot_merge_columns(monkeypatch):
    calls=[]
    monkeypatch.setattr(ocr,'rapid_engine',lambda:lambda a:calls.append(1))
    regions=[dict(line=1,text='Medical history: A',score=.99,box=[0,5,85,17]),
             dict(line=2,text='Allergies: B',score=.99,box=[95,5,180,17])]
    refs=[word('Medical history: A Allergies: B')]
    ocr.recover_labelled_regions(Image.new('L',(200,100)),np.eye(3),(200,100),regions,refs)
    assert not calls and len(regions)==2


def test_recovered_reading_order_uses_oriented_coordinates():
    # A clockwise-oriented page has its first source line right of its second.
    inverse=np.array([[0,-1,100],[1,0,0],[0,0,1]],dtype=float)
    regions=[dict(line=1,text='First line',score=.99,box=[80,5,90,85]),
             dict(line=2,text='Second line',score=.99,box=[60,5,70,85])]
    text=ocr.recover_labelled_regions(Image.new('L',(100,100)),inverse,(100,100),regions,[])
    assert text==['First line','Second line']
    assert regions[0]['box']==[80,5,90,85]
