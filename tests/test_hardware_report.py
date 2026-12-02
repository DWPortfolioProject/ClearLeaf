import json
import pytest

from evaluation.hardware_report import export


def report():
    return {'profile': 'cpu32', 'freeze_sha256': 'frozen', 'model_digest': 'weights',
            'complete': True, 'browser_version': 'pinned', 'startup_seconds': [2, 2, 2],
            'hardware': {'cpu': 'Test CPU', 'cores': 4, 'threads': 8,
                         'installed_ram_bytes': 32 * 1024**3, 'visible_ram_bytes': 31 * 1024**3,
                         'os': 'Windows', 'os_version': 'test'},
            'runs': [{'pass': i // 5 + 1, 'position': i % 5 + 1,
                      'case_id': f'case-{i%5}', 'format': 'searchable',
                      'seconds': i + 1, 'success': True, 'model_cold': i % 5 == 0,
                      'resources': {'cpu_seconds': 1, 'peak_process_rss_bytes': 1,
                                    'peak_system_used_bytes': 1}}
                     for i in range(15)]}


def test_export_uses_complete_profile_mean_and_keeps_missing_profiles_unmeasured(tmp_path):
    source = tmp_path / 'report.json'
    source.write_text(json.dumps(report()), encoding='utf-8')
    result = export([source], tmp_path / 'public')
    assert result['profiles']['cpu32']['summary']['mean_seconds'] == 8
    assert result['profiles']['cpu8']['status'] == 'not measured'
    assert (tmp_path / 'public/hardware-timings.csv').read_text().count('\n') == 16
    text = (tmp_path / 'public/README.md').read_text(encoding='utf-8')
    assert '**8.00s**' in text and 'Model-cold' in text
    interrupted = report()
    interrupted['complete'] = False
    source.write_text(json.dumps(interrupted), encoding='utf-8')
    result = export([source], tmp_path / 'partial')
    assert result['profiles']['cpu32']['summary']['mean_seconds'] is None
    interrupted['active'] = {'case_id': 'case-0'}
    source.write_text(json.dumps(interrupted), encoding='utf-8')
    result = export([source], tmp_path / 'running')
    assert result['profiles']['cpu32']['summary']['status'] == 'in progress'


def test_export_rejects_diagnostics_and_mismatched_revisions(tmp_path):
    source = tmp_path / 'report.json'
    diagnostic = {**report(), 'diagnostic_smoke': True}
    source.write_text(json.dumps(diagnostic), encoding='utf-8')
    with pytest.raises(ValueError, match='Diagnostic'):
        export([source], tmp_path / 'diagnostic')
    source.write_text(json.dumps(report()), encoding='utf-8')
    other = tmp_path / 'other.json'
    other.write_text(json.dumps({**report(), 'profile': 'gpu32-vram8', 'freeze_sha256': 'different'}), encoding='utf-8')
    with pytest.raises(ValueError, match='different frozen'):
        export([source, other], tmp_path / 'mixed')
