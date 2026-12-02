"""Deterministic export; never asks the model to rewrite clinical statements."""
def source_label(evidence):
    end = evidence.get('end_line') or evidence['line']
    return f"Source {evidence['document_id']}, page {evidence['page']}, line {evidence['line']}" + (f'–{end}' if end!=evidence['line'] else '')


def render_summary(result):
    from ...models import GROUPS
    facts = result.facts
    corrected = set(result.metadata.get('staff_corrected_fields', []))
    lines = ['STAFF REVIEWED' if result.metadata.get('staff_reviewed') else 'DRAFT — staff review required',
             'Administrative status: '+result.status.replace('_',' '),'','Intake overview']
    for field in ('patient_name','requested_specialty','clinical_question','requested_service','presenting_complaint','preferred_language','interpreter_needed','patient_expectations'):
        if facts.values.get(field): lines.append(f'{field.replace("_"," ").capitalize()}: {facts.values[field]}')
    entries=result.metadata.get('medication_entries',[])
    currentness=result.metadata.get('currentness',{}).get('medications',{})
    lines.append('Medication documentation: '+str(len(entries))+' source passage(s); list currentness: '+currentness.get('state','currentness_unverified').replace('_',' '))
    checks=list(result.metadata.get('report_checks',{}).values())
    if checks:lines.append('Required reports: '+str(sum(bool(row['satisfied'])for row in checks))+' of '+str(len(checks))+' satisfied; evidence below')
    lines += ['','Unresolved required items:']+[i.message for i in result.issues if not i.resolved and i.severity=='required']
    lines += ['','Additional uncertainties:']+[i.message for i in result.issues if not i.resolved and i.severity=='informational']
    for group,fields in GROUPS.items():
        lines += ['',group]
        absent=[]
        for field in fields:
            value, state = facts.values.get(field),facts.states.get(field,'not_found')
            if not value and state=='not_found': absent.append(field.replace('_',' ')); continue
            lines.append(f'{field.replace("_"," ").capitalize()}: {value or state.replace("_"," ")}'+(' [staff correction; original evidence below]' if field in corrected else '')+f' [{state.replace("_"," ")}]')
            for c in facts.candidates:
                if c.field!=field: continue
                excluded = c.evidence.document_id in facts.excluded_document_ids
                lines.append('  '+('Excluded attachment — ' if excluded else '')+source_label(c.evidence.model_dump())+': '+c.value)
        if absent: lines.append('Not found in supplied packet: '+', '.join(absent))
    lines += ['','Currentness:']
    for field,info in result.metadata.get('currentness',{}).items():
        lines.append(field.replace('_',' ').capitalize()+': '+info['state'].replace('_',' ')+
                     (f"; documented review date {info['documented_review_date']}" if info.get('documented_review_date') else '')+
                     (f"; staff confirmed {info['staff_confirmed_at']}" if info.get('staff_confirmed_at') else ''))
    lines += ['','Required report checks:']
    for check in result.metadata.get('report_checks',{}).values():
        lines.append(check['requirement']['name']+(': satisfied' if check['satisfied'] else ': unresolved'))
        for row in check.get('matches',[]):
            lines.append('  '+source_label(row['evidence'])+f"; status {row['status']}; study date {row.get('study_date') or 'unverified'}; issue date {row.get('issue_date') or 'unverified'}; patient matched {row['patient_matched']}")
    lines += ['','Source quality:']
    for document in result.metadata.get('document_coverage',[]):
        lines.append('Processing coverage: '+document['filename']+' — '+document['status'])
        coverage=result.metadata.get('extraction_coverage',{}).get(document['document_id'],{})
        for page in document['pages']:
            processed=coverage.get(page['page'],coverage.get(str(page['page'])))
            lines.append(f"  Page {page['page']}: {page['method']}; "+(f"{processed}/{page['lines']} source lines processed" if processed is not None else 'extraction coverage not recorded'))
            for warning in page['warnings']:lines.append(f"  Source {document['document_id']}, page {page['page']}: "+warning)
    for doc_id,details in facts.document_details.items():
        lines += ['', 'Document details: '+doc_id]
        for item in details.get('facts',[]):
            lines.append(item['key'].replace('_',' ').capitalize()+': '+item['value']+' — '+source_label(item['evidence']))
        for warning in details.get('warnings',[]): lines.append('Source review: '+str(warning))
    if facts.rejected_candidates:
        lines += ['', 'Withheld candidates (not accepted facts):']
        seen=set()
        for item in facts.rejected_candidates:
            c=item['candidate']; label=(c['field'],c['value'],str(c['evidence']),item['reason'])
            if label in seen: continue
            seen.add(label)
            lines.append(c['field'].replace('_',' ')+': '+c['value']+' — '+item['reason']+' — '+source_label(c['evidence']))
    for field,items in result.metadata.get('field_source_warnings',{}).items():
        for item in items: lines.append(field.replace('_',' ')+': '+'; '.join(item['messages'])+' — '+source_label(item['evidence']))
    return '\n'.join(lines)
