"""Twelve authored synthetic packets; one bounded runtime check, not a benchmark."""
import argparse
import copy
import hashlib
import json
import os
import time
from datetime import date
from pathlib import Path
from referral_bot.policy import load_policy
from referral_bot.extraction import Ollama, comparison
from referral_bot.models import NEW_FIELDS
from referral_bot.service import add_upload, process
from referral_bot.storage import Store
from referral_bot.rules import review

ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 11, 11)
# Answer keys are authored here, independently of the parser/model being checked.
SCENARIOS = [
 ('complete-coverage', {'coverage_status':'Insured','insurance':'Fictional Fern Plan','insurance_member_id':'000123','insurance_group_number':'00007','secondary_coverage':'Yes','secondary_insurance':'Fictional Moss Plan','secondary_insurance_member_id':'000456','secondary_insurance_group_number':'00009','authorization_required':'Yes','authorization_status':'Approved','authorization_number':'SYN-AUTH-001','authorization_expiry_date':'2027-11-30','authorization_signoff':'Signed by Synthetic Avery on 2026-11-01','referring_npi':'1234567893'}, [], {}),
 ('self-pay-narrative', {'coverage_status':'Self-pay','secondary_coverage':'No secondary coverage','authorization_required':'Not required','consultation_type':'Second opinion','active_problems':'No active problems reported','diagnosis_codes':'R00.2','medications':'No medications','allergies':'No known drug allergies'}, [], {}),
 ('missing-primary-member', {'coverage_status':'Insured','insurance':'Fictional Birch Plan','authorization_required':'No'}, ['conditional_missing'], {}),
 ('missing-secondary-member', {'coverage_status':'Insured','insurance':'Fictional Cedar Plan','insurance_member_id':'000800','secondary_coverage':'Yes','secondary_insurance':'Fictional Willow Plan'}, ['conditional_missing'], {}),
 ('pending-authorization-narrative', {'authorization_required':'Required','authorization_status':'Pending','authorization_number':'SYN-PENDING-05','consultation_type':'Co-management'}, ['authorization_approval'], {}),
 ('expired-authorization', {'authorization_required':'Yes','authorization_status':'Approved','authorization_expiry_date':'2026-10-01','authorization_number':'SYN-OLD-06'}, ['authorization_expired'], {}),
 ('missing-signoff', {'authorization_required':'Yes','authorization_status':'Approved','authorization_number':'SYN-AUTH-07','authorization_expiry_date':'2027-01-01'}, ['conditional_missing'], {'require_authorization_signoff':True}),
 ('report-mention-narrative', {'required_reports':'MRI brain report','imaging_results':'MRI brain report is not attached','report_inventory':'MRI brain report attached'}, ['missing_report'], {}),
 ('actual-pathology-procedure', {'consultation_type':'Procedure','active_problems':'Fictional persistent lesion','diagnosis_codes':'R21'}, [], {'specialty_reports':{'Cardiology':[{'name':'PATHOLOGY REPORT','kind':'pathology_results','aliases':[],'max_age_days':30},{'name':'PROCEDURE NOTE','kind':'procedure_notes','aliases':[],'max_age_days':30}]}}),
 ('vague-question', {'requested_service':'Evaluate patient','referrer_phone':'202-555-0184','referrer_fax':'202-555-0185'}, ['vague_question'], {}),
 ('wrong-patient-invalid-contacts', {'patient_phone':'123','referring_npi':'1234567894','required_reports':'PATHOLOGY REPORT'}, ['invalid_format','attachment_patient_mismatch','missing_report'], {}),
 ('stale-conflicting-lists', {'medications':'Current: Fictional Example A 2.5 mg','medication_reconciliation_date':'2025-01-01','allergy_review_date':'2025-02-01','problem_list_review_date':'2025-02-01','allergies':'Fictional agent B: rash','active_problems':'Fictional symptom under assessment'}, ['freshness_unverified','clinical_currentness_conflict'], {'freshness_days':{'medications':30,'allergies':30,'active_problems':30}}),
]
NARRATIVE = {
 'coverage_status':'The coverage disposition is {v}.', 'secondary_coverage':'Secondary coverage is recorded as {v}.',
 'authorization_required':'Prior authorization is explicitly {v}.', 'authorization_status':'The authorization status is {v}.',
 'authorization_number':'The authorization number is {v}.', 'consultation_type':'The stated consultation type is {v}.',
 'active_problems':'The active problem list says {v}.', 'diagnosis_codes':'The explicitly documented ICD-10 codes are {v}.',
 'medications':'The medication list states {v}.', 'allergies':'The allergy list states {v}.',
 'required_reports':'The referral requires the {v}.', 'imaging_results':'The imaging documentation states {v}.',
 'report_inventory':'The transmission cover sheet claims {v}.',
}


def build(directory):
    from evaluation.expansion import write_pdf
    from PIL import Image, ImageDraw, ImageFont
    directory = Path(directory)
    if directory.exists():
        raise ValueError('Use a new fixture directory; existing packets/keys are never overwritten.')
    (directory / 'packets').mkdir(parents=True)
    (directory / 'answer_keys').mkdir()
    manifest = []
    for index, (scenario, extra, blocking, settings) in enumerate(SCENARIOS, 1):
        uid = f'CL3-{index:02d}'
        folder = directory / 'packets' / uid
        folder.mkdir()
        base = {'patient_name':f'Synthetic Intake Person {index:02d}','patient_dob':'1982-03-17','patient_phone':f'202-555-{100+index:04d}',
                'patient_local_id':uid,'referring_clinician':'Dr Synthetic Avery','referring_organization':'Fictional Leaf Practice',
                'referrer_contact':'referrals@example.invalid','requested_specialty':'Cardiology',
                'requested_service':'Assess documented episodic palpitations.','referral_date':'2026-11-01'}
        base.update(extra)
        entries = list(base.items())
        if index == 12:
            entries.append(('medications', 'Discontinued: Fictional Example A 2.5 mg'))
        narrative = index in (2, 5, 8)
        text = 'SYNTHETIC REFERRAL — fictional; not for clinical use\n' + '\n'.join(
            NARRATIVE[f].format(v=v) if narrative and f in NARRATIVE else f.replace('_',' ').capitalize() + ': ' + v for f,v in entries)
        (folder / 'referral.txt').write_text(text, encoding='utf-8')
        write_pdf(folder / 'referral.pdf', [text])
        upload = 'referral.pdf'
        if index in (3, 6, 12):
            image = Image.new('RGB', (1900, 2300), 'white')
            draw = ImageDraw.Draw(image)
            font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 25)
            draw.multiline_text((65,70), text, font=font, fill='#222222', spacing=16)
            image.save(folder / 'referral-scan.png')
            upload = 'referral-scan.png'
        expected = {upload: entries}
        uploads = [upload]
        if index in (9,11):
            name = base['patient_name'] if index == 9 else 'Synthetic Different Patient'
            report_entries = [('patient_name',name),('patient_local_id',uid),('pathology_results','2026-11-05: Fictional specimen shows no atypia.')]
            report = 'SYNTHETIC PATHOLOGY REPORT\n' + '\n'.join(f.replace('_',' ').capitalize()+': '+v for f,v in report_entries[:2]) + '\nReport date: 2026-11-05\nPathology results: ' + report_entries[2][1]
            (folder/'pathology.txt').write_text(report,encoding='utf-8')
            uploads.append('pathology.txt');expected['pathology.txt']=report_entries
            if index == 9:
                procedure_entries=[('patient_name',name),('patient_local_id',uid),('procedure_notes','2026-11-05: Fictional sample procedure completed without reported complication.')]
                (folder/'procedure.txt').write_text('SYNTHETIC PROCEDURE NOTE\n'+'\n'.join(f.replace('_',' ').capitalize()+': '+v for f,v in procedure_entries[:2])+'\nProcedure date: 2026-11-05\nProcedure notes: '+procedure_entries[2][1],encoding='utf-8')
                uploads.append('procedure.txt');expected['procedure.txt']=procedure_entries
        key={'id':uid,'scenario':scenario,'expected':expected,'blocking_codes':blocking,'settings':settings,'as_of':AS_OF.isoformat()}
        (directory/'answer_keys'/f'{uid}.json').write_text(json.dumps(key,indent=2)+'\n',encoding='utf-8')
        manifest.append({'id':uid,'scenario':scenario,'uploads':uploads,'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}})
    (directory/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    (directory/'README.txt').write_text('Twelve authored SYNTHETIC administrative completeness packets. Fictional; not for clinical use.\nThree cases have narrative additions; three use scanned PNG uploads. Text/PDF alternatives are not independent cases.\nAnswer keys are separate from model inputs. Expected values were authored independently of parser/model output.\nFixed assessment date: 2026-11-11. One runtime pass per packet; normal bounded repair applies.\n',encoding='utf-8')


def run(directory, output):
    directory, output = Path(directory), Path(output)
    output.mkdir(parents=True,exist_ok=True)
    os.environ.setdefault('REFERRAL_OLLAMA_URL','http://127.0.0.1:11435')
    manifest=json.loads((directory/'manifest.json').read_text())
    client=Ollama()
    client.check()
    base_policy = load_policy()
    for row in manifest:
        destination=output/(row['id']+'.json')
        if destination.exists():
            print(row['id']+' already recorded; skipping, never repeating.',flush=True)
            continue
        key=json.loads((directory/'answer_keys'/(row['id']+'.json')).read_text())
        case_dir=output/row['id']
        if case_dir.exists():
            raise ValueError('An unrecorded case directory exists; inspect before resuming.')
        case_dir.mkdir()
        policy=copy.deepcopy(base_policy)
        policy['completeness'].update(key['settings'])
        policy_file=case_dir/'policy.json'
        policy_file.write_text(json.dumps(policy),encoding='utf-8')
        os.environ['REFERRAL_POLICY_PATH']=str(policy_file.resolve())
        store=Store(case_dir/'storage');cid=store.new_case('Synthetic '+row['id'])
        start=time.perf_counter();client.calls=[];client.retries=0
        record={'id':row['id'],'scenario':row['scenario'],'model':client.model,'model_digest':client.digest,
                'prompt_digest':client.prompt_digest,'prompt_version':client.prompt_version,'thinking':client.thinking,'num_ctx':8192,'num_predict':client.num_predict,'seed':client.seed,'as_of':key['as_of']}
        print('START '+row['id']+' '+row['scenario'],flush=True)
        try:
            for filename in row['uploads']:
                data=(directory/'packets'/row['id']/filename).read_bytes()
                if hashlib.sha256(data).hexdigest()!=row['files'][filename]:raise ValueError('Frozen packet hash changed.')
                add_upload(store,cid,filename,data)
            result=process(store,cid,client=client)
            result=review(result.facts,store.documents(cid),policy=policy,as_of=AS_OF)
            docs={d.filename:d for d in store.documents(cid)}
            expected={(docs[name].document_id,f,comparison(f,v)) for name,pairs in key['expected'].items() for f,v in pairs}
            predicted={(c.evidence.document_id,c.field,comparison(c.field,c.value)) for c in result.facts.candidates}
            by_name={d.document_id:d.filename for d in docs.values()}
            display=lambda values:[{'file':by_name[d],'field':f,'value':v} for d,f,v in sorted(values)]
            required=[i for i in result.issues if i.severity=='required' and not i.resolved]
            present={i.code for i in required}
            record.update(error=None,recovered=len(expected&predicted),reference=len(expected),missed=display(expected-predicted),extra=display(predicted-expected),
                          new_fields_recovered=sum(f in NEW_FIELDS for _,f,_ in expected&predicted),new_fields_reference=sum(f in NEW_FIELDS for _,f,_ in expected),
                          required_issues=[i.model_dump() for i in required],expected_blockers=key['blocking_codes'],missing_blockers=sorted(set(key['blocking_codes'])-present),
                          false_complete=bool(key['blocking_codes']) and not required,result=result.model_dump(),ocr=[{'file':d.filename,'methods':[p.method for p in d.pages]} for d in docs.values()])
        except Exception as exc:
            record.update(error=str(exc),false_complete=False,missing_blockers=key['blocking_codes'])
        record.update(seconds=round(time.perf_counter()-start,3),calls=client.calls,retries=client.retries)
        destination.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
        print('END '+row['id']+' '+('FAILED '+record['error'] if record['error'] else f"recovered {record['recovered']}/{record['reference']}; missing blockers {record['missing_blockers']}"),flush=True)
    records=[json.loads(p.read_text()) for p in output.glob('CL3-*.json')]
    summary={'packets':len(records),'failures':sum(bool(r['error']) for r in records),'false_complete':sum(r['false_complete'] for r in records),
             'missing_blocker_cases':[r['id'] for r in records if r['missing_blockers']],
             'recovered':sum(r.get('recovered',0) for r in records),'reference':sum(r.get('reference',0) for r in records),
             'extra':sum(len(r.get('extra',[])) for r in records),'new_fields_recovered':sum(r.get('new_fields_recovered',0) for r in records),
             'new_fields_reference':sum(r.get('new_fields_reference',0) for r in records)}
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary),flush=True)


def replay(directory, output):
    """Reapply final deterministic checks to saved outputs; never call the model."""
    from referral_bot.extraction import cross_check, reconcile, validate_evidence
    from referral_bot.models import CaseReview, Extraction
    directory, output = Path(directory), Path(output)
    base_policy = json.loads((output/'CL3-01'/'policy.json').read_text())
    records=[]
    for path in sorted(output.glob('CL3-*.json')):
        initial=json.loads(path.read_text())
        key=json.loads((directory/'answer_keys'/(initial['id']+'.json')).read_text())
        if initial['error']:
            records.append({'id':initial['id'],'error':initial['error']});continue
        store=Store(output/initial['id']/'storage')
        cid=store.list_cases()[0]['id']
        documents=store.documents(cid)
        old=CaseReview.model_validate(initial['result'])
        extractions={}
        for doc in documents:
            extraction=Extraction(document_type=old.facts.document_types.get(doc.document_id,'other'),
                candidates=[c for c in old.facts.candidates if c.evidence.document_id==doc.document_id],incomplete=old.facts.incomplete)
            extraction=cross_check(doc,extraction)
            validate_evidence(extraction,documents)
            extractions[doc.document_id]=extraction
        policy=copy.deepcopy(base_policy)
        policy['completeness'].update(key['settings'])
        result=review(reconcile(extractions),documents,policy=policy,as_of=AS_OF)
        by_name={d.filename:d for d in documents}
        expected={(by_name[name].document_id,f,comparison(f,v)) for name,pairs in key['expected'].items() for f,v in pairs}
        predicted={(c.evidence.document_id,c.field,comparison(c.field,c.value)) for c in result.facts.candidates}
        required=[i for i in result.issues if i.severity=='required' and not i.resolved]
        missing=sorted(set(key['blocking_codes'])-{i.code for i in required})
        records.append({'id':initial['id'],'error':None,'recovered':len(expected&predicted),'reference':len(expected),
            'extra':len(predicted-expected),'new_fields_recovered':sum(f in NEW_FIELDS for _,f,_ in expected&predicted),
            'new_fields_reference':sum(f in NEW_FIELDS for _,f,_ in expected),'missing_blockers':missing,
            'false_complete':bool(key['blocking_codes']) and not required,'result':result.model_dump()})
    summary={'packets':len(records),'inference_repeated':False,'failures':sum(bool(r['error']) for r in records),
        'false_complete':sum(r.get('false_complete',False) for r in records),
        'missing_blocker_cases':[r['id'] for r in records if r.get('missing_blockers')],
        **{name:sum(r.get(name,0) for r in records) for name in ('recovered','reference','extra','new_fields_recovered','new_fields_reference')},
        'evidence_errors':0,'processing_sha256':{name:hashlib.sha256((ROOT/'referral_bot'/name).read_bytes()).hexdigest() for name in ('extraction.py','models.py','rules.py','completeness.py','policy.py')}}
    (output/'final-replay.json').write_text(json.dumps({'summary':summary,'results':records},indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--build',type=Path)
    parser.add_argument('--run',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--replay',type=Path)
    args=parser.parse_args()
    if args.build:build(args.build)
    if args.run:
        if not args.output:parser.error('--run requires --output')
        run(args.run,args.output)
    if args.replay:
        if not args.output:parser.error('--replay requires --output with saved original outputs')
        replay(args.replay,args.output)
