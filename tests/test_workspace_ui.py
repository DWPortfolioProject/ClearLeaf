import json
import pytest
from referral_bot.workspace_ui import (ProcessingProgress, ObservedOllama, recent_call_times,
    saved_progress, progress_html, copy_button_html, script_data)
from referral_bot.workbench import referral_details_text
from referral_bot.extraction import Ollama, OutputLimitError
from referral_bot.storage import Store
from tests.test_workflow import calculate, docs


def request(lines=(1,), repair=False):
    return json.dumps(dict(document_id='synthetic',page=1,source_lines=[dict(line=n,text='Documented text') for n in lines]))+(' Previous response failed validation' if repair else '')


def test_progress_repair_split_coverage_and_terminal_states():
    samples=[];clock=[0]
    progress=ProcessingProgress(samples.append,[10],clock=lambda:clock[0])
    progress.expected=1
    progress.request(request())
    assert samples[-1]['remaining']==[7,20] and samples[-1]['progress']<1
    clock[0]=12;progress.response()
    progress.request(request(repair=True))
    assert progress.sections==0 and not progress.done_lines
    progress.length_failure()
    assert progress.expected==2 and progress.sections==0
    progress.request(request((1,)));clock[0]=20;progress.response()
    progress.request(request((2,)));clock[0]=25;progress.response();progress.document_done()
    assert progress.sections==2 and len(progress.done_lines)==2
    assert all(s['progress']<1 for s in samples)
    assert progress.finish(ValueError('Synthetic failure'))['progress']<1
    assert samples[-1]['state']=='error' and samples[-1]['remaining'] is None
    assert progress.finish()['progress']==1 and samples[-1]['state']=='complete'


def test_unknown_estimate_and_safe_html():
    p=ProcessingProgress(lambda _:None)
    assert p.publish()['remaining'] is None
    dangerous='</script><img src=x onerror=alert(1)> & 0.25 mg – synthetic'
    assert json.loads(script_data(dangerous))==dangerous
    assert '</script><img' not in progress_html(dict(stage=dangerous))
    assert dangerous not in copy_button_html(dangerous)
    assert 'synthetic' not in copy_button_html(dangerous,True)
    assert 'Taking longer than estimated; still processing' in progress_html({})


def test_observation_preserves_model_calls_and_errors(monkeypatch):
    calls=[];p=ProcessingProgress(lambda _:None)
    def complete(self,*args):calls.append(args);return 'unchanged raw model reply'
    monkeypatch.setattr(Ollama,'complete',complete)
    client=ObservedOllama(p)
    try:
        args=('same system',request(),{'type':'object'})
        assert client.complete(*args)=='unchanged raw model reply'
        assert calls==[args]
        def fail(*args):raise OutputLimitError('length')
        monkeypatch.setattr(Ollama,'complete',fail)
        with pytest.raises(OutputLimitError):client.complete(*args)
        assert p.stage=='Splitting a long section'
    finally:client.session.close()


def test_saved_error_and_history_are_read_only_and_malformed_samples_ignored(tmp_path):
    store=Store(tmp_path/'storage');cid=store.new_case();job=store.start_job(cid)
    store.finish_job(job,error='Synthetic model output limit')
    before=store.get(cid)
    status=saved_progress(store,before)
    assert status['state']=='error' and 'too long for the AI' in status['detail']
    assert store.get(cid)==before and saved_progress(store,None)['state']=='idle'
    with store.connect() as db:
        for n,data in enumerate(('not json',[],dict(model='test',calls=[None,dict(total_duration='bad'),dict(done_reason='stop',total_duration=12e9,load_duration=2e9)]))):
            db.execute("INSERT INTO jobs(id,case_id,status,finished,metadata) VALUES(?,?,'complete',?,?)",('sample'+str(n),cid,str(n),json.dumps(data) if n else data))
    assert recent_call_times(store,'test')==[10]


def test_copy_includes_all_groups_exact_values_sources_and_corrections():
    documents=docs();result=calculate(documents)
    result.facts.values['otc_medications']='Synthetic dose 0.25 mg – as documented'
    result.metadata['staff_corrected_fields']=['otc_medications']
    text=referral_details_text(result,documents,'2026-11-20')
    for field,value in result.facts.values.items():
        if value:assert value in text
    assert 'Synthetic dose 0.25 mg – as documented [staff correction]' in text
    assert 'Source: '+documents[0].filename in text and 'page 1, lines' in text
    assert 'Preferred language:' not in text
    assert 'Staff review required' in text and 'Saved at: 2026-11-20' in text
