"""Local constrained generation for loaded adapters and merged checkpoints."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import torch
from lmformatenforcer import JsonSchemaParser
from lmformatenforcer.integrations.transformers import (
    build_token_enforcer_tokenizer_data, build_transformers_prefix_allowed_tokens_fn)
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, set_seed
from peft import PeftModel

from referral_bot.refinement_contract import CompactExtraction
from referral_bot.extraction_contract import SparseExtraction
from referral_bot.refinement_contract import SCHEMA
from evaluation.qlora_compare import detailed_score, summarize, save_report, source_fingerprint, prefix_fingerprint


def prompt_text(row, tokenizer, system=None, template=None):
    if template is not None:
        from evaluation.refinement_template import render
        return render(template,system or row['messages'][0]['content'],json.dumps(row['source'],ensure_ascii=False))
    messages = [{'role':'system','content':system or row['messages'][0]['content']},
                {'role':'user','content':json.dumps(row['source'],ensure_ascii=False)}]
    messages[-1]['content'] += ' /no_think'
    return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)


def prompt_ids(row, tokenizer, system=None, template=None):
    return tokenizer.encode(prompt_text(row,tokenizer,system,template),add_special_tokens=False)


def evaluate(model, tokenizer, rows, options, progress=None, system=None, schema=None, template=None):
    was_training = model.training
    model.eval()
    tokenizer_data = getattr(tokenizer,'_referral_tokenizer_data',None)
    if tokenizer_data is None:
        tokenizer_data=build_token_enforcer_tokenizer_data(tokenizer)
        tokenizer._referral_tokenizer_data=tokenizer_data
    base = model.get_base_model() if hasattr(model, 'get_base_model') else model
    # Training keeps the frozen head in BF16 while norms may output FP32.
    hook = base.lm_head.register_forward_pre_hook(lambda m, args: (args[0].to(m.weight.dtype),))
    results = []
    schema = schema or SCHEMA
    prepared={row['id']:prompt_ids(row,tokenizer,system,template) for row in rows}
    prefix_sha=prefix_fingerprint([{'id':row['id'],'token_ids_sha256':hashlib.sha256(json.dumps(prepared[row['id']]).encode()).hexdigest()} for row in rows])
    try:
        for row in rows:
            before=time.perf_counter(); raw='';error=None;parsed=None;contract_error=None;tokens=0;failure_kind=None
            try:
                set_seed(options.get('seed',20261111))
                assert len(prepared[row['id']])+options.get('num_predict',2048)<=options.get('num_ctx',8192),'Context budget exceeded.'
                ids=torch.tensor([prepared[row['id']]],device=base.get_input_embeddings().weight.device)
                temperature=options.get('temperature',0)
                kwargs={'do_sample':temperature>0,'temperature':temperature if temperature>0 else None,
                        'top_p':options.get('top_p',.8) if temperature>0 else None,
                        'top_k':options.get('top_k',20) if temperature>0 else None,
                        'repetition_penalty':1.0,'max_new_tokens':options.get('num_predict',2048),
                        'max_time':options.get('max_time',300),'use_cache':True,
                        'logits_to_keep':1,
                        'pad_token_id':tokenizer.eos_token_id,'eos_token_id':tokenizer.eos_token_id,
                        'prefix_allowed_tokens_fn':build_transformers_prefix_allowed_tokens_fn(tokenizer_data,JsonSchemaParser(schema))}
                with torch.inference_mode():
                    generated=model.generate(input_ids=ids,attention_mask=torch.ones_like(ids),**kwargs)[0,len(ids[0]):]
                tokens=len(generated);raw=tokenizer.decode(generated,skip_special_tokens=True)
                if not tokens or generated[-1].item()!=tokenizer.eos_token_id:
                    failure_kind='output_limit' if tokens>=options.get('num_predict',2048) else 'time_limit'
                    raise ValueError('Generation reached its token/time limit without EOS; no partial answer accepted.')
                parsed=CompactExtraction.model_validate_json(raw)
                try:SparseExtraction.model_validate_json(raw)
                except ValueError as exc:contract_error=str(exc)
                del ids,generated
            except Exception as exc:
                error=f'{type(exc).__name__}: {exc}'
                failure_kind=failure_kind or ('memory' if isinstance(exc,torch.OutOfMemoryError) else 'invalid_output')
                if isinstance(exc,torch.OutOfMemoryError):torch.cuda.empty_cache()
            item={'id':row['id'],'seconds':round(time.perf_counter()-before,3),'error':error,
                  'contract_error':contract_error,'failure_kind':failure_kind,'raw':raw,'metadata':{'eval_count':tokens},
                  'score':detailed_score(row,parsed,error)}
            results.append(item)
            if progress:progress(results)
            print(json.dumps({'validation_id':row['id'],'seconds':item['seconds'],'tp':item['score']['tp'],
                              'fp':item['score']['fp'],'fn':item['score']['fn'],'error':error}),flush=True)
    finally:
        hook.remove()
        model.train(was_training)
    return {'results':results,'summary':summarize(results),'complete':True,'options':options,
            'backend':'Transformers + lm-format-enforcer','schema':schema,
            'source_sha256':source_fingerprint(rows),
            'prefix_sha256':prefix_sha,
            'prompt_sha256':hashlib.sha256((system or rows[0]['messages'][0]['content']).encode()).hexdigest()}


def main():
    p=argparse.ArgumentParser();p.add_argument('--base',type=Path,required=True)
    p.add_argument('--adapter',type=Path);p.add_argument('--precision',choices=['nf4','bf16'],required=True)
    p.add_argument('--data',type=Path,required=True);p.add_argument('--ids',nargs='+',required=True)
    p.add_argument('--options',type=Path,required=True);p.add_argument('--prompt',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise SystemExit('Choose a new output file.')
    rows=[json.loads(s) for s in a.data.read_text(encoding='utf-8').splitlines()]
    rows=[r for r in rows if r['id'] in a.ids]
    assert len(rows)==len(a.ids) and all(r['split']!='unseen' for r in rows)
    torch.set_num_threads(8)
    configuration=json.loads(a.options.read_text())
    options=configuration.get('options',configuration);schema=configuration.get('schema',SCHEMA)
    tokenizer=AutoTokenizer.from_pretrained(a.base,local_files_only=True)
    kwargs={'torch_dtype':torch.bfloat16,'local_files_only':True,'attn_implementation':'sdpa'}
    if a.precision=='nf4':
        kwargs.update(device_map={'':0},quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=torch.bfloat16))
    else:kwargs['device_map']={'':'cpu'}
    model=AutoModelForCausalLM.from_pretrained(a.base,**kwargs)
    if a.precision=='nf4':
        for name,param in model.named_parameters():
            if 'norm' in name:param.data=param.data.float()
    if a.adapter:model=PeftModel.from_pretrained(model,a.adapter,local_files_only=True,device_map={'':0} if a.precision=='nf4' else {'':'cpu'})
    template=json.loads(Path(configuration['prefix_template']).read_text(encoding='utf-8'))['template'] if configuration.get('prefix_template') else None
    report=evaluate(model,tokenizer,rows,options,lambda results:save_report(a.output,{'complete':False,'results':results}),a.prompt.read_text(encoding='utf-8'),schema,template)
    report.update(base=str(a.base),adapter=str(a.adapter) if a.adapter else None,precision=a.precision)
    save_report(a.output,report)


if __name__=='__main__':main()
