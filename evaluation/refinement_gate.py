"""Write and verify immutable prompt/decoding gates before any weight update."""
import argparse
import hashlib
import json
from pathlib import Path
from evaluation.qlora_compare import gate, save_report


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_gate(report_file, baseline, candidate, data, prompt, output, phase='prompt'):
    report=json.loads(report_file.read_text(encoding='utf-8'))
    assert report['complete'] and report['split']=='dev', 'Only complete development comparisons can authorize training.'
    conditions={c['name']:c for c in report['conditions']};b,c=conditions[baseline],conditions[candidate]
    assert b['model_info']['digest']==c['model_info']['digest']
    assert b['schema']==c['schema'], 'Do not change prompt and grammar together.'
    assert report['data_sha256']==sha(data/'dev.jsonl')
    assert c['prompt']==prompt.read_text(encoding='utf-8')
    if phase=='prompt':assert b['effective_options']==c['effective_options'], 'Prompt gate requires identical decoding.'
    else:assert b['prompt']==c['prompt'], 'Decoding comparison requires an identical prompt.'
    proof=gate(report['results'][baseline],report['results'][candidate])
    proof.update(phase=phase,report=str(report_file),report_sha256=sha(report_file),
                 prompt_sha256=hashlib.sha256(prompt.read_text(encoding='utf-8').encode()).hexdigest(),
                 prompt_file_sha256=sha(prompt),training_sha256=sha(data/'train.jsonl'),
                 validation_sha256=sha(data/'validation.jsonl'),options=c['effective_options'],
                 schema=c['schema'],model_digest=c['model_info']['digest'],baseline_name=baseline,candidate_name=candidate)
    save_report(output,proof)
    return proof


def verify(proof_file, prompt_file, training_file, validation_file=None):
    proof=json.loads(proof_file.read_text(encoding='utf-8'))
    if not proof.get('passed'):raise ValueError('Training blocked: development gate failed.')
    if proof.get('phase')!='prompt':raise ValueError('Training requires a prompt gate at the selected decoding settings.')
    for key,file in [('prompt_file_sha256',prompt_file),('training_sha256',training_file),('report_sha256',Path(proof['report']))]:
        if proof.get(key)!=sha(file):raise ValueError(f'Gated artifact changed: {file}')
    if proof['prompt_sha256']!=hashlib.sha256(prompt_file.read_text(encoding='utf-8').encode()).hexdigest():
        raise ValueError('Rendered prompt content changed.')
    if validation_file and proof['validation_sha256']!=sha(validation_file):raise ValueError('Validation set changed after gating.')
    report=json.loads(Path(proof['report']).read_text(encoding='utf-8'))
    actual=gate(report['results'][proof['baseline_name']],report['results'][proof['candidate_name']])
    if not report['complete'] or not actual['passed']:raise ValueError('Stored results do not support this gate.')
    if proof.get('prefix_template'):
        template_file=Path(proof['prefix_template'])
        if proof.get('prefix_template_sha256')!=sha(template_file):raise ValueError('Deployed prompt template changed.')
        template=json.loads(template_file.read_text(encoding='utf-8'))
        if not template['passed'] or template['prompt_sha256']!=proof['prompt_sha256'] or template['model_digest']!=proof['model_digest']:
            raise ValueError('Prompt-token parity proof does not match this model and prompt.')
        parity_file=Path(proof['endpoint_parity'])
        if proof.get('endpoint_parity_sha256')!=sha(parity_file) or not json.loads(parity_file.read_text())['passed']:
            raise ValueError('Raw/chat endpoint parity has not passed.')
    return proof


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--report',type=Path,required=True)
    p.add_argument('--baseline',required=True);p.add_argument('--candidate',required=True)
    p.add_argument('--data',type=Path,required=True);p.add_argument('--prompt',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--phase',choices=['prompt','decoding'],default='prompt');a=p.parse_args()
    if a.output.exists():raise SystemExit('Choose a new gate file.')
    result=write_gate(a.report,a.baseline,a.candidate,a.data,a.prompt,a.output,a.phase)
    print(json.dumps({'passed':result['passed'],'reasons':result['reasons']},indent=2))
