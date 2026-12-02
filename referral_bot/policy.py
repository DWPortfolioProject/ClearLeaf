"""Offline office checklist validation and atomic, conflict-aware persistence."""
import hashlib
import copy
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Literal, Annotated
from pydantic import Field, ValidationError
from .models import StrictModel, FIELDS

POLICY_PATH = Path(__file__).resolve().parents[1] / 'clinic_policy.json'
BASE_REQUIRED_FIELDS = ('patient_name','patient_dob','patient_phone','referring_clinician',
    'referring_organization','referrer_contact','requested_specialty','requested_service','referral_date')
FRESHNESS_FIELDS = ('medications','allergies','active_problems')
SCREENING_PRESET = 'standard-outpatient-v1'
AUTOMATIC_SCREENING = (
    'Patient identity and contact — name, date of birth and phone, with format and conflict checks',
    'Referring clinician, practice and a usable contact route (phone, fax or email)',
    'Destination specialty, reason for referral and referral date; a too-general request is flagged',
    'Clinical basics most often missing: relevant history, current medications and allergies ("nil" or "no known allergies" counts as stated)',
    'Notes, not requirements: urgency not stated, patient address, interpreter need, no investigations included',
)
CONDITIONAL_SCREENING = (
    'Referring provider NPI format when supplied; add it to required fields if your payers need it',
    'Insurer and member details when insured; documented self-pay/uninsured is respected',
    'Secondary member details when secondary coverage is documented',
    'Approval evidence when authorization is required; check documented codes, visits and dates',
    'Reports explicitly requested or required by the configured specialty checklist',
)


class ReportRequirement(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    kind: Literal['laboratory_results', 'imaging_results', 'diagnostic_results', 'pathology_results', 'procedure_notes', 'clinic_note']
    aliases: list[str] = Field(default_factory=list)
    max_age_days: int | None = Field(default=None, ge=1, le=36500, strict=True)
    require_final: bool = False


class CompletenessPolicy(StrictModel):
    require_group_number: bool = False
    require_authorization: bool = False
    require_authorization_number: bool = False
    require_authorization_expiry: bool = False
    require_authorization_signoff: bool = False
    require_contact_verification: bool = False
    require_medication_verification: bool = False
    require_allergy_verification: bool = False
    require_problem_verification: bool = False
    freshness_days: dict[str, Annotated[int, Field(strict=True, ge=1, le=36500)]] = Field(default_factory=dict)
    specialty_reports: dict[str, list[ReportRequirement]] = Field(default_factory=dict)


def policy_digest(policy):
    return hashlib.sha256(json.dumps(policy, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def validate_policy(policy):
    policy = copy.deepcopy(policy)
    policy.setdefault('date_order', 'auto')
    if policy['date_order'] not in ('auto', 'DMY', 'MDY'):
        raise ValueError('Date order must be auto, DMY or MDY.')
    required = policy.get('required_referral_fields')
    if not isinstance(required, list) or any(f not in FIELDS for f in required):
        raise ValueError('Required fields must use known extraction fields.')
    if not set(BASE_REQUIRED_FIELDS).issubset(required):
        raise ValueError('Core identity, referral and contact requirements cannot be removed.')
    policy['required_referral_fields'] = list(dict.fromkeys(required))
    if not policy.get('specialty_directory'):
        raise ValueError('Keep at least one configured specialty.')
    try:
        config = CompletenessPolicy.model_validate(policy.get('completeness', {}))
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc
    if any(f not in FRESHNESS_FIELDS for f in config.freshness_days):
        raise ValueError('Clinical freshness limits apply to medications, allergies or active problems; set report ages in specialty records.')
    specialties = {s['specialty'].casefold() for s in policy['specialty_directory']}
    if any(s.casefold() not in specialties for s in config.specialty_reports):
        raise ValueError('Report checklists must use a configured specialty.')
    for reports in config.specialty_reports.values():
        for report in reports:
            if not report.name.strip() or any(not a.strip() or len(a) > 200 for a in report.aliases):
                raise ValueError('Report names and aliases must be nonempty and at most 200 characters.')
    policy['completeness'] = config.model_dump()
    return policy


def policy_path():
    return Path(os.environ.get('REFERRAL_POLICY_PATH', POLICY_PATH))


def load_policy(path=None):
    return validate_policy(json.loads(Path(path or policy_path()).read_text(encoding='utf-8')))


@contextmanager
def _lock(path):
    with Path(str(path) + '.lock').open('a+b') as handle:
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('Another window is saving the checklist. Try again.') from exc
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def _atomic(path, contents):
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode='wb') as handle:
            name = handle.name
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if name and Path(name).exists():
            Path(name).unlink()


def save_policy(policy, expected_digest, path=None):
    path = Path(path or policy_path())
    validated = validate_policy(policy)
    with _lock(path):
        previous = load_policy(path)
        if policy_digest(previous) != expected_digest:
            raise ValueError('The checklist changed in another window. Reload it before saving your changes.')
        validated['policy_version'] = 'office-v3-' + policy_digest(validated)[:12]
        _atomic(Path(str(path) + '.previous'), path.read_bytes())
        _atomic(path, (json.dumps(validated, indent=2) + '\n').encode())
    return validated
