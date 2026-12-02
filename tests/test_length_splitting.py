import json
import pytest
from referral_bot.documents import read_document
from referral_bot.extraction import Ollama, REFINED_MODEL, OutputLimitError, baseline, validate_evidence
from referral_bot.source_layout import chunks, split_chunk, heading_kind
from referral_bot.service import add_upload, process, validate_coverage
from referral_bot.storage import Store


def narrative(count=16):
    return read_document('long.txt', ('CLINIC NOTE\n'+'\n'.join('Fictional finding number '+str(n)+'.' for n in range(count))).encode(),'long')


def reply(content):
    rows=json.loads(content)['source_lines']
    return json.dumps({'document_type':'clinic_note','incomplete':False,'candidates':[
        {'field':'examination_findings','value':r['text'],'line':r['line']} for r in rows if r['text'].startswith('Fictional finding')]})


def test_length_failure_splits_without_repairing_same_oversized_request():
    doc=narrative();client=Ollama(REFINED_MODEL);calls=[]
    def complete(system,content,schema):
        calls.append(json.loads(content))
        if len(calls)==1:raise OutputLimitError('length')
        return reply(content)
    client.complete=complete
    result=client.extract(doc)
    assert len(calls)==3 and client.retries==0 and len(client.splits)==1
    assert calls[1]['source_lines']+calls[2]['source_lines']==calls[0]['source_lines']
    assert all(c['document_context']['sections'][0]['kind']=='clinic_note' for c in calls)
    assert len(result.candidates)==16
    validate_evidence(result,[doc]);validate_coverage(result,doc)


def test_splitter_preserves_label_value_blocks_and_source_numbers():
    doc=read_document('blocks.txt',b'CLINIC NOTE\nPatient name\nFictional Long\nPatient address\n24 Test Lane\nExample NSW 2000\nUnlabelled tail.','blocks')
    analysis=baseline(doc)
    rows=[{'line':n,'text':text} for n,text in enumerate(doc.pages[0].text.splitlines(),1)]
    children=split_chunk(rows,analysis,1)
    assert children[0]+children[1]==rows
    assert all(not ({2,3}&{r['line'] for r in child}) or {2,3}<={r['line'] for r in child} for child in children)


def test_long_clinical_block_continuations_are_kept_without_redundant_model_calls(monkeypatch):
    monkeypatch.setenv('REFERRAL_WHOLE_PAGE','0')  # this test covers the leftover-lines mode
    doc=read_document('block.txt',('CLINIC NOTE\nMedical history: documented entry\n'+'continuing historical entry.\n'*70).encode(),'block')
    analysis=baseline(doc);parts=chunks(doc,analysis,2000)
    assert len(parts)>2 and all(len(rows)<=24 for _,rows in parts)
    assert [r['line'] for _,rows in parts for r in rows]==list(range(1,len(doc.pages[0].text.splitlines())+1))
    # Force the model path without changing the labelled clinical block.
    doc.pages[0].text+='\nUnlabelled context:\nAn unlabelled ending.'
    client=Ollama(REFINED_MODEL);calls=[]
    def complete(system,content,schema):
        calls.append(json.loads(content));return '{"document_type":"clinic_note","candidates":[],"incomplete":false}'
    client.complete=complete;result=client.extract(doc)
    assert len(calls)==1 and [r['text'] for r in calls[0]['source_lines'] if r['text']]==['Unlabelled context:','An unlabelled ending.']
    assert next(c.value for c in result.candidates if c.field=='medical_history').count('continuing historical entry.')==70
    validate_coverage(result,doc)


def test_unmapped_assessment_heading_and_value_stay_together():
    text='Speech Pathology Assessment\n'+'A descriptive source statement.\n'*22+'Repetition\nImpaired (phrase length 2-3 words)\n'
    doc=read_document('assessment.txt',text.encode(),'assessment')
    parts=chunks(doc,baseline(doc),2000)
    paired=[rows for _,rows in parts if any(r['text']=='Repetition' for r in rows)]
    assert len(paired)==1 and paired[0][-1]['text']=='Impaired (phrase length 2-3 words)'


@pytest.mark.parametrize('count,expected_calls',[(0,1),(40,4)])
def test_length_failures_are_bounded_and_actionable(count,expected_calls):
    doc=narrative(count) if count else read_document('one.txt',b'One unlabelled statement','one')
    client=Ollama(REFINED_MODEL);calls=[]
    def complete(*args):calls.append(1);raise OutputLimitError('length')
    client.complete=complete
    with pytest.raises(ValueError,match='safety limit; no partial result accepted'):client.extract(doc)
    assert len(calls)==expected_calls


def test_malformed_json_keeps_the_single_repair_allowance():
    client=Ollama(REFINED_MODEL);calls=[]
    def complete(*args):calls.append(1);return '{broken'
    client.complete=complete
    with pytest.raises(ValueError,match='after repair'):client.extract(narrative())
    assert len(calls)==2 and client.retries==1 and not client.splits


def test_omitted_placeholders_do_not_require_citations_but_real_facts_do():
    client=Ollama(REFINED_MODEL)
    client.complete=lambda *a:json.dumps({'document_type':'clinic_note','incomplete':False,'candidates':[{'field':'patient_name','value':'[not supplied]','line':999}]})
    assert not client.extract(narrative()).candidates
    client.complete=lambda *a:json.dumps({'document_type':'clinic_note','incomplete':False,'candidates':[{'field':'patient_name','value':'Invented Patient','line':999}]})
    with pytest.raises(ValueError,match='Line reference is outside this chunk'):client.extract(narrative())


def test_fully_labelled_continuation_chunks_never_request_redundant_model_output():
    doc=read_document('mixed.txt',('IMAGING REPORT\nThis report concerns Fictional Reader.\nPatient local ID: TEST\n'+
        '\n'.join('Imaging results: documented entry '+str(n) for n in range(40))+'\nIssue date: 2026-11-02').encode(),'mixed')
    client=Ollama(REFINED_MODEL);calls=[]
    def complete(system,content,schema):
        source=json.loads(content);calls.append(source)
        assert any('This report concerns' in r['text'] for r in source['source_lines'])
        return json.dumps({'document_type':'supplement','incomplete':False,'candidates':[{'field':'patient_name','value':'Fictional Reader','line':2}]})
    client.complete=complete;result=client.extract(doc)
    assert len(calls)==1 and len([c for c in result.candidates if c.field=='imaging_results'])==40
    validate_coverage(result,doc)


def test_context_does_not_present_unsupplied_labelled_fields_to_the_model(monkeypatch):
    monkeypatch.setenv('REFERRAL_WHOLE_PAGE','0')  # this test covers the leftover-lines mode
    doc=read_document('context.txt',b'CLINIC NOTE\nThe patient being assessed is Fictional Reader.\nDate of birth: 1980-01-01\nPatient local ID: READ\nSource context: layout marker only','context')
    client=Ollama(REFINED_MODEL);calls=[]
    def complete(system,content,schema):
        source=json.loads(content);calls.append(source)
        assert source['document_context']['blocks']==[]
        assert [r['line'] for r in source['source_lines']]==[2]
        return json.dumps({'document_type':'clinic_note','incomplete':False,'candidates':[{'field':'patient_name','value':'Fictional Reader','line':2}]})
    client.complete=complete;result=client.extract(doc)
    assert len(calls)==1
    validate_evidence(result,[doc]);validate_coverage(result,doc)


def test_failed_later_split_never_saves_partial_result_or_cache(tmp_path):
    store=Store(tmp_path);case=store.new_case()
    add_upload(store,case,'long.txt',narrative().pages[0].text.encode())
    client=Ollama(REFINED_MODEL);client.check=lambda:None
    def complete(system,content,schema):
        rows=json.loads(content)['source_lines']
        if len(rows)>10 or rows[0]['line']>1:raise OutputLimitError('length')
        return reply(content)
    client.complete=complete
    with pytest.raises(ValueError,match='safety limit'):process(store,case,client=client)
    assert store.get(case)['status']=='processing_failed' and store.get(case)['result'] is None
    with store.connect() as db:assert db.execute('SELECT count(*) FROM extraction_cache').fetchone()[0]==0


@pytest.mark.parametrize('title',['Speech Pathology Assessment','Occupational Therapy Assessment','Physiotherapy Assessment','Neuropsychological Assessment'])
def test_specific_assessment_titles_are_supporting_documents(title):
    assert heading_kind(title)=='supplement'
    assert heading_kind('The '+title+' is pending.') is None


def test_real_line_outside_the_section_withholds_one_value_and_keeps_the_document(monkeypatch):
    monkeypatch.setenv('REFERRAL_WHOLE_PAGE','0')  # this test covers the leftover-lines mode
    doc=narrative(60);client=Ollama(REFINED_MODEL);parts=chunks(doc,baseline(doc),client.chunk_chars)
    assert len(parts)>1
    outside=parts[-1][1][-1]  # a real line that only the last section contains
    def complete(system,content,schema):
        content=content.split('\nPrevious response')[0]  # the retry appends a note after the JSON
        rows=json.loads(content)['source_lines'];own=json.loads(reply(content))
        if outside['line'] not in {r['line'] for r in rows}:
            own['candidates'].append({'field':'medical_history','value':outside['text'],'line':outside['line']})
        return json.dumps(own)
    client.complete=complete
    extracted=client.extract(doc)
    assert sum(c.field=='examination_findings' for c in extracted.candidates)==60
    withheld=[r for r in extracted.rejected_candidates if r.get('category')=='unsupported_model_value']
    assert withheld and withheld[0]['candidate']['evidence']['line']==outside['line']
    assert 'outside the section' in withheld[0]['reason']


def test_line_that_does_not_exist_still_fails_the_document():
    client=Ollama(REFINED_MODEL)
    client.complete=lambda *a:json.dumps({'document_type':'clinic_note','incomplete':False,'candidates':[{'field':'patient_name','value':'Invented Patient','line':5000}]})
    with pytest.raises(ValueError,match='Line reference is outside this chunk'):client.extract(narrative(60))
