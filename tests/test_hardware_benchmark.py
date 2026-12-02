import pytest
from evaluation.hardware_benchmark import summarize, validate_hardware
from types import SimpleNamespace
from unittest.mock import Mock
from evaluation.hardware_benchmark import unload_and_wait


def pc(ram=32):
    return {'manufacturer': 'Alienware', 'model': 'Alienware m18 R2',
            'installed_ram_bytes': ram * 1024**3, 'ac_power': True, 'hypervisor_present': True,
            'gpus': [{'total_mib': 8188}]}


def test_physical_profiles_check_dimms_not_available_or_visible_memory():
    validate_hardware(pc(), 'cpu32')
    validate_hardware(pc(), 'gpu32-vram8')
    for profile in ['cpu8', 'cpu16']:
        with pytest.raises(ValueError, match='installed DIMMs'):
            validate_hardware(pc(), profile)
    guest = {**pc(16), 'manufacturer': 'Microsoft Corporation', 'model': 'Virtual Machine'}
    with pytest.raises(ValueError, match='Virtual guest'):
        validate_hardware(guest, 'cpu16')


def test_profile_rejects_battery_and_incorrect_vram():
    with pytest.raises(ValueError, match='AC power'):
        validate_hardware({**pc(), 'ac_power': False}, 'cpu32')
    with pytest.raises(ValueError, match='8GB'):
        validate_hardware({**pc(), 'gpus': [{'total_mib': 4096}]}, 'gpu32-vram8')


def test_arithmetic_average_uses_all_fifteen_and_does_not_hide_failures():
    rows = [{'pass': i//5 + 1, 'case_id': f'case-{i%5}', 'seconds': i+1,
             'model_cold': i%5 == 0, 'success': True} for i in range(15)]
    result = summarize(rows)
    assert result['mean_seconds'] == 8 and result['median_seconds'] == 8
    assert result['per_referral_mean']['case-0'] == 6
    assert result['batch_seconds']['1'] == 15
    assert summarize(rows[:14])['mean_seconds'] is None
    rows[7]['success'] = False
    assert summarize(rows)['mean_seconds'] is None
    assert summarize(rows)['completed'] == 14


def test_unload_waits_for_asynchronous_release_and_times_out(monkeypatch):
    monkeypatch.setattr('evaluation.hardware_benchmark.time.sleep', lambda _: None)
    session = Mock()
    responses = [Mock(), Mock()]
    responses[0].json.return_value = {'models': [{'name': 'qwen3:8b'}]}
    responses[1].json.return_value = {'models': []}
    session.get.side_effect = responses
    client = SimpleNamespace(unload=Mock(), session=session, base_url='http://localhost')
    unload_and_wait(client)
    client.unload.assert_called_once()
    assert session.get.call_count == 2
    session.get.side_effect = None
    session.get.return_value = responses[0]
    clock = iter([0, 31])
    monkeypatch.setattr('evaluation.hardware_benchmark.time.monotonic', lambda: next(clock))
    with pytest.raises(RuntimeError, match='did not unload'):
        unload_and_wait(client)
