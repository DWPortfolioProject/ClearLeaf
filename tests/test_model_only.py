from evaluation.model_only import references, score_document, DocumentAnswer, select_cases, read_rows, ROOT, summarize


def test_references_keep_conflicts_and_explicit_negatives():
    doc={'document_id':'clinic-note','text':'SYNTHETIC CLINIC NOTE\nPatient dob | 1976-04-18\nPatient dob | 1988-12-20\nAllergies | No known drug allergies\nMedications | Not documented'}
    expected=references(doc)
    assert len(expected['patient_dob'])==2 and expected['allergies']=={'no known drug allergies'}
    assert not expected['medications']


def test_empty_model_is_not_repaired_by_labels():
    doc={'document_id':'referral','text':'Patient name | Example Person'}
    answer=DocumentAnswer(document_id='referral',document_type='referral_request',candidates=[],incomplete=False)
    scored=score_document(doc,answer)
    assert not scored['field_matches']['patient_name'] and scored['predicted']=={}
    assert scored['missing_fields']==['patient_name']


def test_failed_output_is_counted_wrong_even_for_empty_fields():
    scored=score_document({'document_id':'referral','text':'Patient name | Example Person'},None,'Bad JSON')
    assert not any(scored['field_matches'].values())
    summary=summarize([{'error':'Bad JSON','seconds':1,'documents':[scored]}])
    assert summary['failed_cases']==1 and summary['populated_field_accuracy']==0


def test_balanced_validation_selection():
    cases=select_cases([c for c in read_rows(ROOT/'evaluation/expanded-v2/referrals.jsonl') if c['split']=='validation'])
    assert len(cases)==30 and all(c['split']=='validation' for c in cases)


def test_correct_value_with_bad_citation_is_flagged():
    doc={'document_id':'referral','text':'SYNTHETIC REFERRAL\nPatient name | Example Person'}
    answer=DocumentAnswer(document_id='referral',document_type='referral_request',candidates=[{'field':'patient_name','value':'Example Person','line':1}],incomplete=False)
    scored=score_document(doc,answer)
    assert scored['field_matches']['patient_name'] and len(scored['unsupported_evidence'])==1


def test_production_format_accepts_complete_response_and_rejects_truncation():
    import pytest
    from evaluation.model_only_documents import accept
    good={'done':True,'done_reason':'stop','message':{'content':'{"document_type":"clinic_note","candidates":[],"incomplete":false}'}}
    assert accept(good,'clinic-note').document_id=='clinic-note'
    with pytest.raises(ValueError,match='Truncated'):accept({**good,'done_reason':'length'},'clinic-note')
