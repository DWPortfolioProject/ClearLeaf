"""Prepare source-only HF chat prefixes for byte-matched Ollama stage checks."""
import argparse
import hashlib
import json
from pathlib import Path
from transformers import AutoTokenizer
from evaluation.refinement_hf import prompt_text, prompt_ids


def prepare(data, prompt, tokenizer_path, output, template_path=None):
    if output.exists():raise ValueError('Choose a new prepared-prompt file.')
    tokenizer=AutoTokenizer.from_pretrained(tokenizer_path,local_files_only=True)
    system=prompt.read_text(encoding='utf-8');records=[]
    template=json.loads(template_path.read_text(encoding='utf-8'))['template'] if template_path else None
    for line in data.read_text(encoding='utf-8').splitlines():
        row=json.loads(line);text=prompt_text(row,tokenizer,system,template)
        ids=tokenizer.encode(text,add_special_tokens=False)
        assert ids==prompt_ids(row,tokenizer,system,template)
        records.append({'id':row['id'],'text':text,'source_sha256':hashlib.sha256(json.dumps(row['source'],ensure_ascii=False).encode()).hexdigest(),
                        'prompt_sha256':hashlib.sha256(system.encode()).hexdigest(),
                        'token_ids_sha256':hashlib.sha256(json.dumps(ids).encode()).hexdigest()})
    output.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records),encoding='utf-8')
    print(f'Prepared {len(records)} source-only prefixes; training/generation token IDs match.')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,required=True);p.add_argument('--prompt',type=Path,required=True)
    p.add_argument('--tokenizer',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--template',type=Path);a=p.parse_args()
    prepare(a.data,a.prompt,a.tokenizer,a.output,a.template)
