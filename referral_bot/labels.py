"""The shared label list (labels.json): one place for the label variations the rules and the scan
layout step recognise. The built-in labels stay; this file adds to them."""
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from .models import FIELDS

LABEL_FILE = Path(__file__).with_name('labels.json')


def label_key(value):
    return re.sub(r'\s+', ' ', value.casefold().strip(' .:\t'))


@lru_cache(maxsize=4)
def load_labels(path=None):
    """Read and check the label file. A mistake in the file is reported, never silently ignored."""
    path = Path(path or os.environ.get('REFERRAL_LABEL_FILE') or LABEL_FILE)
    data = json.loads(path.read_text(encoding='utf-8'))
    fields, by_section, details = data.get('fields', {}), data.get('by_section', {}), data.get('report_details', {})
    problems = [f'unknown field "{field}"' for field in fields if field not in FIELDS]
    problems += [f'"{label}" names unknown field "{target}"' for label, roles in by_section.items()
                 for target in (roles.get('patient'), roles.get('referrer')) if target and target not in FIELDS]
    owner = {}
    for field, names in fields.items():
        for name in names:
            previous = owner.setdefault(label_key(name), field)
            if previous != field:
                problems.append(f'label "{name}" is listed under both {previous} and {field}')
    if problems:
        raise ValueError('labels.json: ' + '; '.join(problems))
    return {'fields': {field: [label_key(name) for name in names] for field, names in fields.items()},
            'by_section': {label_key(label): (roles.get('patient'), roles.get('referrer')) for label, roles in by_section.items()},
            'report_details': {label_key(label): target for label, target in details.items()}}
