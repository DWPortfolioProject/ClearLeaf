import copy
import json
import pytest
from referral_bot.models import LEGACY_FIELDS as FIELDS
from referral_bot.refinement_contract import CompactExtraction
from referral_bot.refinement_contract import SYSTEM, SCHEMA
from evaluation.qlora_compare import detailed_score, gate, summarize
from evaluation.refinement_data import build
from evaluation.refinement_audit import audit
from tests.test_qlora_compare import fixture


def item(uid, answer=None):
    row=fixture()
    parsed=CompactExtraction.model_validate(answer or row['expected'])
    return {'id':uid,'error':None,'contract_error':None,'seconds':1,'metadata':{},'score':detailed_score(row,parsed)}


def test_corrected_prompt_retains_field_vocabulary_and_original_wire_schema():
    assert all(field in SYSTEM for field in FIELDS)
    assert SCHEMA==CompactExtraction.model_json_schema()
    for term in ['referral_date','otc_medications','receiving_clinic','end_line','retain explicit negatives']:
        assert term in SYSTEM


def test_gate_rejects_equal_aggregate_identity_errors_moving_between_cases():
    good=item('a');bad=item('b')
    bad['score']['missing_identity']=[['patient_dob','1984-01-02']]
    candidate=[copy.deepcopy(good),copy.deepcopy(bad)]
    candidate[0]['score']['missing_identity']=bad['score']['missing_identity']
    candidate[1]['score']['missing_identity']=[]
    result=gate([good,bad],candidate)
    assert not result['passed'] and 'new missing_identity' in ' '.join(result['reasons'])


def test_gate_blocks_precision_decline_and_truncation():
    baseline=[item('a')];candidate=copy.deepcopy(baseline)
    candidate[0]['score']['fp']=1
    assert not gate(baseline,candidate)['passed']
    candidate=copy.deepcopy(baseline);candidate[0]['error']='length'
    assert not gate(baseline,candidate)['passed']
    assert gate(baseline,baseline)['passed']


def test_wrong_field_assignment_counts_even_if_value_exists_in_source():
    row=fixture();wrong=copy.deepcopy(row['expected'])
    wrong['candidates'][0]['field']='referral_date'
    result=detailed_score(row,CompactExtraction.model_validate(wrong))
    assert result['wrong_fields']==[('referral_date','1984-01-02')]
    assert result['missing_identity']==[('patient_dob','1984-01-02')]


def test_clinical_date_misassigned_as_referral_date_is_a_wrong_field():
    row={'source':{'source_lines':[{'line':1,'text':'Examination: 2025-03-12: pulse 72/min'}]},
         'expected':{'document_type':'clinic_note','incomplete':False,'candidates':[
             {'field':'examination_findings','value':'2025-03-12: pulse 72/min','line':1}]},
         'annotations':[{'field':'examination_findings','line':1,'end_line':1}]}
    answer=CompactExtraction.model_validate({'document_type':'clinic_note','incomplete':False,
        'candidates':[{'field':'referral_date','value':'2025-03-12','line':1}]})
    assert detailed_score(row,answer)['wrong_fields']==[('referral_date','2025-03-12')]


def test_stage_comparison_refuses_changed_sources(tmp_path):
    from evaluation.refinement_stages import compare_stages
    rows=[item('a')];entries=[]
    for i in range(3):
        report={'complete':True,'results':rows,'options':{'temperature':0},'schema':{},
                'prompt_sha256':'same','prefix_sha256':'same','source_sha256':'same' if i<2 else 'different'}
        file=tmp_path/f'{i}.json';file.write_text(json.dumps(report));entries.append({'name':str(i),'path':str(file)})
    with pytest.raises(ValueError,match='Stage sources'):compare_stages(entries)


def test_prompt_gate_distinguishes_windows_file_hash_from_rendered_prompt(tmp_path):
    import hashlib
    from evaluation.refinement_gate import write_gate,verify
    prompt=tmp_path/'prompt.txt';prompt.write_bytes(b'line one\r\nline two')
    for name in ['train','dev','validation']:(tmp_path/f'{name}.jsonl').write_text('{}\n')
    condition={'model_info':{'digest':'test'},'schema':{},'effective_options':{'temperature':0},'prompt':'line one\nline two'}
    report={'complete':True,'split':'dev','data_sha256':hashlib.sha256((tmp_path/'dev.jsonl').read_bytes()).hexdigest(),
            'conditions':[dict(condition,name='old'),dict(condition,name='new')],
            'results':{'old':[item('a')],'new':[item('a')]}}
    file=tmp_path/'results.json';file.write_text(json.dumps(report))
    proof=tmp_path/'gate.json';write_gate(file,'old','new',tmp_path,prompt,proof)
    assert verify(proof,prompt,tmp_path/'train.jsonl')['passed']


def test_serialized_data_audit_detects_corrupt_annotations_after_hash_refresh(tmp_path):
    directory=tmp_path/'fixtures';build(directory)
    assert audit(directory)['passed']
    file=directory/'train.jsonl';rows=[json.loads(s) for s in file.read_text(encoding='utf-8').splitlines()]
    rows[0]['annotations'][0]['value']='unsupported invented value'
    file.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    import hashlib
    manifest=json.loads((directory/'manifest.json').read_text())
    manifest['splits']['train']['sha256']=hashlib.sha256(file.read_bytes()).hexdigest()
    (directory/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(AssertionError):audit(directory)
