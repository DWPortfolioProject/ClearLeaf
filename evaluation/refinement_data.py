"""Diverse synthetic extraction records with explicit, auditable span annotations."""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from referral_bot.models import LEGACY_FIELDS as FIELDS
from referral_bot.extraction_contract import SparseExtraction
from referral_bot.refinement_contract import SYSTEM, BASELINE, SCHEMA

SPECIALTIES = ['Cardiology','Dermatology','Endocrinology','Gastroenterology','Neurology',
               'Orthopedics','Pulmonology','Rheumatology','Urology','ENT']
NARRATIVE = {
 'patient_name': 'This referral concerns {v}.', 'patient_dob': 'The patient was born on {v}.',
 'patient_phone': 'The patient can be reached on {v}.', 'patient_address': 'The home address is {v}.',
 'patient_local_id': 'The patient record identifier is {v}.', 'insurance': 'The recorded coverage is {v}.',
 'insurance_member_id': 'The coverage member identifier is {v}.', 'authorization': 'The authorization identifier is {v}.',
 'accommodations': 'The documented access requirements are {v}.',
 'referring_clinician': 'The clinician making this referral is {v}.',
 'referring_organization': 'The organization sending this referral is {v}.',
 'receiving_clinician': 'The specialist requested by name is {v}.',
 'receiving_clinic': 'The organization receiving this referral is {v}.',
 'referrer_contact': 'The designated referral coordinator is {v}.',
 'referrer_phone': 'The sending practice telephone number is {v}.',
 'referrer_fax': 'The sending practice fax number is {v}.',
 'referrer_email': 'The sending practice general email address is {v}.',
 'referral_date': 'The referral was issued on {v}.', 'requested_specialty': 'The requested specialty is {v}.',
 'requested_service': 'The consultation question is: {v}.', 'requested_priority': 'The sender explicitly selected priority {v}.',
 'presenting_complaint': 'The patient describes the following complaint: {v}.',
 'symptom_duration': 'The stated duration of this complaint is {v}.',
 'symptom_severity': 'The patient describes the severity as {v}.',
 'symptom_triggers': 'The reported symptom triggers are {v}.',
 'medical_history': 'Relevant past medical history: {v}.', 'surgical_history': 'Past operations: {v}.',
 'family_history': 'The family history records {v}.', 'social_history': 'The social history records {v}.',
 'medications': 'Prescribed medication entry: {v}.', 'otc_medications': 'Over-the-counter medicine or supplement: {v}.',
 'previous_treatments': 'Previous treatment and response: {v}.', 'allergies': 'Drug allergy and reaction: {v}.',
 'adverse_reactions': 'Other documented adverse reactions: {v}.',
 'examination_findings': 'Primary care examination entry: {v}.',
 'laboratory_results': 'Laboratory result entry: {v}.', 'imaging_results': 'Imaging finding entry: {v}.',
 'diagnostic_results': 'Other investigation entry: {v}.', 'required_reports': 'The explicitly required document is {v}.',
 'report_inventory': 'Report receipt status: {v}.',
}
SCENARIOS = ['general','dates','providers','medicines','negatives','history','wrapped','conflict','reports','missing','coverage','complete']


def values(rng, uid, i):
    year = 1950 + rng.randrange(50)
    date = f'2026-{rng.randint(1,9):02d}-{rng.randint(1,28):02d}'
    dose = rng.choice(['0.25','0.5','2.5','7.5','12.5','25'])
    agent = rng.choice(['Amber','Birch','Cedar','Dune','Elm','Flint','Grove','Hazel'])
    return {
     'patient_name':f'Fictional {uid} Person', 'patient_dob':f'{year}-{rng.randint(1,12):02d}-{rng.randint(1,28):02d}',
     'patient_phone':f'202-555-{100+i%100:04d}', 'patient_address':f'{100+i} Imaginary Lane, Demo City, ZZ 00000',
     'patient_local_id':uid, 'insurance':f'Fictional {agent} Plan', 'insurance_member_id':f'SYN-MEMBER-{uid}',
     'authorization':f'SYN-AUTH-{uid}', 'accommodations':rng.choice(['Spanish interpreter requested','Wheelchair access requested','Written instructions requested']),
     'referring_clinician':f'Dr Sender {agent}', 'referring_organization':f'Fictional {agent} Primary Care',
     'receiving_clinician':f'Dr Specialist {agent}', 'receiving_clinic':f'Fictional {agent} Specialty Clinic',
     'referrer_contact':f'Coordinator Sample {agent}', 'referrer_phone':'202-555-0181','referrer_fax':'202-555-0182',
     'referrer_email':f'{agent.lower()}.{i}@practice.example.invalid', 'referral_date':date,
     'requested_specialty':SPECIALTIES[i%10], 'requested_service':rng.choice(['Assess the documented symptoms and advise on further investigation','Review the supplied findings and advise on management','Clarify the cause of the documented complaint']),
     'requested_priority':rng.choice(['Routine','Urgent','Soon']),
     'presenting_complaint':rng.choice(['Intermittent dizziness on standing','Persistent left knee pain','Recurrent itching of both hands','Intermittent palpitations at rest']),
     'symptom_duration':rng.choice(['Six weeks','Three months','Ten days','Two years']),
     'symptom_severity':rng.choice(['Mild','Moderate','Severe according to the patient']),
     'symptom_triggers':rng.choice(['Standing after sitting','Climbing stairs','No triggers identified']),
     'medical_history':rng.choice(['Migraine documented in 2014','Asthma diagnosed in childhood','No previous medical conditions reported']),
     'surgical_history':rng.choice(['Appendicectomy in 2007','Left knee arthroscopy in 2018','No previous operations reported']),
     'family_history':rng.choice(['Father had migraine','Sibling has asthma','No relevant family history reported']),
     'social_history':rng.choice(['Never smoked; works in an office','Former smoker; stopped in 2019','Night-shift worker; lives with spouse']),
     'medications':f'{date}: Fictional prescribed agent {agent} {dose} mg orally once daily; current',
     'otc_medications':f'Fictional OTC supplement {agent} {rng.choice([5,10,20,40])} mg each morning',
     'previous_treatments':rng.choice(['Six-week exercise program; no improvement reported','Four-week topical treatment; partial improvement reported','No previous treatments reported']),
     'allergies':rng.choice([f'Fictional agent {agent} caused a rash','No known drug allergies']),
     'adverse_reactions':'None reported',
     'examination_findings':f'2025-11-{1+i%28:02d}: pulse {60+i%31} beats/min; blood pressure {110+i%30}/{70+i%15} mmHg',
     'laboratory_results':f'2025-10-{1+i%28:02d}: fictional analyte {rng.choice(["0.75","3.8","4.3","6.2"])} mmol/L',
     'imaging_results':f'2025-09-{1+i%28:02d}: fictional scan describes no acute finding',
     'diagnostic_results':f'2025-08-{1+i%28:02d}: fictional test measurement {rng.choice(["0.25","2.75","12.5"])} units',
     'required_reports':rng.choice(['Prior sleep study report','Prior ambulatory monitor report','Prior imaging report']),
     'report_inventory':rng.choice(['Prior sleep study report not received','Prior ambulatory monitor report received','Prior imaging report not received']),
    }


def build(out, system=None):
    system=system or SYSTEM
    if out.exists(): raise ValueError('Dataset versions are immutable; choose a new directory.')
    out.mkdir(parents=True)
    (out/'prompt.txt').write_text(system, encoding='utf-8')
    (out/'baseline.txt').write_text(BASELINE, encoding='utf-8')
    (out/'schema.json').write_text(json.dumps(SCHEMA,indent=2),encoding='utf-8')
    manifest={'seed':20261111,'synthetic_only':True,'review':'Machine-validated annotations; scenario wording and category rules reviewed in code. No clinician review claimed.', 'splits':{}}
    ids=set()
    for split,count in [('train',300),('dev',12),('validation',12),('unseen',60)]:
        rng=random.Random(20261111+['train','dev','validation','unseen'].index(split)*101)
        rows=[];coverage=Counter()
        for i in range(count):
            uid=f'R2-{split}-{i:03d}';assert uid not in ids;ids.add(uid)
            scenario=SCENARIOS[i%12]; v=values(rng,uid,i)
            chosen=['patient_name','patient_dob','patient_local_id']
            cases={
             'dates':['referral_date','examination_findings','laboratory_results'],
             'providers':['referring_clinician','referring_organization','receiving_clinician','receiving_clinic'],
             'medicines':['medications','otc_medications','allergies'],
             'negatives':['medications','allergies','surgical_history'],
             'history':['medications','medical_history','previous_treatments'],
             'wrapped':['requested_service','medications'],
             'conflict':['referral_date','referring_clinician'],
             'reports':['imaging_results','required_reports','report_inventory'],
             'coverage':['insurance','insurance_member_id','authorization','accommodations'],
             'complete':['patient_phone','requested_service','requested_specialty','referrer_email','referral_date'],
            }
            chosen+=cases.get(scenario,[])
            pool=[f for f in FIELDS if f not in chosen];rng.shuffle(pool)
            chosen+=pool[:max(0,8-len(chosen))]
            if scenario=='negatives': v.update(medications='No medications',allergies='No known drug allergies',surgical_history='No previous operations reported')
            if scenario=='missing': chosen=['patient_name','patient_dob']
            clinical=(i+i//12)%2==1
            lines=[f'SYNTHETIC {"CLINIC NOTE" if clinical else "REFERRAL REQUEST"} — fictional data only']
            entries=[(f,v[f],True) for f in chosen]
            if scenario=='history':
                entries.append(('medications',f'2024-02-12: Fictional prescribed agent Quartz {rng.choice([1,5,15])} mg daily; stopped',True))
            if scenario=='conflict': entries.append(('patient_dob',f'1949-12-{1+i%28:02d}',True))
            absent=[f for f in FIELDS if f not in chosen];rng.shuffle(absent)
            entries += [(f, rng.choice(['Not supplied','Not documented','Unknown','N/A']),False) for f in absent[:2]]
            rng.shuffle(entries);target=[];annotations=[]
            style=(i//12)%3 if split=='train' else (i%3)
            for f,value,present in entries:
                content = (NARRATIVE[f].format(v=value) if style!=0 else f'{f.replace("_"," ").capitalize()}: {value}')
                first=len(lines)+1
                if scenario=='wrapped' and f=='requested_service':
                    words=content.split();cut=len(words)//2;lines.extend([' '.join(words[:cut]),'  '+' '.join(words[cut:])]);end=len(lines)
                else: lines.append(content);end=first
                annotations.append({'field':f,'value':value,'state':'found' if present else 'not_found','line':first,'end_line':end})
                if present:
                    item={'field':f,'value':value,'line':first}
                    if end!=first:item['end_line']=end
                    target.append(item);coverage[f]+=1
            incomplete = i%17==16
            if incomplete: lines.append('TRANSMISSION INTERRUPTED — remaining pages absent.')
            result={'document_type':'clinic_note' if clinical else 'referral_request','candidates':target,'incomplete':incomplete}
            SparseExtraction.model_validate(result)
            source={'document_id':uid,'page':1,'source_lines':[{'line':n,'text':s} for n,s in enumerate(lines,1)]}
            row={'id':uid,'family_id':uid,'split':split,'scenario':scenario,'specialty':SPECIALTIES[i%10],
                 'source':source,'expected':result,'annotations':annotations,
                 'messages':[{'role':'system','content':system},{'role':'user','content':json.dumps(source,ensure_ascii=False)},
                             {'role':'assistant','content':json.dumps(result,ensure_ascii=False,separators=(',',':'))}]}
            rows.append(row)
        file=out/f'{split}.jsonl';file.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
        manifest['splits'][split]={'records':count,'facts':sum(len(r['expected']['candidates']) for r in rows),'field_coverage':dict(coverage),'sha256':hashlib.sha256(file.read_bytes()).hexdigest()}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps({s:{'records':v['records'],'facts':v['facts'],'fields':len(v['field_coverage'])} for s,v in manifest['splits'].items()},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--system',type=Path);a=p.parse_args();build(a.output,a.system.read_text(encoding='utf-8') if a.system else None)
