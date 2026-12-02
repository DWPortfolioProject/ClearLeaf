"""Check chunked completion loss and gradients against Transformers on a tiny model."""
import torch
from peft import LoraConfig, get_peft_model
from transformers import Qwen3Config, Qwen3ForCausalLM
from evaluation.qlora_train import completion_loss

torch.manual_seed(7)
base = Qwen3ForCausalLM(Qwen3Config(vocab_size=97, hidden_size=32, intermediate_size=64,
    num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2, head_dim=8,
    max_position_embeddings=128, attention_dropout=0))
model = get_peft_model(base, LoraConfig(r=2, target_modules=['q_proj', 'v_proj'],
    lora_alpha=4, lora_dropout=0, task_type='CAUSAL_LM'))
model.train()
ids = torch.randint(0, 97, (1, 77))
labels = ids.clone()
labels[:, :12] = -100
reference = model(input_ids=ids, labels=labels).loss
reference.backward()
grads = {n: p.grad.clone() for n, p in model.named_parameters() if p.grad is not None}
model.zero_grad(set_to_none=True)
actual = completion_loss(model, ids, labels)
actual.backward()
torch.testing.assert_close(reference, actual, rtol=1e-5, atol=1e-5)
for n, p in model.named_parameters():
    if n in grads:
        torch.testing.assert_close(grads[n], p.grad, rtol=1e-4, atol=1e-6)
print('Chunked completion loss and adapter gradients match standard causal-LM loss.')
