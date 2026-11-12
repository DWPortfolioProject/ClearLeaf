"""Merge the saved adapter into a CPU BF16 checkpoint before GGUF quantization."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

p = argparse.ArgumentParser()
p.add_argument('--base', type=Path, required=True)
p.add_argument('--adapter', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
if a.output.exists(): raise SystemExit('Choose a new output directory.')
torch.set_num_threads(8)
start = time.perf_counter()
base = AutoModelForCausalLM.from_pretrained(a.base, local_files_only=True,
    torch_dtype=torch.bfloat16, device_map=None, low_cpu_mem_usage=True)
model = PeftModel.from_pretrained(base, a.adapter, local_files_only=True, torch_device='cpu')
assert all(p.device.type == 'cpu' for p in model.parameters()), 'Merge must not use meta/offloaded tensors.'
assert any('lora_B' in n and torch.count_nonzero(v).item() for n, v in model.named_parameters())
model = model.merge_and_unload(safe_merge=True)
assert not any('lora_' in n for n, _ in model.named_parameters())
assert all(p.device.type == 'cpu' for p in model.parameters())
model.save_pretrained(a.output, safe_serialization=True, max_shard_size='2GB')
AutoTokenizer.from_pretrained(a.base, local_files_only=True).save_pretrained(a.output)
manifest = {'complete': True, 'seconds': round(time.perf_counter()-start, 3), 'dtype': 'bfloat16',
            'adapter_sha256': hashlib.sha256((a.adapter/'adapter_model.safetensors').read_bytes()).hexdigest()}
(a.output/'merge-result.json').write_text(json.dumps(manifest, indent=2))
print(json.dumps(manifest), flush=True)
