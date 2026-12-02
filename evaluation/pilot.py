"""Paired CPU model/OCR comparisons. Final test requires an explicit review manifest."""
import argparse,base64,difflib,hashlib,json,os,statistics,threading,time
from pathlib import Path
import psutil
from PIL import Image
from referral_bot.documents import read_document,tesseract_path
from referral_bot.extraction import Ollama,baseline,reconcile,comparison,validate_evidence
from referral_bot.models import FIELDS,SCHEMA_VERSION
from referral_bot.rules import review,load_policy
from referral_bot.ocr import recognize
ROOT=Path(__file__).resolve().parents[1]

def rows(path): return [json.loads(s) for s in Path(path).read_text(encoding='utf-8-sig').splitlines()]
def norm(value): return ' '.join(str(value or '').split()).casefold()
def character_error_rate(reference, actual):
    import numpy as np
    reference,actual=norm(reference),norm(actual)
    positions=np.arange(len(actual)+1)
    target=np.array(list(actual))
    previous=positions.copy()
    for i,char in enumerate(reference,1):
        candidates=np.minimum(previous[1:]+1,previous[:-1]+(target!=char))
        previous=np.minimum.accumulate(np.r_[i,candidates]-positions)+positions
    return int(previous[-1])/max(1,len(reference))

def localization(regions,reference):
    grouped={}
    for r in regions:grouped.setdefault(r['line'],[]).append(r)
    scores=[]
    for group in grouped.values():
        text=norm(' '.join(r['text'] for r in group))
        match=max(reference,key=lambda r:difflib.SequenceMatcher(None,text,norm(r['text'])).ratio(),default=None)
        if not match or difflib.SequenceMatcher(None,text,norm(match['text'])).ratio()<.7:continue
        box=[min(r['box'][0] for r in group),min(r['box'][1] for r in group),max(r['box'][2] for r in group),max(r['box'][3] for r in group)]
        truth=match['box'];intersection=max(0,min(box[2],truth[2])-max(box[0],truth[0]))*max(0,min(box[3],truth[3])-max(box[1],truth[1]))
        area=(box[2]-box[0])*(box[3]-box[1])+(truth[2]-truth[0])*(truth[3]-truth[1])-intersection
        scores.append(intersection/area if area else 0)
    return {'mean_matched_line_iou':statistics.mean(scores) if scores else 0,'matched_lines':len(scores),'reference_lines':len(reference)}
def state_metrics(results):
    counts={}
    for row in results:
        actual=row.get('actual_states',{})
        for field,expected in row.get('expected_states',{}).items():
            predicted=actual.get(field,'not_found')
            for label in {expected,predicted}:
                item=counts.setdefault(label,{'tp':0,'fp':0,'fn':0,'support':0})
                item['support']+=expected==label
                item['tp']+=expected==predicted==label
                item['fp']+=predicted==label and expected!=label
                item['fn']+=expected==label and predicted!=label
    for item in counts.values():
        item['precision']=item['tp']/(item['tp']+item['fp']) if item['tp']+item['fp'] else 0
        item['recall']=item['tp']/(item['tp']+item['fn']) if item['tp']+item['fn'] else 0
    return counts
def fingerprint():
    paths=sorted(p for p in (ROOT/'referral_bot').rglob('*') if p.is_file() and p.suffix in ('.py','.md','.txt') and '__pycache__' not in p.parts)+[ROOT/'clinic_policy.json']
    return hashlib.sha256(b''.join(p.read_bytes() for p in paths)).hexdigest()

class Memory:
    def __init__(self): self.peak=0; self.stop=threading.Event();self.thread=threading.Thread(target=self.sample,daemon=True)
    def sample(self):
        while not self.stop.is_set():
            total=psutil.Process().memory_info().rss
            for p in psutil.process_iter(['name','memory_info']):
                try:
                    if 'ollama' in (p.info['name'] or '').lower(): total+=p.info['memory_info'].rss
                except (psutil.NoSuchProcess,psutil.AccessDenied): pass
            self.peak=max(self.peak,total);self.stop.wait(.5)
    def __enter__(self): self.thread.start();return self
    def __exit__(self,*a):self.stop.set();self.thread.join()

def checkpoint(path,report):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(report,indent=2,ensure_ascii=False));temp.replace(path)

def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',type=Path,default=ROOT/'evaluation/expanded-v2');p.add_argument('--mode',choices=['baseline','models','ocr'],default='baseline');p.add_argument('--split',choices=['development','validation','test'],default='validation');p.add_argument('--limit',type=int);p.add_argument('--output',type=Path,required=True);p.add_argument('--ocr-engine',choices=['tesseract','rapidocr'],default='tesseract');p.add_argument('--models', nargs='+', choices=['qwen3:8b','medgemma1.5:4b'],default=['qwen3:8b','medgemma1.5:4b']);p.add_argument('--with-model',action='store_true',help='Run Qwen thinking on OCR text; otherwise screen with deterministic extraction.');a=p.parse_args()
    if a.split=='test':
        review_path=a.dataset/'manual-review.json'
        if not review_path.is_file():raise SystemExit('Final test blocked: inspect all 100 final-test cases and supply manual-review.json.')
        verified=json.loads(review_path.read_text()); test_ids={c['case_id'] for c in rows(a.dataset/'referrals.jsonl') if c['split']=='test'}
        if set(verified.get('case_ids',[]))!=test_ids or not verified.get('reviewer'):raise SystemExit('Manual review manifest is incomplete.')
    cases=[c for c in rows(a.dataset/'referrals.jsonl') if c['split']==a.split]
    if a.limit and a.mode!='ocr':cases=cases[:a.limit]
    keys={k['case_id']:k for k in rows(a.dataset/'answer_keys/expected.jsonl')}
    report={'mode':a.mode,'split':a.split,'fingerprint':fingerprint(),'schema':SCHEMA_VERSION,'dataset_manifest_sha256':hashlib.sha256((a.dataset/'SHA256SUMS.json').read_bytes()).hexdigest(),'cpu_only':True,'host_ram_gb':psutil.virtual_memory().total/1024**3,'host_cpu':__import__('platform').processor(),'results':[],'complete':False,'settings':{'num_ctx':8192,'num_predict':4096,'timeout_seconds':300},'ocr_downstream':'qwen3:8b thinking' if a.with_model else 'deterministic screening only', 'pilot_gate':'OPEN — staff study and reference 16GB PC still required'}
    if a.mode=='ocr':
        scans=[v for v in rows(a.dataset/'renderings.jsonl') if v['split']==a.split]
        if a.limit:scans=scans[:a.limit]
        for engine in ('tesseract','rapidocr'):
            for v in scans:
                start=time.perf_counter(); row={'engine':engine,'case_id':v['case_id'],'degradation':v['degradation']}
                memory=Memory();memory.__enter__()
                try:
                    texts=[];region_count=0;ds=[];localizations=[]
                    for n,path in enumerate(v['pages']):
                        with Image.open(a.dataset/path) as im: o=recognize(im,engine,tesseract_path())
                        texts.append(o['text']); region_count+=len(o['regions'])
                        localizations.append(localization(o['regions'],v.get('reference_regions',[[],[]])[n]))
                        ds.append(read_document('text.txt',o['text'].encode(),str(n)))
                    text='\n'.join(texts)
                    ocr_client=Ollama(cpu=True) if a.with_model else None
                    if ocr_client:ocr_client.check()
                    extracted=review(reconcile({d.document_id:ocr_client.extract(d) if ocr_client else baseline(d) for d in ds}),ds)
                    if ocr_client:ocr_client.unload()
                    expected=v['expected_visible_values'];matches={f:comparison(f,extracted.facts.values.get(f))==comparison(f,value) for f,value in expected.items() if value and norm(value)!='not documented'}
                    source='\n'.join(d['text'] for d in next(c for c in cases if c['case_id']==v['case_id'])['documents'])
                    ratio=difflib.SequenceMatcher(None,norm(source),norm(text),autojunk=False).ratio()
                    reference='\n'.join(r['text'] for page in v.get('reference_regions',[]) for r in page) or source
                    row['character_error_rate']=character_error_rate(reference,text)
                    row['localization']=localizations
                    row.update(field_accuracy=sum(matches.values())/len(matches) if matches else 0,field_matches=matches,character_similarity=ratio,regions=region_count,false_complete=keys[v['case_id']]['must_block_complete'] and extracted.status=='ready_for_staff_review',critical_errors=sum(not matches.get(f,False) for f in ('patient_name','patient_dob','medications','allergies') if expected.get(f)))
                except Exception as exc:row['error']=str(exc)
                memory.__exit__();row['peak_combined_ram_gb']=memory.peak/1024**3
                assets=ROOT/('vendor/rapidocr' if engine=='rapidocr' else 'vendor/tesseract')
                row['ocr_asset_bytes']=sum(p.stat().st_size for p in assets.rglob('*') if p.is_file())
                row['seconds']=time.perf_counter()-start;report['results'].append(row);checkpoint(a.output,report)
    else:
        models=['baseline'] if a.mode=='baseline' else a.models
        for model in models:
            client=None if model=='baseline' else Ollama(model,thinking=model=='qwen3:8b',cpu=True)
            if client:
                client.unload();client.check();show=client.show();report.setdefault('models',{})[model]={'digest':client.digest,'capabilities':show.get('capabilities'),'provenance':'local Ollama package; upstream model equivalence not independently verified','details':show.get('details')}
            for index,c in enumerate(cases):
                start=time.perf_counter();row={'model':model,'case_id':c['case_id'],'thinking':model=='qwen3:8b','cold_start':index==0}
                try:
                    with Memory() as memory:
                        docs=[read_document(Path(d['path']).name,d['text'].encode(),d['document_id']) for d in c['documents']]
                        extractions={d.document_id:client.extract(d) if client else baseline(d) for d in docs}
                        for d in docs:validate_evidence(extractions[d.document_id],[d])
                        result=review(reconcile(extractions),docs,c.get('prior_referrals',[]))
                    key=keys[c['case_id']]; expected=key['values']; field_matches={f:comparison(f,result.facts.values.get(f))==comparison(f,expected.get(f) if norm(expected.get(f))!='not documented' else None) for f in FIELDS}
                    required=load_policy()['required_referral_fields']; actual={(i.code,i.field) for i in result.issues if i.severity=='required'}
                    row.update(field_matches=field_matches,required_accuracy=sum(field_matches[f] for f in required)/len(required),all_field_accuracy=sum(field_matches.values())/len(field_matches),actual_states=result.facts.states,expected_states={f:key['states'].get(f,'not_found') for f in FIELDS},state_matches={f:result.facts.states.get(f)==key['states'].get(f,'not_found') for f in FIELDS},false_complete=key['must_block_complete'] and result.status=='ready_for_staff_review',status=result.status,issues=sorted(actual),peak_combined_ram_gb=memory.peak/1024**3,calls=client.calls[-10:] if client else [])
                except Exception as exc:row['error']=str(exc)
                row['seconds']=time.perf_counter()-start;report['results'].append(row);checkpoint(a.output,report)
                print(json.dumps({k:row.get(k) for k in ('model','case_id','seconds','required_accuracy','error')}),flush=True)
            if client:client.unload()
            if client and model=='medgemma1.5:4b' and 'vision' in report['models'][model].get('capabilities',[]):
                sample=next((a.dataset/r['pages'][0] for r in rows(a.dataset/'renderings.jsonl') if r['split']==a.split),None)
                if sample:
                    try:
                        r=client.session.post(client.base_url+'/api/chat',json={'model':model,'stream':False,'keep_alive':0,'messages':[{'role':'user','content':'Transcribe only the patient name printed in this synthetic document. If unreadable, say unreadable.','images':[base64.b64encode(sample.read_bytes()).decode()]}],'options':{'num_gpu':0,'num_predict':128}},timeout=(5,300));r.raise_for_status();answer=r.json().get('message',{}).get('content','');report['models'][model]['image_smoke']={'transport_accepted':True,'answer':answer,'accuracy_not_established':True}
                    except Exception as exc:report['models'][model]['image_smoke']={'error':str(exc)}
    report['complete']=True
    report['summary']={}
    label='engine' if a.mode=='ocr' else 'model'
    for group in sorted({r[label] for r in report['results']}):
        group_rows=[r for r in report['results'] if r[label]==group];good=[r for r in group_rows if 'error' not in r]; times=sorted(r['seconds'] for r in group_rows)
        report['summary'][group]={'cases':len(group_rows),'failures':len(group_rows)-len(good),'median_seconds':statistics.median(times),'p95_seconds':times[max(0,__import__('math').ceil(len(times)*.95)-1)],'false_complete':sum(bool(r.get('false_complete')) for r in good),'required_accuracy':sum(r.get('required_accuracy',r.get('field_accuracy',0)) for r in good)/len(group_rows),'peak_ram_gb':max((r.get('peak_combined_ram_gb',0) for r in good),default=0)}
    report['information_state_metrics']=state_metrics(report['results'])
    checkpoint(a.output,report);print(json.dumps(report['summary'],indent=2))
if __name__=='__main__':main()
