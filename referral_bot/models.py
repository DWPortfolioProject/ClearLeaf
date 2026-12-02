from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

CORE_FIELDS = ('patient_name', 'patient_dob', 'patient_phone', 'patient_address',
          'patient_local_id', 'referring_clinician', 'referring_organization',
          'referrer_contact', 'requested_specialty', 'requested_service',
          'referral_date', 'requested_priority')
GROUPS = {
    'Patient and coverage': CORE_FIELDS[:5] + ('insurance', 'insurance_member_id', 'authorization', 'accommodations'),
    'Providers and referral': CORE_FIELDS[5:] + ('referrer_phone', 'referrer_fax', 'referrer_email', 'receiving_clinician', 'receiving_clinic', 'presenting_complaint', 'symptom_duration', 'symptom_severity', 'symptom_triggers'),
    'History and treatments': ('medical_history', 'surgical_history', 'family_history', 'social_history', 'medications', 'otc_medications', 'previous_treatments', 'allergies', 'adverse_reactions'),
    'Findings and reports': ('examination_findings', 'laboratory_results', 'imaging_results', 'diagnostic_results', 'required_reports', 'report_inventory'),
}
LEGACY_FIELDS = tuple(dict.fromkeys(f for fields in GROUPS.values() for f in fields))
ADDITIONAL_GROUPS = {
    'Patient and coverage': ('coverage_status', 'insurance_group_number', 'secondary_coverage',
        'secondary_insurance', 'secondary_insurance_member_id', 'secondary_insurance_group_number',
        'authorization_required', 'authorization_status', 'authorization_number',
        'authorization_expiry_date', 'authorization_signoff'),
    'Providers and referral': ('consultation_type', 'referring_npi'),
    'History and treatments': ('active_problems', 'diagnosis_codes', 'medication_reconciliation_date',
        'allergy_review_date', 'problem_list_review_date'),
    'Findings and reports': ('pathology_results', 'procedure_notes'),
}
V3_FIELDS = tuple(f for fields in ADDITIONAL_GROUPS.values() for f in fields)
V4_GROUPS = {
    'Patient and coverage': ('authorization_approved_codes', 'authorization_visit_limit', 'authorization_start_date'),
    'Providers and referral': ('requested_procedure_codes', 'requested_visits', 'requested_service_date'),
}
V4_FIELDS = tuple(f for fields in V4_GROUPS.values() for f in fields)
V5_GROUPS = {
    'Patient and coverage': ('preferred_language', 'interpreter_needed'),
    'Providers and referral': ('clinical_question', 'patient_expectations'),
}
V5_FIELDS = tuple(f for fields in V5_GROUPS.values() for f in fields)
NEW_FIELDS = V3_FIELDS + V4_FIELDS + V5_FIELDS
GROUPS = {name: fields + ADDITIONAL_GROUPS[name] for name, fields in GROUPS.items()}
GROUPS = {name: fields + V4_GROUPS.get(name, ()) for name, fields in GROUPS.items()}
GROUPS = {name: fields + V5_GROUPS.get(name, ()) for name, fields in GROUPS.items()}
FIELDS = tuple(dict.fromkeys(f for fields in GROUPS.values() for f in fields))
AUTHORIZATION_FIELDS = {f for f in FIELDS if f == 'authorization' or f.startswith('authorization_')}
REPEATED_FIELDS = set(GROUPS['History and treatments'] + GROUPS['Findings and reports']) - {
    'required_reports', 'medication_reconciliation_date', 'allergy_review_date', 'problem_list_review_date'}
FieldName = Literal.__getitem__(FIELDS)
InformationState = Literal['found', 'explicitly_none', 'not_found', 'report_absent', 'conflicting', 'unreadable', 'not_applicable', 'not_assessed', 'unverified']
SCHEMA_VERSION = 6


def unassessed_fields(schema_version):
    return (V3_FIELDS if schema_version < 3 else ()) + (V4_FIELDS if schema_version < 4 else ()) + (V5_FIELDS if schema_version < 5 else ())

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Page(StrictModel):
    number: int
    text: str
    method: str = 'text'
    ocr_version: str | None = None
    ocr_engine: str | None = None
    ocr_review_lines: list[int] = Field(default_factory=list)
    regions: list[dict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    width: int | None = None
    height: int | None = None

class Document(StrictModel):
    document_id: str
    filename: str
    sha256: str
    pages: list[Page] = Field(default_factory=list)
    status: str = 'complete'
    error: str | None = None
    original_path: str = ''
    date_order: Literal['auto','DMY','MDY'] | None = None

class Evidence(StrictModel):
    document_id: str
    page: int = Field(ge=1)
    line: int = Field(ge=1)
    end_line: int | None = Field(default=None, ge=1)
    quote: str = Field(min_length=1)

class Candidate(StrictModel):
    field: FieldName
    value: str = Field(min_length=1)
    evidence: Evidence
    source_kind: Literal['referral_request','clinic_note','supplement','other'] | None = None
    source_role: str = 'unknown'
    raw_value: str | None = None

class Extraction(StrictModel):
    document_type: Literal['referral_request', 'clinic_note', 'supplement', 'other']
    candidates: list[Candidate] = Field(default_factory=list)
    incomplete: bool = False
    coverage: dict[int, int] = Field(default_factory=dict)
    document_details: dict = Field(default_factory=dict)
    rejected_candidates: list[dict] = Field(default_factory=list)

class ReferralFacts(StrictModel):
    values: dict[str, str | None] = Field(default_factory=lambda: dict.fromkeys(FIELDS))
    candidates: list[Candidate] = Field(default_factory=list)
    source_candidates: list[Candidate] = Field(default_factory=list)
    document_types: dict[str, str] = Field(default_factory=dict)
    incomplete: bool = False
    states: dict[str, InformationState] = Field(default_factory=dict)
    clinical_entries: list[Candidate] = Field(default_factory=list)
    excluded_document_ids: list[str] = Field(default_factory=list)
    document_details: dict[str, dict] = Field(default_factory=dict)
    rejected_candidates: list[dict] = Field(default_factory=list)

class ReviewIssue(StrictModel):
    code: str
    field: str = ''
    message: str
    evidence: list[Evidence] = Field(default_factory=list)
    resolved: bool = False
    severity: Literal['required', 'informational'] = 'required'

class CaseReview(StrictModel):
    schema_version: int = 1
    facts: ReferralFacts
    issues: list[ReviewIssue] = Field(default_factory=list)
    status: str = 'needs_manual_review'
    target_clinic_id: str | None = None
    draft: str = ''
    summary: str = ''
    requires_staff_signoff: bool = True
    metadata: dict = Field(default_factory=dict)
