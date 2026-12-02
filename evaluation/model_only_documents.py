"""Raw first-pass accuracy using the app's existing per-document request format."""
import argparse,hashlib,json,time
from pathlib import Path
from referral_bot.extraction import Ollama,SYSTEM,CompactExtraction
from evaluation.model_only import ROOT,read_rows,select_cases,score_document,summarize,checkpoint,DocumentAnswer

PROMPT = SYSTEM + '\nOutput shape: {"document_type":"referral_request","candidates":[{"field":"patient_name","value":"copied name","line":1}],"incomplete":false}. The candidates array must contain ALL present facts; do not omit it.'


def accept(data,document_id):
    if data.get('done_reason')=='length' or not data.get('done',False):
        raise ValueError('Truncated or incomplete response; no facts accepted.')
    parsed=CompactExtraction.model_validate_json(data.get('message',{}).get('content',''))
    return DocumentAnswer(document_id=document_id,**parsed.model_dump())


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--models',nargs='+',choices=['qwen3:8b','medgemma1.5:4b'],default=['qwen3:8b','medgemma1.5:4b'])
    p.add_argument('--limit',type=int,default=30);a=p.parse_args()
    if not 1 <= a.limit <= 30:p.error('--limit must be between 1 and 30')
    if a.output.exists():raise SystemExit('Choose a new output directory.')
    a.output.mkdir(parents=True)
    selected=select_cases([c for c in read_rows(ROOT/'evaluation/expanded-v2/referrals.jsonl') if c['split']=='validation'])
    selected=selected[:a.limit]
    schema=CompactExtraction.model_json_schema()
    report={'complete':False,'scope':'Raw first-pass per-document extraction using the app prompt and schema, think:false for both models, no label-parser assistance, no repairs, no OCR and no business-rule scoring.',
            'cases_per_model':len(selected),'documents_per_model':sum(len(c['documents']) for c in selected),'case_ids':[c['case_id'] for c in selected],
            'settings':{'think':False,'temperature':0,'num_ctx':8192,'num_predict':4096,'timeout_seconds':300,'hardware':'automatic GPU/CPU selection'},
            'prompt':PROMPT,'schema':schema,'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'scorer_sha256':hashlib.sha256((ROOT/'evaluation/model_only.py').read_bytes()).hexdigest(),
            'input_sha256':hashlib.sha256(json.dumps(selected,sort_keys=True).encode()).hexdigest(),
            'reference_note':'Explicit per-document fixture labels used only for scoring. Extra source-supported facts can be valid but unannotated. Failures count as missed fields. No final-test cases used.',
            'models':{},'results':[],'summaries':{}}
    checkpoint(a.output/'results.json',report)
    for model in a.models:
        client=Ollama(model,thinking=False);client.check();client.unload()
        report['models'][model]={'digest':client.digest,'details':client.show().get('details')}
        folder=a.output/model.replace(':','-');folder.mkdir();completed=[]
        for index,case in enumerate(selected,1):
            start=time.perf_counter();scores=[];errors=[];raw_docs=[]
            for source in case['documents']:
                content={'document_id':source['document_id'],'page':1,'source_lines':[{'line':n,'text':line} for n,line in enumerate(source['text'].splitlines(),1)]}
                raw={};answer=None;error=None;before=time.perf_counter()
                try:
                    response=client.session.post(client.base_url+'/api/chat',json={'model':model,'think':False,'stream':False,'keep_alive':'10m','messages':[{'role':'system','content':PROMPT},{'role':'user','content':json.dumps(content)}],'format':schema,'options':{'temperature':0,'num_ctx':8192,'num_predict':4096}},timeout=(5,300))
                    response.raise_for_status();data=response.json()
                    raw={'content':data.get('message',{}).get('content',''),'thinking_present':bool(data.get('message',{}).get('thinking')),'metadata':{k:v for k,v in data.items() if k!='message'}}
                    answer=accept(data,source['document_id'])
                except Exception as exc:error=str(exc);errors.append(source['document_id']+': '+error)
                scores.append(score_document(source,answer,error))
                raw_docs.append({'document_id':source['document_id'],'request':content,'raw_response':raw,'error':error,'seconds':round(time.perf_counter()-before,3)})
            row={'model':model,'case_id':case['case_id'],'scenario':case['scenario'],'specialty':case['specialty'],'seconds':round(time.perf_counter()-start,3),'error':'; '.join(errors) or None,'documents':scores}
            (folder/(case['case_id']+'.json')).write_text(json.dumps({'score':row,'raw_documents':raw_docs},indent=2,ensure_ascii=False),encoding='utf-8')
            completed.append(row);report['results'].append(row);report['summaries'][model]=summarize(completed);checkpoint(a.output/'results.json',report)
            print(json.dumps({'model':model,'completed':index,'of':len(selected),'seconds':row['seconds'],'failed_documents':sum(bool(s['failure']) for s in scores),'populated_accuracy_so_far':round(report['summaries'][model]['populated_field_accuracy'],4)}),flush=True)
        client.unload()
    report['complete']=True;checkpoint(a.output/'results.json',report);print(json.dumps(report['summaries'],indent=2),flush=True)

if __name__=='__main__':main()
