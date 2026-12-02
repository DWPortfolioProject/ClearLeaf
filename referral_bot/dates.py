"""Explicit, source-preserving calendar interpretation shared across the workbench."""
import re
from datetime import datetime

VERSION = 'date-order-v1'
DATE_FIELDS = {'patient_dob','referral_date','requested_service_date'}


def assess_date(value, order='auto', birth=False):
    if order not in ('auto','DMY','MDY'):
        raise ValueError('Date order must be auto, DMY or MDY.')
    raw = (value or '').strip()
    text = re.sub(r'\s*\(Age\s+\d{1,3}(?:\s+years?)?\)\s*$', '', raw, flags=re.I).strip() if birth else raw
    result = {'raw':raw,'order':order,'status':'missing' if not text else 'invalid','iso':None}
    for fmt in ('%Y-%m-%d','%d %b %Y','%d %B %Y','%b %d, %Y','%B %d, %Y'):
        try:
            result.update(status='resolved',iso=datetime.strptime(text,fmt).date().isoformat()); return result
        except ValueError:
            pass
    # 17.11.2026 and 17-11-2026 are the same kind of date as 17/11/2026.
    if re.fullmatch(r'\d{1,2}([/.-])\d{1,2}\1\d{4}',text):
        text=re.sub(r'[.-]','/',text)
        options=set()
        for selected,fmt in (('DMY','%d/%m/%Y'),('MDY','%m/%d/%Y')):
            if order!='auto' and selected!=order: continue
            try: options.add(datetime.strptime(text,fmt).date().isoformat())
            except ValueError: pass
        if len(options)==1: result.update(status='resolved',iso=options.pop())
        elif len(options)>1: result['status']='ambiguous'
    return result


def parse_date(value, order='auto', birth=False):
    result=assess_date(value,order,birth)
    return datetime.strptime(result['iso'],'%Y-%m-%d').date() if result['iso'] else None


def is_date_field(field):
    return field in DATE_FIELDS or field.endswith('_date')


def prepare_dates(facts, documents, office_order='auto'):
    """Normalize only after role validation; keep originals for a model-free reassessment."""
    from .extraction import populate_values
    orders={d.document_id:d.date_order or office_order for d in documents}
    assessments=[]; accepted=[]
    if not facts.source_candidates:
        facts.source_candidates=[c.model_copy(deep=True) for c in facts.candidates]
    facts.rejected_candidates=[item for item in facts.rejected_candidates if not item['reason'].startswith('Date ')]
    for candidate in (c.model_copy(deep=True) for c in facts.source_candidates):
        if not is_date_field(candidate.field):
            accepted.append(candidate); continue
        raw=candidate.raw_value or candidate.value
        assessment=assess_date(raw, orders.get(candidate.evidence.document_id,office_order), candidate.field=='patient_dob')
        assessments.append(dict(assessment,field=candidate.field,evidence=candidate.evidence.model_dump()))
        candidate.raw_value=raw
        if assessment['iso']:
            candidate.value=assessment['iso']; accepted.append(candidate)
        else:
            facts.rejected_candidates.append({'candidate':candidate.model_dump(),'reason':'Date '+assessment['status']+'; choose the documented date order or correct the source.'})
    facts.candidates=accepted
    for document_id, details in facts.document_details.items():
        for item in details.get('facts',[]):
            if is_date_field(item['key']):
                assessment=assess_date(item['value'],orders.get(document_id,office_order))
                item['date_assessment']=assessment
                item['normalized_value']=assessment['iso']
                assessments.append(dict(assessment,field=item['key'],evidence=item['evidence']))
    populate_values(facts)
    return assessments
