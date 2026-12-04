"""Shared labelled-block analysis. Never chooses facts from filenames or model labels."""
import re
from .models import Candidate, Evidence, Extraction, REPEATED_FIELDS

VERSION='source-layout-v9.3-memo-labels-and-value-boundaries'
CHUNK_VERSION='source-blocks-v2-bounded-splitting'
REFERRAL_FIELDS={'referring_clinician','referring_organization','referrer_contact','referrer_phone','referrer_fax','referrer_email','referring_npi','receiving_clinician','receiving_clinic','requested_specialty','requested_service','clinical_question','referral_date','requested_priority'}
META_LABELS={
    'requesting clinician':'requesting_clinician','requesting doctor':'requesting_clinician',
    'reported by':'reporting_clinician','reporting clinician':'reporting_clinician','report author':'reporting_clinician',
    'facility':'facility','provider no':'provider_identifier','provider number':'provider_identifier',
    
    'examination date':'examination_date','study date':'study_date','specimen date':'specimen_date',
    'collection date':'specimen_date','procedure date':'procedure_date','issue date':'issue_date',
    'reference no':'reference_identifier','reference number':'reference_identifier',
    'issued date':'issue_date','report date':'issue_date','publication date':'issue_date',
    'report priority':'report_priority','report status':'status','status':'status','accession no':'accession_identifier',
    'examination':'examination','clinical indication':'clinical_indication',
    'prescriber no':'provider_identifier','signed (electronic)':'prescriber_signature',
    'specimen collected':'specimen_date','specimen received':'specimen_received','specimen type':'specimen_type','lab ref':'reference_identifier',
    # Medical certificates
    'certificate no':'reference_identifier','certificate number':'reference_identifier','date issued':'issue_date',
    'date of examination':'examination_date','occupation':'occupation',
}
MULTILINE={'patient_address','requested_service','clinical_question','patient_expectations','accommodations','presenting_complaint'} | REPEATED_FIELDS
LETTER_SECTIONS={'presenting complaint':('field','presenting_complaint'),
    'relevant history':('field','medical_history'),'examination':('field','examination_findings'),
    'investigations to date':('field','diagnostic_results'),'summary and request':('field','requested_service')}
PRESCRIPTION_SECTIONS={'prescribed medications':('field','medications'),
    'indication':('meta','prescription_indication'),'instructions to pharmacist':('meta','pharmacist_instructions'),
    'instructions to patient':('meta','patient_instructions'),'prescriber':('meta','prescriber')}
ASSESSMENT_SECTIONS={
    'reason for referral':('meta','clinical_indication'),
    'relevant background':('field','medical_history'),
    'assessment findings':('field','examination_findings'),
    'functional communication':('field','examination_findings'),
    'therapy goals':('meta','therapy_goals'),
    'therapy plan':('meta','therapy_plan'),
}
SECTION_HEADERS={'patient details','patient information','demographics','findings','impression','history','medications','allergies','reported by','clinical indication','examination','assessment','plan'}
# Generic labels whose meaning depends on the form section they sit in:
# (field in a patient section or no section, field in a referring-provider section).
CONTEXT_LABELS={
    'name':('patient_name','referring_clinician'),
    'phone':('patient_phone','referrer_phone'),'telephone':('patient_phone','referrer_phone'),
    'phone number':('patient_phone','referrer_phone'),'tel':(None,'referrer_phone'),
    'fax':(None,'referrer_fax'),'email':(None,'referrer_email'),'e-mail':(None,'referrer_email'),
    'address':('patient_address',None),
}
# The shared label file adds section-dependent labels and report-detail labels to the built-in ones.
from .labels import load_labels
CONTEXT_LABELS.update(load_labels()['by_section'])
META_LABELS.update({name: target for name, target in load_labels()['report_details'].items() if name not in META_LABELS})


def tidy_person(field, value):
    """A person's name without what forms attach to it: "Ms Jane Citizen, DOB 1/2/1960" or
    "Dr A Brown (Provider 123)". What remains is still copied from the source line."""
    if field not in ('patient_name', 'referring_clinician', 'receiving_clinician'):
        return value
    name = re.split(r',?\s*\b(?:DOB|D\.O\.B\.?|Date of birth|born)\b', value, maxsplit=1, flags=re.I)[0]
    name = re.sub(r'\s*\([^()]*\)\s*$', '', name).strip(' ,;')
    if field == 'patient_name':
        name = re.sub(r'^(?:Mr|Mrs|Ms|Miss|Master|Mx)\.?\s+(?=\S)', '', name)
    return name if re.search(r'[A-Za-z]{2}', name) else value


# Column headings of a printed prescription table are labels, never medicines.
PRESCRIPTION_TABLE_HEADER=re.compile(r'^(?:(?:Drug\s*/\s*Form\s*/\s*Strength|Dose\s*/\s*Route\s*/\s*Frequency|Quantity|Repeats|PBS)\s*)+',re.I)
# Australian public insurance: the label names the insurer and the value is the member number.
MEDICARE_LABELS={'medicare','medicare no','medicare number','medicare card','medicare card no','medicare card number'}
JOINED_REPORT_HEADING=re.compile(r'\b(ECG|EKG|LABORATORY|PROCEDURE|PATHOLOGY|IMAGING|RADIOLOGY)REPORT\b',re.I)


def clean(value):
    return ' '.join(value.replace('\x7f','').replace('â€¢','').split())


def key(value):
    return re.sub(r'\s+',' ',value.casefold().strip(' .:\t'))


def heading_title(line):
    text=re.sub(r'^SYNTHETIC\s+','',line.strip(),flags=re.I)
    # Only known nonclinical annotations may follow a standalone document title.
    return re.sub(r'\s+[–—-]\s+(?:(?:fictional;\s*)?not for clinical use|confidential|copy)\.?$', '',text,flags=re.I)


REFERRAL_TITLE=re.compile(r'(?:(?:CLINICAL|MEDICAL|GP|GENERAL PRACTITIONER|OUTPATIENT|URGENT|ROUTINE|SPECIALIST|PATIENT|HOSPITAL|EXTERNAL|INTERNAL|NEW|FAX|FAXED|FACSIMILE|ELECTRONIC)\s+){0,2}'
                          r'(?:E-?REFERRAL|REFERRAL(?:\s+(?:REQUEST|LETTER|FORM))?|CONSULTATION REQUEST|REQUEST FOR CONSULTATION)',re.I)
# "Referral to Cardiology": the destination must be capitalised, so a sentence is never a title.
REFERRAL_DESTINATION_TITLE=re.compile(r'(?i:referral\s+(?:to|for))\s+(?:(?:the|of|and|&)\s+|[A-Z][\w&/-]*\s*){1,5}')
PROSE_WORDS=re.compile(r'\b(?:i|we|you|your|she|he|her|his|their|they|my|our|has|have|had|was|were|is|are|be|been|see|in|from|per|as|with|by|on|at|that|which|will|please|thank|thanks)\b',re.I)
# A whole line that is one Australian street address: optional unit, street number, street, suburb, state, postcode.
RE_LINE_ADDRESS=re.compile(r"\s*(?:(?:Unit|Apt|Apartment|Flat|Suite|Level)\s+\w+\s*[,/]?\s*)?\d+[A-Za-z]?(?:\s*[/-]\s*\d+[A-Za-z]?)?\s+[A-Za-z][A-Za-z' .-]+,"
                           r"\s*[A-Za-z][A-Za-z' -]+,?\s+(?:NSW|VIC|QLD|SA|WA|TAS|ACT|NT)\s+\d{4}\s*")
REPORT_TITLE=re.compile(r'\b(?:REPORT|PROCEDURE NOTE)\b',re.I)


def title_like(text):
    """A title is all caps, Title Case, or a short capitalised phrase without sentence words."""
    words=re.findall(r"[A-Za-z][A-Za-z'-]*",text)
    if not words: return False
    if all(word[0].isupper() or word.casefold() in ('and','of','for','the','to','or') for word in words): return True
    first=text.lstrip()[:1]
    return (first.isupper() or first.isdigit()) and not PROSE_WORDS.search(text)


def heading_kind(line):
    text=heading_title(line)
    # Only an explicit annotation may follow a complete heading; prose is not a heading.
    text=re.sub(r'\s+[—–-]\s+(?:fictional;\s*not for clinical use|synthetic training document|not for clinical use)\.?\s*$', '', text, flags=re.I)
    text=JOINED_REPORT_HEADING.sub(r'\1 REPORT',text)
    if key(text) in META_LABELS: return None
    if ':' in text or len(text)>150: return None
    if REFERRAL_TITLE.fullmatch(text) or REFERRAL_DESTINATION_TITLE.fullmatch(text): return 'referral_request'
    if re.fullmatch(r'(?:[\w/-]+\s+){0,3}CLINIC NOTE',text,re.I) and not re.match(r'^(?:the|this|a|an)\b',text,re.I) and title_like(text): return 'clinic_note'
    if re.fullmatch(r'(?:Speech Pathology|Occupational Therapy|Physiotherapy|Neuropsychological) Assessment',text,re.I): return 'supplement'
    # Other hospital and clinic records that commonly arrive with, or instead of, a referral.
    if re.fullmatch(r'(?:ED|Emergency(?: Department)?|Nursing|Triage|Pre-?admission)\s+(?:Assessment|Summary|Notes?)'
                    r'|(?:Nursing\s+)?Admission\s+(?:Checklist|Assessment|Form)|Discharge\s+(?:Summary|Letter)'
                    r'|Operation\s+(?:Report|Note)|Operative\s+(?:Report|Note)|Progress\s+Notes?|Medication\s+Chart',text,re.I): return 'supplement'
    if re.fullmatch(r'Prescription(?:\s*\(PBS\s*/\s*Private\))?',text,re.I): return 'supplement'
    if re.fullmatch(r'(?:Medical|Sick|Fitness(?: for Work)?|Work Capacity|Workers Compensation) Certificate|Certificate of (?:Capacity|Fitness)',text,re.I): return 'supplement'
    if re.fullmatch(r'(?:[\w&/()–—-]+\s+){0,8}(?:REPORT|PROCEDURE NOTE|AUTHORIZATION (?:APPROVAL|LETTER|NOTICE|DETERMINATION)|SUPPLEMENT|ADDENDUM)(?:\s*[-–—(]?\s*(?:FINAL|PRELIMINARY|PROVISIONAL|CORRECTED|AMENDED|WITHDRAWN|CANCELLED)\)?)?',text,re.I) and not re.search(r'^(?:the|this|a|an|patient)\b|\b(?:requires?|needed|pending|attached|requested|not supplied|not available)\b',text,re.I) and title_like(text): return 'supplement'
    return None


def heading_scope(line):
    """Scope set by an all-caps form section heading; None when the line is not one."""
    text=line.strip().rstrip(':').strip()
    if (not text or len(text)>60 or re.search(r'[\d:|=]',text) or not re.search(r'[A-Za-z]{3}',text)
            or text!=text.upper()):
        return None
    if re.search(r'\b(?:REFERRING|REFERRER|PROVIDER|PHYSICIAN|CLINICIAN|SENDER|FROM)\b',text): return 'referrer'
    if re.search(r'\b(?:PATIENT|DEMOGRAPHICS)\b',text): return 'patient_identity'
    return 'unknown'


def section_heading(line):
    """An all-caps heading of two or more words, e.g. "WORKING DIAGNOSIS"; never a clinical value."""
    return bool(re.fullmatch(r"[A-Z][A-Z&/()'.-]*(?:\s+[A-Z&/()'.-]+)+:?",line.strip()))


def context_field(name,scope,kind,letter=False):
    """Field for a generic label in this section; False when the label is not section-dependent here."""
    if kind=='supplement': return False
    if name in CONTEXT_LABELS:
        patient,referrer=CONTEXT_LABELS[name]
        if scope=='referrer': return referrer
        # A bare "Name" is only the patient's name inside a patient section.
        return patient if name!='name' or scope=='patient_identity' else None
    if name=='date' and kind=='referral_request' and not letter and scope not in ('patient_identity','referrer'):
        return 'referral_date'
    return False


def report_field(text):
    text=JOINED_REPORT_HEADING.sub(r'\1 REPORT',text)
    if re.search(r'\b(?:ECG|EKG|ELECTROCARDIOGRAM)\b',text,re.I): return 'diagnostic_results'
    if re.search(r'\b(?:PATHOLOGY|HISTOLOGY)\b',text,re.I): return 'pathology_results'
    if re.search(r'\b(?:LAB|LABORATORY|BLOOD)\b',text,re.I): return 'laboratory_results'
    if re.search(r'\bPROCEDURE\b',text,re.I): return 'procedure_notes'
    if re.search(r'\b(?:IMAGING|IMG|RADIOLOGY|MRI|CT|X-RAY|XRAY|ULTRASOUND|DOPPLER|MAMMOGRAM|MAMMOGRAPHY)\b',text,re.I): return 'imaging_results'
    return None


def evidence(doc,page,start,end):
    return Evidence(document_id=doc.document_id,page=page.number,line=start,end_line=end,
                    quote='\n'.join(page.text.splitlines()[start-1:end]))


SIGN_OFF=re.compile(r'(?:Thanks|Thank you|Many thanks|With (?:many )?thanks|(?:With )?(?:kind|best|warm) regards|Regards|Yours sincerely|Yours faithfully|Yours truly|Sincerely|Cheers)[,.!]?',re.I)
# Words a referrer uses to ask for the patient to be seen. Each needs the asking itself, not just a clinical word.
REQUEST_PHRASE=re.compile(r'\b(?:Could you (?:please )?(?:see|review|assess)|Please (?:see|review|assess)|Thank you for seeing|I am referring|I would be grateful (?:if you could|for)'
                          r'|I would appreciate (?:an?|your)|I am requesting|for your (?:assessment|opinion|review) (?:and|of|regarding)'
                          r'|(?:needs|requires|would benefit from) (?:an? |your |specialist |further |ongoing )?(?:opinion|review|assessment|advice|management|investigation|evaluation)\b|needs to be seen (?:in|by)'
                          r'|This is a referral (?:to|for)|(?:review|appointment|assessment|opinion) is requested)\b',re.I)
REPLY_PHRASE=re.compile(r'\bThank you for (?:referring|your referral|the referral)\b',re.I)
FAMILY_OR_CARER=re.compile(r'\b(?:mother|father|mum|mom|dad|parent|daughter|son|wife|husband|partner|spouse|sister|brother|carer|caregiver|guardian|next of kin|nok)\b',re.I)
SPECIALTIES={'cardiology','dermatology','gastroenterology','neurology','pulmonology','respiratory','respiratory medicine','endocrinology','orthopedics','orthopaedics',
    'nephrology','renal','rheumatology','urology','ophthalmology','oncology','haematology','hematology','gynaecology','gynecology','obstetrics','paediatrics','pediatrics',
    'psychiatry','general surgery','vascular surgery','neurosurgery','ent','immunology','geriatrics','pain medicine','plastic surgery','infectious diseases',
    'renal medicine','general medicine','emergency medicine','colorectal surgery','cardiothoracic surgery','palliative care','rehabilitation medicine'}
# A memo or internal consultation request lists its header as bare words, each on its own line.
MEMO_LABELS={'from':('field','referring_clinician'),'to':('field','receiving_clinician'),'subject':('meta','subject'),'patient (mrn)':('field','patient_name')}
PERSON_TITLE=re.compile(r"^(?:Dr|Doctor|Prof|Professor|A/Prof|Assoc\.? Prof|Mr|Mrs|Ms|Miss|RN|NP)\b\.?\s+[A-Z]")
DIAGNOSIS_LABELS={'working diagnosis','provisional diagnosis','principal diagnosis','primary diagnosis','diagnosis'}
ICD_CODE=re.compile(r'\bICD-?10(?:-[A-Z]{2})?\s*:?\s*([A-Z]\d{2}(?:\.\d{1,4})?)\b')
# Words that mark a short capitalised line as a form label ("Date / Shift", "Reviewing Nurse", "Ward / Bed").
LABEL_NOUNS={'date','time','shift','ward','bed','no','number','ref','reference','id','nurse','clinician','doctor','officer','status','priority',
    'category','mode','type','unit','room','team','signature','kin','gp'}
PRIORITY_IN_REQUEST=re.compile(r'\bfor\s+(?:an?\s+)?(?<!non-)(urgent|semi-urgent|routine)\b',re.I)


# Short labels that fax and cover forms pack several to a line: "Pt: ACHEBE, Desmond   DOB 21.07.1963   Ph 0491 570 110".
PACKED_LABELS={'pt':'patient_name','patient':'patient_name','dob':'patient_dob','d.o.b':'patient_dob','ph':'phone','phone':'phone','mob':'phone',
    'mobile':'phone','tel':'phone','fax':'referrer_fax','medicare':'insurance_member_id','mrn':'patient_local_id','urn':'patient_local_id','email':'email'}
PACKED_START=re.compile(r'(?:^\s*|\s{2,}|\s\|\s)(Pt|Patient|DOB|D\.O\.B|Ph|Phone|Mob|Mobile|Tel|Fax|Medicare|MRN|URN|Email)\b\.?\s*:?\s+(?=\S)',re.I)


def packed_parts(line):
    """The label and value pairs of a line that packs several details together; [] unless the line starts
    with one of the short labels, holds at least two, and every one has its own value straight after it."""
    starts=list(PACKED_START.finditer(line))
    if len(starts)<2 or line[:starts[0].start(1)].strip(): return []
    parts=[]
    for match,following in zip(starts,starts[1:]+[None]):
        value=line[match.end():following.start() if following else len(line)].strip(' |\t')
        if not value or len(value)>70: return []
        parts.append((PACKED_LABELS[match[1].casefold()],value))
    return parts


def unknown_stacked_label(text, following):
    """In a form that puts each label on its own line above its value, a short capitalised line with a
    label word in it, followed by another line, is the next label even when the app does not know it."""
    text=text.strip()
    words=re.findall(r"[A-Za-z]+",text)
    return bool(following.strip() and words and len(words)<=4 and not re.search(r'\d|[.,;:]$',text)
                and all(word[0].isupper() for word in words) and any(word.casefold() in LABEL_NOUNS for word in words))


# A referral says who it is from, what is wanted, and when: two different labels of this kind are two signs.
REFERRAL_LABEL_FIELDS=('referring_clinician','requested_service','requested_specialty','referral_date','requested_priority')


def referral_signs(doc, lookup):
    """Signs, from the contents alone, that a document with no recognised heading is a referral.

    Returns {sign: (description, page, line)}. Two different signs are needed; a reply to a
    referral ("Thank you for referring ...") is never one."""
    signs={}
    for page in doc.pages:
        lines=page.text.splitlines()
        for index,line in enumerate(lines):
            where=(page.number,index+1)
            if REPLY_PHRASE.search(line): return {}
            if page.number==1 and index<8 and re.search(r'\be?-?referral\b',line,re.I) and (re.match(r'^\s*(?:Subject|Re)\s*:',line,re.I) or len(line.split())<=6):
                signs.setdefault('subject',('the word "referral" in its subject or heading line',*where))
            if REQUEST_PHRASE.search(line):
                signs.setdefault('request',('a request to see the patient ("'+REQUEST_PHRASE.search(line)[0]+'")',*where))
            labelled=re.match(r'^\s*([^:|=]{1,60}?)\s*(?:[:|=]|$)',line)
            field=lookup.get(key(labelled[1])) if labelled and line.strip()[:1].isupper() else None
            if field in REFERRAL_LABEL_FIELDS:
                signs.setdefault('label:'+field,('a referral label ("'+labelled[1].strip()+'")',*where))
            if SIGN_OFF.fullmatch(line.strip()) and any(re.match(r'^\s*Dr\.?\s+[A-Z]',text) for text in lines[index+1:index+4]):
                signs.setdefault('signoff',("a doctor's sign-off",*where))
            # A letter to another doctor about a named patient: "Dear Dr ..." followed by a "Re:" line.
            if page.number==1 and re.match(r'^\s*Dear\s+(?:Dr|Doctor|Colleague|Prof|Professor|Sir|Madam)\b',line,re.I) and any(re.match(r'^\s*Re\s*:\s*\S',text,re.I) for text in lines[index+1:index+5]):
                signs.setdefault('letter',('a letter to a doctor about a named patient',*where))
            # A fax cover sent by a doctor: "FROM: Dr ..." with a "TO:" line beside it.
            if page.number==1 and index<12 and re.match(r'^\s*From\s*:\s*Dr\.?\s+[A-Z]',line,re.I) and any(re.match(r'^\s*To\s*:\s*\S',text,re.I) for text in lines[max(0,index-3):index+4]):
                signs.setdefault('cover',('a cover sheet from a doctor',*where))
    return signs


def analyze(doc, legacy, aliases):
    lookup={key(alias):field for field,values in aliases.items() for alias in values}
    lookup.update({'medical record no':'patient_local_id','medical record number':'patient_local_id','mrn':'patient_local_id'})
    blocks=[]; candidates=[]; details=[]; contexts=[]; warnings=[]
    letter=any(key(heading_title(line))=='referral letter' for p in doc.pages for line in p.text.splitlines())
    document_kind='other'; previous_kind='other'; previous_report_field=None; prescription_page=False
    every_line=[line for p in doc.pages for line in p.text.splitlines()]
    email_style=any(re.match(r'^\s*Subject\s*:',line,re.I) for line in every_line[:6])
    # Memo layout: "From" and "To" each alone on a line, with the value on the line beneath.
    memo_style={'from','to'}<={key(line) for line in every_line if line.strip()[:1].isupper()}
    # Sent within one hospital: its letterhead is the sender's, so its name and phone are the referrer's.
    internal=any(re.search(r'\b(?:Memo|Internal Correspondence)\b',line,re.I) for line in every_line[:12])
    lookup.update({name:'active_problems' for name in DIAGNOSIS_LABELS if name not in lookup})
    lookup.setdefault('requested actions','clinical_question')
    # "Background:" is the presenting story when the past history has its own label. Without one it
    # could be either, so it is left for the AI as before.
    if any(lookup.get(key(line.split(':')[0]))=='medical_history' for line in every_line if ':' in line):
        lookup['background']='presenting_complaint'
    # A referral with no recognised heading is recognised from what it says: two different signs are needed.
    signs={} if any(heading_kind(line) for line in every_line) else referral_signs(doc,lookup)
    if len(signs)>=2:
        previous_kind='referral_request'
        first=min(signs.values(),key=lambda item:(item[1],item[2]))
        reason=' and '.join(item[0] for item in signs.values())
        contexts.append({'page':1,'line':1,'kind':'referral_request','heading':'Referral (recognised from its contents)'})
        source=next(p for p in doc.pages if p.number==first[1])
        details.append({'key':'recognised_as_referral','value':reason,'evidence':evidence(doc,source,first[2],first[2]).model_dump()})
        # An untitled letter ("Dear Dr ..." with an "RE:" line) is read the same way as a titled one.
        letter=letter or (any(re.match(r'^\s*Dear\b',line,re.I) for line in every_line) and any(re.match(r'^\s*RE\s*:',line,re.I) for line in every_line))
    for page in doc.pages:
        lines=page.text.splitlines()
        kinds=[heading_kind(line) for line in lines]
        kind=next((v for v in kinds if v),previous_kind)
        first_heading=next((text for text,k in zip(lines,kinds) if k),None)
        heading_index=next((n for n,k in enumerate(kinds) if k),None)
        carried=False
        if heading_index and page.number>1 and previous_kind!='other':
            # Labelled fields above a heading further down the page still belong to the previous
            # document; only a letterhead (no known field labels) belongs to the new one.
            for text in lines[:heading_index]:
                labelled=re.match(r'^\s*([^:|=]{1,90}?)\s*[:|=]\s*\S',text)
                if labelled and key(labelled[1]) in lookup and key(labelled[1]) not in CONTEXT_LABELS:
                    kind=previous_kind;carried=True;break
        if first_heading is not None:
            prescription_page=bool(re.fullmatch(r'Prescription(?:\s*\(PBS\s*/\s*Private\))?',heading_title(first_heading),re.I))
        # The report type comes from the title (or the letterhead above a report title), never from
        # a keyword in the body: "chest x-ray" in a discharge summary does not make it an imaging report.
        if first_heading is None or carried: page_report_field=previous_report_field
        else:
            # Letterhead: short name-like lines next to the title (a scan may list it above or below).
            nearby=lines[max(0,heading_index-5):heading_index]+lines[heading_index+1:heading_index+4]
            letterhead='\n'.join(text for text in nearby if not re.search(r'[\d:|=]',text) and len(text.split())<=8)
            page_report_field=report_field(first_heading) or (report_field(letterhead) if REPORT_TITLE.search(heading_title(first_heading)) else None)
        scope='unknown';index=0;sender_line=None
        def read_packed(line,number,current_kind):
            """Candidates for a packed line, or [] when whose phone number it is cannot be told."""
            parts=packed_parts(line)
            if not parts: return []
            names={name for name,_ in parts}
            patient_line=bool(names & {'patient_name','patient_dob','insurance_member_id','patient_local_id'}) or scope=='patient_identity' and 'referrer_fax' not in names
            # A phone and fax pair belongs to the sender only straight under the sender's own line.
            sender=not patient_line and current_kind=='referral_request' and (scope=='referrer' or sender_line==number-1)
            if not patient_line and not sender: return []
            from .extraction import normalize
            found=[]
            for name,value in parts:
                field={'phone':'patient_phone' if patient_line else 'referrer_phone','email':None if patient_line else 'referrer_email'}.get(name,name)
                if not field or patient_line and field=='referrer_fax': continue
                role='patient_identity' if field.startswith('patient_') else 'referral_request'
                found.append(Candidate(field=field,value=normalize(field,tidy_person(field,clean(value))),evidence=evidence(doc,page,number,number),source_kind=current_kind,source_role=role))
                if field=='insurance_member_id':
                    found.append(Candidate(field='insurance',value='Medicare',evidence=evidence(doc,page,number,number),source_kind=current_kind,source_role=role))
            return found
        def spaced(name):
            # OCR often joins a trailing "No." to its word: "MedicareNo." is the label "Medicare No".
            apart=re.sub(r'(?<=[a-z]{3})no$',' no',name)
            return apart if apart!=name and (apart in MEDICARE_LABELS or apart in META_LABELS or apart in lookup or apart in ('provider no','prescription no')) else name
        def label(line,current_kind):
            name=spaced(key(line))
            # A label standing alone on a line is capitalised; "examination." ending a wrapped sentence is not one.
            if not line.strip()[:1].isupper() and not re.search(r'[:|=]',line): name=''
            if memo_style and current_kind=='referral_request' and name in MEMO_LABELS:return (*MEMO_LABELS[name],'')
            if memo_style and internal and current_kind=='referral_request' and name=='hospital':return ('field','referring_organization','')
            if letter and current_kind=='referral_request' and name in LETTER_SECTIONS:return (*LETTER_SECTIONS[name],'')
            if prescription_page and name in PRESCRIPTION_SECTIONS:return (*PRESCRIPTION_SECTIONS[name],'')
            if letter and current_kind=='referral_request' and name=='re':return ('field','patient_name','')
            if prescription_page and name=='date':return ('meta','issue_date','')
            if name in MEDICARE_LABELS:return ('field','insurance_member_id','')
            if name in ('provider no','prescription no'):return ('meta',{'provider no':'provider_identifier','prescription no':'prescription_identifier'}[name],'')
            if current_kind=='supplement' and name in ASSESSMENT_SECTIONS:return (*ASSESSMENT_SECTIONS[name],'')
            # A report's letterhead phone and address are the facility's until a patient block starts.
            if current_kind=='supplement' and scope!='patient_identity' and name in ('phone','phone number','address'):return ('meta','facility_address' if name=='address' else 'facility_phone','')
            if name in META_LABELS and (current_kind=='supplement' or name.endswith('date')): return ('meta',META_LABELS[name],'')
            contextual=context_field(name,scope,current_kind,letter)
            if contextual is not False: return ('field',contextual,'') if contextual else None
            if name in lookup: return ('field',lookup[name],'')
            match=re.match(r'^\s*([^:|=]{1,90}?)\s*[:|=]\s*(.*)$',line)
            if match:
                name=spaced(key(match[1]));value=match[2]
                # Email-style referral: "To:" is the clinic it is sent to, "Sent:" its date; "Subject:" is kept as a detail.
                if email_style and current_kind=='referral_request' and name in ('to','sent','subject') and value.strip():
                    return ('field','receiving_clinic',value) if name=='to' else ('field','referral_date',value) if name=='sent' else ('meta','subject',value)
                if letter and current_kind=='referral_request' and name in ('imaging','bloods'):return ('field','imaging_results' if name=='imaging' else 'laboratory_results',value)
                # The same two labels inside a hospital record's investigations paragraph, when a result follows.
                if current_kind=='supplement' and name in ('imaging','bloods') and len(value.strip())>=15:return ('field','imaging_results' if name=='imaging' else 'laboratory_results',value)
                # An internal memo's letterhead is the sending hospital's own.
                if internal and current_kind=='referral_request' and scope=='unknown' and page.number==1 and name in ('tel','telephone','phone','fax') and re.search(r'\d{4}',value):
                    return ('field','referrer_fax' if name=='fax' else 'referrer_phone',value)
                if letter and current_kind=='referral_request' and name=='re':return ('field','patient_name',value)
                if name in MEDICARE_LABELS:return ('field','insurance_member_id',value)
                if name in ('provider no','prescription no'):return ('meta',{'provider no':'provider_identifier','prescription no':'prescription_identifier'}[name],value)
                if name in META_LABELS and (current_kind=='supplement' or name.endswith('date')): return ('meta',META_LABELS[name],value)
                if name=='date' and current_kind=='supplement': return ('meta','issue_date',value)
                if current_kind=='supplement' and scope!='patient_identity' and name in ('phone','phone number','address'):return ('meta','facility_address' if name=='address' else 'facility_phone',value)
                if name in ('tel','telephone','fax','email') and current_kind=='supplement': return ('meta','facility_'+('fax' if name=='fax' else 'email' if name=='email' else 'phone'),value)
                contextual=context_field(name,scope,current_kind,letter)
                if contextual is not False: return ('field',contextual,value) if contextual else None
                if name in lookup: return ('field',lookup[name],value)
            return None
        while index<len(lines):
            line=lines[index];number=index+1
            if any(r.get('boundary_review') and r['line']==number for r in page.regions):
                warnings.append({'page':page.number,'line':number,'message':'Uncertain OCR region was kept separate from neighboring values. Inspect the original.'})
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'uncertain_ocr'})
                index+=1;continue
            if (letter and page.number>1 and number==1 and line==doc.pages[0].text.splitlines()[0]
                    or prescription_page and index<5 and (index==0 or re.match(r'^(?:Suite\s+\d|\d+\s)',line)) and not kinds[index]):
                details.append({'key':'facility_header','value':line,'evidence':evidence(doc,page,number,number).model_dump()})
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'document_header'})
                index+=1;continue
            header=re.fullmatch(r'\s*Referral:\s*(.+?)\s*\|\s*DOB:\s*(.+?)\s*\|\s*MRN:\s*([A-Za-z0-9-]+)\s*',line,re.I)
            if letter and page.number>1 and number<=3 and header:
                for field,value in zip(('patient_name','patient_dob','patient_local_id'),header.groups()):
                    candidates.append(Candidate(field=field,value=clean(value),evidence=evidence(doc,page,number,number),source_kind=kind,source_role='patient_identity'))
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'page_identity_header'})
                index+=1;continue
            if letter and kind=='referral_request':
                patient_names={c.value for c in candidates if c.field=='patient_name'}
                subjects=['patient']+[name.split()[0] for name in patient_names] if len(patient_names)==1 else []
                if any(line.casefold().startswith(subject.casefold()+' is aware of the referral') for subject in subjects):
                    end=index+1
                    while end<len(lines) and lines[end].strip() and not re.match(r'Yours (?:sincerely|faithfully)',lines[end],re.I) and not label(lines[end],kind):end+=1
                    passage=clean(' '.join(lines[index:end]));field='patient_expectations' if re.search(r'\b(?:keen to proceed|wants|hopes|expects)\b',passage,re.I) else None
                    if field:
                        # Only the sentences about the patient: "Results have been forwarded. Please do not
                        # hesitate to contact me ..." is the doctor's closing, not what the patient expects.
                        about=[]
                        for sentence_text in re.split(r'(?<=[.!?])\s+',passage):
                            if about and not re.match(r'(?:He|She|They)\b',sentence_text) and not any(sentence_text.casefold().startswith(s.casefold()+' ') for s in subjects): break
                            about.append(sentence_text)
                        passage=' '.join(about)
                    if field:candidates.append(Candidate(field=field,value=passage,evidence=evidence(doc,page,number,end),source_kind=kind,source_role='documented_patient_statement'))
                    else:details.append({'key':'patient_referral_statement','value':passage,'evidence':evidence(doc,page,number,end).model_dump()})
                    blocks.append({'page':page.number,'start':number,'end':end,'field':field,'kind':kind,'role':'documented_patient_statement'})
                    index=end;continue
                re_index=next((n for n,t in enumerate(lines) if key(t)=='re' or re.match(r'^RE\s*:',t,re.I)),None)
                if page.number==1 and re_index is not None and index<re_index and not kinds[index]:
                    from .dates import assess_date
                    category='letter_header';field=None;value=line
                    recipient_block=any(assess_date(t)['status'] in ('resolved','ambiguous') for t in lines[:index])
                    if not recipient_block and re.match(r'^\s*(?:Tel|Phone|Telephone|Fax|E-?mail)\s*:',line,re.I):
                        # The sender's letterhead: its phone, fax and email are the referrer's contact routes.
                        routes={'tel':'referrer_phone','phone':'referrer_phone','telephone':'referrer_phone',
                                'fax':'referrer_fax','email':'referrer_email','e-mail':'referrer_email'}
                        for part in line.split('|'):
                            route=re.match(r'^\s*([A-Za-z-]+)\s*:\s*(.+?)\s*$',part)
                            if route and route[1].casefold() in routes:
                                candidates.append(Candidate(field=routes[route[1].casefold()],value=clean(route[2]),evidence=evidence(doc,page,number,number),
                                                            source_kind=kind,source_role='referral_request'))
                        blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'letter_letterhead_contact'})
                        index+=1;continue
                    # "Consultant, General Surgery" under the addressee names the specialty being referred to.
                    addressee_role=re.fullmatch(r'\s*(?:(?:Senior\s+)?(?:Staff\s+)?Specialist|Consultant|Registrar|Director|Head of Department)\b[^,]*,\s*([A-Z][A-Za-z &/-]+?)\s*',line)
                    if recipient_block and addressee_role:
                        field='requested_specialty';value=addressee_role[1]
                    elif assess_date(line)['status'] in ('resolved','ambiguous'):
                        field='referral_date'
                    elif recipient_block and re.fullmatch(r'Dr\.?\s+[A-Za-z][A-Za-z .\x27-]+',line.strip()):field='receiving_clinician'
                    elif recipient_block and re.search(r'\b(?:Hospital|Department|Clinic)\b',line):field='receiving_clinic'
                    if field:candidates.append(Candidate(field=field,value=clean(value),evidence=evidence(doc,page,number,number),source_kind=kind,source_role='referral_request'))
                    elif line.strip():details.append({'key':category,'value':line,'evidence':evidence(doc,page,number,number).model_dump()})
                    blocks.append({'page':page.number,'start':number,'end':number,'field':field,'kind':kind,'role':category})
                    index+=1;continue
                # "RE: Ms Harriet Lindqvist, DOB 23/08/1958" with a bare street address on the very next line:
                # the address belongs to the patient named in the subject line, not to a letterhead.
                if (page.number==1 and re_index is not None and index==re_index+1 and not kinds[index] and RE_LINE_ADDRESS.fullmatch(line)
                        and any(c.field=='patient_name' and c.evidence.page==page.number and c.evidence.line==number-1 for c in candidates)):
                    candidates.append(Candidate(field='patient_address',value=clean(line),evidence=evidence(doc,page,number,number),source_kind=kind,source_role='patient_identity'))
                    blocks.append({'page':page.number,'start':number,'end':number,'field':'patient_address','kind':kind,'role':'patient_identity'})
                    scope='patient_identity'
                    index+=1;continue
                signature=next((n for n,t in enumerate(lines) if re.fullmatch(r'Yours (?:sincerely|faithfully),?',t.strip(),re.I)),None)
                if signature is not None and index>=signature and not kinds[index]:
                    field=None
                    if re.fullmatch(r'Dr\.?\s+[A-Za-z][A-Za-z .\x27-]+',line.strip()):field='referring_clinician'
                    elif line.strip()==doc.pages[0].text.splitlines()[0].strip():field='referring_organization'
                    if field:candidates.append(Candidate(field=field,value=clean(line),evidence=evidence(doc,page,number,number),source_kind=kind,source_role='referral_request'))
                    elif line.strip():details.append({'key':'letter_signature','value':line,'evidence':evidence(doc,page,number,number).model_dump()})
                    blocks.append({'page':page.number,'start':number,'end':number,'field':field,'kind':kind,'role':'letter_signature'})
                    index+=1;continue
                if re.match(r'^(?:Dear Dr\b|Thank you for seeing\b)',line,re.I):
                    end=index+1
                    if not line.startswith('Dear '):
                        while end<len(lines) and lines[end].strip() and not label(lines[end],kind):end+=1
                    details.append({'key':'referral_introduction','value':clean(' '.join(lines[index:end])),'evidence':evidence(doc,page,number,end).model_dump()})
                    # "... whom I am referring for urgent colorectal surgical assessment" states the priority asked for.
                    asked_priority=PRIORITY_IN_REQUEST.search(clean(' '.join(lines[index:end])))
                    if asked_priority and not any(c.field=='requested_priority' for c in candidates):
                        candidates.append(Candidate(field='requested_priority',value=asked_priority[1],evidence=evidence(doc,page,number,end),source_kind=kind,source_role='referral_request'))
                    blocks.append({'page':page.number,'start':number,'end':end,'field':None,'kind':kind,'role':'letter_introduction'})
                    index=end;continue
            if re.fullmatch(r'Page\s+\d+\s+of\s+\d+',line.strip(),re.I):
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'document_annotation'})
                index+=1;continue
            if re.match(r'^(?:Source context\s*[:|=]|SYNTHETIC(?: TRAINING)? DOCUMENT\b|All patient data is fictional\b|Generated for .* training\b)',line,re.I):
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'document_annotation'})
                index+=1;continue
            if kind=='supplement' and index<8 and re.fullmatch(r'Speech Pathology Australia \(Certified Practising\)',line,re.I):
                details.append({'key':'facility_registration','value':line,'evidence':evidence(doc,page,number,number).model_dump()})
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'report_metadata'})
                index+=1;continue
            if kind=='supplement' and index<5 and re.search(r'\b(?:NSW|VIC|QLD|SA|WA|TAS|ACT|NT)\s+\d{4}\s*$',line) and re.match(r'^\d+\s',line) and any(f['key']=='facility' and f['evidence']['page']==page.number for f in details):
                details.append({'key':'facility_address','value':line,'evidence':evidence(doc,page,number,number).model_dump()})
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'report_facility'})
                index+=1;continue
            page_header=re.fullmatch(r"\s*MRN:\s*([A-Za-z0-9-]+)\s*\|\s*([A-Za-z'-]+),\s*([A-Z](?:[ .]*[A-Z])*\.?)\s*\|\s*[^|]+",line)
            if page.number>1 and number<=3 and page_header:
                uid,surname,initials=page_header.groups()
                names={c.value for c in candidates if c.field=='patient_name' and c.evidence.page<page.number}
                ids={c.value for c in candidates if c.field=='patient_local_id' and c.evidence.page<page.number}
                full=next(iter(names)) if len(names)==1 else ''
                words=re.findall(r"[A-Za-z]+(?:['-][A-Za-z]+)*",full)
                expected=''.join(w[0] for w in words[:-1]).casefold()
                supplied=''.join(re.findall(r'[A-Z]',initials)).casefold()
                corroborated=len(words)>1 and words[-1].casefold()==surname.casefold() and expected.startswith(supplied) and {clean(v).casefold() for v in ids}=={uid.casefold()}
                header_evidence=Evidence(document_id=doc.document_id,page=page.number,line=number,quote=line)
                candidates.append(Candidate(field='patient_local_id',value=uid,evidence=header_evidence,source_kind=kind,source_role='patient_identity'))
                if not corroborated:
                    alias=line.split('|')[1].strip()
                    candidates.append(Candidate(field='patient_name',value=alias,evidence=header_evidence,source_kind=kind,source_role='patient_identity'))
                details.append({'key':'page_header_name','value':line.split('|')[1].strip(),'evidence':header_evidence.model_dump()})
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'page_identity_header'})
                index+=1;continue
            if re.search(r'\S\s{3,}\S',line) and len(re.findall(r'[A-Za-z][A-Za-z ]{1,30}:',line))>1 and '|' not in line:
                # Each short label followed at once by its own value is not ambiguous: read them separately.
                together=read_packed(line,number,kind)
                # "DATE: 24 Jun 2026   PAGES: 5" in a fax or cover sheet header: the date the referral was sent.
                sent=re.match(r'^\s*Date\s*:\s*(\S.*?)\s{2,}(?:(?:No\.?\s+of\s+)?Pages?|Time|Ref(?:erence)?(?:\s+No\.?)?)\s*:',line,re.I)
                if not together and sent and kind=='referral_request' and scope!='patient_identity' and not any(c.field=='referral_date' for c in candidates):
                    from .dates import assess_date
                    if assess_date(sent[1])['status'] in ('resolved','ambiguous'):
                        together=[Candidate(field='referral_date',value=clean(sent[1]),evidence=evidence(doc,page,number,number),source_kind=kind,source_role='referral_request')]
                if together:
                    candidates.extend(together)
                    if any(c.field.startswith('patient_') for c in together): scope='patient_identity'
                    blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'packed_line'})
                    index+=1;continue
                warnings.append({'page':page.number,'line':number,'message':'Ambiguous column reading order. Inspect the original before associating labels and values.'})
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'ambiguous_layout'})
                index+=1;continue
            if kinds[index]:
                kind=kinds[index];scope='unknown'
                prescription_page=bool(re.fullmatch(r'Prescription(?:\s*\(PBS\s*/\s*Private\))?',heading_title(line),re.I))
                if kind=='supplement':
                    page_report_field=report_field(line) or (page_report_field if REPORT_TITLE.search(heading_title(line)) else None)
                    details.append({'key':'title','value':clean(line),'evidence':evidence(doc,page,number,number).model_dump()})
                    statuses=re.findall(r'\b(final|preliminary|provisional|corrected|amended|withdrawn|cancelled)\b',line,re.I)
                    if len(statuses)==1: details.append({'key':'status','value':statuses[0],'evidence':evidence(doc,page,number,number).model_dump()})
                contexts.append({'page':page.number,'line':number,'kind':kind,'heading':clean(line)})
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'document_heading'})
                index+=1;continue
            # Word tables preserve cell boundaries with pipes. Header rows are labels, never values.
            cells=[key(cell) for cell in line.split('|')]
            if len(cells)>1 and all(cell in lookup or cell in META_LABELS for cell in cells):
                next_line=lines[index+1] if index+1<len(lines) else ''
                values=[cell.strip() for cell in next_line.split('|')]
                usable=len(values)==len(cells) and all(values) and not any(key(value) in lookup or key(value) in META_LABELS for value in values)
                consume=bool(next_line.strip()) and not heading_kind(next_line) and not label(next_line,kind)
                end=number+1 if consume else number
                if usable and consume:
                    from .extraction import normalize
                    for name,value in zip(cells,values):
                        field=lookup.get(name)
                        if field and not(kind=='supplement' and field in REFERRAL_FIELDS):
                            role='patient_identity' if field.startswith('patient_') else 'clinical_content' if field in REPEATED_FIELDS else 'referral_request'
                            candidates.append(Candidate(field=field,value=normalize(field,clean(value)),evidence=evidence(doc,page,number,end),source_kind=kind,source_role=role))
                        else:
                            details.append({'key':field or META_LABELS[name],'value':clean(value),'evidence':evidence(doc,page,number,end).model_dump()})
                else:
                    warnings.append({'page':page.number,'line':number,'message':'Table headers and values do not align unambiguously. Inspect the original before associating these values.'})
                blocks.append({'page':page.number,'start':number,'end':end,'field':None,'kind':kind,'role':'labelled_table' if usable and consume else 'ambiguous_layout'})
                index=end;continue
            normalized=key(line)
            # Without a report type from the title, these sections stay unclaimed for the model
            # rather than being covered with no field or filed under a guessed one.
            if normalized in ('findings','impression') and kind=='supplement' and page_report_field:
                scope='unknown'
                start=index+1;end=start
                while end<len(lines) and not heading_kind(lines[end]) and key(lines[end]) not in SECTION_HEADERS and not label(lines[end],kind): end+=1
                values=lines[start:end]
                if values and page_report_field:
                    first=start+1;last=end
                    candidates.append(Candidate(field=page_report_field,value=clean(' '.join(values)),evidence=evidence(doc,page,first,last),source_kind=kind,source_role='clinical_content'))
                blocks.append({'page':page.number,'start':number,'end':max(number,end),'field':page_report_field,'kind':kind,'role':'clinical_content'})
                index=end;continue
            section=heading_scope(line) if kind!='supplement' else None
            following=lines[index+1] if index+1<len(lines) else ''
            if section and (not following.strip() or label(following,kind) or heading_scope(following) or kinds[index+1]):
                scope=section
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'section_heading'})
                index+=1;continue
            parsed=label(line,kind);sentence=False
            declined=re.match(r'^\s*address\s*[:|=]\s*(\S.*)$',line,re.I)
            if not parsed and declined and scope=='referrer':
                # The referrer's own address: recorded as a detail so it can never become the patient's.
                details.append({'key':'referrer_address','value':clean(declined[1]),'evidence':evidence(doc,page,number,number).model_dump()})
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'referrer_detail'})
                index+=1;continue
            if not parsed:
                together=read_packed(line,number,kind)
                # "Medicare 5067 43129 3": the insurer's name followed by nothing but the number.
                alone=re.fullmatch(r'\s*Medicare\s+(?:No\.?\s*)?(\d[\d ]{8,13}\d)\s*',line,re.I)
                if alone and not together:
                    together=[Candidate(field='insurance_member_id',value=clean(alone[1]),evidence=evidence(doc,page,number,number),source_kind=kind,source_role='referral_request'),
                              Candidate(field='insurance',value='Medicare',evidence=evidence(doc,page,number,number),source_kind=kind,source_role='referral_request')]
                # "From: Dr Helena Voss, Stonebridge General Practice": the sender and, after the comma, the practice.
                sender=re.match(r"^\s*(?i:From)\s*:\s*((?:Dr|Doctor|Prof|Professor|A/Prof)\.?\s+[A-Z][A-Za-z .'-]+?)\s*(?:,\s*([A-Z][^,\d@]{2,60}?))?\s*$",line) if kind=='referral_request' else None
                if sender and not together:
                    together=[Candidate(field='referring_clinician',value=clean(sender[1]),evidence=evidence(doc,page,number,number),source_kind=kind,source_role='referral_request')]
                    if sender[2]: together.append(Candidate(field='referring_organization',value=clean(sender[2]),evidence=evidence(doc,page,number,number),source_kind=kind,source_role='referral_request'))
                    sender_line=number
                if together:
                    candidates.extend(together)
                    if any(c.field.startswith('patient_') for c in together): scope='patient_identity'
                    blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'packed_line'})
                    index+=1;continue
                if normalized in ('patient details','patient information','demographics'): scope='patient_identity'
                if re.match(r'^\s*(?:(?:Staff Specialist|Consultant)\s*,|Senior Speech Pathologist\s*$)',line,re.I) and kind=='supplement':
                    details.append({'key':'reporting_role','value':clean(line),'evidence':evidence(doc,page,number,number).model_dump()})
                    blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'report_metadata'})
                # Narrative roles have the same boundaries as explicit labels.
                narrative=re.match(r'^\s*(?:The\s+)?(.+?)\s+(?:is recorded as|is|are|states|says)\s+(.+?)\s*[.]?\s*$',line,re.I)
                # A one-word subject ("Patient is ...", "Medications are ...") is ordinary prose, not a label.
                if narrative and key(narrative[1]) in lookup and (' ' in key(narrative[1]) or re.search(r'\sis recorded as\s',line,re.I)):
                    # A sentence is complete on its own line: the sentences after it are separate facts.
                    parsed=('field',lookup[key(narrative[1])],narrative[2]);sentence=True
                else:
                    if kind=='supplement' and index<5 and re.search(r'\b(?:hospital|clinic|diagnostic service|medical centre)\b',line,re.I):
                        details.append({'key':'facility','value':clean(line),'evidence':evidence(doc,page,number,number).model_dump()})
                        blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'report_facility'})
                    index+=1;continue
            category,field,value=parsed
            if category=='meta' and field=='facility': scope='report_facility'
            if category=='field' and field=='patient_address' and kind=='supplement' and scope=='report_facility':
                category='meta';field='facility_address'
            if category=='field' and field.startswith('patient_'): scope='patient_identity'
            if category=='field' and field in ('referring_clinician','referring_organization') and kind!='supplement': scope='referrer'
            role='patient_identity' if field.startswith('patient_') else 'clinical_content' if field in REPEATED_FIELDS else 'referral_request'
            if category=='meta': role='report_metadata'
            start=number;end=number
            memo_label=key(line) if memo_style and kind=='referral_request' and key(line) in MEMO_LABELS else None
            # "Working diagnosis: ..." inside a paragraph is one statement; the sentences after it are not part of it.
            diagnosis_label=category=='field' and field=='active_problems' and key(re.split(r'[:|=]',line)[0]) in DIAGNOSIS_LABELS
            if value and diagnosis_label: sentence=True
            stacked=not value
            if not value:
                next_index=index+1
                # A memo's subject may itself read like a title ("Specialist consultation request").
                titled_subject=memo_label=='subject' and next_index<len(lines) and bool(kinds[next_index])
                if next_index<len(lines) and lines[next_index].strip() and not label(lines[next_index],kind) and (not kinds[next_index] or titled_subject) and key(lines[next_index]) not in SECTION_HEADERS:
                    value=lines[next_index];start=next_index+1;end=start
                    if titled_subject:
                        contexts.append({'page':page.number,'line':start,'kind':kinds[next_index],'heading':clean(value)})
            if memo_label=='patient (mrn)' and value and end<len(lines):
                # "Patient (MRN)" / "Joanne Citizen" / "(959704)": the bracketed line is the record number.
                record=re.fullmatch(r'\s*\(\s*([A-Za-z0-9-]{3,})\s*\)\s*',lines[end])
                if record:
                    candidates.append(Candidate(field='patient_local_id',value=record[1],evidence=evidence(doc,page,end+1,end+1),source_kind=kind,source_role='patient_identity'))
                    end+=1
            if memo_label in ('from','to') and value:
                # "Dr Mohammed Kapoor, Consultant, Renal Medicine": the person, then their role and specialty.
                parts=[part.strip() for part in clean(value).split(',')]
                if not PERSON_TITLE.match(parts[0]):
                    field='referring_organization' if memo_label=='from' else 'receiving_clinic'
                else:
                    if memo_label=='to' and len(parts)>1 and parts[-1].casefold() in SPECIALTIES:
                        candidates.append(Candidate(field='requested_specialty',value=parts[-1],evidence=evidence(doc,page,start,end),source_kind=kind,source_role='referral_request'))
                    value=parts[0]
            # In a hospital record that is not a test report, "EXAMINATION" heads the examination findings;
            # on a test report it names the test ("12-lead Electrocardiogram") and stays a report detail.
            if category=='meta' and field=='examination' and kind=='supplement' and not page_report_field and len(value.split())>=6 and re.search(r'[.;]',value):
                category='field';field='examination_findings';role='clinical_content'
            if value and not sentence and (field in MULTILINE or category=='meta' and field in ('facility','clinical_indication','therapy_goals','therapy_plan','prescription_indication','pharmacist_instructions','patient_instructions','prescriber') or memo_label=='subject'):
                while end<len(lines):
                    continuation=lines[end]
                    # The next label of a stacked form ends the value, even a label the app does not know.
                    if stacked and unknown_stacked_label(continuation,lines[end+1] if end+1<len(lines) else ''): break
                    # So does a heading that opens the sender's or the patient's own section ("SENDER").
                    if heading_scope(continuation) in ('referrer','patient_identity'): break
                    # "Chloe is aware of the referral ..." closes a letter; it is not part of the request list above it.
                    if letter and re.match(r"\s*(?:The patient|[A-Z][A-Za-z'-]+) is aware of the referral\b",continuation): break
                    # A diagnosis under its heading runs on only as a numbered list or a wrapped line; anything
                    # else ("Tissue specimen", "COMMENT", "RECOMMENDATIONS") is the next part of the report.
                    if diagnosis_label and not re.match(r'\s*(?:\d+\s*[.)]|[a-z(])',continuation): break
                    uncertain=any(r.get('boundary_review') and r['line']==end+1 for r in page.regions)
                    if uncertain:
                        warnings.append({'page':page.number,'line':end+1,'message':'Uncertain OCR boundary after '+field.replace('_',' ')+'. Inspect the original; neighboring text was not appended.'})
                        break
                    if not continuation.strip() or label(continuation,kind) or heading_kind(continuation) or (continuation.strip()==continuation.strip().upper() and key(continuation) in SECTION_HEADERS) or re.match(r'^(?:Staff Specialist|Consultant)\s*,',continuation,re.I): break
                    # A letter's sign-off ends the request paragraph; the signature below it is the referrer.
                    if re.match(r'^\s*(?:Yours (?:sincerely|faithfully)|Kind regards|Regards|Sincerely)\b',continuation,re.I): break
                    # An all-caps section heading ("ED PRESENTATION DETAILS") starts a new section.
                    if section_heading(continuation): break
                    # A line that opens with another detail's label ("Medicare 5067 43129 3", "Ph 0491 ...") is that detail.
                    if re.match(r'^\s*(?:Medicare|DOB|D\.O\.B\.?|Ph|Phone|Mobile|Mob|Tel|Fax|Email|NOK|MRN|URN)\b[ .:]+\S',continuation,re.I): break
                    # So does another form label the parser does not know, e.g. "Admission No." from a merged column.
                    if re.fullmatch(r"[A-Z][A-Za-z /.()-]{1,30}?\s*(?:No\.?|Number|ID|:)",continuation.strip()): break
                    if re.match(r'^\s*[A-Za-z][A-Za-z /()_-]{1,65}:',continuation) and not (letter and field=='requested_service' and re.match(r'^I would be grateful if you could assess and consider:',continuation)): break
                    value+=' '+continuation;end+=1
            end=max(end,number)
            if value and prescription_page and field=='medications':
                value=PRESCRIPTION_TABLE_HEADER.sub('',clean(value))
            if not value:
                blocks.append({'page':page.number,'start':number,'end':number,'field':None,'kind':kind,'role':'empty_label'})
            if value:
                # Compound contact lines remain separate facts with the same original source line.
                names=sorted(set(lookup)|set(META_LABELS)|{'fax','tel','telephone','email'},key=len,reverse=True)
                portions=re.split(r'\s*[|;]\s*(?=(?:'+ '|'.join(re.escape(name) for name in names)+r')\s*:)',value,flags=re.I)
                value=portions[0]
                for tail in portions[1:]:
                    matched=label(tail,kind)
                    if matched:
                        tail_category,tail_field,tail_value=matched
                        if tail_category=='field' and not(kind=='supplement' and tail_field in REFERRAL_FIELDS):
                            from .extraction import normalize
                            candidates.append(Candidate(field=tail_field,value=normalize(tail_field,clean(tail_value)),evidence=evidence(doc,page,start,end),source_kind=kind,source_role='patient_identity' if tail_field.startswith('patient_') else 'clinical_content' if tail_field in REPEATED_FIELDS else 'referral_request'))
                        else: details.append({'key':tail_field,'value':clean(tail_value),'evidence':evidence(doc,page,start,end).model_dump()})
                if kind=='supplement' and category=='field' and field in REFERRAL_FIELDS:
                    category='meta';role='report_metadata'
                blocks.append({'page':page.number,'start':number,'end':end,'field':field if category=='field' else None,'kind':kind,'role':role})
                if clean(value).casefold().strip('[] .') not in {'not supplied','not provided','unknown','not documented','n/a','missing'}:
                    if category=='field':
                        from .extraction import normalize
                        birth=re.search(r'\b(?:DOB|D\.O\.B\.?|Date of birth)\b\s*:?\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2} [A-Za-z]{3,9} \d{4})',value,re.I) if field=='patient_name' else None
                        if birth:
                            # "RE: Ms Jane Citizen, DOB 23/08/1958" states both on one line.
                            candidates.append(Candidate(field='patient_dob',value=birth[1],evidence=evidence(doc,page,start,end),source_kind=kind,source_role=role))
                        record=re.search(r'\(\s*(?:MRN|URN|UR)\b\s*:?\s*([A-Za-z0-9-]{3,})',value,re.I) if field=='patient_name' else None
                        if record:
                            # "Joanne Citizen (MRN: 959704)" states the record number with the name.
                            candidates.append(Candidate(field='patient_local_id',value=record[1],evidence=evidence(doc,page,start,end),source_kind=kind,source_role=role))
                        code=ICD_CODE.search(value) if field=='active_problems' else None
                        if code:
                            candidates.append(Candidate(field='diagnosis_codes',value=code[1],evidence=evidence(doc,page,start,end),source_kind=kind,source_role=role))
                        value=tidy_person(field,clean(value))
                        candidates.append(Candidate(field=field,value=normalize(field,clean(value)),evidence=evidence(doc,page,start,end),source_kind=kind,source_role=role))
                        if field=='insurance_member_id' and re.match(r'\s*medicare\b',line,re.I):
                            # The label itself names the insurer: an Australian Medicare number is the patient's coverage.
                            candidates.append(Candidate(field='insurance',value='Medicare',evidence=evidence(doc,page,number,number),source_kind=kind,source_role=role))
                    else:
                        details.append({'key':field,'value':clean(value),'evidence':evidence(doc,page,start,end).model_dump()})
                        # "Subject: Referral - Jane Citizen - Dermatology": a part that is exactly a specialty is the one requested.
                        for part in (re.split(r'\s+[-–—|]\s+',clean(value)) if field=='subject' else ()):
                            if part.casefold() in SPECIALTIES:
                                candidates.append(Candidate(field='requested_specialty',value=part,evidence=evidence(doc,page,start,end),source_kind=kind,source_role='referral_request'))
                        # "Subject: Specialist consultation request — Benign palpitations" states what is asked and why.
                        if field=='subject' and kind=='referral_request' and re.search(r'\b(?:consultation|referral|review|assessment)\s+request\s*[-–—:]\s*\S',clean(value),re.I):
                            candidates.append(Candidate(field='requested_service',value=clean(value),evidence=evidence(doc,page,start,end),source_kind=kind,source_role='referral_request'))
            index=end
        previous_kind=kind
        previous_report_field=page_report_field
    taken=lambda page_number,number: any(b['page']==page_number and b['start']<=number<=b['end'] for b in blocks)
    for page in doc.pages:
        lines=page.text.splitlines()
        page_kind=kind_at({'sections':contexts},page.number,len(lines),'other')
        # The sign-off of a note or email: the doctor, then the practice and its contact lines.
        sign=next((n for n,text in enumerate(lines) if SIGN_OFF.fullmatch(text.strip())),None)
        if sign is not None and page_kind=='referral_request' and not letter:
            doctor=practice=False
            for index in range(sign+1,min(len(lines),sign+7)):
                text=lines[index].strip();number=index+1;found=[]
                if not text or taken(page.number,number): break
                # A section heading under the signature ("REQUESTED ACTIONS") is never the practice's name.
                if text.rstrip(':')==text.rstrip(':').upper() and not re.search(r'\d',text) and len(text)>3: break
                if not doctor and re.fullmatch(r"Dr\.?\s+[A-Za-z][A-Za-z .'-]+(?:,\s*[A-Za-z .()-]+)?",text):
                    found.append(('referring_clinician',re.split(r',',text)[0]));doctor=True
                elif re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',text): found.append(('referrer_email',text))
                elif re.search(r'\d{4}',text):
                    for route in re.finditer(r'\b(Ph|Phone|Tel|Telephone|T|Fax|F)\b[:.]?\s*(\(?\+?\d[\d ()-]{6,}\d)',text,re.I):
                        found.append(('referrer_fax' if route[1].casefold().startswith('f') else 'referrer_phone',route[2].strip()))
                elif doctor and not practice and len(text.split())<=7 and not re.search(r'\d',text):
                    found.append(('referring_organization',text));practice=True
                if not found: break
                for field,value in found:
                    candidates.append(Candidate(field=field,value=clean(value),evidence=evidence(doc,page,number,number),source_kind=page_kind,source_role='referral_request'))
                blocks.append({'page':page.number,'start':number,'end':number,'field':found[0][0],'kind':page_kind,'role':'sign_off'})
        # "Could you please see Jane Citizen (DOB ...) for review of severe eczema." states the reason for
        # referral: the words after "for", to the end of the sentence. No block is made, so the AI still
        # reads the patient's details from the same lines.
        if page_kind=='referral_request' and not any(c.field=='requested_service' for c in candidates):
            for index,text in enumerate(lines):
                opener=re.search(r'\b(?:Could you (?:please )?see|Please see|Thank you for seeing)\b',text,re.I)
                if not opener: continue
                span=[text]+[t for t in lines[index+1:index+4]]
                if '' in [t.strip() for t in span]: span=span[:[t.strip() for t in span].index('')]
                joined=' '.join(span)
                asked=re.search(r'\b(?:Could you (?:please )?see|Please see|Thank you for seeing)\s+.{2,90}?\s+for\s+(?:an?\s+|the\s+)?(.{8,400}?)\.(?:\s|$)',joined,re.I)
                if asked:
                    reach=0;end=index
                    for offset,part in enumerate(span):
                        reach+=len(part)+1
                        if reach>=asked.end(1): end=index+offset;break
                    candidates.append(Candidate(field='requested_service',value=clean(asked[1]),evidence=evidence(doc,page,index+1,end+1),source_kind=page_kind,source_role='referral_request'))
                break
        # "I am writing regarding Joanne Citizen (MRN 959704, DOB 23/10/1962)": details in brackets straight
        # after the name the rules already read belong to that patient. No block is made.
        for name in {c.value for c in candidates if c.field=='patient_name' and len(c.value.split())>=2}:
            for index,text in enumerate(lines):
                bracket=re.search(re.escape(name)+r'\s*\(([^()]{5,80})\)',text)
                if not bracket or taken(page.number,index+1): continue
                found=[('patient_local_id',re.search(r'\b(?:MRN|URN|UR)\b\s*:?\s*([A-Za-z0-9-]{3,})',bracket[1],re.I)),
                       ('patient_dob',re.search(r'\b(?:DOB|D\.O\.B\.?|Date of birth|born)\b\s*:?\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2} [A-Za-z]{3,9} \d{4})',bracket[1],re.I))]
                for field,match in found:
                    if match and not any(c.field==field and c.value==match[1] and c.evidence.page==page.number and c.evidence.line==index+1 for c in candidates):
                        candidates.append(Candidate(field=field,value=match[1],evidence=evidence(doc,page,index+1,index+1),source_kind=page_kind,source_role='patient_identity'))
        # A fax or form addressed "To: Hunter Endocrine Centre (Endocrinology)" names the specialty in brackets.
        if page_kind=='referral_request' and not any(c.field=='requested_specialty' for c in candidates):
            for index,text in enumerate(lines[:12]):
                addressed=re.match(r'^\s*(?:To|Attention|Attn|Referred to)\s*:\s*.*\(([^()]{3,40})\)\s*$',text,re.I)
                if addressed and addressed[1].strip().casefold() in SPECIALTIES:
                    candidates.append(Candidate(field='requested_specialty',value=addressed[1].strip(),evidence=evidence(doc,page,index+1,index+1),source_kind=page_kind,source_role='referral_request'))
                    break
        # "Best contact is Naomi Citizen (mother) on 0491 ..." gives the number to reach the patient on,
        # and whose it is. No block is made, so the rest of these lines are still read normally.
        for index,text in enumerate(lines):
            joined=text+(' '+lines[index+1] if index+1<len(lines) else '')
            contact=re.search(r'\b(?:Best contact(?: number)?|Contact)\s+(?:is|:)\s*([A-Z][^.\d:]*?)\s+on\s+(\+?\(?\d[\d ()-]{7,}\d)',joined) \
                or re.search(r'\b(?:He|She|They|The patient)\s+can be (?:reached|contacted)\s+on\s+()(\+?\(?\d[\d ()-]{7,}\d)',joined)
            if contact and contact.start()<len(text) and not re.search(r'\b(?:Dr|Doctor|practice|surgery|clinic|reception)\b',contact[1],re.I):
                end=index+1 if contact[2] in text else index+2
                source=evidence(doc,page,index+1,end)
                candidates.append(Candidate(field='patient_phone',value=clean(contact[2]),evidence=source,source_kind=page_kind,source_role='patient_identity'))
                if contact[1]: details.append({'key':'patient_contact_person','value':clean(contact[1]),'evidence':source.model_dump()})
    # "Dr A. Fraser" in a memo's summary table and "Dr Anish Fraser" in its header are one doctor: the
    # fuller name is kept, and the short form is recorded as a detail instead of a second, conflicting value.
    for field in ('referring_clinician','receiving_clinician'):
        full=[c.value for c in candidates if c.field==field and not re.fullmatch(r"\S+\.?\s+[A-Z]\.?\s+[A-Za-z'-]+",c.value)]
        for c in [c for c in candidates if c.field==field]:
            short=re.fullmatch(r"(\S+)\.?\s+([A-Z])\.?\s+([A-Za-z'-]+)",c.value)
            if short and any(re.fullmatch(re.escape(short[1])+r"\.?\s+"+short[2]+r"[a-z][A-Za-z'-]*(?:\s+[A-Za-z'.-]+)*\s+"+re.escape(short[3]),name,re.I) for name in full):
                candidates.remove(c)
                details.append({'key':field+'_short_form','value':c.value,'evidence':c.evidence.model_dump()})
    for c in legacy.candidates:
        if any(b['page']==c.evidence.page and b['start']<=c.evidence.line<=b['end'] for b in blocks): continue
        # Section-dependent labels were already decided above with their section; the older pass has none.
        generic=re.match(r'^\s*([^:|=]+?)\s*[:|=]',c.evidence.quote)
        if generic and key(generic[1]) in CONTEXT_LABELS: continue
        c.source_kind=kind_at({'sections':contexts},c.evidence.page,c.evidence.line,'other')
        candidates.append(c)
    # A labelled accommodations block may explicitly document interpreter need.
    for candidate in list(candidates):
        if candidate.field!='accommodations':continue
        if re.search(r'\b(?:mother|father|sister|brother|daughter|son|wife|husband|spouse|partner|carer|caregiver|family|relative|clinician|doctor|referrer|staff|hypothetical|if|may|might|could|would|should)\b',candidate.value,re.I):continue
        if any(re.match(r'(?:(?:no\s+)?interpreter\s+(?:(?:is|was)\s+)?(?:(?:not|no longer)\s+)?(?:needed|required|requested)\b|(?:patient\s+)?(?:needs|requires|requests)\s+(?:an?\s+)?interpreter\b)',clause,re.I) for clause in re.split(r';\s*',candidate.value)):
            candidates.append(candidate.model_copy(update={'field':'interpreter_needed'}))
    types={c['kind'] for c in contexts}
    document_kind='referral_request' if 'referral_request' in types else 'clinic_note' if 'clinic_note' in types else 'supplement' if 'supplement' in types else 'other'
    return Extraction(document_type=document_kind,candidates=candidates,incomplete=legacy.incomplete,coverage=legacy.coverage,
        document_details={'facts':details,'sections':contexts,'blocks':blocks,'warnings':warnings,'parser_version':VERSION})


def kind_at(details,page,line,fallback='other'):
    sections=details.get('sections',[])
    preceding=[s for s in sections if (s['page'],s['line'])<=(page,line)]
    return preceding[-1]['kind'] if preceding else sections[0]['kind'] if sections else fallback


def rejection(candidate,reason):
    return {'candidate':candidate.model_dump(),'reason':reason}


def validate_roles(extraction, doc=None):
    from .completeness import valid_phone
    accepted=[]
    for c in extraction.candidates:
        reason=None
        page=next((p for p in doc.pages if p.number==c.evidence.page),None) if doc else None
        source_lines=range(c.evidence.line,(c.evidence.end_line or c.evidence.line)+1)
        critical=c.field in ('patient_name','patient_dob','patient_local_id') or c.field=='medications' and bool(re.search(r'\d',c.value))
        if page and page.method=='ocr' and (any(n in source_lines for n in page.ocr_review_lines)
                or critical and not any(r.get('corroborated') is True and r['line'] in source_lines for r in page.regions)):
            reason='OCR value needs verification against the original image; recognition quality or fallback cannot establish this fact.'
        elif c.field in ('referrer_phone','referrer_fax','referrer_contact') and FAMILY_OR_CARER.search(c.evidence.quote) and not re.search(r'\b(?:practice|surgery|clinic|reception|fax)\b',c.evidence.quote,re.I):
            reason='This number or contact belongs to a family member or carer, not to the referrer.'
        elif c.field=='patient_name' and len(re.findall(r'[A-Za-z]',c.value))<=len(re.findall(r'\d',c.value)):
            reason='Documented value is a number, not a person\'s name; the label and value may be from different columns. Check the original.'
        elif c.field in ('patient_phone','referrer_phone','referrer_fax') and not valid_phone(c.value): reason='Documented value is not a valid phone/fax format.'
        elif c.field=='referrer_email' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',c.value): reason='Documented value is not a valid email format.'
        elif c.field=='referrer_contact' and not re.search(r'[^\s@]+@[^\s@]+\.[^\s@]+',c.value) and not any(valid_phone(v) for v in re.findall(r'\+?\d[\d ()./-]{6,}\d',c.value)): reason='A contact route needs a documented phone or email, not a name or provider identifier.'
        elif c.source_kind in ('supplement','other') and c.field in REFERRAL_FIELDS: reason='This document is not a referral, so it cannot say who is referring or what is being asked for.'
        elif c.field=='patient_address' and c.source_kind=='supplement' and c.source_role=='unknown': reason='Unlabelled report address has no verified patient role; inspect source reading order.'
        elif c.field.startswith('authorization') and c.source_kind=='supplement' and not any(re.search(r'\bauthorization\b',item['value'],re.I) for item in extraction.document_details.get('facts',[]) if item['key']=='title'):
            reason='Report authentication does not establish payer authorization.'
        elif c.field=='active_problems' and re.search(r'\b(?:mother|father|sister|brother|family history)\b',c.evidence.quote,re.I): reason='Family-member context cannot establish the patient active problem.'
        elif c.field=='patient_phone' and re.search(r'\b(?:next.of.kin|provider no|Medicare|facility|hospital telephone)\b',c.evidence.quote,re.I) \
                and not re.search(r'\b(?:Ph|Phone|Mob|Mobile|Tel)\b\.?\s*:?\s*'+re.escape(c.value),c.evidence.quote,re.I): reason='This contact or identifier is not documented as the patient phone.'
        elif c.field in ('examination_findings','diagnostic_results','imaging_results','laboratory_results') and c.source_role=='unknown' and re.search(r'\b(planned|ordered|awaiting|pending)\b',c.evidence.quote,re.I): reason='A planned or pending investigation is not a completed finding.'
        elif re.match(r'^\s*(?:Source context|Generated for|All patient data is fictional|SYNTHETIC TRAINING DOCUMENT)',c.evidence.quote,re.I): reason='Source annotation is not a patient fact.'
        elif c.field in REPEATED_FIELDS and (section_heading(c.value) or re.match(r'^\s*(?:Documented|Dictated|Signed|Electronically signed)\s*(?:on|at)?\s*:?\s*\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}',c.value,re.I)):
            reason='A section heading or documentation timestamp is not a clinical finding.'
        if reason: extraction.rejected_candidates.append(rejection(c,reason))
        else: accepted.append(c)
    extraction.candidates=accepted
    return extraction


def entry_heading(text):
    words=re.findall(r"[A-Za-z][A-Za-z'-]*",text)
    return bool(words) and len(text)<90 and not re.search(r'[\d:.!?;,]',text) and all(
        word[0].isupper() or word.casefold() in ('and','of','for','the','with','level') for word in words)


def source_atoms(rows, analysis, page_number):
    """Keep labelled values together whenever the source budget permits."""
    atoms=[];index=0
    blocks=analysis.document_details['blocks']
    while index<len(rows):
        block=next((b for b in blocks if b['page']==page_number and b['start']==rows[index]['line']),None)
        end=index+1
        if block:
            while end<len(rows) and rows[end]['line']<=block['end']:end+=1
        elif entry_heading(rows[index]['text']):
            # These are layout boundaries only; unknown headings never assign a clinical field.
            while end<len(rows) and rows[end]['text'].strip() and not entry_heading(rows[end]['text']) and not any(
                    b['page']==page_number and b['start']==rows[end]['line'] for b in blocks):end+=1
        atoms.append(rows[index:end]);index=end
    return atoms


def split_chunk(rows, analysis, page_number):
    """Bisect at a source block boundary, then at an original line if necessary."""
    if len(rows)<2:return []
    atoms=source_atoms(rows,analysis,page_number)
    boundaries=[];index=0
    for atom in atoms[:-1]:
        index+=len(atom);boundaries.append(index)
    if not boundaries:boundaries=list(range(1,len(rows)))
    total=sum(len(r['text'])+30 for r in rows)
    cut=min(boundaries,key=lambda n:abs(sum(len(r['text'])+30 for r in rows[:n])-total/2))
    return [rows[:cut],rows[cut:]]


def chunks(doc,analysis,budget,max_lines=24):
    parts=[]
    for page in doc.pages:
        rows=[{'line':n,'text':text} for n,text in enumerate(page.text.splitlines(),1)]
        if any(len(r['text'])>2400 for r in rows): raise ValueError('Source line exceeds extraction budget. Reformat this document into shorter lines.')
        atoms=source_atoms(rows,analysis,page.number)
        part=[];size=0
        for atom in atoms:
            cost=sum(len(r['text'])+30 for r in atom)
            if cost>budget or len(atom)>max_lines:
                # Long clinical blocks continue with explicit section context and original line numbers.
                for row in atom:
                    row_cost=len(row['text'])+30
                    if part and (size+row_cost>budget or len(part)>=max_lines): parts.append((page.number,part));part=[];size=0
                    # A single original line is indivisible; its existing 2,400-character cap still applies.
                    part.append(row);size+=row_cost
            else:
                if part and (size+cost>budget or len(part)+len(atom)>max_lines): parts.append((page.number,part));part=[];size=0
                part.extend(atom);size+=cost
        if part: parts.append((page.number,part))
    return parts
