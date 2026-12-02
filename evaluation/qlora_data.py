"""Fresh fictional SFT data with disjoint tuning and unseen narrative layouts."""
import hashlib,json,random
from pathlib import Path
from referral_bot.extraction_contract import SYSTEM,SparseExtraction
from referral_bot.models import LEGACY_FIELDS as FIELDS, REPEATED_FIELDS
REPEATED_FIELDS = REPEATED_FIELDS.intersection(FIELDS)

VALUES={
 'patient_name':'Jordan Example','patient_dob':'1982-03-17','patient_phone':'202-555-0147','patient_address':'27 Fictional Avenue, Example City, ZZ 00000','patient_local_id':'SYN-NEW-1047',
 'insurance':'Fictional Community Plan','insurance_member_id':'DEMO-7418','authorization':'AUTH-DEMO-704','accommodations':'Spanish interpreter requested; telephone contact preferred',
 'referring_clinician':'Dr Avery Example','referring_organization':'Fictional Birch Practice','referrer_contact':'referrals@example.invalid','requested_specialty':'Cardiology','requested_service':'Review the documented intermittent palpitations and prior assessment','referral_date':'2026-10-06','requested_priority':'Routine',
 'referrer_phone':'202-555-0184','referrer_fax':'202-555-0162','referrer_email':'clinic@example.invalid','receiving_clinician':'Dr Rowan Sample','receiving_clinic':'Fictional Specialist Clinic',
 'presenting_complaint':'Intermittent palpitations during evening rest','symptom_duration':'Eight weeks','symptom_severity':'Documented as intermittent','symptom_triggers':'Coffee and evening rest',
 'medical_history':'Primary care assessment completed on 2026-09-12','surgical_history':'No prior operations reported','family_history':'Sibling has a documented history of similar symptoms','social_history':'Office worker; stopped smoking in 2017','medications':'Example medicine C 2.5 mg orally once daily','otc_medications':'None reported','previous_treatments':'Six-week physiotherapy trial; patient reported no improvement','allergies':'Example drug D caused a rash','adverse_reactions':'None reported',
 'examination_findings':'2026-10-01: pulse 78 beats/min; blood pressure 124/76 mmHg','laboratory_results':'2026-09-25: example analyte 4.3 mmol/L; reference 3.5–5.1 mmol/L','imaging_results':'2026-08-20: prior report summarized; actual report not attached','diagnostic_results':'2026-09-18: example diagnostic measurement 12.5 units','required_reports':'Prior ambulatory monitor report','report_inventory':'Prior ambulatory monitor report is not attached',
}
PHRASES={
 'patient_name':'The patient is named','patient_dob':'Their date of birth is','patient_phone':'The patient can be called at','patient_address':'The home address is','patient_local_id':'The local patient identifier is',
 'insurance':'Coverage is recorded as','insurance_member_id':'The insurance member number is','authorization':'The supplied authorization number is','accommodations':'Communication and attendance needs are',
 'referring_clinician':'The referring clinician is','referring_organization':'The sending practice is','referrer_contact':'Direct referral correspondence goes to','requested_specialty':'The requested specialty is','requested_service':'The consultation question is','referral_date':'The referral was dated','requested_priority':'The sender explicitly marked the priority as',
 'referrer_phone':'The referring practice telephone is','referrer_fax':'The referring practice fax is','referrer_email':'The referring practice email is','receiving_clinician':'The receiving specialist is','receiving_clinic':'The receiving clinic is',
 'presenting_complaint':'The presenting complaint is described as','symptom_duration':'The documented symptom duration is','symptom_severity':'The documented symptom severity is','symptom_triggers':'The reported triggers are',
 'medical_history':'Relevant medical history states','surgical_history':'Past surgical history states','family_history':'The family history records','social_history':'The social history records','medications':'The current medication list states','otc_medications':'Over-the-counter medication use is documented as','previous_treatments':'Previous treatment and its outcome are documented as','allergies':'The allergy history states','adverse_reactions':'The adverse reaction history states',
 'examination_findings':'The primary care examination documented','laboratory_results':'Laboratory testing reported','imaging_results':'The imaging record states','diagnostic_results':'The diagnostic test record states','required_reports':'The referral explicitly requires','report_inventory':'Available report documentation states',
}

# Held-out clinical values differ from training, as well as their narrative layout.
UNSEEN_VALUES={
 'patient_address':'91 Imaginary Road, Sample Town, ZZ 00000',
 'insurance':'Fictional Harbor Plan','authorization':'SYN-AUTH-902',
 'accommodations':'Hearing support requested; written instructions preferred',
 'referring_clinician':'Dr Taylor Mock','referring_organization':'Fictional Cedar Practice',
 'referrer_contact':'intake@cedar.example.invalid','requested_specialty':'Neurology',
 'requested_service':'Assess the documented episodic dizziness and prior investigations',
 'referral_date':'2026-11-02','requested_priority':'Urgent',
 'referrer_phone':'202-555-0193','referrer_fax':'202-555-0187','referrer_email':'sender@cedar.example.invalid',
 'receiving_clinician':'Dr Morgan Demo','receiving_clinic':'Fictional Harbor Specialist Service',
 'presenting_complaint':'Episodic dizziness when standing','symptom_duration':'Three months',
 'symptom_severity':'Described as moderate; episodes last two minutes','symptom_triggers':'Standing after prolonged sitting',
 'medical_history':'Migraine documented since 2012','surgical_history':'Appendicectomy in 2008',
 'family_history':'Father reported to have a tremor','social_history':'Night-shift worker; never smoked',
 'medications':'Fictional medicine K 7.5 mg orally twice daily','otc_medications':'Fictional supplement Z 20 mg each morning',
 'previous_treatments':'Four-week exercise program; partial improvement reported',
 'allergies':'Fictional agent R caused nausea','adverse_reactions':'No adverse reactions reported',
 'examination_findings':'2026-10-28: pulse 64 beats/min; blood pressure 138/82 mmHg',
 'laboratory_results':'2026-10-30: fictional analyte 6.2 mmol/L; reference 4.0–7.0 mmol/L',
 'imaging_results':'2026-10-12: fictional scan report describes no acute finding; report absent',
 'diagnostic_results':'2026-10-20: fictional test measurement 0.75 units',
 'required_reports':'Prior sleep study report','report_inventory':'Prior sleep study report was requested but not received',
}


def build(directory):
 directory=Path(directory)
 if directory.exists():raise ValueError('Choose a new experiment dataset directory.')
 directory.mkdir(parents=True)
 rng=random.Random(20261110);sets={};all_ids=set()
 for split,count in [('train',96),('tune',12),('unseen',16)]:
  rows=[]
  for i in range(count):
   uid=f'QL-{split}-{i:03d}';assert uid not in all_ids;all_ids.add(uid)
   clinical=i%2==1
   pool=list(REPEATED_FIELDS-{'report_inventory'}) if clinical else [f for f in FIELDS if f not in REPEATED_FIELDS and f not in ('patient_name','patient_dob')]
   pool=sorted(pool);chosen=['patient_name','patient_dob']+[pool[(i*3+j)%len(pool)] for j in range(3)]
   chosen=list(dict.fromkeys(chosen));missing=[f for f in FIELDS if f not in chosen];rng.shuffle(missing);missing=missing[:2]
   entries=[]
   for f in chosen:
    value=(UNSEEN_VALUES if split=='unseen' and f in UNSEEN_VALUES else VALUES)[f]
    if f=='patient_name':value=f'Fictional {split.title()} Person {i:03d}'
    elif f=='patient_dob':value=f'{1968+(i%35):04d}-{1+(i%12):02d}-{1+(i%27):02d}'
    elif f=='patient_local_id':value=uid
    elif f=='insurance_member_id':value=f'SYN-{split}-{i:04d}'
    elif f=='patient_phone':value=f'202-555-{100+(i%100):04d}'
    elif f=='medications' and i%3==0:value='No medications'
    elif f=='allergies' and i%3==0:value='No known drug allergies'
    entries.append((f,value,True))
   entries.extend((f,['Not documented','Not supplied'][j%2],False) for j,f in enumerate(missing))
   rng.shuffle(entries)
   lines=['SYNTHETIC CLINIC NOTE — fictional data only' if clinical else 'SYNTHETIC REFERRAL REQUEST — fictional data only']
   target=[]
   for f,value,present in entries:
    if split=='unseen':line=f'{PHRASES[f]} {value}.'
    elif split=='tune':line=f'{f.replace("_"," ").upper()} | {value}'
    elif i%4==0:line=f'{PHRASES[f]}: {value}'
    else:line=f'{f.replace("_"," ").capitalize()}: {value}'
    lines.append(line)
    if present:target.append({'field':f,'value':value,'line':len(lines)})
   # Negative examples teach omission even when a named section exists.
   if split=='train' and i%12==0:
    lines=['SYNTHETIC CLINIC NOTE — fictional data only','Allergies: Not documented','Medications: Not supplied'];target=[];clinical=True
   if split=='train' and i%16==1:
    lines.append('Patient dob: 1991-11-23');target.append({'field':'patient_dob','value':'1991-11-23','line':len(lines)})
   result={'document_type':'clinic_note' if clinical else 'referral_request','candidates':target,'incomplete':False}
   SparseExtraction.model_validate(result)
   source={'document_id':uid,'page':1,'source_lines':[{'line':n,'text':text} for n,text in enumerate(lines,1)]}
   for c in target:assert c['value'] in lines[c['line']-1]
   messages=[{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps(source,ensure_ascii=False)},{'role':'assistant','content':json.dumps(result,ensure_ascii=False,separators=(',',':'))}]
   rows.append({'id':uid,'split':split,'source':source,'expected':result,'messages':messages})
  sets[split]=rows
  (directory/(split+'.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
 manifest={'synthetic_only':True,'seed':20261110,'counts':{k:len(v) for k,v in sets.items()},'unseen_layout':'narrative wording and new clinical values, no colon or pipe labels; never loaded by training','train_placeholders_omitted':True,'files':{name+'.jsonl':hashlib.sha256((directory/(name+'.jsonl')).read_bytes()).hexdigest() for name in sets}}
 (directory/'manifest.json').write_text(json.dumps(manifest,indent=2))
 print(json.dumps(manifest,indent=2))

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();build(a.output)
