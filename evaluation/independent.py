"""Separate small document-format evaluation, never blended with the text benchmark."""
import json
import time
from pathlib import Path
from referral_bot.documents import read_document
from referral_bot.extraction import baseline, reconcile, comparison
from referral_bot.rules import review
root=Path(__file__).resolve().parents[1]
expected={'patient_name':'Morgan Sample','patient_dob':'1982-07-19','patient_phone':'202-555-0142','referring_clinician':'Dr. Robin Example','referring_organization':'Fictional Harbour Practice','referrer_contact':'intake@harbour.example.invalid','requested_specialty':'Cardiology','requested_service':'Consultation about a previously documented follow-up recommendation.','referral_date':'2026-10-01'}
results=[]
for ext in ('txt','png','pdf'):
    start=time.perf_counter(); docs=[]
    for name in ('referral','clinic-note'):
        path=root/'examples/independent'/f'{name}.{ext}'
        docs.append(read_document(path.name,path.read_bytes(),name))
    facts=reconcile({d.document_id:baseline(d) for d in docs if d.status=='complete'})
    result=review(facts,docs)
    matches={k:comparison(k,facts.values[k])==comparison(k,v) for k,v in expected.items()}
    results.append({'format':ext,'engine':'baseline','seconds':time.perf_counter()-start,'field_matches':matches,'status':result.status,'errors':[d.error for d in docs if d.error]})
out=root/'evaluation/results/independent-ocr.json'; out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps({'cases':1,'formats':3,'limitations':'One independently authored synthetic packet. No general OCR accuracy claim.', 'results':results},indent=2))
print(out.read_text())
