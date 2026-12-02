import copy
import json
import shutil
from datetime import date
from pathlib import Path
import pytest
from referral_bot.models import FIELDS, V5_FIELDS, unassessed_fields, Extraction, Page
from referral_bot.documents import read_document
from referral_bot.extraction import Ollama, REFINED_MODEL, baseline, reconcile, validate_evidence
from referral_bot.rules import review, intake_summary
from referral_bot.policy import load_policy, validate_policy, policy_digest
from referral_bot.completeness import make_verification, report_key
from referral_bot.intake_bundle import instructions
from referral_bot.intake_bundle.scripts.review_details import explicitly_none
from referral_bot.service import validate_coverage
from tests.test_completeness import calculate, active, TODAY
from tests.test_workflow import docs


def report(status='Final', study='2026-11-05', issue='2026-11-10'):
    identity={c.field:c.value for c in baseline(docs()[0]).candidates}
    return read_document('imaging.txt',f'SYNTHETIC IMAGING REPORT\nPatient name: {identity["patient_name"]}\nPatient local id: {identity["patient_local_id"]}\nReport status: {status}\nStudy date: {study}\nIssue date: {issue}\nImaging results: Fictional source finding'.encode(),'report')


def report_policy(final=False, age=None):
    policy=load_policy()
    specialty=next(c.value for c in baseline(docs()[0]).candidates if c.field=='requested_specialty')
    req={'name':'IMAGING REPORT','kind':'imaging_results','aliases':[],'max_age_days':age,'require_final':final}
    policy['completeness']['specialty_reports']={specialty:[req]}
    return policy,req


def test_bundle_default_on_and_explicit_legacy_override(monkeypatch):
    monkeypatch.delenv('REFERRAL_INTAKE_GUIDANCE',raising=False)
    default=Ollama(REFINED_MODEL)
    assert default.guidance_mode=='intake-v2'
    monkeypatch.setenv('REFERRAL_INTAKE_GUIDANCE','current')
    current=Ollama(REFINED_MODEL)
    assert current.guidance_mode=='current'
    monkeypatch.setenv('REFERRAL_INTAKE_GUIDANCE','intake-v1')
    candidate=Ollama(REFINED_MODEL)
    assert candidate.prompt_digest==default.prompt_digest
    assert candidate.system.startswith(current.system)
    assert all(f in candidate.system for f in V5_FIELDS)
    assert candidate.prompt_digest!=current.prompt_digest
    assert (candidate.thinking,candidate.chunk_chars,candidate.num_predict)==(current.thinking,current.chunk_chars,current.num_predict)
    assert len(instructions.load_guidance().split())<=800 and len(FIELDS)==70


def test_invalid_bundle_fails_actionably(tmp_path,monkeypatch):
    shutil.copytree(instructions.ROOT,tmp_path/'bundle')
    monkeypatch.setattr(instructions,'ROOT',tmp_path/'bundle')
    (instructions.ROOT/'references/extraction.md').unlink()
    with pytest.raises(ValueError,match='Restore'): instructions.load_guidance()


def test_new_fields_preserve_evidence_and_optional_defaults():
    result,_=calculate('Consultation question: Is further investigation needed?\nPreferred language: Spanish\nInterpreter required: Yes\nPatient expectations: Wants an explanation')
    assert result.facts.values['clinical_question']=='Is further investigation needed?'
    assert result.facts.values['preferred_language']=='Spanish'
    assert result.facts.values['interpreter_needed']=='Yes'
    assert result.facts.values['patient_expectations']=='Wants an explanation'
    absent,_=calculate()
    # The requested service carries the reason; no separate note unless the office requires a question.
    assert not any(i.field=='clinical_question' for i in absent.issues)
    assert 'consultation question' not in absent.draft.casefold()
    policy=load_policy();policy['required_referral_fields'].append('clinical_question')
    required,_=calculate(policy=policy)
    assert any(i.field=='clinical_question' for i in active(required,'missing'))


@pytest.mark.parametrize('value',['Denies rash; reports nausea','No known drug allergies; possible reaction to Fictional A','No rash','Not reviewed','Unknown'])
def test_partial_negative_never_erases_positive_or_unknown(value):
    assert not explicitly_none('allergies',value)
    # The sample referral states its own allergies; replace that line with the value under test.
    documents=docs()
    page=documents[0].pages[0]
    page.text='\n'.join(line for line in page.text.splitlines() if not line.startswith('Allergies:'))+'\nAllergies: '+value
    result=review(reconcile({d.document_id:baseline(d) for d in documents}),documents,as_of=TODAY)
    assert result.facts.states['allergies']!='explicitly_none'


def test_whole_negative_and_context_preserved():
    result,_=calculate('Allergies: No known drug allergies\nFamily history: Mother has diabetes\nMedical history: MRI planned if symptoms persist')
    assert result.facts.states['allergies']=='explicitly_none'
    assert 'Mother has diabetes' in result.facts.values['family_history']
    assert not result.facts.values['active_problems']
    assert 'MRI planned' in result.facts.values['medical_history']


def test_recent_entry_does_not_establish_list_reconciliation():
    policy=load_policy();policy['completeness']['freshness_days']={'medications':30}
    result,_=calculate('Medications: 2026-11-10: Current: Fictional A 2.5 mg daily',policy)
    assert active(result,'freshness_unverified')
    checked,_=calculate('Medications: Fictional A 2.5 mg daily\nMedication reconciliation date: 2026-11-10',policy)
    assert not active(checked,'freshness_unverified')


@pytest.mark.parametrize('status,final,blocked',[('Final',True,False),('Preliminary',True,True),('Preliminary',False,False),('Withdrawn',False,True),('Cancelled',False,True),('Corrected',True,True)])
def test_report_status_gates(status,final,blocked):
    policy,_=report_policy(final)
    result,_=calculate(policy=policy,additional=[report(status)])
    assert bool(active(result,'missing_report')) is blocked
    check=next(iter(result.metadata['report_checks'].values()))
    assert check['matches'][0]['status']==status.casefold()


def test_issue_date_does_not_refresh_old_or_undated_study():
    policy,_=report_policy(age=30)
    result,_=calculate(policy=policy,additional=[report(study='2025-01-01')])
    assert active(result,'missing_report')
    undated=report();undated.pages[0].text=undated.pages[0].text.replace('Study date: 2026-11-05','Report date: 2026-11-10')
    result,_=calculate(policy=policy,additional=[undated])
    assert active(result,'missing_report')


def test_staff_finality_is_explicit_and_cannot_override_withdrawal():
    policy,req=report_policy(final=True)
    result,documents=calculate(policy=policy,additional=[report('Preliminary')])
    key=report_key(req)
    confirmation=make_verification(key,'present','Checked original',result.facts,documents,policy,'report',1)
    present=review(result.facts,documents,policy=policy,resolutions={'staff_verifications':{key:confirmation}},as_of=TODAY)
    assert active(present,'missing_report')
    confirmation=make_verification(key,'present','Verified final original',result.facts,documents,policy,'report',1,final=True)
    final=review(result.facts,documents,policy=policy,resolutions={'staff_verifications':{key:confirmation}},as_of=TODAY)
    assert not active(final,'missing_report')
    withdrawn,documents=calculate(policy=policy,additional=[report('Withdrawn')])
    confirmation=make_verification(key,'present','Checked original',withdrawn.facts,documents,policy,'report',1,final=True)
    still=review(withdrawn.facts,documents,policy=policy,resolutions={'staff_verifications':{key:confirmation}},as_of=TODAY)
    assert active(still,'missing_report')


def test_ocr_warnings_are_linked_to_affected_evidence():
    documents=docs();page=documents[0].pages[0]
    candidate=next(c for c in baseline(documents[0]).candidates if c.field=='patient_phone')
    page.warnings=['Check original OCR'];page.regions=[{'line':candidate.evidence.line,'score':.4}]
    result=review(reconcile({d.document_id:baseline(d) for d in documents}),documents)
    assert result.metadata['field_source_warnings']['patient_phone'][0]['evidence']['line']==candidate.evidence.line
    assert result.metadata['document_coverage'][0]['pages'][0]['warnings']


def test_coverage_rejects_missing_chunks_and_summary_marks_corrections():
    document=docs()[0];extraction=baseline(document)
    validate_coverage(extraction,document)
    extraction.coverage[1]-=1
    with pytest.raises(ValueError,match='coverage'): validate_coverage(extraction,document)
    documents=docs();facts=reconcile({d.document_id:baseline(d) for d in documents})
    result=review(facts,documents,corrections={'patient_phone':'202-555-0190'})
    summary=intake_summary(result)
    assert 'staff correction' in summary and 'Source ' in summary and '202-555-0190' in summary
    for field,value in result.facts.values.items():
        if value: assert value in summary
    assert unassessed_fields(4)==V5_FIELDS


def test_review_digest_invalidates_assessment_and_confirmation(monkeypatch):
    from referral_bot import completeness
    result,documents=calculate()
    policy=load_policy()
    assert instructions.assessment_current(result,policy_digest(policy))
    confirmation=make_verification('medications','confirmed','Checked',result.facts,documents,policy)
    monkeypatch.setattr(completeness,'review_digest',lambda:'different')
    assert not completeness.current_verifications({'staff_verifications':{'medications':confirmation}},result.facts,documents,policy)
    monkeypatch.setattr(instructions,'review_digest',lambda:'different')
    assert not instructions.assessment_current(result,policy_digest(policy))


def test_missing_resource_fails_without_fallback(tmp_path,monkeypatch):
    target=tmp_path/'bundle'
    shutil.copytree(instructions.ROOT,target,ignore=shutil.ignore_patterns('__pycache__'))
    (target/'references/extraction.md').unlink()
    monkeypatch.setattr(instructions,'ROOT',target)
    with pytest.raises(ValueError,match='incomplete'): instructions.load_guidance()


def test_bad_coverage_cannot_be_cached_or_ready(tmp_path,monkeypatch):
    from referral_bot import service
    from referral_bot.storage import Store
    store=Store(tmp_path/'data');case=store.new_case()
    service.add_upload(store,case,'synthetic.txt',b'Patient name: Synthetic Example')
    original=service.baseline
    def partial(doc):
        extracted=original(doc);extracted.coverage={};return extracted
    monkeypatch.setattr(service,'baseline',partial)
    with pytest.raises(ValueError,match='coverage'): service.process(store,case,'baseline')
    assert store.get(case)['status']=='processing_failed' and not store.get(case)['result']


def test_bundle_ui_new_fields_and_medication_source(tmp_path,monkeypatch):
    from tests.test_checklist_ui import setup
    from referral_bot.service import add_upload,process
    app,store,case,path=setup(tmp_path,monkeypatch)
    identity={c.field:c.value for c in baseline(docs()[0]).candidates}
    text=f"SYNTHETIC SUPPLEMENT\nPatient name: {identity['patient_name']}\nPatient local id: {identity['patient_local_id']}\nPreferred language: Spanish\nInterpreter needed: Yes\nMedications: Fictional Agent A 2.5 mg daily"
    add_upload(store,case,'needs.txt',text.encode())
    process(store,case,'baseline')
    app.run()
    assert not app.exception
    labels=[x.label for x in app.text_input]+[x.label for x in app.text_area]
    assert 'Preferred language' in labels and 'Interpreter needed' in labels
    app.session_state['group_'+case]='Referral'
    app.run()
    assert any(x.label=='Consultation question' for x in app.text_area)
    app.session_state['group_'+case]='Clinical'
    app.run()
    assert not app.exception and any(x.label.startswith('Documented medication entries') for x in app.expander)


def test_summary_includes_failed_packet_reference_facts(tmp_path,monkeypatch):
    from evaluation import intake_bundle as evaluation
    data=tmp_path/'fixtures';out=tmp_path/'results';data.mkdir();out.mkdir()
    packet=data/'IB-01';packet.mkdir()
    (packet/'answer-key.json').write_text(json.dumps({'facts':[{'document':'d0','field':'patient_name','value':'Synthetic Person'}]}))
    (data/'SHA256SUMS.json').write_text('{}')
    for condition in ('current','bundle'):
        (out/f'IB-01-{condition}.json').write_text(json.dumps({'id':'IB-01','condition':condition,'error':'Extraction failed','raw':[],'warm_seconds':1}))
    monkeypatch.setattr(evaluation,'DATA',data);monkeypatch.setattr(evaluation,'OUTPUT',out)
    evaluation.summarize()
    result=json.loads((out/'comparison.json').read_text())
    assert result['conditions']['current']['shared']['reference']==1
    assert result['conditions']['current']['shared']['recall']==0
    assert not result['promoted']


def test_comparison_failures_remain_in_reference_denominator(tmp_path,monkeypatch):
    from evaluation import intake_bundle as evaluation
    data=tmp_path/'fixtures';output=tmp_path/'results'
    (data/'IB-01').mkdir(parents=True);output.mkdir()
    gold=[{'document':'d0','field':'patient_name','value':'Synthetic Example'}]
    (data/'IB-01/answer-key.json').write_text(json.dumps({'facts':gold}))
    (data/'SHA256SUMS.json').write_text('{}')
    for condition in ('current','bundle'):
        record={'id':'IB-01','error':'failed','raw':[],'warm_seconds':0}
        (output/('IB-01-'+condition+'.json')).write_text(json.dumps(record))
    monkeypatch.setattr(evaluation,'DATA',data);monkeypatch.setattr(evaluation,'OUTPUT',output)
    evaluation.summarize()
    report=json.loads((output/'comparison.json').read_text())
    assert all(row['shared']['reference']==1 and row['shared']['recall']==0 for row in report['conditions'].values())
    assert not report['promoted']
