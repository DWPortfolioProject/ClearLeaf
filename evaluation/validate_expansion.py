"""Independent serialized-fixture checks; no application parser or generator imports."""
import argparse,hashlib,json
from collections import Counter
from pathlib import Path

def validate(root):
    root=Path(root)
    rows=lambda name:[json.loads(line) for line in (root/name).read_text(encoding='utf-8-sig').splitlines()]
    cases=rows('referrals.jsonl'); keys={k['case_id']:k for k in rows('answer_keys/expected.jsonl')}
    assert len(cases)==500 and len(keys)==500
    assert set(Counter(c['specialty'] for c in cases).values())=={50}
    assert Counter(c['split'] for c in cases)=={'development':300,'validation':100,'test':100}
    assert sum(c['authorship']=='individual_vignette' for c in cases)==50
    families={}
    for case in cases:
        assert families.setdefault(case['patient_group'],case['split'])==case['split'], 'Patient leakage'
        source='\n'.join(d['text'] for d in case['documents'])
        for d in case['documents']:
            assert (root/d['path']).read_text(encoding='utf-8')==d['text']
            assert d['text'].startswith('SYNTHETIC')
        assert (root/'cases'/case['case_id']/'packet.pdf').is_file()
        for field,value in keys[case['case_id']]['values'].items():
            if value:
                assert ' '.join(value.split()) in ' '.join(source.split()), (case['case_id'],field)
    assert len(rows('followups.jsonl'))==60
    scans=rows('renderings.jsonl'); assert len(scans)==100
    for variant in scans:
        if variant['degradation']=='cropping': assert 'patient_phone' not in variant['expected_visible_values']
        assert all((root/p).is_file() for p in variant['pages'])
    checksums=json.loads((root/'SHA256SUMS.json').read_text())
    for name,digest in checksums.items(): assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest,name
    report={'status':'PASS','cases':500,'patient_groups':len(families),'scan_packets':100,'followups':60,'manual_final_test_review':'pending','frozen':False}
    (root/'validation.json').write_text(json.dumps(report,indent=2));return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--dataset',type=Path,default=Path('evaluation/expanded-v2'));a=p.parse_args();print(json.dumps(validate(a.dataset),indent=2))
