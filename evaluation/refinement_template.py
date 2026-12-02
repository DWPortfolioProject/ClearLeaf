"""Capture and verify the deployed Ollama prompt prefix using its returned context IDs."""
import argparse
import hashlib
import json
from pathlib import Path
from transformers import AutoTokenizer
from referral_bot.extraction import Ollama


def render(template,system,user):
    return template['before_system']+system+template['between']+user+template['after_user']


def capture(data,prompt,tokenizer_path,output):
    if output.exists():raise ValueError('Choose a new template artifact.')
    tokenizer=AutoTokenizer.from_pretrained(tokenizer_path,local_files_only=True)
    rows=[json.loads(s) for s in data.read_text(encoding='utf-8').splitlines()]
    assert all(r['split']=='dev' for r in rows)
    system=prompt.read_text(encoding='utf-8');client=Ollama(thinking=False);client.check();template=None;cases=[]
    for row in rows:
        user=json.dumps(row['source'],ensure_ascii=False)
        response=client.session.post(client.base_url+'/api/generate',json={'model':client.model,'system':system,'prompt':user,
            'think':False,'stream':False,'options':{'temperature':0,'seed':20261110,'num_ctx':8192,'num_predict':1}},timeout=(5,60))
        response.raise_for_status();answer=response.json();count=answer.get('eval_count',0)
        assert count>0 and answer.get('context'),'Ollama did not expose context token IDs.'
        ids=answer['context'][:-count];prefix=tokenizer.decode(ids,skip_special_tokens=False)
        assert tokenizer.encode(prefix,add_special_tokens=False)==ids,'HF and deployed tokenizer IDs differ.'
        if template is None:
            before,found,rest=prefix.partition(system);assert found
            between,found,after=rest.partition(user);assert found
            template={'before_system':before,'between':between,'after_user':after}
        assert render(template,system,user)==prefix,'Prompt rendering is not stable across documents.'
        cases.append({'id':row['id'],'prefix_token_count':len(ids),'prefix_sha256':hashlib.sha256(prefix.encode()).hexdigest()})
        print(json.dumps(cases[-1]),flush=True)
    result={'template':template,'cases':cases,'passed':True,'model_digest':client.digest,
            'source_data_sha256':hashlib.sha256(data.read_bytes()).hexdigest(),'prompt_sha256':hashlib.sha256(system.encode()).hexdigest(),
            'note':'Exact context IDs from /api/generate under the deployed template; final raw-versus-chat comparison checks endpoint parity.'}
    output.write_text(json.dumps(result,indent=2),encoding='utf-8');return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,required=True);p.add_argument('--prompt',type=Path,required=True)
    p.add_argument('--tokenizer',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    capture(a.data,a.prompt,a.tokenizer,a.output)
