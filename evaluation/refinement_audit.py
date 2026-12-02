"""Validate serialized sources/keys independently of the fixture generator."""
import argparse
import hashlib
import json
from collections import Counter,defaultdict
from pathlib import Path
from referral_bot.extraction_contract import SparseExtraction, PLACEHOLDERS
from referral_bot.models import LEGACY_FIELDS as FIELDS


def audit(directory):
    manifest=json.loads((directory/'manifest.json').read_text(encoding='utf-8'))
    families=set();ids=set();summary={};clinical=set()
    for split,info in manifest['splits'].items():
        file=directory/f'{split}.jsonl'
        assert hashlib.sha256(file.read_bytes()).hexdigest()==info['sha256']
        rows=[json.loads(s) for s in file.read_text(encoding='utf-8').splitlines()]
        assert len(rows)==info['records'];coverage=Counter();scenario_types=defaultdict(set)
        for row in rows:
            assert row['id'] not in ids and row['family_id'] not in families
            ids.add(row['id']);families.add(row['family_id'])
            assert row['split']==split and 'SYNTHETIC' in row['source']['source_lines'][0]['text']
            result=SparseExtraction.model_validate(row['expected']);lines={v['line']:v['text'] for v in row['source']['source_lines']}
            scenario_types[row['scenario']].add(result.document_type)
            expected={(c.field,c.value,c.line,c.end_line or c.line) for c in result.candidates}
            annotated={(a['field'],a['value'],a['line'],a['end_line']) for a in row['annotations'] if a['state']=='found'}
            assert expected==annotated
            covered={1}
            for a in row['annotations']:
                text=' '.join(lines[n].strip() for n in range(a['line'],a['end_line']+1))
                assert a['value'] in text,(row['id'],a)
                covered.update(range(a['line'],a['end_line']+1))
                if a['state']=='not_found':assert a['value'].casefold() in PLACEHOLDERS
            assert all(n in covered or 'TRANSMISSION INTERRUPTED' in text for n,text in lines.items())
            assert result.incomplete==any('TRANSMISSION INTERRUPTED' in s for s in lines.values())
            assert json.loads(row['messages'][-1]['content'])==row['expected']
            assert json.loads(row['messages'][1]['content'])==row['source'], 'Training user message differs from its scored source.'
            for c in result.candidates:
                coverage[c.field]+=1
                if split=='train' and c.field=='medications' and c.value!='No medications':clinical.add(c.value)
        summary[split]={'records':len(rows),'facts':sum(coverage.values()),'covered_fields':len(coverage)}
        if split=='train':
            assert set(coverage)==set(FIELDS) and len(clinical)>=30
            assert all(len(kinds)==2 for kinds in scenario_types.values()), 'Scenario must not determine document type.'
    report={'passed':True,'unique_families':len(families),'splits':summary,'distinct_training_medication_entries':len(clinical),
            'scope':'Serialized coverage, spans, placeholders, split isolation and transmission labels. Not clinician review.'}
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);a=p.parse_args()
    report=audit(a.directory);(a.directory/'audit.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
