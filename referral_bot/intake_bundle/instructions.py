"""Fixed resource loading and reproducible assessment fingerprints."""
import hashlib
import os
from pathlib import Path

VERSION = 'intake-v2'
ROOT = Path(__file__).resolve().parent
RESOURCES = ('SKILL.md', 'references/extraction.md', 'references/review-and-summary.md', 'references/sources.md')
NEW_FIELDS = ('clinical_question', 'preferred_language', 'interpreter_needed', 'patient_expectations')


def load_guidance():
    required = ('__init__.py','instructions.py','scripts/review_details.py','scripts/render_summary.py','scripts/validate_bundle.py')
    if not all((ROOT / name).is_file() for name in required):
        raise ValueError('Intake bundle helpers are missing. Restore the matching bundle release and retry.')
    try:
        texts = [(ROOT / name).read_text(encoding='utf-8').strip() for name in RESOURCES]
    except OSError as exc:
        raise ValueError('Intake bundle is incomplete. Restore the bundled Markdown resources and retry processing.') from exc
    # Preserve the evaluated prompt bytes while using standard skill metadata on disk.
    model_entrypoint = texts[0].replace('metadata:\n  version: '+VERSION, 'version: '+VERSION)
    guidance = '\n\n'.join((model_entrypoint,texts[1]))
    if not all(texts) or len(guidance.split()) > 800 or not all(field in guidance for field in NEW_FIELDS):
        raise ValueError('Intake bundle instructions are invalid. Restore the matching bundle release and retry.')
    if not texts[0].startswith('---\nname: clearleaf-intake\n') or VERSION not in texts[0]:
        raise ValueError('Intake bundle version/frontmatter is invalid. Restore the matching bundle release.')
    return guidance


def bundle_digest():
    load_guidance()
    files = sorted(p for p in ROOT.rglob('*') if p.is_file() and p.suffix in ('.md', '.py') and '__pycache__' not in p.parts)
    return hashlib.sha256(b''.join(p.relative_to(ROOT).as_posix().encode() + b'\0' + p.read_bytes() for p in files)).hexdigest()


def review_digest():
    runtime = ROOT.parent
    names = ('models.py', 'rules.py', 'completeness.py', 'policy.py', 'extraction.py', 'source_layout.py', 'dates.py', 'documents.py', 'ocr.py', 'service.py')
    return hashlib.sha256(bundle_digest().encode() + b''.join((runtime / name).read_bytes() for name in names)).hexdigest()


def assessment_current(result, policy_hash):
    from ..models import SCHEMA_VERSION
    return bool(result and result.schema_version >= SCHEMA_VERSION
                and result.metadata.get('policy_digest') == policy_hash
                and result.metadata.get('review_sha256') == review_digest())


def guidance_enabled():
    # User-selected default; the comparison findings remain recorded separately.
    mode = os.environ.get('REFERRAL_INTAKE_GUIDANCE', VERSION)
    if mode not in ('current', 'intake-v1', VERSION):
        raise ValueError('REFERRAL_INTAKE_GUIDANCE must be current, intake-v1 (compatibility alias) or intake-v2.')
    load_guidance()
    return mode != 'current'
