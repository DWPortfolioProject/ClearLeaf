"""Source-preserving review details, shared by checking, UI and summaries."""
import re
from ..instructions import VERSION, bundle_digest, review_digest


def explicitly_none(field, value):
    text = ' '.join((value or '').casefold().split()).strip(' .')
    allowed = {
        'allergies': {'none', 'none reported', 'no allergies', 'no known allergies', 'no known drug allergies', 'nkda'},
        'adverse_reactions': {'none', 'none reported', 'no adverse reactions', 'no known adverse reactions'},
        'medications': {'none', 'none reported', 'no medications', 'no current medications'},
        'otc_medications': {'none', 'none reported', 'no otc medications', 'no supplements'},
        'active_problems': {'none', 'none reported', 'no active problems'},
        'secondary_coverage': {'none', 'no', 'no secondary coverage'},
    }
    return text in allowed.get(field, {'none', 'none reported'} if field.endswith('_history') else set())


def _status(value):
    raw=value.casefold().strip(' .')
    known={'final','preliminary','provisional','partial','corrected','amended','appended','cancelled','canceled','withdrawn','entered-in-error'}
    return {'provisional':'preliminary','canceled':'cancelled'}.get(raw,raw) if raw in known else 'unverified'


def report_context(page, start=1, end=None, date_order='auto'):
    from ...dates import parse_date
    from ...source_layout import heading_kind
    statuses=set();studies=set();issued=set();evidence=[]
    lines=page.text.splitlines();stop=end or len(lines)+1
    for number,line in enumerate(lines,1):
        if not start<=number<stop:continue
        status=re.fullmatch(r'\s*(?:Report )?status\s*(?::\s*(.*))?\s*',line,re.I)
        dated=re.fullmatch(r'\s*(Examination|Study|Specimen|Collection|Procedure|Issue|Issued|Publication|Report) date\s*(?::\s*(.*))?\s*',line,re.I)
        value=(status[1] if status else dated[2] if dated else None)
        last=number
        if (status or dated) and not value and number<len(lines) and number+1<stop:
            value=lines[number];last=number+1
        if status:statuses.add(_status(value or ''))
        elif number==start and heading_kind(line)=='supplement':
            statuses.update(_status(v) for v in re.findall(r'\b(final|preliminary|provisional|corrected|amended|appended|cancelled|withdrawn)\b',line,re.I))
        if dated:
            parsed=parse_date(value,date_order)
            (studies if dated[1].casefold() in ('examination','study','specimen','collection','procedure') else issued).add(parsed.isoformat() if parsed else None)
        if status or dated:evidence.append({'page':page.number,'line':number,'end_line':last,'quote':'\n'.join(lines[number-1:last])})
    return {'status':next(iter(statuses)) if len(statuses)==1 else 'unverified',
            'withdrawn':bool(statuses & {'cancelled','withdrawn','entered-in-error'}),
            'study_date':next(iter(studies)) if len(studies)==1 else None,
            'issue_date':next(iter(issued)) if len(issued)==1 else None,
            'status_values':sorted(statuses),'study_date_values':list(studies),'issue_date_values':list(issued),
            'metadata_evidence':evidence}


def _sections(doc):
    from ...source_layout import heading_kind
    return [(page.number,number,line,kind)for page in doc.pages
            for number,line in enumerate(page.text.splitlines(),1)if(kind:=heading_kind(line))]


def _section_context(doc, facts, start, end):
    from ...dates import parse_date
    details=facts.document_details.get(doc.document_id,{})
    metadata=[item for item in details.get('facts',[])if start<=(item['evidence']['page'],item['evidence']['line'])<end]
    statuses=set();studies=set();issued=set();evidence=[];warnings=[];pages=[]
    for page in doc.pages:
        if (page.number,len(page.text.splitlines()))<start or (page.number,1)>=end:continue
        pages.append(page.number);warnings.extend(page.warnings)
        context=report_context(page,start[1] if page.number==start[0] else 1,end[1] if page.number==end[0] else None,doc.date_order or 'auto')
        statuses.update(context['status_values']);studies.update(context['study_date_values']);issued.update(context['issue_date_values']);evidence.extend(context['metadata_evidence'])
    for item in metadata:
        if item['key']=='status':statuses.add(_status(item['value']))
    for target,keys in ((studies,{'examination_date','study_date','specimen_date','collection_date','procedure_date'}),(issued,{'issue_date'})):
        entries=[item for item in metadata if item['key']in keys]
        if entries:
            target.clear()
            for item in entries:
                parsed=parse_date(item['value'],doc.date_order or 'auto') if 'normalized_value'not in item else None
                target.add(item.get('normalized_value') if 'normalized_value'in item else parsed.isoformat() if parsed else None)
    return dict(status=next(iter(statuses))if len(statuses)==1 else'unverified',withdrawn=bool(statuses&{'cancelled','withdrawn','entered-in-error'}),
                study_date=next(iter(studies))if len(studies)==1 else None,issue_date=next(iter(issued))if len(issued)==1 else None,
                metadata_evidence=evidence,source_details=metadata,pages=pages,warnings=list(dict.fromkeys(warnings)))


def report_context_for_page(doc, facts, number):
    # Staff confirms a page; retain status/date context from its logical section.
    headings=_sections(doc);limit=(number,len(next(p for p in doc.pages if p.number==number).text.splitlines()))
    start=max(((p,n)for p,n,_,_ in headings if(p,n)<=(number,1)),default=(1,1))
    end=min(((p,n)for p,n,_,_ in headings if(p,n)>limit),default=(max(p.number for p in doc.pages)+1,1))
    return _section_context(doc,facts,start,end)


def report_details(requirement, facts, documents, safe_ids):
    from ...completeness import REPORT_FIELDS
    from ...models import Evidence
    from ...source_layout import heading_title,JOINED_REPORT_HEADING
    rows=[];names=[requirement['name']]+requirement.get('aliases',[])
    for doc in documents:
        if doc.status!='complete':continue
        headings=_sections(doc)
        for index,(page,number,title,kind)in enumerate(headings):
            canonical=JOINED_REPORT_HEADING.sub(r'\1 REPORT',heading_title(title))
            if kind not in ('supplement','clinic_note')or not any(re.search(r'(?<!\w)'+re.escape(JOINED_REPORT_HEADING.sub(r'\1 REPORT',name))+r'(?!\w)',canonical,re.I)for name in names):continue
            start=(page,number);end=headings[index+1][:2]if index+1<len(headings)else(max(p.number for p in doc.pages)+1,1)
            kinds=(requirement['kind'],)if requirement.get('kind')and requirement['kind']!='clinic_note'else REPORT_FIELDS+('medical_history','examination_findings')
            content=[c for c in facts.candidates if c.field in kinds and c.evidence.document_id==doc.document_id
                     and start<(c.evidence.page,c.evidence.line)<end and not re.search(r'\b(not attached|not supplied|pending|awaiting|ordered|planned)\b',c.value,re.I)]
            row=_section_context(doc,facts,start,end)
            row.update(document_id=doc.document_id,page=page,patient_matched=doc.document_id in safe_ids,content_present=bool(content),
                       evidence=Evidence(document_id=doc.document_id,page=page,line=number,quote=title).model_dump(),content_evidence=[c.evidence.model_dump()for c in content])
            rows.append(row)
    return rows


def build_review_details(result, documents, safe_ids, corrections):
    from ...completeness import parse_date
    from ...models import Candidate
    facts = result.facts
    warnings = {}
    sources=list(facts.candidates)+[Candidate.model_validate(item['candidate'])for item in facts.rejected_candidates]
    for candidate in sources:
        if candidate.evidence.document_id not in safe_ids:
            continue
        doc = next((d for d in documents if d.document_id==candidate.evidence.document_id),None)
        page = next((p for p in doc.pages if p.number==candidate.evidence.page),None) if doc else None
        if not page or not page.warnings:
            continue
        end = candidate.evidence.end_line or candidate.evidence.line
        regions = [r for r in page.regions if candidate.evidence.line<=r.get('line',0)<=end]
        if not regions or any(n in page.ocr_review_lines for n in range(candidate.evidence.line,end+1)) or any(r.get('score',1)<.75 or r.get('spacing_adjusted') or r.get('recovery_method')
                              or r.get('requires_review') or r.get('numeric_disagreement') or r.get('boundary_review') for r in regions):
            item={'evidence':candidate.evidence.model_dump(),'messages':page.warnings}
            if item not in warnings.setdefault(candidate.field,[]):warnings[candidate.field].append(item)
    dates = {'medications':'medication_reconciliation_date','allergies':'allergy_review_date','active_problems':'problem_list_review_date'}
    currentness = {}
    for field, date_field in dates.items():
        verification = result.metadata.get('staff_verifications',{}).get(field,{})
        currentness[field] = {'documented_review_date':facts.values.get(date_field),
            'staff_confirmed_at':verification.get('confirmed_at') if verification.get('value')=='confirmed' else None,
            'state':'freshness_unverified' if any(i.code=='freshness_unverified' and i.field==date_field for i in result.issues)
                    else 'staff_confirmed' if verification.get('value')=='confirmed' else 'documented_review_date' if parse_date(facts.values.get(date_field)) else 'currentness_unverified'}
    coverage = [{'document_id':d.document_id,'filename':d.filename,'status':d.status,
                 'pages':[{'page':p.number,'method':p.method,'warnings':p.warnings,'lines':len(p.text.splitlines())} for p in d.pages]} for d in documents]
    result.metadata.update(bundle_version=VERSION,bundle_sha256=bundle_digest(),review_sha256=review_digest(),
        staff_corrected_fields=sorted(corrections),field_source_warnings=warnings,currentness=currentness,document_coverage=coverage,
        medication_entries=[c.model_dump() for c in facts.clinical_entries if c.field in ('medications','otc_medications')])
