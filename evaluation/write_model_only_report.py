"""Write a human-readable report only after both standalone runs complete."""
import argparse,json,statistics
from collections import Counter
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args();data=json.loads((a.run/'results.json').read_text(encoding='utf-8'))
 if not data['complete']:raise SystemExit('Run is incomplete; no final report written.')
 lines=['# Model-only extraction accuracy','', 'Qwen3 8B with thinking disabled and MedGemma 1.5 4B were tested separately on the same 30 validation referrals / 60 source documents each. All ten specialties and all ten scenario types have three cases each.','',
 'This uses the application’s existing per-document prompt and structured-output schema. Each document gets one attempt. There is no label-parser assistance, model-output repair, OCR, or business-rule processing. Raw final responses are saved; private thinking traces are not retained.','',
 '| Model | Present fields recovered, failures included | History/treatment/report fields | Failed documents / 60 | Failed cases / 30 | Median packet time |',
 '|---|---:|---:|---:|---:|---:|']
 for name,s in data['summaries'].items():
  lines.append(f"| {name} | {s['populated_field_accuracy']:.1%} ({s['populated_field_correct']}/{s['populated_field_total']}) | {s['clinical_field_accuracy']:.1%} | {s['failed_documents']}/60 | {s['failed_cases']}/30 | {s['median_seconds']:.1f}s |")
 lines+=['','## Scoring','',
 'A populated field is correct only when its normalized set of extracted values matches the explicit reference values for that source document. Case, whitespace, dates and phone formatting are normalized. Separate dated entries can be returned together or separately. A failed document scores zero accepted fields. Omitted fields count as misses. The headline denominator includes failed responses.','',
 'The reference reader is used only after inference for scoring. It never supplies facts to either model. It reads the controlled, explicit labels in these synthetic fixtures and preserves conflicting source values. A wrong-patient note is scored against its own printed contents; patient matching, duplicate detection and administrative readiness are outside this raw-extraction test.','',
 'Free-text context can contain additional valid facts without an exhaustive field annotation. Extras are reported separately for adjudication; an extra is not automatically a hallucination. Unsupported-evidence counts mean a claimed value or citation failed source validation.','', '## Per-model diagnostics','']
 for name,s in data['summaries'].items():
  rows=[r for r in data['results'] if r['model']==name];docs=[d for r in rows for d in r['documents']];good=[d for d in docs if not d['failure']]
  denominator=sum(len(d['populated_fields']) for d in good);numerator=sum(sum(d['field_matches'][f] for f in d['populated_fields']) for d in good)
  misses=Counter(f for d in docs for f in d['missing_fields']);wrong=Counter(f for d in docs for f in d['wrong_fields']);extras=Counter(f for d in docs for f in d['extra_fields']);failures=Counter(d['failure'] for d in docs if d['failure'])
  lines += [f'### {name}','',f"Completed-document populated-field accuracy: {numerator/denominator:.1%} ({numerator}/{denominator})." if denominator else 'No successfully completed documents.',
            f"All-field accuracy including absent slots: {s['all_field_accuracy']:.1%}. Extra fields: {s['extra_fields']}. Source-evidence failures: {s['unsupported_evidence']}.",
            'Most often omitted: '+', '.join(f'{f} ({n})' for f,n in misses.most_common(8))+'.',
            'Wrong populated fields: '+(', '.join(f'{f} ({n})' for f,n in wrong.most_common(8)) or 'none')+'.',
            'Extra fields needing review: '+(', '.join(f'{f} ({n})' for f,n in extras.most_common(8)) or 'none')+'.',
            'Response failures: '+('; '.join(f'{reason} ({n})' for reason,n in failures.items()) or 'none')+'.','']
 lines += ['## Limits and reproducibility','',
 'These are largely labeled, procedurally generated English text fixtures. They are not an independent clinical benchmark. Results do not establish OCR accuracy, real-office performance, or clinical safety. This is validation data, not the untouched final-test split. Do not treat thousands of field slots as thousands of independent patient cases.','',
 'The earlier combined-document batch-schema diagnostic was stopped and preserved separately. Its schema differs from the application’s format and its scores are excluded here. The per-document protocol remained fixed throughout the primary run.','',
 'Both models requested think:false, temperature 0, 8192 context tokens, 4096 output tokens and a 300-second timeout. Hardware was auto-selected by Ollama; timings are not CPU-only measurements. Models ran sequentially with unloading between them. Model digests, prompt, schema, runner/scorer hashes and input hashes are in results.json.','',
 'Reproduce: `.venv/Scripts/python.exe -m evaluation.model_only_documents --output evaluation/results/NEW_DIRECTORY`.','']
 (a.run/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
 print(a.run/'REPORT.md')
if __name__=='__main__':main()
