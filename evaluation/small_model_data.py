"""Training examples for a small extraction model, captured from the app's own request path.

Fictional referrals are generated in the layouts a clinic receives (letter, sectioned form, fax
cover, e-referral printout, email-style note). The generator places every value, so it knows the
line each fact is on. Each document is then run through the app's real extraction code with a
recording stand-in for the model, which captures the exact instructions and source lines the app
would send today (only the lines the rules could not read). The target answer for each captured
request is the known facts on the lines it shows.

Nothing here reads the held-out test referrals or their answer key.

  python -m evaluation.small_model_data --output work/small-1.7b/data --documents 1500
"""
import argparse
import hashlib
import json
import os
import random
import re
import textwrap
from pathlib import Path

os.environ['REFERRAL_PROMPT'] = 'short'  # the single short set of instructions, for training and for the app
os.environ.setdefault('REFERRAL_RESULTS_DIR', str(Path(__file__).resolve().parent.parent / 'work' / 'small-1.7b' / 'unused-run-results'))

from referral_bot.documents import read_document
from referral_bot.extraction import (CompactExtraction, Ollama, baseline, cross_check)
from referral_bot.models import Candidate, Evidence, Extraction

FIRST_F = ['Harriet', 'Mei', 'Aroha', 'Priya', 'Sofia', 'Ngozi', 'Eleni', 'Brigid', 'Yasmin', 'Carmel', 'Thandiwe', 'Ingrid',
           'Rosa', 'Leilani', 'Fatima', 'Agnes', 'Dorothy', 'Hana', 'Marguerite', 'Siobhan', 'Lucia', 'Anjali', 'Wanjiru', 'Elsie']
FIRST_M = ['Tomasz', 'Wei', 'Tane', 'Desmond', 'Giorgio', 'Arjun', 'Callum', 'Emeka', 'Stavros', 'Hamid', 'Lachlan', 'Viktor',
           'Sione', 'Rafael', 'Declan', 'Kenji', 'Mustafa', 'Bernard', 'Oluwaseun', 'Patrick', 'Dmitri', 'Jarrah', 'Anton', 'Clive']
LAST = ['Okonkwo', 'Papadakis', 'Van der Merwe', 'Tanaka', 'Whitlock', 'Brennan', 'Kaur', 'Moreau', 'Ferreira', 'Ivanov', 'Tuilagi',
        'Abdullah', 'Sorensen', 'McAllen', 'Rossi', 'Chowdhury', 'Walters', 'Jovanovic', 'Nakamura', 'Pereira', 'Lindgren', 'Osei',
        'Fairweather', 'Delacroix', 'Hartigan', 'Mbeki', 'Yildiz', 'Castellanos', 'Prentice', 'Wojcik', 'Ngata', 'Sandoval',
        "O'Rourke", 'Baptiste', 'Kozlov', 'Thackeray', 'Nair', 'Hughes-Lambert', 'Stavridis', 'Whitby']
STREETS = ['Wattle Street', 'Banksia Road', 'Station Parade', 'Ironbark Lane', 'Harbour Crescent', 'Mill Road', 'Kingfisher Court',
           'Bottlebrush Drive', 'Old Coast Road', 'Victoria Avenue', 'Quarry Street', 'Lilly Pilly Close', 'Railway Terrace',
           'Orchard Way', 'Fig Tree Avenue', 'Gallery Place', 'Cedar Grove', 'Merchant Street', 'Paperbark Rise', 'Lakeside Boulevard']
PLACES = [('Marrickville', 'NSW', '2204'), ('Footscray', 'VIC', '3011'), ('Toowong', 'QLD', '4066'), ('Glenelg', 'SA', '5045'),
          ('Fremantle', 'WA', '6160'), ('Sandy Bay', 'TAS', '7005'), ('Belconnen', 'ACT', '2617'), ('Nightcliff', 'NT', '0810'),
          ('Parramatta', 'NSW', '2150'), ('Geelong West', 'VIC', '3218'), ('Cairns North', 'QLD', '4870'), ('Wollongong', 'NSW', '2500'),
          ('Bendigo', 'VIC', '3550'), ('Mount Gambier', 'SA', '5290'), ('Bunbury', 'WA', '6230'), ('Dubbo', 'NSW', '2830')]
PRACTICES = ['Riverbend Medical Centre', 'Eastgate Family Practice', 'Hillcrest General Practice', 'Seaview Medical Group',
             'Market Square Clinic', 'Parkside Family Medicine', 'The Junction Surgery', 'Northbank Health Centre',
             'Wattle Grove Medical Practice', 'Bayside Doctors', 'Old Mill Family Clinic', 'Ridgeway Health', 'Canal Street Medical',
             'Greenfields GP Clinic', 'Lighthouse Family Practice', 'St Brigid Road Surgery']
SPECIALTIES = {
    'Cardiology': (['exertional chest tightness', 'palpitations on climbing stairs', 'a new systolic murmur', 'poorly controlled hypertension',
                    'episodes of presyncope', 'breathlessness on exertion'],
                   ['ECG showed sinus rhythm with occasional ectopics', 'Echocardiogram reported an ejection fraction of 55%',
                    'ECG showed left ventricular hypertrophy by voltage criteria']),
    'Dermatology': (['a changing pigmented lesion on the left shoulder', 'widespread plaque psoriasis', 'severe eczema not controlled with topical steroids',
                     'recurrent hives of unknown cause', 'a non-healing ulcer on the lower leg', 'persistent acne with scarring'],
                    ['Skin swab grew Staphylococcus aureus', 'Punch biopsy showed spongiotic dermatitis']),
    'Gastroenterology': (['iron deficiency anaemia', 'six months of altered bowel habit', 'persistent reflux despite a proton pump inhibitor',
                          'unexplained weight loss of 6 kg', 'intermittent rectal bleeding', 'abnormal liver function tests'],
                         ['Faecal calprotectin was 310 ug/g', 'Abdominal ultrasound showed a mildly fatty liver', 'Coeliac serology was negative']),
    'Neurology': (['recurrent migraine with aura', 'a resting tremor of the right hand', 'two unprovoked seizures', 'numbness in both feet',
                   'worsening memory over the past year', 'episodes of transient visual loss'],
                  ['MRI brain showed scattered white matter hyperintensities', 'Nerve conduction studies were consistent with a sensory neuropathy',
                   'CT head was unremarkable']),
    'Endocrinology': (['poorly controlled type 2 diabetes', 'a thyroid nodule found on ultrasound', 'newly diagnosed hyperthyroidism',
                       'osteoporosis with a recent wrist fracture', 'fatigue with a low morning cortisol', 'raised calcium on routine bloods'],
                      ['HbA1c was 9.4%', 'TSH was 0.02 mIU/L with a free T4 of 31 pmol/L', 'Thyroid ultrasound showed a 2.1 cm solid nodule']),
    'Orthopaedics': (['right knee pain with locking', 'chronic left shoulder pain', 'a suspected scaphoid non-union', 'hip pain limiting walking',
                      'recurrent ankle instability', 'low back pain with left leg sciatica'],
                     ['X-ray of the right knee showed moderate medial compartment osteoarthritis', 'MRI of the lumbar spine showed an L4/5 disc protrusion',
                      'Shoulder ultrasound showed a full-thickness supraspinatus tear']),
    'Nephrology': (['declining kidney function', 'persistent proteinuria', 'recurrent kidney stones', 'resistant hypertension with a raised creatinine',
                    'microscopic haematuria', 'a family history of polycystic kidney disease'],
                   ['eGFR has fallen from 58 to 41 over twelve months', 'Urine albumin to creatinine ratio was 84 mg/mmol',
                    'Renal ultrasound showed normal sized kidneys with no obstruction']),
    'Rheumatology': (['painful swollen small joints of both hands', 'suspected polymyalgia rheumatica', 'recurrent gout despite allopurinol',
                      'inflammatory back pain', 'a positive ANA with joint pain', 'Raynaud phenomenon with finger ulcers'],
                     ['CRP was 46 mg/L and ESR 58 mm/hr', 'Rheumatoid factor was positive at 112 IU/mL', 'Uric acid was 0.52 mmol/L']),
    'Urology': (['lower urinary tract symptoms', 'a raised PSA', 'recurrent urinary tract infections', 'visible haematuria',
                 'a renal cyst found incidentally', 'stress urinary incontinence'],
                ['PSA was 7.8 ug/L, up from 4.1 a year ago', 'Urine culture grew E. coli sensitive to trimethoprim', 'Bladder scan showed a residual of 180 mL']),
    'Respiratory Medicine': (['a chronic cough for three months', 'worsening breathlessness with known COPD', 'suspected obstructive sleep apnoea',
                              'poorly controlled asthma', 'recurrent chest infections', 'a lung nodule on chest X-ray'],
                             ['Spirometry showed an FEV1 of 62% predicted', 'Chest X-ray showed hyperinflated lungs', 'CT chest showed a 7 mm right upper lobe nodule']),
    'Ophthalmology': (['gradual loss of vision in the right eye', 'diabetic eye screening changes', 'raised intraocular pressure', 'recurrent red eye',
                       'new floaters and flashes', 'a droopy left eyelid'],
                      ['Visual acuity was 6/18 right and 6/9 left', 'Retinal photographs showed scattered dot haemorrhages']),
    'Haematology': (['a persistently low platelet count', 'unexplained macrocytosis', 'a raised ferritin', 'recurrent deep vein thrombosis',
                     'enlarged neck lymph nodes', 'a low white cell count'],
                    ['Platelets were 86 x 10^9/L on two occasions', 'Ferritin was 912 ug/L with a transferrin saturation of 58%']),
}
SERVICE_VERBS = ['assessment of', 'review of', 'further investigation of', 'an opinion on', 'ongoing management of', 'evaluation of', 'advice regarding']
MEDICATIONS = ['Perindopril 5 mg daily', 'Atorvastatin 40 mg at night', 'Metformin 1 g twice daily', 'Amlodipine 10 mg daily',
               'Pantoprazole 40 mg daily', 'Sertraline 100 mg daily', 'Salbutamol inhaler 2 puffs as needed', 'Levothyroxine 75 mcg daily',
               'Apixaban 5 mg twice daily', 'Paracetamol 1 g four times daily', 'Metoprolol 50 mg twice daily', 'Empagliflozin 10 mg daily',
               'Tiotropium 18 mcg inhaled daily', 'Allopurinol 300 mg daily', 'Rosuvastatin 10 mg daily', 'Gabapentin 300 mg three times daily',
               'Esomeprazole 20 mg daily', 'Insulin glargine 24 units at night', 'Frusemide 40 mg in the morning', 'Methotrexate 15 mg weekly',
               'Tamsulosin 400 mcg daily', 'Prednisolone 5 mg daily', 'Candesartan 16 mg daily', 'Escitalopram 10 mg daily']
ALLERGENS = [('Penicillin', 'rash'), ('Sulfonamides', 'hives'), ('Codeine', 'nausea and vomiting'), ('Aspirin', 'wheeze'),
             ('Latex', 'contact dermatitis'), ('Cephalexin', 'swelling of the lips'), ('Iodine contrast', 'itch'), ('Morphine', 'confusion'),
             ('Trimethoprim', 'rash'), ('Ibuprofen', 'stomach upset')]
HISTORY = ['hypertension', 'type 2 diabetes', 'asthma', 'hypothyroidism', 'atrial fibrillation', 'osteoarthritis of both knees', 'depression',
           'gastro-oesophageal reflux', 'chronic kidney disease stage 3', 'ischaemic heart disease', 'obstructive sleep apnoea', 'gout',
           'migraine', 'coeliac disease', 'a previous stroke in 2021', 'breast cancer treated in 2017', 'hyperlipidaemia', 'anxiety']
SURGERY = ['an appendicectomy in 1998', 'a left total knee replacement in 2020', 'a laparoscopic cholecystectomy in 2015',
           'a right inguinal hernia repair in 2012', 'two caesarean sections', 'a tonsillectomy in childhood', 'cataract surgery to both eyes in 2022']
EXAM = ['blood pressure was 148/86 mmHg and heart rate 72 bpm and regular', 'weight was 94 kg with a BMI of 31', 'chest was clear with good air entry',
        'there was mild pitting oedema to both ankles', 'abdomen was soft and non-tender with no masses', 'heart sounds were dual with no murmurs',
        'oxygen saturation was 96% on room air', 'there was reduced range of movement with crepitus', 'cranial nerves were intact and gait was normal',
        'temperature was 36.8 and she looked well', 'there was tenderness over the joint line', 'peripheral pulses were present and equal']
LABS = ['haemoglobin was 104 g/L with a ferritin of 9 ug/L', 'creatinine was 132 umol/L with an eGFR of 44', 'HbA1c was 8.1%',
        'full blood count and electrolytes were normal', 'TSH was 6.8 mIU/L', 'LDL cholesterol was 4.2 mmol/L', 'CRP was 22 mg/L',
        'liver function tests showed an ALT of 96 U/L', 'vitamin B12 was low at 118 pmol/L', 'potassium was 5.6 mmol/L']
SOCIAL = ['lives alone and stopped smoking in 2019', 'is a non-smoker and drinks alcohol occasionally', 'smokes ten cigarettes a day',
          'works night shifts as a nurse', 'is retired and cares for a grandchild three days a week', 'drinks about fourteen standard drinks a week',
          'lives with a partner and drives independently', 'has never smoked and does not drink alcohol']
FAMILY = ['father had a myocardial infarction at 58', 'mother has type 2 diabetes', 'sister was diagnosed with breast cancer at 44',
          'brother has coeliac disease', 'mother had a stroke at 71', 'father died of bowel cancer at 66', 'two siblings have psoriasis']
TREATMENTS = ['a six-week course of physiotherapy', 'two courses of oral antibiotics', 'a trial of amitriptyline', 'topical steroid cream for a month',
              'a low FODMAP diet', 'a steroid injection in March', 'simple analgesia and rest', 'an increase in the inhaler dose']
DURATIONS = ['three months', 'about six weeks', 'the past year', 'two weeks', 'several months', 'around eighteen months', 'four days', 'ten weeks']
LANGUAGES = ['Mandarin', 'Farsi', 'Arabic', 'Vietnamese', 'Greek', 'Cantonese', 'Punjabi', 'Samoan', 'Italian', 'Spanish']
OCCUPATIONS = ['retired teacher', 'bus driver', 'bookkeeper', 'farmer', 'university student', 'chef', 'retired engineer', 'childcare worker',
               'electrician', 'pensioner', 'librarian', 'truck driver']
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
NOTICES = ['This document is confidential and intended only for the named recipient.',
           'If you have received this in error please notify the sender and destroy all copies.',
           'Electronically generated. No signature required.', 'Please quote the referral number in all correspondence.',
           'Privacy notice: information is collected in line with the practice privacy policy.',
           'This referral is valid for twelve months from the date of issue.']


def written_date(rng, year_range=(2026, 2026), numeric=None):
    year, month, day = rng.randint(*year_range), rng.randint(1, 12), rng.randint(1, 28)
    style = rng.choice(['long', 'long', 'short', 'slash', 'dot', 'iso']) if numeric is None else ('slash' if numeric else 'long')
    return {'long': f'{day} {MONTHS[month - 1]} {year}', 'short': f'{day} {MONTHS[month - 1][:3]} {year}',
            'slash': f'{day:02d}/{month:02d}/{year}', 'dot': f'{day:02d}.{month:02d}.{year}', 'iso': f'{year}-{month:02d}-{day:02d}'}[style]


class Person:
    def __init__(self, rng):
        self.female = rng.random() < .5
        self.first = rng.choice(FIRST_F if self.female else FIRST_M)
        self.last = rng.choice(LAST)
        self.name = f'{self.first} {self.last}'
        self.title = rng.choice(['Mrs', 'Ms', 'Miss'] if self.female else ['Mr'])
        self.he, self.his, self.him = ('She', 'Her', 'her') if self.female else ('He', 'His', 'him')


class Case:
    """One fictional referral: every value that may appear, before any layout is chosen."""
    def __init__(self, rng):
        r = self.rng = rng
        self.patient = Person(r)
        self.age = r.randint(19, 91)
        self.dob = written_date(r, (2026 - self.age, 2026 - self.age))
        self.occupation = r.choice(OCCUPATIONS)
        place = r.choice(PLACES)
        self.address = f'{r.randint(1, 240)} {r.choice(STREETS)}, {place[0]} {place[1]} {place[2]}'
        self.mobile = f'04{r.randint(10, 99)} {r.randint(100, 999)} {r.randint(100, 999)}'
        self.medicare = f'{r.randint(2000, 6999)} {r.randint(10000, 99999)} {r.randint(1, 9)}'
        self.kin = Person(r)
        self.kin_phone = f'04{r.randint(10, 99)} {r.randint(100, 999)} {r.randint(100, 999)}'
        self.kin_role = r.choice(['daughter', 'mother', 'sister', 'partner', 'neighbour'] if self.kin.female else ['son', 'father', 'brother', 'partner', 'neighbour'])
        doctor, specialist = Person(r), Person(r)
        self.referrer = f'Dr {doctor.name}'
        self.practice = r.choice(PRACTICES)
        area = r.choice(['02', '03', '07', '08'])
        self.practice_phone = f'({area}) 5550 {r.randint(1000, 9999)}'
        self.practice_fax = f'({area}) 5550 {r.randint(1000, 9999)}'
        self.practice_email = f"{r.choice(['reception', 'admin', 'referrals', 'frontdesk'])}@{re.sub(r'[^a-z]', '', self.practice.casefold())[:14]}.example"
        self.practice_address = f'{r.randint(1, 300)} {r.choice(STREETS)}, {r.choice(PLACES)[0]}'
        self.provider = f'{r.randint(100000, 999999)}{r.choice("ABCFHJKLTWXY")}{r.choice("ABFHJKLTWXY")}'
        self.specialty = r.choice(list(SPECIALTIES))
        complaints, results = SPECIALTIES[self.specialty]
        self.complaint = r.choice(complaints)
        self.result = r.choice(results)
        self.service = f'{r.choice(SERVICE_VERBS)} {self.complaint}'
        self.specialist = f'Dr {specialist.name}' if r.random() < .6 else None
        self.clinic = f"{r.choice(['Central', 'Riverside', 'Northern', 'Coastal', 'Metropolitan', 'Highlands', 'Southside', 'Lakes District'])} {self.specialty} {r.choice(['Clinic', 'Service', 'Outpatients', 'Centre'])}"
        self.priority = r.choice(['Routine', 'Routine', 'Urgent', 'Semi-urgent', 'routine', 'urgent'])
        self.referral_date = written_date(r)
        self.duration = r.choice(DURATIONS)
        self.medications = r.sample(MEDICATIONS, r.choice([0, 1, 2, 2, 3, 4]))
        self.allergy = r.choice(ALLERGENS) if r.random() < .6 else None
        self.history = r.sample(HISTORY, r.choice([0, 1, 2, 3]))
        self.surgery = r.choice(SURGERY) if r.random() < .4 else None
        self.exam, self.lab = r.choice(EXAM), r.choice(LABS)
        self.social, self.family = r.choice(SOCIAL), r.choice(FAMILY)
        self.treatment = r.choice(TREATMENTS)
        self.language = r.choice(LANGUAGES) if r.random() < .12 else None


class Builder:
    """A document under construction: paragraphs with the facts each one states."""
    def __init__(self, rng):
        self.rng, self.items = rng, []

    def add(self, text, wrap=True, **facts):
        pairs = []
        for field, value in facts.items():
            for one in (value if isinstance(value, list) else [value]):
                if one is None:
                    continue
                assert ' '.join(one.split()) in ' '.join(text.split()), (field, one, text)
                pairs.append((field.rstrip('_'), one))
        self.items.append((text, pairs, wrap))

    def blank(self):
        self.items.append(('', [], False))

    def render(self):
        """Physical lines, and each fact with the lines its value sits on."""
        width = self.rng.choice([64, 72, 80, 88, 100, 400])
        lines, facts = [], []
        for text, pairs, wrap in self.items:
            physical = textwrap.wrap(text, width, break_on_hyphens=False, break_long_words=False) if wrap and text else [text]
            start = len(lines) + 1
            lines.extend(physical)
            for field, value in pairs:
                value = ' '.join(value.split())
                span = next(((a, b) for size in range(1, len(physical) + 1) for a in range(len(physical) - size + 1)
                             for b in [a + size] if value in ' '.join(physical[a:b])), None)
                assert span, (value, physical)
                facts.append({'field': field, 'value': value, 'line': start + span[0], 'end_line': start + span[1] - 1})
        return lines, facts


def narrative(case, b, include):
    """Free-text sentences. include names the details this document states in sentences."""
    r, p = case.rng, case.patient
    sentences = []

    def say(text, **facts):
        sentences.append((text, facts))

    if 'intro' in include:
        r.choice([
            lambda: say(f'Thank you for seeing {p.title} {p.name}, a {case.age}-year-old {case.occupation}, for {case.service}.',
                        patient_name=p.name, requested_service=case.service),
            lambda: say(f'Could you please see {p.name} for {case.service}?', patient_name=p.name, requested_service=case.service),
            lambda: say(f'I would be grateful for {case.service} in this {case.age}-year-old {case.occupation}.', requested_service=case.service),
            lambda: say(f'I am referring {p.title} {p.name} to you for {case.service}.', patient_name=p.name, requested_service=case.service),
            lambda: say(f'Please see {p.first}, who I have looked after for some years, for {case.service}.', requested_service=case.service),
            lambda: say(f'{p.title} {p.name} (date of birth {case.dob}) needs {case.service}.', patient_name=p.name, patient_dob=case.dob,
                        requested_service=case.service),
        ])()
    if 'dob' in include and not any('patient_dob' in facts for _, facts in sentences):
        r.choice([lambda: say(f'{p.his} date of birth is {case.dob}.', patient_dob=case.dob),
                  lambda: say(f'{p.he} was born on {case.dob}.', patient_dob=case.dob),
                  lambda: say(f'{p.first} ({case.dob}) attended last week.', patient_dob=case.dob)])()
    if 'address' in include:
        r.choice([lambda: say(f'{p.he} lives at {case.address}.', patient_address=case.address),
                  lambda: say(f'{p.his} home address is {case.address}.', patient_address=case.address),
                  lambda: say(f'{p.first} resides at {case.address} with family.', patient_address=case.address),
                  lambda: say(f'Correspondence for the patient should go to {case.address}.', patient_address=case.address)])()
    if 'phone' in include:
        r.choice([lambda: say(f'{p.he} can be contacted on {case.mobile}.', patient_phone=case.mobile),
                  lambda: say(f'The best number for {p.him} is {case.mobile}.', patient_phone=case.mobile),
                  lambda: say(f'{p.his} mobile is {case.mobile}; {p.his.lower()} {case.kin_role} {case.kin.first} is on {case.kin_phone} if needed.',
                              patient_phone=case.mobile),
                  lambda: say(f'{p.first} prefers a call to {case.mobile} in the afternoon.', patient_phone=case.mobile)])()
    if 'kin' in include:
        say(f'{p.his} {case.kin_role}, {case.kin.name}, is next of kin and can be reached on {case.kin_phone}.')
    if 'medicare' in include:
        r.choice([lambda: say(f'{p.his} Medicare number is {case.medicare}.', insurance_member_id=case.medicare),
                  lambda: say(f'Medicare card {case.medicare}, valid to 08/2028.', insurance_member_id=case.medicare)])()
    if 'specialty' in include:
        r.choice([lambda: say(f'I am requesting a {case.specialty} appointment.', requested_specialty=case.specialty),
                  lambda: say(f'{p.he} needs to be seen in {case.specialty}.', requested_specialty=case.specialty),
                  lambda: say(f'This is a referral to {case.specialty} at the {case.clinic}.', requested_specialty=case.specialty, receiving_clinic=case.clinic),
                  lambda: say(f'I think {case.specialty} input would help.', requested_specialty=case.specialty)])()
    if 'priority' in include:
        r.choice([lambda: say(f'I would appreciate a {case.priority.lower()} appointment.', requested_priority=case.priority.lower()),
                  lambda: say(f'Please triage this referral as {case.priority}.', requested_priority=case.priority),
                  lambda: say(f'In my view this is {case.priority.lower()}.', requested_priority=case.priority.lower()),
                  lambda: say(f'{case.priority} review is requested.', requested_priority=case.priority)])()
    if 'referral_date' in include:
        r.choice([lambda: say(f'This referral was written on {case.referral_date}.', referral_date=case.referral_date),
                  lambda: say(f'Referral dated {case.referral_date}.', referral_date=case.referral_date)])()
    if 'referrer' in include:
        r.choice([lambda: say(f'This referral is from {case.referrer} at {case.practice}.', referring_clinician=case.referrer, referring_organization=case.practice),
                  lambda: say(f'I am {case.referrer}, a general practitioner at {case.practice}.', referring_clinician=case.referrer, referring_organization=case.practice)])()
    if 'referrer_contact' in include:
        r.choice([lambda: say(f'You can reach me at the practice on {case.practice_phone} or by email at {case.practice_email}.',
                              referrer_phone=case.practice_phone, referrer_email=case.practice_email),
                  lambda: say(f'Our practice phone is {case.practice_phone} and the fax is {case.practice_fax}.',
                              referrer_phone=case.practice_phone, referrer_fax=case.practice_fax),
                  lambda: say(f'Please fax your reply to the practice on {case.practice_fax}.', referrer_fax=case.practice_fax)])()
    if 'complaint' in include:
        r.choice([lambda: say(f'{p.he} reports {case.duration} of {case.complaint}.', symptom_duration=case.duration, presenting_complaint=case.complaint),
                  lambda: say(f'{p.he} has had {case.complaint} for {case.duration}.', presenting_complaint=case.complaint, symptom_duration=case.duration),
                  lambda: say(f'The main problem is {case.complaint}.', presenting_complaint=case.complaint)])()
    if 'history' in include:
        if case.history:
            listed = ', '.join(case.history[:-1]) + (' and ' if len(case.history) > 1 else '') + case.history[-1]
            r.choice([lambda: say(f'{p.his} past medical history includes {listed}.', medical_history=list(case.history)),
                      lambda: say(f'{p.he} has a background of {listed}.', medical_history=list(case.history))])()
        else:
            say(f'{p.he} has no significant past medical history.', medical_history='no significant past medical history')
        if case.surgery:
            say(f'{p.he} had {case.surgery}.', surgical_history=case.surgery)
    if 'medications' in include:
        if case.medications:
            listed = ', '.join(case.medications[:-1]) + (' and ' if len(case.medications) > 1 else '') + case.medications[-1]
            r.choice([lambda: say(f'{p.he} takes {listed}.', medications=list(case.medications)),
                      lambda: say(f'Regular medicines are {listed}.', medications=list(case.medications))])()
        else:
            r.choice([lambda: say(f'{p.he} takes no regular medications.', medications='no regular medications'),
                      lambda: say('No regular medications.', medications='No regular medications')])()
    if 'allergies' in include:
        if case.allergy:
            value = f'{case.allergy[0]} ({case.allergy[1]})'
            r.choice([lambda: say(f'{p.he} is allergic to {value}.', allergies=value),
                      lambda: say(f'Known allergy: {value}.', allergies=value)])()
        else:
            r.choice([lambda: say(f'{p.he} has no known drug allergies.', allergies='no known drug allergies'),
                      lambda: say('Nil known allergies.', allergies='Nil known allergies')])()
    if 'exam' in include:
        say(f'On examination {case.exam}.', examination_findings=case.exam)
    if 'lab' in include:
        r.choice([lambda: say(f'Recent bloods: {case.lab}.', laboratory_results=case.lab),
                  lambda: say(f'On recent blood tests {case.lab}.', laboratory_results=case.lab)])()
    if 'result' in include:
        field = 'laboratory_results' if re.match(r'(HbA1c|TSH|PSA|CRP|Uric|Faecal|Coeliac|Rheumatoid|Platelets|Ferritin|eGFR|Urine|Skin swab|Punch)', case.result) else \
            'imaging_results' if re.match(r'(X-ray|MRI|CT|Chest X-ray|Abdominal|Renal|Thyroid|Shoulder|Echocardiogram|Retinal)', case.result) else 'diagnostic_results'
        say(f'{case.result}.', **{field: case.result})
    if 'social' in include:
        say(f'{p.he} {case.social}.', social_history=case.social)
    if 'family' in include:
        say(f'{p.his} {case.family}.', family_history=case.family)
    if 'treatment' in include:
        say(f'{p.he} has tried {case.treatment} with little benefit.', previous_treatments=f'{case.treatment} with little benefit')
    if 'language' in include and case.language:
        say(f'{p.he} will need a {case.language} interpreter for the appointment.', interpreter_needed=f'{case.language} interpreter')
    if 'visit' in include:
        say(f'{p.he} was last seen here on {written_date(r)} and will be reviewed again after your appointment.')
    if 'thanks' in include:
        say(r.choice(['Thank you for your help.', 'Many thanks for seeing this patient.', 'I would value your opinion.',
                      'Please do not hesitate to contact me if you need anything further.']))
    return sentences


def paragraphs(b, sentences, rng, single=False):
    """Lay sentences out as paragraphs, keeping each sentence's facts with its text."""
    index = 0
    while index < len(sentences):
        size = 1 if single else rng.choice([1, 2, 2, 3])
        group = sentences[index:index + size]
        facts = {}
        for n, (_, some) in enumerate(group):
            for field, value in some.items():
                facts.setdefault(field, []).extend(value if isinstance(value, list) else [value])
        b.add(' '.join(text for text, _ in group), **facts)
        index += size


CLINICAL = ['complaint', 'history', 'medications', 'allergies', 'exam', 'lab', 'result', 'social', 'family', 'treatment']


def pick(rng, always, sometimes, share=.6):
    return set(always) | {name for name in sometimes if rng.random() < share}


def letter(case, rng):
    b, p = Builder(rng), case.patient
    b.add(case.practice, wrap=False)
    b.add(case.practice_address, wrap=False)
    b.add(f'Ph {case.practice_phone}   Fax {case.practice_fax}', wrap=False)
    if rng.random() < .6: b.add(case.practice_email, wrap=False)
    b.blank()
    if rng.random() < .8: b.add(case.referral_date, wrap=False, referral_date=case.referral_date)
    b.blank()
    if case.specialist: b.add(case.specialist, wrap=False, receiving_clinician=case.specialist)
    b.add(case.clinic, wrap=False, receiving_clinic=case.clinic)
    b.blank()
    b.add(f"Dear {case.specialist.split()[0] + ' ' + case.specialist.split()[-1] if case.specialist else 'Doctor'},", wrap=False)
    b.blank()
    style = rng.random()
    stated = set()
    if style < .5:
        b.add(f'Re: {p.title} {p.name}, DOB {case.dob}', wrap=False, patient_name=p.name, patient_dob=case.dob); stated |= {'dob'}
    elif style < .75:
        b.add(f'RE: {p.name}', wrap=False, patient_name=p.name)
    b.blank()
    include = pick(rng, ['intro'], ['dob', 'address', 'phone', 'medicare', 'specialty', 'priority', 'kin', 'language', 'visit'] + CLINICAL, .55) - stated
    paragraphs(b, narrative(case, b, include), rng)
    b.blank()
    b.add(rng.choice(['Yours sincerely,', 'Kind regards,', 'Yours faithfully,', 'With thanks,']), wrap=False)
    b.blank()
    b.add(case.referrer, wrap=False)
    if rng.random() < .6: b.add(f'Provider No. {case.provider}', wrap=False)
    return b


def form(case, rng):
    b, p = Builder(rng), case.patient
    b.add(rng.choice(['REFERRAL FORM', 'SPECIALIST REFERRAL', 'OUTPATIENT REFERRAL FORM', 'Referral Request']), wrap=False)
    b.blank()
    b.add(rng.choice(['PATIENT DETAILS', 'Patient', 'SECTION 1 - PATIENT']), wrap=False)
    b.add(f"{rng.choice(['Name', 'Patient name', 'Full name'])}: {p.name}", wrap=False, patient_name=p.name)
    b.add(f"{rng.choice(['DOB', 'Date of birth', 'D.O.B.'])}: {case.dob}", wrap=False, patient_dob=case.dob)
    if rng.random() < .7: b.add(f"{rng.choice(['Address', 'Home address'])}: {case.address}", wrap=False, patient_address=case.address)
    if rng.random() < .7: b.add(f"{rng.choice(['Phone', 'Mobile', 'Contact number'])}: {case.mobile}", wrap=False, patient_phone=case.mobile)
    if rng.random() < .6: b.add(f"{rng.choice(['Medicare', 'Medicare no'])}: {case.medicare}", wrap=False, insurance_member_id=case.medicare)
    b.blank()
    b.add(rng.choice(['REFERRING DOCTOR', 'Referrer', 'SECTION 2 - REFERRED BY']), wrap=False)
    b.add(f"{rng.choice(['Name', 'Doctor', 'Referring doctor'])}: {case.referrer}", wrap=False, referring_clinician=case.referrer)
    b.add(f"{rng.choice(['Practice', 'Clinic'])}: {case.practice}", wrap=False, referring_organization=case.practice)
    b.add(f'Phone: {case.practice_phone}', wrap=False, referrer_phone=case.practice_phone)
    b.blank()
    b.add(rng.choice(['REFERRAL DETAILS', 'Request', 'SECTION 3 - REFERRAL']), wrap=False)
    b.add(f"{rng.choice(['Referred to', 'To', 'Clinic'])}: {case.clinic}", wrap=False, receiving_clinic=case.clinic)
    if rng.random() < .6: b.add(f"{rng.choice(['Specialty', 'Specialty requested'])}: {case.specialty}", wrap=False, requested_specialty=case.specialty)
    if rng.random() < .6: b.add(f"{rng.choice(['Date', 'Date of referral', 'Referral date'])}: {case.referral_date}", wrap=False, referral_date=case.referral_date)
    if rng.random() < .5: b.add(f"{rng.choice(['Priority', 'Urgency'])}: {case.priority}", wrap=False, requested_priority=case.priority)
    b.blank()
    b.add(rng.choice(['CLINICAL NOTES', 'Clinical information', 'Reason for referral and history', 'Notes']), wrap=False)
    include = pick(rng, ['intro'], ['address', 'phone', 'specialty', 'priority', 'kin', 'language'] + CLINICAL, .5)
    paragraphs(b, narrative(case, b, include), rng)
    b.blank()
    b.add(rng.choice(NOTICES))
    return b


def fax(case, rng):
    b, p = Builder(rng), case.patient
    b.add(rng.choice(['FACSIMILE', 'FAX COVER SHEET', 'FAX TRANSMISSION']), wrap=False)
    b.blank()
    b.add(f'TO: {case.clinic}', wrap=False, receiving_clinic=case.clinic)
    b.add(f'FROM: {case.referrer}, {case.practice}', wrap=False, referring_clinician=case.referrer, referring_organization=case.practice)
    b.add(f'FAX: {case.practice_fax}   PHONE: {case.practice_phone}', wrap=False, referrer_fax=case.practice_fax, referrer_phone=case.practice_phone)
    b.add(f'DATE: {case.referral_date}   PAGES: {rng.randint(1, 6)}', wrap=False, referral_date=case.referral_date)
    if rng.random() < .7:
        b.add(f'RE: {p.name}  DOB {case.dob}', wrap=False, patient_name=p.name, patient_dob=case.dob)
    b.blank()
    b.add(rng.choice(['MESSAGE', 'Comments', 'Notes']), wrap=False)
    include = pick(rng, ['intro'], ['dob', 'address', 'phone', 'medicare', 'specialty', 'priority', 'kin'] + CLINICAL, .5)
    paragraphs(b, narrative(case, b, include), rng)
    b.blank()
    b.add(rng.choice(NOTICES))
    return b


def printout(case, rng):
    b, p = Builder(rng), case.patient
    b.add(rng.choice(['eReferral', 'ELECTRONIC REFERRAL', 'e-Referral printout']), wrap=False)
    b.add(f'Referral ID: ER-{rng.randint(100000, 999999)}   Printed: {written_date(rng)}', wrap=False)
    b.blank()
    b.add(f'Patient: {p.name}', wrap=False, patient_name=p.name)
    b.add(f'Born: {case.dob}   Sex: {"F" if p.female else "M"}', wrap=False, patient_dob=case.dob)
    if rng.random() < .6: b.add(f'Contact: {case.mobile}', wrap=False, patient_phone=case.mobile)
    b.add(f'Sender: {case.referrer} ({case.practice})', wrap=False, referring_clinician=case.referrer, referring_organization=case.practice)
    b.add(f'Recipient: {case.clinic}', wrap=False, receiving_clinic=case.clinic)
    if rng.random() < .6: b.add(f'Service: {case.specialty}', wrap=False, requested_specialty=case.specialty)
    if rng.random() < .5: b.add(f'Urgency: {case.priority}', wrap=False, requested_priority=case.priority)
    b.blank()
    b.add(rng.choice(['Clinical summary', 'Referral narrative', 'Reason for referral']), wrap=False)
    include = pick(rng, ['intro'], ['address', 'phone', 'medicare', 'specialty', 'priority', 'referral_date', 'language', 'visit'] + CLINICAL, .5)
    paragraphs(b, narrative(case, b, include), rng)
    b.blank()
    b.add(f'Page 1 of {rng.randint(1, 3)}', wrap=False)
    return b


def email(case, rng):
    b, p = Builder(rng), case.patient
    if rng.random() < .8:
        b.add(f'From: {case.referrer} <{case.practice_email}>', wrap=False, referring_clinician=case.referrer, referrer_email=case.practice_email)
        b.add(f'To: {case.clinic} intake', wrap=False, receiving_clinic=case.clinic)
        b.add(f'Sent: {case.referral_date}', wrap=False, referral_date=case.referral_date)
        b.add(f"Subject: {rng.choice(['Referral', 'New referral', 'Patient referral', 'Referral request'])} - {p.name}", wrap=False, patient_name=p.name)
        b.blank()
    b.add(rng.choice(['Hi team,', 'Dear colleagues,', 'Hello,', f"Dear {case.specialist or 'Doctor'},"]), wrap=False)
    b.blank()
    include = pick(rng, ['intro', 'dob'], ['address', 'phone', 'medicare', 'specialty', 'priority', 'referrer', 'referrer_contact', 'kin', 'language', 'thanks'] + CLINICAL, .6)
    paragraphs(b, narrative(case, b, include), rng)
    b.blank()
    b.add(rng.choice(['Thanks,', 'Regards,', 'Cheers,', 'Many thanks,']), wrap=False)
    b.add(case.referrer, wrap=False)
    b.add(case.practice, wrap=False)
    return b


POLICY_REFUSALS = ('This document is not a referral', 'This contact or identifier is not documented as the patient phone')
LAYOUTS = {'letter': letter, 'form': form, 'fax': fax, 'printout': printout, 'email': email}


def generate(rng, number):
    layout = rng.choice(list(LAYOUTS))
    builder = LAYOUTS[layout](Case(rng), rng)
    lines, facts = builder.render()
    return {'id': f'SM-{number:05d}', 'layout': layout, 'lines': lines, 'facts': facts}


class Recorder(Ollama):
    """The app's own client with the model replaced by a stand-in that records each request."""
    def __init__(self):
        super().__init__('recorder', thinking=False)
        self.requests = []

    def complete(self, system, content, schema):
        self.requests.append((system, content))
        return '{"document_type":"referral_request","candidates":[],"incomplete":false}'


def examples_for(record, recorder):
    """One training example per request the app would send for this document."""
    text = '\n'.join(record['lines'])
    doc = read_document(record['id'] + '.txt', text.encode('utf-8'), record['id'])
    if len(doc.pages) != 1 or doc.pages[0].text.splitlines() != record['lines']:
        return [], 'layout_changed_on_reading'
    labelled = baseline(doc)
    covered = {(b['page'], n) for b in labelled.document_details.get('blocks', []) for n in range(b['start'], b['end'] + 1)}
    recorder.requests = []
    try:
        recorder.extract(doc)
    except ValueError as exc:
        return [], 'app_error: ' + str(exc)[:80]
    rows = []
    for index, (system, content) in enumerate(recorder.requests):
        if 'Previous response failed validation' in content:
            continue
        shown = {row['line'] for row in json.loads(content)['source_lines']}
        open_lines = {n for n in shown if (1, n) not in covered}
        wanted, seen = [], set()
        for f in record['facts']:
            if all(n in open_lines for n in range(f['line'], f['end_line'] + 1)) and (f['field'], f['value'], f['line']) not in seen:
                seen.add((f['field'], f['value'], f['line'])); wanted.append(f)
        # Keep only what the app itself would accept from a model for these lines.
        proposal = Extraction(document_type=labelled.document_type, candidates=[
            Candidate(field=f['field'], value=f['value'], evidence=Evidence(document_id=doc.document_id, page=1, line=f['line'],
                      end_line=f['end_line'], quote='\n'.join(record['lines'][f['line'] - 1:f['end_line']]))) for f in wanted])
        import referral_bot.extraction as app
        previous = os.environ.get('REFERRAL_AI_BLANKS_ONLY')
        os.environ['REFERRAL_AI_BLANKS_ONLY'] = '0'  # judge each fact on its own line, not on what the rules filled elsewhere
        try:
            checked = app.cross_check(doc, proposal, labelled, withhold_unsupported=True)
        finally:
            if previous is None: os.environ.pop('REFERRAL_AI_BLANKS_ONLY', None)
            else: os.environ['REFERRAL_AI_BLANKS_ONLY'] = previous
        accepted = {(c.field, ' '.join(c.value.split()), c.evidence.line) for c in checked.candidates}
        # Two refusals are office policy about the document, not a fault in the reading: the rules did not
        # recognise the document as a referral, or a relative is named on the same line as the patient's
        # number. The model is still taught to read those values; the app goes on applying its policy.
        accepted |= {(x['candidate']['field'], ' '.join(x['candidate']['value'].split()), x['candidate']['evidence']['line'])
                     for x in checked.rejected_candidates if x['reason'].startswith(POLICY_REFUSALS)}
        kept = [f for f in wanted if (f['field'], f['value'], f['line']) in accepted]
        answer = {'document_type': 'referral_request',
                  'candidates': [{'field': f['field'], 'value': f['value'], 'line': f['line'],
                                  **({'end_line': f['end_line']} if f['end_line'] != f['line'] else {})}
                                 for f in sorted(kept, key=lambda f: (f['line'], f['field']))],
                  'incomplete': False}
        CompactExtraction.model_validate(answer)
        rows.append({'id': f"{record['id']}-{index}", 'document': record['id'], 'layout': record['layout'],
                     'system': system, 'user': content, 'assistant': json.dumps(answer, ensure_ascii=False, separators=(',', ':')),
                     'facts': len(kept), 'dropped_by_app_checks': len(wanted) - len(kept), 'lines_shown': len(shown)})
    return rows, None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--documents', type=int, default=1500)
    p.add_argument('--seed', type=int, default=20261203)
    p.add_argument('--validation-share', type=float, default=.1)
    p.add_argument('--show', type=int, default=0, help='Print this many documents and their examples instead of writing files.')
    a = p.parse_args()
    rng = random.Random(a.seed)
    recorder = Recorder()
    if a.show:
        for number in range(a.show):
            record = generate(rng, number)
            rows, problem = examples_for(record, recorder)
            print('=' * 100, record['id'], record['layout'], problem or '')
            print('\n'.join(f'{n:3} {line}' for n, line in enumerate(record['lines'], 1)))
            for row in rows:
                print('--- request shows lines', [r['line'] for r in json.loads(row['user'])['source_lines']])
                print('    target', row['assistant'], ' dropped', row['dropped_by_app_checks'])
        return
    if a.output.exists():
        raise SystemExit('Choose a new output folder; existing data is kept.')
    a.output.mkdir(parents=True)
    splits, problems, counts = {'train': [], 'validation': []}, {}, {}
    for number in range(a.documents):
        record = generate(rng, number)
        rows, problem = examples_for(record, recorder)
        if problem:
            problems[problem] = problems.get(problem, 0) + 1
        split = 'validation' if rng.random() < a.validation_share else 'train'
        splits[split].extend(dict(row, split=split) for row in rows)
    for split, rows in splits.items():
        (a.output / f'{split}.jsonl').write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n', encoding='utf-8')
        for row in rows:
            for candidate in json.loads(row['assistant'])['candidates']:
                counts[candidate['field']] = counts.get(candidate['field'], 0) + 1
    manifest = {'seed': a.seed, 'documents': a.documents, 'synthetic_only': True, 'prompt': 'short',
                'system_sha256': hashlib.sha256(recorder.system.encode('utf-8')).hexdigest(),
                'requests': {s: len(rows) for s, rows in splits.items()},
                'requests_with_no_facts': {s: sum(not r['facts'] for r in rows) for s, rows in splits.items()},
                'targets_dropped_by_app_checks': sum(r['dropped_by_app_checks'] for rows in splits.values() for r in rows),
                'documents_skipped': problems, 'facts_by_field': dict(sorted(counts.items(), key=lambda kv: -kv[1])),
                'held_out_test_referrals_read': False}
    (a.output / 'manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf-8')
    print(json.dumps(manifest, indent=1))


if __name__ == '__main__':
    main()
