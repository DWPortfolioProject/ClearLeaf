"""Capture fresh final model responses before label cross-checking; synthetic data only."""
import hashlib,json,time
from pathlib import Path
from referral_bot.extraction import Ollama,SYSTEM,CompactExtraction
root=Path(__file__).resolve().parents[1]
source=(root/'evaluation/expanded-v2/cases/P2-00-030/clinic-note.txt').read_text(encoding='utf-8')
output=root/'evaluation/results/response-examples';output.mkdir(exist_ok=True)
(output/'source.txt').write_text(source,encoding='utf-8')
content=json.dumps({'document_id':'example-clinic-note','page':1,'source_lines':[{'line':n,'text':line} for n,line in enumerate(source.splitlines(),1)]})
report={'notice':'Fresh captures, not original benchmark responses. No deterministic cross-check or repair. Current prompt. GPU use allowed; timings not comparable to CPU benchmarks.','source_sha256':hashlib.sha256(source.encode()).hexdigest(),'results':[]}
for model,thinking in [('qwen3:8b',True),('medgemma1.5:4b',False)]:
 client=Ollama(model,thinking=thinking)
 client.check()
 start=time.perf_counter()
 try:
  raw=client.complete(SYSTEM,content,CompactExtraction.model_json_schema())
  parsed=CompactExtraction.model_validate_json(raw)
  row={'model':model,'thinking_requested':thinking,'model_digest':client.digest,'seconds':round(time.perf_counter()-start,2),'candidate_count':len(parsed.candidates),'response':json.loads(raw),'calls':client.calls}
  (output/(model.split(':')[0]+'.json')).write_text(json.dumps(row,indent=2,ensure_ascii=False),encoding='utf-8')
  print(json.dumps(row,ensure_ascii=False),flush=True)
 except Exception as exc:
  row={'model':model,'error':str(exc)};print(json.dumps(row),flush=True)
 finally:
  client.unload()
 report['results'].append(row)
 (output/'comparison.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
