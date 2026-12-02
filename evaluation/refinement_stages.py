"""Compare saved adapter, merge and export stages with identical sources/settings."""
import argparse
import hashlib
import json
from pathlib import Path
from evaluation.qlora_compare import gate, summarize, save_report


def compare_stages(entries):
    results=[];fingerprint=None;reference=None
    for entry in entries:
        file=Path(entry['path']);report=json.loads(file.read_text(encoding='utf-8'))
        if not report.get('complete'):raise ValueError(f'Incomplete stage: {file}')
        if entry.get('condition'):
            name=entry['condition'];condition=next(c for c in report['conditions'] if c['name']==name)
            rows=report['results'][name];options=condition['effective_options'];schema=condition['schema']
            prompt_sha=hashlib.sha256(condition['prompt'].encode()).hexdigest()
            prefix_sha=condition['prefix_sha256']
            if not condition.get('prepared_prompts'):raise ValueError('Export-stage comparison requires byte-matched prepared prefixes.')
        else:
            rows=report['results'];options=report['options'];schema=report['schema'];prompt_sha=report['prompt_sha256'];prefix_sha=report['prefix_sha256']
        effective={k:options.get(k,default) for k,default in [('temperature',0),('num_predict',2048),('seed',20261111)]}
        if effective['temperature']>0:effective.update(top_p=options.get('top_p',.8),top_k=options.get('top_k',20))
        current=(report['source_sha256'],prompt_sha,prefix_sha,json.dumps(schema,sort_keys=True),json.dumps(effective,sort_keys=True),[r['id'] for r in rows])
        if fingerprint is not None and fingerprint!=current:raise ValueError('Stage sources, prompt, grammar, decoding or case IDs differ.')
        fingerprint=current;reference=reference or rows
        results.append({'stage':entry['name'],'path':str(file),'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),
                        'summary':summarize(rows),'gate_vs_adapter':gate(reference,rows)})
    if len(results)<3:raise ValueError('At least adapter, merged and quantized stages are required.')
    return {'complete':True,'stages':results,'source_sha256':fingerprint[0],
            'note':'HF and Ollama have different kernels and grammar implementations. F16-GGUF versus Q4-GGUF under the same Ollama backend isolates quantization more closely.'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise SystemExit('Choose a new report file.')
    result=compare_stages(json.loads(a.manifest.read_text()));save_report(a.output,result)
    print(json.dumps({s['stage']:s['summary'] for s in result['stages']},indent=2))
