import json
from referral_bot.extraction import Ollama, reconcile
from tests.test_workflow import docs

def test_model_cannot_suppress_explicit_conflict():
    doc=docs()[0]
    doc.pages[0].text+='\nDate of birth: 1900-01-01\n'
    client=Ollama()
    client.complete=lambda *args: json.dumps({'document_type':'referral_request','candidates':[], 'incomplete':False})
    result=client.extract(doc)
    facts=reconcile({doc.document_id:result})
    assert facts.values['patient_dob'] is None
    assert len([c for c in facts.candidates if c.field=='patient_dob'])==2
