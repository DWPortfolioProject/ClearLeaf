"""Six independently worded synthetic challenge documents; never training data."""
import argparse
import hashlib
import json
from pathlib import Path
from referral_bot.extraction_contract import SparseExtraction

# Each tuple explicitly annotates every clinical/administrative fact on its line.
CASES=[
 ('dates','referral_request',[
  ('On 2026-07-14 Dr Avery Example of Fictional Birch Practice issued this referral.', [('referral_date','2026-07-14'),('referring_clinician','Dr Avery Example'),('referring_organization','Fictional Birch Practice')]),
  ('Patient Casey Sample was born 1979-02-13; record SYN-914; patient telephone 202-555-0134.', [('patient_name','Casey Sample'),('patient_dob','1979-02-13'),('patient_local_id','SYN-914'),('patient_phone','202-555-0134')]),
  ('Consultation question: Advise on the next investigation.', [('requested_service','Advise on the next investigation')]),
  ('Examination record: 2025-11-09: pulse 82 beats/min; blood pressure 128/74 mmHg.', [('examination_findings','2025-11-09: pulse 82 beats/min; blood pressure 128/74 mmHg')]),
  ('Laboratory entry: 2025-10-03: fictional analyte 0.75 units.', [('laboratory_results','2025-10-03: fictional analyte 0.75 units')]),
  ('Send to Fictional Harbor Service, specialty Cardiology.', [('receiving_clinic','Fictional Harbor Service'),('requested_specialty','Cardiology')]),
 ]),
 ('people_and_organizations','referral_request',[
  ('Referral issued 2026-06-19 for Morgan Fable, DOB 1965-08-22, record SYN-306.', [('referral_date','2026-06-19'),('patient_name','Morgan Fable'),('patient_dob','1965-08-22'),('patient_local_id','SYN-306')]),
  ('Sent by Dr Taylor Mock at Fictional Cedar Primary Care.', [('referring_clinician','Dr Taylor Mock'),('referring_organization','Fictional Cedar Primary Care')]),
  ('Receiving organization: Fictional Ridge Service. Attention of specialist Dr Robin Demo.', [('receiving_clinic','Fictional Ridge Service'),('receiving_clinician','Dr Robin Demo')]),
  ('The designated referral coordinator is Casey Example.', [('referrer_contact','Casey Example')]),
  ('General practice email: general@cedar.example.invalid; practice fax: 202-555-0189.', [('referrer_email','general@cedar.example.invalid'),('referrer_fax','202-555-0189')]),
  ('Consultation question: Recommend a follow-up interval.', [('requested_service','Recommend a follow-up interval')]),
 ]),
 ('current_historical_and_otc','clinic_note',[
  ('Jordan Demo; DOB 1988-12-02; patient record SYN-552.', [('patient_name','Jordan Demo'),('patient_dob','1988-12-02'),('patient_local_id','SYN-552')]),
  ('Active prescription entry: 2026-05-02: Fictional agent Y 2.5 mg orally at night; current.', [('medications','2026-05-02: Fictional agent Y 2.5 mg orally at night; current')]),
  ('Stopped prescription entry: 2024-09-10: Fictional agent Y 1 mg daily; stopped.', [('medications','2024-09-10: Fictional agent Y 1 mg daily; stopped')]),
  ('Purchased without prescription: Fictional OTC supplement Z 20 mg each morning.', [('otc_medications','Fictional OTC supplement Z 20 mg each morning')]),
  ('Drug allergy record: No known drug allergies.', [('allergies','No known drug allergies')]),
  ('Other adverse reactions: None reported.', [('adverse_reactions','None reported')]),
 ]),
 ('conflicting_identifiers_and_wrap','clinic_note',[
  ('Patient name is Avery Fable; patient identifier is SYN-228.', [('patient_name','Avery Fable'),('patient_local_id','SYN-228')]),
  ('The packet gives two birth dates: 1975-03-11 and 1977-03-11.', [('patient_dob','1975-03-11'),('patient_dob','1977-03-11')]),
  ('Question from the GP: Review persistent', [('requested_service','Review persistent discomfort following exercise',1)]),
  ('  discomfort following exercise.', []),
  ('The separately recorded complaint is intermittent discomfort.', [('presenting_complaint','intermittent discomfort')]),
  ('Past operations: No prior operations reported.', [('surgical_history','No prior operations reported')]),
  ('The GP selected Routine priority.', [('requested_priority','Routine')]),
 ]),
 ('absent_report_and_cutoff','supplement',[
  ('Supplement for Mina Sample, DOB 1992-04-18, record SYN-771.', [('patient_name','Mina Sample'),('patient_dob','1992-04-18'),('patient_local_id','SYN-771')]),
  ('Quoted imaging entry: 2025-12-11: fictional scan describes no acute finding.', [('imaging_results','2025-12-11: fictional scan describes no acute finding')]),
  ('Document explicitly required: Prior imaging report.', [('required_reports','Prior imaging report')]),
  ('Receipt status: Prior imaging report not received.', [('report_inventory','Prior imaging report not received')]),
  ('TRANSMISSION INTERRUPTED — remaining pages absent.', []),
 ]),
 ('explicit_negatives_and_missing','referral_request',[
  ('Patient Noah Example, born 1958-01-07, identifier SYN-487.', [('patient_name','Noah Example'),('patient_dob','1958-01-07'),('patient_local_id','SYN-487')]),
  ('Prescription history: No prescribed medicines.', [('medications','No prescribed medicines')]),
  ('OTC history: No OTC medicines or supplements.', [('otc_medications','No OTC medicines or supplements')]),
  ('Allergy information was not provided.', [('allergies','not provided',False)]),
  ('Family history: No relevant family history reported.', [('family_history','No relevant family history reported')]),
  ('Consultation question: Advise on follow-up requirements.', [('requested_service','Advise on follow-up requirements')]),
  ('Sender priority: Unknown.', [('requested_priority','Unknown',False)]),
 ]),
]


def build(out):
    if out.exists():raise ValueError('Choose a new challenge directory.')
    out.mkdir(parents=True);rows=[]
    for i,(scenario,kind,body) in enumerate(CASES):
        uid=f'HC-{i+1:02d}';lines=[f'SYNTHETIC {kind.upper().replace("_"," ")} — fictional data only']
        expected=[];annotations=[]
        for text,facts in body:
            lines.append(text);number=len(lines)
            for fact in facts:
                field,value,*extra=fact;present=not extra or extra[0] is not False
                end=number+(extra[0] if extra and isinstance(extra[0],int) and not isinstance(extra[0],bool) else 0)
                annotations.append({'field':field,'value':value,'state':'found' if present else 'not_found','line':number,'end_line':end})
                if present:
                    candidate={'field':field,'value':value,'line':number}
                    if end>number:candidate['end_line']=end
                    expected.append(candidate)
        result={'document_type':kind,'candidates':expected,'incomplete':scenario=='absent_report_and_cutoff'}
        SparseExtraction.model_validate(result)
        source={'document_id':uid,'page':1,'source_lines':[{'line':n,'text':s} for n,s in enumerate(lines,1)]}
        rows.append({'id':uid,'family_id':uid,'split':'unseen','scenario':scenario,'source':source,'expected':result,'annotations':annotations,
                     'messages':[{'role':'system','content':'Replaced by the frozen selected prompt.'},{'role':'user','content':json.dumps(source,ensure_ascii=False)},
                                 {'role':'assistant','content':json.dumps(result,ensure_ascii=False,separators=(',',':'))}]})
    file=out/'unseen.jsonl';file.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    manifest={'synthetic_only':True,'review':'Six explicitly authored and span-annotated challenge documents. Not clinician review; never used to select weights.',
              'splits':{'unseen':{'records':len(rows),'sha256':hashlib.sha256(file.read_bytes()).hexdigest()}}}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();print(json.dumps(build(a.output),indent=2))
