"""V6 experimental prompt; retains the baseline's field coverage and JSON grammar."""
import json
from pathlib import Path
from typing import Literal
from pydantic import Field
from .models import StrictModel

VERSION = 'extract-v6-validated-roles'
_frozen = json.loads(Path(__file__).with_name('refinement_v2_contract.json').read_text(encoding='utf-8'))
BASELINE, SYSTEM, SCHEMA = (_frozen[key] for key in ('baseline', 'system', 'schema'))


class CompactCandidate(StrictModel):
    field: Literal.__getitem__(tuple(_frozen['fields']))
    value: str = Field(min_length=1)
    line: int = Field(ge=1)
    end_line: int | None = Field(default=None, ge=1)


class CompactExtraction(StrictModel):
    document_type: Literal['referral_request', 'clinic_note', 'supplement', 'other']
    candidates: list[CompactCandidate]
    incomplete: bool
