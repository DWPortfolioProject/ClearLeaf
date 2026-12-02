"""Small local QLoRA experiment. Never reads the unseen comparison set."""
import argparse
import hashlib
import json
import random
import time
from pathlib import Path

import torch
import torch.nn.functional as F
from peft import LoraConfig, get_peft_model
from torch.utils.checkpoint import checkpoint
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from evaluation.refinement_hf import prompt_ids, evaluate
from evaluation.qlora_compare import gate, save_report
from evaluation.refinement_gate import verify


def encode(row, tokenizer, system=None, template=None):
    prefix = prompt_ids(row, tokenizer, system, template)
    answer_ids = tokenizer.encode(row['messages'][2]['content'] + tokenizer.eos_token,
                                  add_special_tokens=False)
    return prefix + answer_ids, [-100] * len(prefix) + answer_ids


def checkpoint_key(report):
    s=report['summary']
    return (s['tp'], -s['fp'], -s['structural_failures'], -s['missing_identity'], -s['identity_errors'])


def completion_loss(model, ids, labels):
    base = model.get_base_model()
    hidden = base.model(input_ids=ids, use_cache=False).last_hidden_state[:, :-1]
    targets = labels[:, 1:]
    mask = targets != -100
    hidden, targets = hidden[mask], targets[mask]
    assert len(targets), 'No supervised completion tokens.'

    def head_loss(h, y):
        return F.cross_entropy(F.linear(h.to(base.lm_head.weight.dtype), base.lm_head.weight).float(), y, reduction='sum')

    # The 152k-token head otherwise stores large logits for every source token.
    losses = [checkpoint(head_loss, hidden[i:i+32], targets[i:i+32], use_reentrant=False)
              for i in range(0, len(targets), 32)]
    return torch.stack(losses).sum() / len(targets)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--steps', type=int, default=32)
    p.add_argument('--max-length', type=int, default=1024)
    p.add_argument('--gate-file', type=Path, required=True)
    p.add_argument('--prompt', type=Path, required=True)
    p.add_argument('--validation', type=Path)
    p.add_argument('--validation-ids', nargs='+')
    p.add_argument('--validate-every', type=int, default=40)
    p.add_argument('--rank', type=int, default=4)
    p.add_argument('--targets', choices=['qv','all-linear'], default='qv')
    p.add_argument('--learning-rate', type=float, default=5e-5)
    p.add_argument('--feasibility', action='store_true')
    a = p.parse_args()
    proof=verify(a.gate_file,a.prompt,a.data/'train.jsonl',a.validation)
    system=a.prompt.read_text(encoding='utf-8')
    template=json.loads(Path(proof['prefix_template']).read_text(encoding='utf-8'))['template'] if proof.get('prefix_template') else None
    if not proof.get('passed') or proof.get('prompt_sha256') != hashlib.sha256(system.encode()).hexdigest():
        raise SystemExit('A passing gate for this exact prompt is required before training.')
    if proof.get('training_sha256') != hashlib.sha256((a.data/'train.jsonl').read_bytes()).hexdigest():
        raise SystemExit('Training data differs from the gated experiment.')
    if not a.feasibility and (not a.validation or not a.validation_ids):
        p.error('Checkpoint selection requires a validation file and explicit IDs.')
    if a.validation and a.validation.stem=='unseen':p.error('Never select checkpoints on unseen data.')
    if a.output.exists():
        raise SystemExit('Choose a new output directory; existing runs are immutable.')
    a.output.mkdir(parents=True)
    seed = 20261110
    random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.set_num_threads(8)
    tokenizer = AutoTokenizer.from_pretrained(a.base, local_files_only=True)
    rows = [json.loads(s) for s in (a.data/'train.jsonl').read_text(encoding='utf-8').splitlines()]
    examples = [(r['id'], *encode(r, tokenizer, system, template)) for r in rows]
    lengths = [len(e[1]) for e in examples]
    excluded = [e[0] for e in examples if len(e[1]) > a.max_length]
    if excluded:raise SystemExit(f'Overlength examples must be explicitly rechunked, never silently dropped: {excluded}')
    assert len(examples) >= 32, 'Insufficient untruncated training examples.'
    settings = {'seed': seed, 'steps': a.steps, 'gradient_accumulation': 4, 'batch_size': 1,
                'learning_rate': a.learning_rate, 'max_length': a.max_length, 'rank': a.rank, 'alpha': 2*a.rank,
                'target_modules': ['q_proj', 'v_proj'] if a.targets=='qv' else 'all-linear', 'quantization': 'NF4 double quantization',
                'compute_dtype': 'bfloat16', 'train_examples': len(examples),
                'excluded_overlength_ids': excluded, 'sequence_length_range': [min(lengths), max(lengths)],
                'training_sha256': hashlib.sha256((a.data/'train.jsonl').read_bytes()).hexdigest(),
                'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'unseen_read': False, 'thinking': False,
                'gate_file':str(a.gate_file),'prompt_sha256':hashlib.sha256(system.encode()).hexdigest(),
                'validation_ids':a.validation_ids,'validate_every':a.validate_every,'decoding':proof['options'],
                'prefix_template':proof.get('prefix_template'),
                'prefix_template_sha256':proof.get('prefix_template_sha256'),
                'chat_template': 'captured deployed Ollama prefix, token-verified' if template else 'official HF enable_thinking=False plus Ollama /no_think user marker'}
    (a.output/'settings.json').write_text(json.dumps(settings, indent=2))
    print(json.dumps(settings), flush=True)
    start = time.perf_counter()
    model = AutoModelForCausalLM.from_pretrained(
        a.base, local_files_only=True, torch_dtype=torch.bfloat16, device_map={'': 0},
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4',
            bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16),
        attn_implementation='sdpa')
    model.config.use_cache = False
    # Keep the large frozen embeddings/head in BF16 to fit the local 8GB card.
    for name, param in model.named_parameters():
        param.requires_grad_(False)
        if 'norm' in name:
            param.data = param.data.float()
    model.enable_input_require_grads()
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant': False})
    model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2*a.rank, lora_dropout=0,
        target_modules=settings['target_modules'], bias='none', task_type='CAUSAL_LM'))
    model.train()
    params = [v for v in model.parameters() if v.requires_grad]
    assert params and all('lora_' in n for n, v in model.named_parameters() if v.requires_grad)
    optimizer = torch.optim.AdamW(params, lr=a.learning_rate, weight_decay=0)
    order = list(range(len(examples)))
    random.shuffle(order)
    if a.feasibility:
        order.remove(max(range(len(examples)), key=lambda n:len(examples[n][1])))
        order.insert(0,max(range(len(examples)), key=lambda n:len(examples[n][1])))
    history = []
    optimizer.zero_grad(set_to_none=True)
    initial = [v.detach().float().cpu().clone() for v in params]
    validation=[];validations=[];best=None;best_step=0;reference=None
    if not a.feasibility:
        validation=[json.loads(s) for s in a.validation.read_text(encoding='utf-8').splitlines()]
        validation=[r for r in validation if r['id'] in a.validation_ids]
        assert len(validation)==len(a.validation_ids) and all(r['split']=='validation' for r in validation)
    def validate(step):
        nonlocal best,best_step,reference
        torch.cuda.empty_cache()
        report=evaluate(model,tokenizer,validation,proof['options'],system=system,schema=proof['schema'],template=template)
        reference=reference or report
        report['gate']=gate(reference['results'],report['results'])
        folder=a.output/f'checkpoint-{step}';folder.mkdir()
        model.save_pretrained(folder/'adapter',safe_serialization=True)
        save_report(folder/'validation.json',report)
        validations.append({'step':step,'summary':report['summary'],'eligible':report['gate']['passed']})
        if report['gate']['passed'] and (best is None or checkpoint_key(report)>checkpoint_key(best)):
            best,best_step=report,step
        save_report(a.output/'selection.json',{'selected_step':best_step,'checkpoints':validations})
    if validation:validate(0)
    print('Model loaded; starting adapter updates.', flush=True)
    for step in range(a.steps):
        before = time.perf_counter()
        losses = []
        for micro in range(4):
            idx = (step * 4 + micro) % len(order)
            if idx == 0 and step:
                random.shuffle(order)
            _, ids, labels = examples[order[idx]]
            ids = torch.tensor([ids], device='cuda')
            labels = torch.tensor([labels], device='cuda')
            loss = completion_loss(model, ids, labels)
            assert torch.isfinite(loss), 'Non-finite training loss.'
            (loss / 4).backward()
            losses.append(loss.item())
            del loss, ids, labels
        grad = torch.nn.utils.clip_grad_norm_(params, 1.0)
        assert torch.isfinite(grad), 'Non-finite gradient.'
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        row = {'step': step+1, 'loss': sum(losses)/4, 'gradient_norm': float(grad),
               'seconds': round(time.perf_counter()-before, 3),
               'gpu_allocated_gib': round(torch.cuda.max_memory_allocated()/1024**3, 3),
               'gpu_reserved_gib': round(torch.cuda.max_memory_reserved()/1024**3, 3)}
        history.append(row)
        (a.output/'history.json').write_text(json.dumps(history, indent=2))
        print(json.dumps(row), flush=True)
        if validation and ((step+1)%a.validate_every==0 or step+1==a.steps):validate(step+1)
    changed = sum(not torch.equal(old, new.detach().float().cpu()) for old, new in zip(initial, params))
    assert changed, 'No adapter weights changed.'
    if a.feasibility:
        model.save_pretrained(a.output/'adapter', safe_serialization=True)
        tokenizer.save_pretrained(a.output/'adapter')
    result = {'complete': True, 'seconds': round(time.perf_counter()-start, 3),
              'trainable_parameters': sum(p.numel() for p in params), 'changed_parameter_tensors': changed,
              'first_loss': history[0]['loss'], 'last_loss': history[-1]['loss'],
              'gpu': torch.cuda.get_device_name(0), 'torch': torch.__version__,
              'peak_gpu_gib': torch.cuda.max_memory_reserved()/1024**3}
    result.update(feasibility=a.feasibility,selected_step=best_step if validation else None,
                  selected_adapter=str(a.output/f'checkpoint-{best_step}'/'adapter') if validation else None,
                  improved=bool(best_step))
    (a.output/'result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
