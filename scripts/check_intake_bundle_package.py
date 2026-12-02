"""Stage a NEW source-only runtime and validate nested bundle resources offline."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def stage(target):
    target=Path(target).resolve()
    if not target.is_relative_to(ROOT) or target==ROOT or target.exists():
        raise ValueError('Choose a new staging folder inside the project; existing outputs are never overwritten.')
    target.mkdir(parents=True)
    shutil.copytree(ROOT/'referral_bot',target/'referral_bot',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for name in ('app.py','clinic_policy.json','requirements-lock.txt'):
        shutil.copy2(ROOT/name,target/name)
    # Both production builders already copy referral_bot recursively.
    result=subprocess.run([sys.executable,'-m','referral_bot.intake_bundle.scripts.validate_bundle'],cwd=target,capture_output=True,text=True,check=True)
    record=json.loads(result.stdout)
    (target/'bundle-validation.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps({'stage':str(target),**record},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    stage(parser.parse_args().output)
