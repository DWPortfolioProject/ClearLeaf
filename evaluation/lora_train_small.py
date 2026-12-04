"""Plain LoRA fine-tuning of a small model (Qwen3 1.7B) on requests captured from the app.

16-bit weights, no quantisation. Loss is computed on the answer only. The checkpoint is chosen by
how well generated answers match the targets on validation requests, not by training loss.

  python -m evaluation.lora_train_small template --base BASE --data DATA --model qwen3:1.7b --output template.json
  python -m evaluation.lora_train_small train --base BASE --data DATA --template template.json --output RUN --timing 20
  python -m evaluation.lora_train_small train --base BASE --data DATA --template template.json --output RUN
"""
import argparse
import json
import math
import os
import random
import time
from pathlib import Path

# transformers' optional hub kernels need the triton package, which has no Windows build.
os.environ.setdefault('USE_HUB_KERNELS', 'NO')

import torch
import torch.nn.functional as F

END = '<|im_end|>'


def read(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def render(template, system, user):
    return template['before_system'] + system + template['between'] + user + template['after_user']


def capture_template(a):
    """The exact text Ollama builds around the instructions and the request, read back from the
    token IDs it reports, so training sees the same prompt the app's model will."""
    import requests
    from transformers import AutoTokenizer
    if a.output.exists():
        raise SystemExit('Choose a new template file.')
    tokenizer = AutoTokenizer.from_pretrained(a.base, local_files_only=True)
    template, cases = None, []
    for row in read(a.data / 'validation.jsonl')[:6]:
        reply = requests.post(a.url + '/api/generate', json={'model': a.model, 'system': row['system'], 'prompt': row['user'], 'think': False,
                              'stream': False, 'options': {'temperature': 0, 'seed': 1, 'num_ctx': 8192, 'num_predict': 1}}, timeout=(5, 900))
        reply.raise_for_status()
        answer = reply.json()
        count = answer.get('eval_count', 0)
        assert count > 0 and answer.get('context'), 'Ollama did not report context token IDs.'
        ids = answer['context'][:-count]
        prefix = tokenizer.decode(ids, skip_special_tokens=False)
        assert tokenizer.encode(prefix, add_special_tokens=False) == ids, 'The training tokenizer and the Ollama tokenizer disagree.'
        if template is None:
            before, found, rest = prefix.partition(row['system']); assert found
            between, found, after = rest.partition(row['user']); assert found
            template = {'before_system': before, 'between': between, 'after_user': after}
        assert render(template, row['system'], row['user']) == prefix, 'Prompt rendering differs between requests.'
        cases.append({'id': row['id'], 'prefix_tokens': len(ids), 'ollama_prompt_eval_count': answer.get('prompt_eval_count')})
        print(json.dumps(cases[-1]), flush=True)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps({'template': template, 'model': a.model, 'cases': cases}, indent=1), encoding='utf-8')
    print(json.dumps(template))


def triples(text):
    """The facts in an answer as (field, value, line); None when the answer is not valid."""
    try:
        answer = json.loads(text)
        return {(c['field'], ' '.join(str(c['value']).split()).casefold(), int(c['line'])) for c in answer['candidates']}
    except (ValueError, KeyError, TypeError):
        return None


def score(rows, answers):
    tp = fp = fn = invalid = exact = 0
    for row, text in zip(rows, answers):
        want, got = triples(row['assistant']), triples(text)
        if got is None:
            invalid += 1; fn += len(want); continue
        tp += len(want & got); fp += len(got - want); fn += len(want - got); exact += want == got
    precision, recall = tp / (tp + fp) if tp + fp else 0.0, tp / (tp + fn) if tp + fn else 0.0
    return {'requests': len(rows), 'right': tp, 'extra': fp, 'missed': fn, 'invalid_answers': invalid, 'exact_requests': exact,
            'precision': round(precision, 4), 'recall': round(recall, 4),
            'f1': round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0}


def train(a):
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer
    if a.output.exists():
        raise SystemExit('Choose a new output folder; existing runs are kept.')
    template = json.loads(a.template.read_text(encoding='utf-8'))['template']
    random.seed(a.seed); torch.manual_seed(a.seed); torch.cuda.manual_seed_all(a.seed)
    torch.backends.cuda.matmul.allow_tf32 = True
    tokenizer = AutoTokenizer.from_pretrained(a.base, local_files_only=True)
    end_id = tokenizer.convert_tokens_to_ids(END)
    pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else end_id

    def encode(row):
        prefix = tokenizer.encode(render(template, row['system'], row['user']), add_special_tokens=False)
        answer = tokenizer.encode(row['assistant'], add_special_tokens=False) + [end_id]
        return prefix, answer

    train_rows, validation_rows = read(a.data / 'train.jsonl'), read(a.data / 'validation.jsonl')
    examples = [encode(row) for row in train_rows]
    validation = [encode(row) for row in validation_rows]
    lengths = [len(p) + len(t) for p, t in examples]
    assert max(lengths) <= a.max_length, f'Longest example is {max(lengths)} tokens; raise --max-length or shorten the data.'
    generation_rows = validation_rows[:a.validation_requests]

    model = AutoModelForCausalLM.from_pretrained(a.base, local_files_only=True, dtype=torch.bfloat16, use_kernels=False).to('cuda')
    model.config.use_cache = False
    for param in model.parameters():
        param.requires_grad_(False)
    if a.gradient_checkpointing:
        model.enable_input_require_grads()
        model.gradient_checkpointing_enable()
    model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=a.dropout, target_modules='all-linear',
                                             bias='none', task_type='CAUSAL_LM'))
    base = model.get_base_model()
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=a.learning_rate, weight_decay=0.0)

    def batch_loss(group):
        """Mean loss over the answer tokens of a padded batch; the output layer runs on those tokens only."""
        width = max(len(p) + len(t) for p, t in group)
        ids = torch.full((len(group), width), pad_id, dtype=torch.long)
        labels = torch.full((len(group), width), -100, dtype=torch.long)
        mask = torch.zeros((len(group), width), dtype=torch.long)
        for n, (prefix, answer) in enumerate(group):
            size = len(prefix) + len(answer)
            ids[n, :size] = torch.tensor(prefix + answer); mask[n, :size] = 1
            labels[n, len(prefix):size] = torch.tensor(answer)
        ids, labels, mask = ids.cuda(), labels.cuda(), mask.cuda()
        hidden = base.model(input_ids=ids, attention_mask=mask, use_cache=False).last_hidden_state[:, :-1]
        targets = labels[:, 1:]
        chosen = targets != -100
        logits = base.lm_head(hidden[chosen])
        return F.cross_entropy(logits.float(), targets[chosen])

    def batches():
        order = sorted(range(len(examples)), key=lambda n: lengths[n] + random.random())
        groups = [order[i:i + a.batch_size] for i in range(0, len(order), a.batch_size)]
        random.shuffle(groups)
        return groups

    steps_per_epoch = math.ceil(len(examples) / a.batch_size / a.accumulation)
    total_steps = a.timing or steps_per_epoch * a.epochs
    warmup = max(1, int(.05 * total_steps))
    rate = lambda step: (step + 1) / warmup if step < warmup else .5 * (1 + math.cos(math.pi * (step - warmup) / max(1, total_steps - warmup)))
    settings = {'base': str(a.base), 'data': str(a.data), 'train_requests': len(examples), 'validation_requests': len(validation),
                'generation_requests': len(generation_rows), 'longest_example_tokens': max(lengths), 'mean_example_tokens': round(sum(lengths) / len(lengths)),
                'precision': 'bfloat16, no quantisation', 'rank': a.rank, 'alpha': 2 * a.rank, 'dropout': a.dropout, 'targets': 'all-linear',
                'learning_rate': a.learning_rate, 'schedule': 'linear warmup 5%, cosine decay', 'epochs': a.epochs, 'batch_size': a.batch_size,
                'accumulation': a.accumulation, 'steps_per_epoch': steps_per_epoch, 'total_steps': total_steps, 'seed': a.seed,
                'gradient_checkpointing': a.gradient_checkpointing, 'trainable_parameters': sum(p.numel() for p in params),
                'gpu': torch.cuda.get_device_name(0), 'torch': torch.__version__}
    print(json.dumps(settings), flush=True)
    if not a.timing:
        a.output.mkdir(parents=True)
        (a.output / 'settings.json').write_text(json.dumps(settings, indent=1), encoding='utf-8')

    @torch.inference_mode()
    def validation_loss():
        model.eval()
        order = sorted(range(len(validation)), key=lambda n: len(validation[n][0]) + len(validation[n][1]))
        total = count = 0
        for i in range(0, len(order), a.batch_size):
            group = [validation[n] for n in order[i:i + a.batch_size]]
            tokens = sum(len(t) for _, t in group)
            total += batch_loss(group).item() * tokens; count += tokens
        model.train()
        return total / count

    @torch.inference_mode()
    def generate():
        model.eval(); model.config.use_cache = True
        answers = [None] * len(generation_rows)
        prefixes = [encode(row)[0] for row in generation_rows]
        order = sorted(range(len(prefixes)), key=lambda n: len(prefixes[n]))
        for i in range(0, len(order), a.generation_batch):
            group = order[i:i + a.generation_batch]
            width = max(len(prefixes[n]) for n in group)
            ids = torch.full((len(group), width), pad_id, dtype=torch.long)
            mask = torch.zeros((len(group), width), dtype=torch.long)
            for row, n in enumerate(group):  # left padding, so every answer starts straight after its prompt
                ids[row, width - len(prefixes[n]):] = torch.tensor(prefixes[n]); mask[row, width - len(prefixes[n]):] = 1
            out = model.generate(input_ids=ids.cuda(), attention_mask=mask.cuda(), do_sample=False, max_new_tokens=a.max_new_tokens,
                                 eos_token_id=end_id, pad_token_id=pad_id, repetition_penalty=1.0, temperature=None, top_p=None, top_k=None)
            for row, n in enumerate(group):
                answers[n] = tokenizer.decode(out[row, width:], skip_special_tokens=True).strip()
        model.config.use_cache = False; model.train()
        return answers

    history, checkpoints, best = [], [], None

    def checkpoint(step):
        nonlocal best
        started = time.perf_counter()
        answers = generate()
        report = dict(score(generation_rows, answers), step=step, validation_loss=round(validation_loss(), 4),
                      seconds=round(time.perf_counter() - started, 1))
        folder = a.output / f'checkpoint-{step}'
        folder.mkdir()
        if step:
            model.save_pretrained(folder / 'adapter', safe_serialization=True)
        (folder / 'validation-answers.json').write_text(json.dumps([{'id': r['id'], 'target': r['assistant'], 'answer': t}
                                                                    for r, t in zip(generation_rows, answers)], indent=1, ensure_ascii=False), encoding='utf-8')
        checkpoints.append(report)
        key = lambda r: (r['f1'], -r['invalid_answers'], -r['validation_loss'])
        if step and (best is None or key(report) > key(best)):
            best = report
        (a.output / 'selection.json').write_text(json.dumps({'selected_step': best['step'] if best else None, 'checkpoints': checkpoints}, indent=1), encoding='utf-8')
        print(json.dumps({'checkpoint': report}), flush=True)

    model.train()
    if not a.timing:
        checkpoint(0)
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    step, queue = 0, []
    every = max(1, round(steps_per_epoch / a.checks_per_epoch))
    optimizer.zero_grad(set_to_none=True)
    while step < total_steps:
        losses = []
        for _ in range(a.accumulation):
            if not queue:
                queue = batches()
            loss = batch_loss([examples[n] for n in queue.pop()])
            assert torch.isfinite(loss), 'Training loss is not a finite number.'
            (loss / a.accumulation).backward()
            losses.append(loss.item())
        for group in optimizer.param_groups:
            group['lr'] = a.learning_rate * rate(step)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        optimizer.step(); optimizer.zero_grad(set_to_none=True)
        step += 1
        elapsed = time.perf_counter() - started
        row = {'step': step, 'of': total_steps, 'loss': round(sum(losses) / len(losses), 4), 'seconds_per_step': round(elapsed / step, 2),
               'gpu_gib': round(torch.cuda.max_memory_reserved() / 1024 ** 3, 2)}
        history.append(row)
        if step % 10 == 0 or step == total_steps or a.timing:
            print(json.dumps(row), flush=True)
        if not a.timing:
            (a.output / 'history.json').write_text(json.dumps(history), encoding='utf-8')
            if step % every == 0 or step == total_steps:
                paused = time.perf_counter()
                checkpoint(step)
                started += time.perf_counter() - paused
    if a.timing:
        per_step = (time.perf_counter() - started) / total_steps
        full = steps_per_epoch * a.epochs
        print(json.dumps({'timing_run': True, 'seconds_per_step': round(per_step, 2), 'peak_gpu_gib': history[-1]['gpu_gib'],
                          'full_run_steps': full, 'projected_training_minutes': round(per_step * full / 60, 1),
                          'first_loss': history[0]['loss'], 'last_loss': history[-1]['loss']}), flush=True)
        return
    result = {'complete': True, 'selected_step': best['step'], 'selected_adapter': str(a.output / f"checkpoint-{best['step']}" / 'adapter'),
              'selected': best, 'before_training': checkpoints[0], 'training_minutes': round((time.perf_counter() - started) / 60, 1),
              'peak_gpu_gib': history[-1]['gpu_gib']}
    (a.output / 'result.json').write_text(json.dumps(result, indent=1), encoding='utf-8')
    print(json.dumps(result), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    t = sub.add_parser('template')
    t.add_argument('--base', type=Path, required=True); t.add_argument('--data', type=Path, required=True)
    t.add_argument('--model', required=True); t.add_argument('--output', type=Path, required=True)
    t.add_argument('--url', default='http://127.0.0.1:11434')
    r = sub.add_parser('train')
    r.add_argument('--base', type=Path, required=True); r.add_argument('--data', type=Path, required=True)
    r.add_argument('--template', type=Path, required=True); r.add_argument('--output', type=Path, required=True)
    r.add_argument('--epochs', type=int, default=3); r.add_argument('--batch-size', type=int, default=4)
    r.add_argument('--accumulation', type=int, default=4); r.add_argument('--learning-rate', type=float, default=1e-4)
    r.add_argument('--rank', type=int, default=16); r.add_argument('--dropout', type=float, default=0.05)
    r.add_argument('--max-length', type=int, default=4096); r.add_argument('--seed', type=int, default=20261203)
    r.add_argument('--checks-per-epoch', type=int, default=1); r.add_argument('--validation-requests', type=int, default=80)
    r.add_argument('--generation-batch', type=int, default=8); r.add_argument('--max-new-tokens', type=int, default=1024)
    r.add_argument('--no-gradient-checkpointing', dest='gradient_checkpointing', action='store_false')
    r.add_argument('--timing', type=int, default=0, help='Run this many steps only, then print the projected time for a full run.')
    a = p.parse_args()
    capture_template(a) if a.command == 'template' else train(a)


if __name__ == '__main__':
    main()
