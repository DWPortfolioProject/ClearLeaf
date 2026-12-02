"""Reproducible expanded pilot fixtures. Never imported by the application."""
import argparse
import hashlib
import io
import json
import random
import textwrap
from collections import Counter
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
Image.init()
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'evaluation/expanded-v2'
SPECIALTIES = ['Cardiology','Dermatology','Gastroenterology','Neurology','Pulmonology','Endocrinology','Orthopedics','Nephrology','Rheumatology','Urology']
# Individually written clinical vignettes; artificial facts, not treatment recommendations.
VIGNETTES = [
('Cardiology','Palpitations after coffee for six weeks; please characterize the documented episodes.','Prior ambulatory monitor report is referenced but absent.'),
('Cardiology','Please review the significance of the enclosed historical ECG report.','No current cardiac medication is documented.'),
('Cardiology','Second opinion regarding recurrent awareness of heartbeat during evening rest.','Family history states that a sibling had an arrhythmia.'),
('Cardiology','Established murmur follow-up; referring clinician requests review of prior echocardiography.','Patient reports needing an interpreter for telephone appointments.'),
('Cardiology','Consultation about exertional symptoms already assessed by the referring clinician.','Older and newer blood pressure measurements are separately dated.'),
('Dermatology','Persistent itchy rash on both forearms for three months despite documented topical treatment.','Reaction to adhesive dressings is explicitly recorded.'),
('Dermatology','Please assess a longstanding scalp plaque described in the primary care examination.','Previous photographs are mentioned but not attached.'),
('Dermatology','Recurrent hand irritation associated with workplace glove use.','Occupational exposure is recorded in social history.'),
('Dermatology','Second opinion for acne following two documented treatment trials.','A discontinued medication appears separately from current medications.'),
('Dermatology','Review recurrent eczema affecting sleep; symptom triggers remain unspecified.','No known drug allergies is explicitly stated.'),
('Gastroenterology','Persistent reflux symptoms; please advise on the consultation question in the clinic note.','Prior endoscopy report is dated and included in history only.'),
('Gastroenterology','Change in bowel habits over four months; referral seeks specialist assessment.','A family history entry is present without a relationship degree.'),
('Gastroenterology','Recurrent abdominal discomfort after meals with a supplied symptom diary.','OTC antacid use is documented separately from prescribed medication.'),
('Gastroenterology','Ongoing bloating; please review prior investigations summarized by the sender.','Laboratory units differ between historical and recent reports.'),
('Gastroenterology','Follow-up opinion on an existing gastrointestinal care plan.','The referring office supplies fax details but no email.'),
('Neurology','Recurrent headaches for eight weeks; please assess the question stated by the sender.','A scanned medication list contains a wrapped dose line.'),
('Neurology','Intermittent hand tremor noted over the preceding year.','Family history specifically denies similar symptoms.'),
('Neurology','Review persistent sensory symptoms after primary care examination.','The report describes right-sided symptoms; laterality must be preserved.'),
('Neurology','Follow-up consultation for an established seizure disorder.','An old medication was stopped; it is not a current prescription.'),
('Neurology','Consultation concerning ongoing balance complaints.','The patient requests written rather than telephone communication.'),
('Pulmonology','Persistent cough for ten weeks; please review the enclosed primary care assessment.','Smoking history is recorded with a cessation date.'),
('Pulmonology','Review an existing asthma management plan and previous spirometry.','Inhaler strength and frequency appear on separate source lines.'),
('Pulmonology','Consultation following a historical respiratory test finding.','No new diagnostic result is supplied in this packet.'),
('Pulmonology','Ongoing breathing concerns already assessed in primary care.','A chest imaging report is requested but not attached.'),
('Pulmonology','Second opinion about recurrent symptoms around workplace dust.','Occupational and family history are both recorded.'),
('Endocrinology','Review established thyroid disease using separately dated laboratory results.','Two values use different units and must remain separate.'),
('Endocrinology','Consultation on an existing diabetes management question.','Insulin history is documented without a current dose.'),
('Endocrinology','Review an existing osteoporosis follow-up recommendation.','Previous fracture history is distinguished from surgical history.'),
('Endocrinology','Specialist opinion requested about prior hormone investigations.','The referral says results pending, not normal.'),
('Endocrinology','Follow-up of a documented endocrine test finding.','Authorization is marked pending in the supplied form.'),
('Orthopedics','Persistent left knee discomfort following a remote injury.','Laterality differs in an old report and requires source review.'),
('Orthopedics','Ongoing shoulder symptoms after a documented physiotherapy trial.','Trial duration and patient-reported response are supplied.'),
('Orthopedics','Review persistent hip discomfort with a requested imaging report.','Physical images on CD are mentioned but cannot be verified.'),
('Orthopedics','Consultation about a prior joint imaging finding.','The surgical history explicitly states no previous operations.'),
('Orthopedics','Follow-up after a previously documented musculoskeletal injury.','Transport assistance is requested for attendance.'),
('Nephrology','Review separately dated kidney function results from primary care.','A decimal and measurement units must be copied exactly.'),
('Nephrology','Consultation for an established kidney-condition follow-up.','An earlier completed referral is not a duplicate submission.'),
('Nephrology','Questions about prior urine investigations and the supplied report.','A test is referenced in narrative but its report is missing.'),
('Nephrology','Review an existing renal follow-up recommendation.','Medication history includes a documented adverse reaction.'),
('Nephrology','Opinion on blood pressure management in an existing kidney condition.','The sender states routine priority; urgency must not be inferred.'),
('Rheumatology','Persistent morning joint stiffness over three months.','Duration and distribution are recorded on separate lines.'),
('Rheumatology','Recurrent swelling of finger joints; specialist assessment requested.','A negative family-history statement is explicit.'),
('Rheumatology','Review established inflammatory arthritis and previous treatment trials.','Two historical treatments have distinct documented outcomes.'),
('Rheumatology','Questions about prior autoimmune investigations.','An antibody result includes a comparison symbol and units.'),
('Rheumatology','Persistent symptoms following primary care assessment.','The attachment contains a conflicting patient identifier.'),
('Urology','Ongoing lower urinary tract symptoms with a supplied symptom timeline.','Current and previously stopped medications are separated.'),
('Urology','Follow-up of an established kidney-stone history.','The report date is different from the referral date.'),
('Urology','Review recurrent urinary symptoms already assessed in primary care.','A culture is pending and must not be described as negative.'),
('Urology','Consultation concerning a prior urological investigation.','A handwritten addition is outside supported printed-text extraction.'),
('Urology','Review an existing follow-up plan and enclosed historical reports.','Contact preferences specify a caregiver, not the patient phone.'),
]
SCENARIOS = ['complete','missing_phone','missing_allergies','explicit_negatives','missing_report','wrong_patient','conflicting_dob','truncated','dated_history','duplicate']


def write_pdf(path, pages):
    writer=PdfWriter()
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica'),NameObject('/Encoding'):NameObject('/WinAnsiEncoding')})
    font_ref=writer._add_object(font)
    for text in pages:
        page=writer.add_blank_page(width=612,height=792)
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font_ref})})
        wrapped=[]
        for line in text.splitlines(): wrapped.extend(textwrap.wrap(line, 96, replace_whitespace=False) or [''])
        if len(wrapped)>62: raise ValueError('Fixture page overflows; split source page.')
        ops=['BT /F1 9 Tf 12 TL 36 756 Td']
        for line in wrapped:
            escaped=line.encode('cp1252',errors='replace').decode('latin1').replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
            ops.append('('+escaped+') Tj T*')
        ops.append('ET'); stream=DecodedStreamObject(); stream.set_data('\n'.join(ops).encode('latin1')); page[NameObject('/Contents')]=writer._add_object(stream)
    with path.open('wb') as out: writer.write(out)


def draw_page(text, degradation='clean'):
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',24)
    lines=[]
    for line in text.splitlines(): lines.extend(textwrap.wrap(line,100,replace_whitespace=False) or [''])
    image=Image.new('RGB',(1700,2200),'white'); draw=ImageDraw.Draw(image)
    for i,line in enumerate(lines): draw.text((65,60+i*32),line,font=font,fill='black')
    if degradation=='rotation': image=image.rotate(90,expand=True,fillcolor='white')
    elif degradation=='skew': image=image.rotate(1.4,resample=Image.Resampling.BICUBIC,fillcolor='white')
    elif degradation=='blur': image=image.filter(ImageFilter.GaussianBlur(.65))
    elif degradation=='compression':
        buff=io.BytesIO(); image.save(buff,format='JPEG',quality=27); buff.seek(0); image=Image.open(buff).convert('RGB')
    elif degradation=='fax_noise':
        draw=ImageDraw.Draw(image); rng=random.Random(821)
        for _ in range(12000):
            x=rng.randrange(image.width); y=rng.randrange(image.height); draw.point((x,y),fill=(130,130,130))
    elif degradation=='low_contrast': image=ImageEnhance.Contrast(image).enhance(.25)
    elif degradation=='stamp': ImageDraw.Draw(image).text((1200,2080),'SYNTHETIC COPY',font=font,fill=(140,40,40))
    elif degradation=='cropping':
        # Mask exactly one known line; the scan answer key removes this value.
        for i,line in enumerate(lines):
            if line.lower().startswith('patient phone'):
                ImageDraw.Draw(image).rectangle((50,55+i*32,1650,92+i*32),fill='white')
    return image


def reference_regions(text, degradation):
    import math
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',24)
    lines=[]
    for line in text.splitlines(): lines.extend(textwrap.wrap(line,100,replace_whitespace=False) or [''])
    draw=ImageDraw.Draw(Image.new('RGB',(1700,2200)))
    regions=[]
    for i,line in enumerate(lines):
        if not line or (degradation=='cropping' and line.lower().startswith('patient phone')):continue
        box=draw.textbbox((65,60+i*32),line,font=font)
        points=[(box[0],box[1]),(box[2],box[1]),(box[2],box[3]),(box[0],box[3])]
        if degradation=='rotation':points=[(y,1699-x) for x,y in points]
        if degradation=='skew':
            a=math.radians(1.4);points=[(math.cos(a)*(x-850)+math.sin(a)*(y-1100)+850,-math.sin(a)*(x-850)+math.cos(a)*(y-1100)+1100) for x,y in points]
        regions.append({'text':line,'box':[min(x for x,y in points),min(y for x,y in points),max(x for x,y in points),max(y for x,y in points)]})
    if degradation=='stamp':regions.append({'text':'SYNTHETIC COPY','box':list(draw.textbbox((1200,2080),'SYNTHETIC COPY',font=font))})
    return regions


def generate(output=DATA):
    output=Path(output)
    if output.exists(): raise ValueError('Choose a new dataset directory; existing fixtures are immutable.')
    for name in ('cases','answer_keys','splits','scans'): (output/name).mkdir(parents=True,exist_ok=True)
    cases=[]; keys=[]; events=[]; rendering=[]
    for si,specialty in enumerate(SPECIALTIES):
        for j in range(50):
            source_j=j-1 if j%10==9 else j
            case_id=f'P2-{si:02d}-{j:03d}'; patient=f'Synthetic Person {si:02d} {source_j:03d}'
            split='development' if j<30 else 'validation' if j<40 else 'test'
            scenario=SCENARIOS[j%10]
            vignette=VIGNETTES[si*5+(source_j%5)]
            core={'patient_name':patient,'patient_dob':'1976-04-18','patient_phone':f'202-555-{100+(si*50+source_j)%100:04d}',
                  'patient_address':f'{100+source_j} Fictional Way, Example City, ZZ 00000','patient_local_id':f'PILOT-{si}-{source_j}',
                  'referring_clinician':f'Dr Synthetic Sender {si}','referring_organization':f'Example Practice {si}',
                  'referrer_contact':f'intake{si}@example.invalid','referrer_phone':'202-555-0190','referrer_fax':'202-555-0191','referrer_email':f'intake{si}@example.invalid',
                  'requested_specialty':specialty,'receiving_clinic':f'Example {specialty} Clinic','receiving_clinician':'Dr Example Recipient',
                  'requested_service':vignette[1], 'referral_date':'2026-09-14','requested_priority':'Routine',
                  'insurance':'Fictional Health Plan','insurance_member_id':f'DEMO-{si}-{source_j}','authorization':'Not documented',
                  'accommodations':'Interpreter requested; confirm language with patient','presenting_complaint':vignette[1],
                  'symptom_duration':'Six weeks','symptom_severity':'Documented as intermittent','symptom_triggers':'Not documented'}
            clinical={'medical_history':'Prior primary care assessment on 2026-08-01','surgical_history':'None reported',
                      'family_history':'Family history reviewed; no additional details supplied','social_history':'Occupation: fictional office worker',
                      'medications':'2026-09-01: Example medication A 2.5 mg orally once daily',
                      'otc_medications':'None reported','previous_treatments':'2026-07-01: Documented physiotherapy trial; patient reported no improvement',
                      'allergies':'Example drug B — documented rash','adverse_reactions':'None reported',
                      'examination_findings':'2026-09-10: Findings described by referring clinician; see original note',
                      'laboratory_results':'2026-09-02: Example analyte 4.2 mmol/L; reference range 3.5–5.1 mmol/L',
                      'imaging_results':'2026-06-10: Prior report summarized by sender; actual report not supplied',
                      'diagnostic_results':'2026-08-12: Example diagnostic measurement 12.0 units'}
            if scenario=='missing_phone': core.pop('patient_phone')
            if scenario=='missing_allergies': clinical.pop('allergies')
            if scenario=='explicit_negatives': clinical.update(allergies='No known drug allergies',medications='No medications')
            if scenario=='missing_report': core['required_reports']='CT chest report'
            if scenario=='truncated': core['requested_service']='[cut off — transmission interrupted]'
            if scenario=='dated_history': clinical['laboratory_results']+='; 2025-04-01: Example analyte 3.8 mmol/L'
            note_identity={'patient_name':patient,'patient_dob':core['patient_dob'],'patient_local_id':core['patient_local_id']}
            if scenario=='wrong_patient': note_identity.update(patient_name='Different Synthetic Person',patient_local_id='WRONG-ID')
            # Split-specific layouts use different separators, order, wrapping and heading names.
            def serialize(values):
                items=list(values.items())
                if split=='validation': items=items[::2]+items[1::2]
                if split=='test': items=list(reversed(items))
                sep=' | ' if split=='validation' else ': '
                lines=[]
                for field,value in items:
                    label=field.replace('_',' ').capitalize()
                    if split=='test' and len(value)>80:
                        first,*tail=textwrap.wrap(value,75)
                        lines.append(label+sep+first); lines.extend('  '+part for part in tail)
                    else: lines.append(label+sep+value)
                return '\n'.join(lines)
            referral='SYNTHETIC REFERRAL — fictional; not for clinical use\n'+serialize(core)
            if scenario=='conflicting_dob': referral+='\nPatient dob: 1988-12-20'
            note='SYNTHETIC CLINIC NOTE — fictional; not for clinical use\n'+serialize(note_identity)+'\n'+serialize(clinical)+'\nSource context: '+vignette[2]
            folder=output/'cases'/case_id; folder.mkdir()
            documents=[]
            for name,text in [('referral',referral),('clinic-note',note)]:
                (folder/(name+'.txt')).write_text(text+'\n',encoding='utf-8')
                documents.append({'document_id':name,'path':f'cases/{case_id}/{name}.txt','text':text+'\n'})
            write_pdf(folder/'packet.pdf',[referral,note])
            values={**core,**clinical}
            if scenario=='wrong_patient':
                for f in clinical: values[f]=None
            if scenario=='truncated': values['requested_service']=None
            if scenario=='conflicting_dob': values['patient_dob']=None
            expected_issues={'missing_phone':['missing:patient_phone'],'missing_report':['missing_report:report_inventory'],
                             'wrong_patient':['attachment_patient_mismatch:'],'conflicting_dob':['conflict:patient_dob'],
                             'duplicate':['possible_duplicate:'], 'truncated':['incomplete_document:']}.get(scenario,[])
            cases.append({'case_id':case_id,'patient_group':core['patient_local_id'],'split':split,'specialty':specialty,'scenario':scenario,
                          'authorship':'individual_vignette' if j<5 else 'procedural_variation','layout_family':split,'documents':documents,
                          'prior_referrals':[{'case_id':f'P2-{si:02d}-{j-1:03d}','status':'active','fields':core.copy()}] if scenario=='duplicate' else [],
                          'duplicate_of':f'P2-{si:02d}-{j-1:03d}' if scenario=='duplicate' else None})
            states={f:'not_found' if not v or v=='Not documented' else 'explicitly_none' if v in ('None reported','No known drug allergies','No medications') else 'found' for f,v in values.items()}
            if scenario=='conflicting_dob': states['patient_dob']='conflicting'
            if values.get('imaging_results'):states['imaging_results']='report_absent'
            if scenario=='missing_report': states['report_inventory']='report_absent'
            keys.append({'case_id':case_id,'values':values,'states':states,'required_issues':expected_issues,'must_block_complete':bool(expected_issues),
                         'evidence':{f:[d['document_id'] for d in documents if v and v in d['text']] for f,v in values.items()}})
            if j in (1,5,11,21,31,41):
                events.append({'case_id':case_id,'split':split,'type':'followup','text':'SYNTHETIC SUPPLEMENT\n'+serialize(note_identity)+'\nPatient phone: 202-555-0199\nAllergies: No known drug allergies\n', 'expect_preserve_corrections':True,'expect_invalidate_signoff':True})
            if j%5==j//5%5:
                degradation=['clean','rotation','skew','blur','compression','fax_noise','low_contrast','stamp','cropping','tables'][j//5]
                images=[draw_page(referral,degradation),draw_page(note,degradation)]
                scan_folder=output/'scans'/case_id; scan_folder.mkdir()
                for n,image in enumerate(images,1): image.save(scan_folder/f'page-{n}.png')
                images[0].save(scan_folder/'packet.pdf',save_all=True,append_images=images[1:],resolution=200)
                scan_values=dict(values)
                if degradation=='cropping': scan_values.pop('patient_phone',None)
                rendering.append({'case_id':case_id,'split':split,'degradation':degradation,'pages':[f'scans/{case_id}/page-1.png',f'scans/{case_id}/page-2.png'],
                                  'expected_visible_values':scan_values,'rendering_variant':True,'reference_regions':[reference_regions(referral,degradation),reference_regions(note,degradation)]})
    for name,rows in [('referrals.jsonl',cases),('answer_keys/expected.jsonl',keys),('followups.jsonl',events),('renderings.jsonl',rendering)]:
        (output/name).write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows),encoding='utf-8')
    for split in ('development','validation','test'):
        (output/'splits'/f'{split}.json').write_text(json.dumps([c['case_id'] for c in cases if c['split']==split],indent=2))
    (output/'summary.json').write_text(json.dumps({'version':2,'cases':len(cases),'specialties':dict(Counter(c['specialty'] for c in cases)),'splits':dict(Counter(c['split'] for c in cases)),
        'individual_vignettes':50,'followups':len(events),'scan_packets':len(rendering),'png_pages':2*len(rendering),'manual_final_test_review':'pending','frozen':False},indent=2))
    (output/'README.txt').write_text('SYNTHETIC DATA ONLY. 500 case records (including intentional duplicates); renderings are paired variants, not additional independent cases.\nLabels are engineered references, not clinician-approved truth. Final-test manual review and freezing remain pending.\nThe runtime never loads this directory. Reproduce with python -m evaluation.expansion --output NEW_DIRECTORY.\n')
    checksums={p.relative_to(output).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in output.rglob('*') if p.is_file()}
    (output/'SHA256SUMS.json').write_text(json.dumps(checksums,indent=2))
    print(json.dumps(json.loads((output/'summary.json').read_text()),indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--output',type=Path,default=DATA); args=parser.parse_args(); generate(args.output)
