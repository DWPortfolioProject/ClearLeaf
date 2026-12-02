import copy
import json
from datetime import date
import pytest
from referral_bot.models import NEW_FIELDS, SCHEMA_VERSION
from referral_bot.documents import read_document
from referral_bot.extraction import baseline, reconcile, Ollama, REFINED_MODEL
from referral_bot.rules import review
from referral_bot.policy import load_policy, policy_digest, save_policy, validate_policy
from referral_bot.completeness import valid_npi, make_verification, report_key
from tests.test_workflow import docs

TODAY = date(2026, 11, 11)


def calculate(extra='', policy=None, additional=(), resolutions=None):
    documents = docs()
    documents[0].pages[0].text += '\n' + extra
    documents += list(additional)
    facts = reconcile({d.document_id: baseline(d) for d in documents})
    return review(facts, documents, policy=policy, resolutions=resolutions, as_of=TODAY), documents


def active(result, code=None):
    return [i for i in result.issues if i.severity == 'required' and not i.resolved and (code is None or i.code == code)]


def test_coverage_is_conditional_and_identifiers_preserve_zeros():
    result, _ = calculate('Insurance: Fictional Plan\nInsurance member id: 000123\nInsurance group number: 0009\nSecondary coverage: No')
    assert result.facts.values['insurance_member_id'] == '000123'
    assert not active(result, 'conditional_missing')
    missing, _ = calculate('Insurance: Fictional Plan')
    assert active(missing, 'conditional_missing')
    assert not any(i.code=='not_found' and i.field=='insurance_member_id' for i in missing.issues)
    assert 'insurance_member_id' not in missing.facts.values or missing.facts.values['insurance_member_id'] is None
    selfpay, _ = calculate('Coverage status: Self-pay\nSecondary coverage: No')
    assert not active(selfpay)
    secondary, _ = calculate('Secondary coverage: Yes\nSecondary insurance: Fictional Secondary')
    assert active(secondary, 'conditional_missing')


def test_groups_requirements_only_when_configured():
    policy = load_policy()
    policy['completeness']['require_group_number'] = True
    result, _ = calculate('Insurance: Fictional Plan\nInsurance member id: 000123', policy)
    assert 'insurance group number' in active(result, 'conditional_missing')[0].message


@pytest.mark.parametrize('status', ['', 'Pending', 'Denied', 'Not approved', 'Approval requested'])
def test_authorization_never_assumes_approval(status):
    result, _ = calculate('Authorization required: Yes\nAuthorization status: ' + status)
    assert active(result, 'authorization_approval')
    assert 'Authorization' in result.draft


def test_authorization_expiry_signoff_and_unknown_dates():
    policy = load_policy()
    policy['completeness'].update(require_authorization_signoff=True, require_authorization_number=True)
    result, _ = calculate('Authorization required: Required\nAuthorization status: Approved\nAuthorization expiry date: 2026-11-10', policy)
    assert active(result, 'authorization_expired') and active(result, 'conditional_missing')
    result, _ = calculate('Authorization required: Yes\nAuthorization status: Approved\nAuthorization expiry date: sometime next year')
    assert active(result, 'date_invalid')
    result, _ = calculate('Authorization required: No\nAuthorization expiry date: 2020-01-01')
    assert not active(result, 'authorization_expired')


def test_vague_question_is_not_a_length_rule():
    documents = docs()
    facts = reconcile({d.document_id: baseline(d) for d in documents})
    generic = review(facts, documents, corrections={'requested_service': 'Evaluate patient'}, as_of=TODAY)
    specific = review(facts, documents, corrections={'requested_service': 'Assess tremor'}, as_of=TODAY)
    assert active(generic, 'vague_question') and not active(specific, 'vague_question')


def test_contact_and_npi_validation_is_format_only():
    assert valid_npi('1234567893') and not valid_npi('1234567894')
    policy = load_policy()
    policy['required_referral_fields'] += ['referrer_phone', 'referring_npi']
    result, _ = calculate('Referrer phone: 123\nReferring NPI: 1234567894', policy)
    assert len(active(result, 'invalid_format')) == 2
    valid, _ = calculate('Referrer phone: +44 20 7946 0958\nReferring NPI: 1234567893', policy)
    assert not active(valid, 'invalid_format')


def test_actual_report_vs_mention_wrong_patient_and_age():
    report = read_document('pathology.txt', b'SYNTHETIC PATHOLOGY REPORT\nPatient name: Ada Reese Rowan\nPatient local ID: SYN-014\nSpecimen date: 2026-11-05\nReport date: 2026-11-06\nPathology results: 2026-11-05: Fictional specimen: no abnormality reported.', 'path')
    # Use the fixture identity rather than trusting a similarly named attachment.
    identity = {c.field: c.value for c in baseline(docs()[0]).candidates}
    report.pages[0].text = report.pages[0].text.replace('SYN-014', identity['patient_local_id'])
    policy = load_policy()
    specialty = identity['requested_specialty']
    policy['completeness']['specialty_reports'] = {specialty: [{'name': 'PATHOLOGY REPORT', 'kind': 'pathology_results', 'aliases': [], 'max_age_days': 30}]}
    result, _ = calculate('Report inventory: PATHOLOGY REPORT attached', policy)
    assert active(result, 'missing_report')
    actual, _ = calculate('', policy, [report])
    assert not active(actual, 'missing_report')
    policy['completeness']['specialty_reports'][specialty][0]['max_age_days'] = 2
    stale, _ = calculate('', policy, [report])
    assert active(stale, 'missing_report')
    report.pages[0].text = report.pages[0].text.replace('Ada Reese Rowan', 'Different Patient')
    wrong, _ = calculate('', policy, [report])
    assert active(wrong, 'missing_report') and active(wrong, 'attachment_patient_mismatch')


def test_verifications_are_bound_to_values_packet_and_policy():
    result, documents = calculate('Medications: No medications')
    policy = load_policy()
    policy['completeness']['require_medication_verification'] = True
    record = make_verification('medications', 'confirmed', 'Staff checked current list.', result.facts, documents, policy)
    resolutions = {'staff_verifications': {'medications': record}}
    verified = review(result.facts, documents, policy=policy, resolutions=resolutions, as_of=TODAY)
    assert not any(i.field == 'medications' and i.code == 'verification_needed' and i.severity == 'required' for i in verified.issues)
    changed = review(result.facts, documents, corrections={'medications': 'New fictional treatment'}, policy=policy, resolutions=resolutions, as_of=TODAY)
    assert any(i.field == 'medications' and i.code == 'verification_needed' and i.severity == 'required' for i in changed.issues)
    documents[0].sha256 = 'changed-packet'
    assert not review(result.facts, documents, policy=policy, resolutions=resolutions, as_of=TODAY).metadata['staff_verifications']
    with pytest.raises(ValueError):
        make_verification('medications', 'confirmed', '', result.facts, documents, policy)


def test_explicit_current_stopped_conflict_and_historical_dates():
    conflict, _ = calculate('Medications: Current: Example A 2.5 mg\nMedications: Discontinued: Example A 2.5 mg')
    assert active(conflict, 'clinical_currentness_conflict')
    history, _ = calculate('Medications: 2025-01-01: Discontinued: Example A 2.5 mg\nMedications: 2026-01-01: Current: Example A 2.5 mg')
    assert not active(history, 'clinical_currentness_conflict')
    policy = load_policy()
    policy['completeness']['freshness_days'] = {'medications': 30}
    stale, _ = calculate('Medication reconciliation date: 2025-01-01', policy)
    assert active(stale, 'freshness_unverified')


def test_policy_atomic_save_backup_and_stale_save_rejection(tmp_path):
    path = tmp_path / 'policy.json'
    original = load_policy()
    path.write_text(json.dumps(original), encoding='utf-8')
    changed = copy.deepcopy(original)
    changed['completeness']['require_group_number'] = True
    saved = save_policy(changed, policy_digest(original), path)
    assert load_policy(path) == saved
    assert json.loads(path.with_suffix('.json.previous').read_text()) == original
    with pytest.raises(ValueError, match='another window'):
        save_policy(original, policy_digest(original), path)
    changed['required_referral_fields'] += ['fabricated_field']
    with pytest.raises(ValueError):
        save_policy(changed, policy_digest(saved), path)
    assert load_policy(path) == saved


def test_runtime_extension_does_not_redefine_historical_contract(monkeypatch):
    from referral_bot.refinement_contract import SYSTEM, SCHEMA
    monkeypatch.setenv('REFERRAL_INTAKE_GUIDANCE','intake-v1')
    client = Ollama(REFINED_MODEL)
    assert all(f in client.system for f in NEW_FIELDS)
    assert 'insurance_group_number' not in SYSTEM
    assert 'insurance_group_number' not in SCHEMA['$defs']['CompactCandidate']['properties']['field']['enum']
    assert SCHEMA_VERSION == 6 and client.thinking is False and client.num_predict == 4096


def test_narrative_whole_sentences_do_not_hide_required_checks():
    result, _ = calculate('Prior authorization is explicitly Required.\nThe authorization status is Pending.\nThe authorization number is SYN-CASE-15.\nThe referral requires the MRI brain report.')
    assert result.facts.values['authorization_required'] == 'Required'
    assert result.facts.values['authorization_number'] == 'SYN-CASE-15'
    assert active(result,'authorization_approval') and active(result,'missing_report')


def test_none_identifiers_and_future_dates_are_not_complete():
    result, _ = calculate('Insurance: Fictional Plan\nInsurance member id: None')
    assert active(result,'conditional_missing')
    documents=docs()
    facts=reconcile({d.document_id:baseline(d) for d in documents})
    result=review(facts,documents,corrections={'patient_dob':'2099-01-01','patient_name':'None'},as_of=TODAY)
    assert active(result,'missing') and active(result,'date_unverified')


def test_decimal_doses_are_not_conflated_by_currentness_check():
    result, _ = calculate('Medications: Current: Example A 2.5 mg\nMedications: Discontinued: Example A 25 mg')
    assert not active(result,'clinical_currentness_conflict')


def test_unsigned_is_missing_signoff_not_approval_evidence():
    policy=load_policy()
    policy['completeness']['require_authorization_signoff']=True
    result,_=calculate('Authorization required: Yes\nAuthorization status: Approved\nAuthorization signoff: Not signed',policy)
    assert active(result,'conditional_missing')
