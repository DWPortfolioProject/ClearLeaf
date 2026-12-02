"""Benchmark-only entry point. The ordinary app keeps its normal model defaults."""
import json
import os
from pathlib import Path
import runpy
import time

import streamlit as st
from referral_bot import extraction, service

ROOT = Path(__file__).resolve().parents[1]
EVENTS = Path(os.environ['CLEARLEAF_BENCH_EVENTS'])
CPU = os.environ['CLEARLEAF_BENCH_DEVICE'] == 'cpu'


def event(kind, **values):
    with EVENTS.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps({'kind': kind, 'at': time.time(), **values}) + '\n')


class BenchmarkOllama(extraction.Ollama):
    def __init__(self):
        super().__init__(thinking=False, cpu=CPU)

    def complete(self, system, content, schema):
        event('request_started')
        before = time.perf_counter()
        try:
            result = super().complete(system, content, schema)
            response = self.session.get(self.base_url + '/api/ps', timeout=5)
            response.raise_for_status()
            models = response.json()['models']
            if not models or any((m['size_vram'] != 0 if CPU else m['size_vram'] <= 0) for m in models):
                raise RuntimeError('The loaded model does not match the requested CPU/GPU profile.')
            event('request_finished', seconds=time.perf_counter() - before, models=models, tokens=self.calls[-1])
            return result
        except Exception as exc:
            event('request_failed', seconds=time.perf_counter() - before, error_type=type(exc).__name__)
            raise


service.Ollama = BenchmarkOllama
namespace = runpy.run_path(str(ROOT / 'app.py'), run_name='__main__')
case = namespace.get('case')
if case and case.get('result'):
    st.html(f'<span data-benchmark-case="{case["id"]}" data-benchmark-revision="{case["revision"]}" style="display:none"></span>')
