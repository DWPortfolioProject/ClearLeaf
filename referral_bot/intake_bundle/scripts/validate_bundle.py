"""Run with python -m referral_bot.intake_bundle.scripts.validate_bundle."""
import json
from ..instructions import VERSION, NEW_FIELDS, load_guidance, bundle_digest, review_digest


def validate():
    from ...models import FIELDS, SCHEMA_VERSION
    if SCHEMA_VERSION != 6 or len(FIELDS)!=70 or not set(NEW_FIELDS).issubset(FIELDS):
        raise ValueError('The intake bundle requires clinical result schema 6 and 70 intake fields.')
    return {'version': VERSION, 'fields': len(FIELDS), 'guidance_words': len(load_guidance().split()),
            'bundle_sha256': bundle_digest(), 'review_sha256': review_digest()}


if __name__ == '__main__':
    print(json.dumps(validate(), indent=2))
