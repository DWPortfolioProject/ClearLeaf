"""Apply the corrected field-role scorer to saved development answers, without new inference."""
import argparse
import hashlib
import json
from pathlib import Path
from referral_bot.refinement_contract import CompactExtraction
from evaluation.qlora_compare import detailed_score, summarize, source_fingerprint, save_report


def rescore(report_path, data, output):
    if output.exists():raise ValueError('Choose a new rescored report.')
    report=json.loads(report_path.read_text(encoding='utf-8'))
    assert report['complete'] and report['split']!='unseen'
    sources={r['id']:r for r in [json.loads(s) for s in data.read_text(encoding='utf-8').splitlines()]}
    for name,rows in report['results'].items():
        for row in rows:
            parsed=None
            if not row['error']:parsed=CompactExtraction.model_validate_json(row['raw'])
            row['score']=detailed_score(sources[row['id']],parsed,row['error'])
        report['summaries'][name]=summarize(rows)
    report['source_sha256']=source_fingerprint([sources[r['id']] for r in next(iter(report['results'].values()))])
    report['rescore_provenance']={'original_report':str(report_path),'original_sha256':hashlib.sha256(report_path.read_bytes()).hexdigest(),
                                'scorer_sha256':hashlib.sha256(Path('evaluation/qlora_compare.py').read_bytes()).hexdigest()}
    save_report(output,report)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--report',type=Path,required=True);p.add_argument('--data',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=rescore(a.report,a.data,a.output);print(json.dumps(result['summaries'],indent=2))
