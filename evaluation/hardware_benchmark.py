"""Native Windows, real-browser upload-to-results benchmark. Never impose a RAM cap."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import socket
import statistics
import subprocess
import sys
import threading
import time

import psutil

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / 'evaluation/hardware-v1'
PROFILES = {'cpu8': (8, 'cpu'), 'cpu16': (16, 'cpu'), 'cpu32': (32, 'cpu'), 'gpu32-vram8': (32, 'gpu')}
ORDERS = [[0, 1, 2, 3, 4], [1, 2, 3, 4, 0], [2, 3, 4, 0, 1]]
MODEL_PORT, APP_PORT = 11437, 8511


def save(path, value):
    path = Path(path)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
    for attempt in range(100):
        try:
            temp.replace(path)
            return
        except PermissionError:
            if attempt == 99:
                raise
            time.sleep(.02)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def hardware():
    if sys.platform != 'win32':
        raise ValueError('Official hardware profiles require native Windows.')
    script = '''$s=Get-CimInstance Win32_ComputerSystem;$c=Get-CimInstance Win32_Processor;$m=Get-CimInstance Win32_PhysicalMemory;$o=Get-CimInstance Win32_OperatingSystem;
    [ordered]@{manufacturer=$s.Manufacturer;model=$s.Model;installed_ram_bytes=($m|Measure-Object Capacity -Sum).Sum;visible_ram_bytes=$s.TotalPhysicalMemory;cpu=$c.Name;cores=$c.NumberOfCores;threads=$c.NumberOfLogicalProcessors;hypervisor_present=$s.HypervisorPresent;os=$o.Caption;os_version=$o.Version;automatic_pagefile=$s.AutomaticManagedPagefile;pagefiles=@(Get-CimInstance Win32_PageFileUsage|Select-Object AllocatedBaseSize,CurrentUsage,PeakUsage)}|ConvertTo-Json -Depth 4'''
    flags = subprocess.CREATE_NO_WINDOW
    info = json.loads(subprocess.check_output(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script], text=True, timeout=30, creationflags=flags))
    info['power_plan'] = subprocess.check_output(['powercfg', '/getactivescheme'], text=True, timeout=10, creationflags=flags).strip()
    battery = psutil.sensors_battery()
    info['ac_power'] = battery.power_plugged if battery else True
    info['python'] = platform.python_version()
    try:
        output = subprocess.check_output(['nvidia-smi', '--query-gpu=name,memory.total,memory.free,driver_version', '--format=csv,noheader,nounits'], text=True, timeout=10, creationflags=flags)
        info['gpus'] = [{'name': row[0].strip(), 'total_mib': int(row[1]), 'free_mib': int(row[2]), 'driver': row[3].strip()} for row in csv.reader(output.splitlines())]
    except (OSError, subprocess.SubprocessError):
        info['gpus'] = []
    return info


def validate_hardware(info, profile):
    ram, device = PROFILES[profile]
    guest = (info['manufacturer'] + ' ' + info['model']).casefold()
    if any(word in guest for word in ('virtual machine', 'vmware', 'virtualbox', 'qemu', 'kvm', 'parallels', 'xen', 'amazon ec2', 'google compute')):
        raise ValueError('Virtual guest hardware cannot supply a physical-hardware result.')
    if int(info['installed_ram_bytes'] or 0) != ram * 1024**3:
        raise ValueError(f'{profile} requires {ram} GiB of installed DIMMs; this PC reports {info["installed_ram_bytes"]} bytes.')
    if not info['ac_power']:
        raise ValueError('Connect AC power before benchmarking.')
    if device == 'gpu' and not any(7.5 * 1024 <= gpu['total_mib'] <= 8.5 * 1024 for gpu in info['gpus']):
        raise ValueError('The GPU profile requires an actual nominal 8GB NVIDIA GPU.')


def summarize(rows):
    finished = [r for r in rows if r.get('success')]
    times = [r['seconds'] for r in finished]
    complete = len(rows) == 15 and len(finished) == 15
    return {'attempted': len(rows), 'completed': len(finished), 'status': 'complete' if complete else 'partial',
            'mean_seconds': statistics.mean(times) if complete else None,
            'median_seconds': statistics.median(times) if complete else None,
            'min_seconds': min(times) if times else None, 'max_seconds': max(times) if times else None,
            'cold_mean_seconds': statistics.mean([r['seconds'] for r in finished if r['model_cold']]) if any(r['model_cold'] for r in finished) else None,
            'warm_mean_seconds': statistics.mean([r['seconds'] for r in finished if not r['model_cold']]) if any(not r['model_cold'] for r in finished) else None,
            'per_referral_mean': {cid: statistics.mean([r['seconds'] for r in finished if r['case_id'] == cid]) for cid in dict.fromkeys(r['case_id'] for r in finished)},
            'batch_seconds': {str(p): sum(r['seconds'] for r in rows if r['pass'] == p) for p in (1, 2, 3)}}


class Resources:
    def __init__(self):
        self.roots = {}
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.samples = []
        self.cpu_seen = {}
        self.thread = threading.Thread(target=self.sample, daemon=True)

    def sample(self):
        while not self.stop.is_set():
            groups, known = {}, set()
            for label, pid in list(self.roots.items()):
                processes = []
                try:
                    root = psutil.Process(pid)
                    processes = [root, *root.children(recursive=True)]
                except psutil.Error:
                    pass
                rss = cpu = 0
                for process in processes:
                    try:
                        if process.pid in known:
                            continue
                        known.add(process.pid)
                        key = (process.pid, process.create_time())
                        times = process.cpu_times()
                        total = times.user + times.system
                        previous = self.cpu_seen.get(key, total)
                        self.cpu_seen[key] = total
                        cpu += max(0, total - previous)
                        rss += process.memory_info().rss
                    except psutil.Error:
                        pass
                groups[label] = {'rss': rss, 'cpu_delta': cpu}
            vm = psutil.virtual_memory()
            with self.lock:
                self.samples.append({'at': time.perf_counter(), 'groups': groups, 'system_used': vm.total - vm.available, 'swap_used': psutil.swap_memory().used})
            self.stop.wait(.25)

    def since(self, start):
        with self.lock:
            samples = [s for s in self.samples if s['at'] >= start]
        return {'peak_process_rss_bytes': max((sum(g['rss'] for g in s['groups'].values()) for s in samples), default=0),
                'peak_system_used_bytes': max((s['system_used'] for s in samples), default=0),
                'peak_swap_used_bytes': max((s['swap_used'] for s in samples), default=0),
                'cpu_seconds': sum(g['cpu_delta'] for s in samples for g in s['groups'].values()),
                'groups_peak_rss': {label: max((s['groups'].get(label, {}).get('rss', 0) for s in samples), default=0) for label in self.roots}}


def stop_owned(process):
    if process is None:
        return
    try:
        root = psutil.Process(process.pid)
        owned = [*root.children(recursive=True), root]
        for child in reversed(owned):
            try:
                child.terminate()
            except psutil.Error:
                pass
        _, alive = psutil.wait_procs(owned, timeout=5)
        for child in alive:
            try:
                child.kill()
            except psutil.Error:
                pass
    except psutil.NoSuchProcess:
        pass


def verify_freeze():
    freeze = json.loads((DATASET / 'freeze.json').read_text(encoding='utf-8'))
    for path, digest in freeze['sources'].items():
        if sha(ROOT / path) != digest:
            raise ValueError('Frozen benchmark source changed: ' + path)
    for item in freeze['inputs']:
        if sha(DATASET / 'inputs' / item['file']) != item['sha256']:
            raise ValueError('Frozen referral changed: ' + item['case_id'])
    return freeze


def unload_and_wait(client):
    client.unload()
    deadline = time.monotonic() + 30
    while True:
        response = client.session.get(client.base_url + '/api/ps', timeout=5)
        response.raise_for_status()
        if not response.json()['models']:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError('Model did not unload before the pass.')
        time.sleep(.25)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=PROFILES, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--preflight-only', action='store_true')
    parser.add_argument('--smoke', action='store_true', help='One diagnostic upload; never produces a publishable average.')
    args = parser.parse_args()
    info = hardware()
    validate_hardware(info, args.profile)
    if args.preflight_only:
        print(json.dumps(info, indent=2))
        return
    freeze = verify_freeze()
    if args.output.exists():
        raise ValueError('Use a new output directory; earlier measurements are never overwritten.')
    args.output.mkdir(parents=True)
    output = args.output.resolve()
    for port in (MODEL_PORT, APP_PORT):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', port))
    device = PROFILES[args.profile][1]
    env = os.environ.copy()
    env.update(OLLAMA_HOST=f'127.0.0.1:{MODEL_PORT}', REFERRAL_OLLAMA_URL=f'http://127.0.0.1:{MODEL_PORT}',
               OLLAMA_NO_CLOUD='1', OLLAMA_NUM_PARALLEL='1', OLLAMA_MAX_LOADED_MODELS='1', REFERRAL_OCR_ENGINE='tesseract',
               PYTHONPATH=str(ROOT), PLAYWRIGHT_BROWSERS_PATH=str(ROOT / 'vendor/benchmark-browser'))
    if device == 'cpu':
        env.update(CUDA_VISIBLE_DEVICES='-1', ROCR_VISIBLE_DEVICES='-1', OLLAMA_VULKAN='0')
    else:
        for key in ('CUDA_VISIBLE_DEVICES', 'ROCR_VISIBLE_DEVICES', 'OLLAMA_VULKAN'):
            env.pop(key, None)
    bundle = ROOT if (ROOT / 'vendor/ollama/ollama.exe').exists() else ROOT / 'dist/ReferralBot-pilot-offline'
    executable = bundle / 'vendor/ollama/ollama.exe'
    models = bundle / 'vendor/models'
    env['OLLAMA_MODELS'] = str(models)
    os.environ['REFERRAL_OLLAMA_URL'] = env['REFERRAL_OLLAMA_URL']
    os.environ['PLAYWRIGHT_BROWSERS_PATH'] = env['PLAYWRIGHT_BROWSERS_PATH']
    from referral_bot.extraction import Ollama, comparison, validate_evidence
    from referral_bot.models import CaseReview, Extraction, FIELDS
    from referral_bot.storage import Store
    from referral_bot.rules import load_policy
    from playwright.sync_api import sync_playwright
    report = {'version': 1, 'profile': args.profile, 'hardware': info, 'model': 'qwen3:8b', 'thinking': False,
        'dataset_sha256': sha(DATASET / 'manifest.json'), 'freeze_sha256': sha(DATASET / 'freeze.json'),
        'settings': {'temperature': 0, 'num_ctx': 8192, 'num_predict': 4096, 'timeout_seconds': 300, 'single_repair': True},
        'browser_headless': True, 'diagnostic_smoke': args.smoke,
        'scope': 'Native Windows; real Chromium upload-to-current-result rendering, initial app startup separate. Three five-packet batches; first model-cold. No RAM caps. Synthetic documents only.',
        'runs': [], 'startup_seconds': [], 'complete': False}
    keys = json.loads((DATASET / 'answer_keys.json').read_text(encoding='utf-8'))
    server = app = None
    client = Ollama(thinking=False, cpu=device == 'cpu')
    resources = Resources()
    log = (output / 'private-model.log').open('w', encoding='utf-8')
    try:
        server = subprocess.Popen([str(executable), 'serve'], env=env, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        resources.roots['model'] = server.pid
        for attempt in range(60):
            try:
                model = client.check()
                report['model_digest'] = model['digest']
                report['ollama_version'] = client.session.get(client.base_url + '/api/version', timeout=5).json()['version']
                if model['digest'] != freeze['model_digest']:
                    raise ValueError('Model digest differs from frozen benchmark.')
                break
            except Exception:
                if server.poll() is not None or attempt == 59:
                    raise
                time.sleep(.5)
        resources.thread.start()
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, channel='chromium')
            report['browser_version'] = browser.version
            children = psutil.Process().children()
            browser_root = next((p for p in children if p.pid != server.pid), None)
            if browser_root:
                resources.roots['browser'] = browser_root.pid
            for pass_index, order in enumerate([ORDERS[0][:1]] if args.smoke else ORDERS, 1):
                verify_freeze()
                unload_and_wait(client)
                data = output / f'pass-{pass_index}'
                data.mkdir()
                events = data / 'events.jsonl'
                env.update(REFERRAL_DATA_DIR=str(data / 'data'), CLEARLEAF_BENCH_EVENTS=str(events), CLEARLEAF_BENCH_DEVICE=device)
                app_log = (data / 'private-app.log').open('w', encoding='utf-8')
                start_app = time.perf_counter()
                app = subprocess.Popen([sys.executable, '-m', 'streamlit', 'run', 'evaluation/hardware_app.py', '--server.address', '127.0.0.1', '--server.port', str(APP_PORT), '--server.headless', 'true', '--browser.gatherUsageStats', 'false'], cwd=ROOT, env=env, stdout=app_log, stderr=app_log, creationflags=subprocess.CREATE_NO_WINDOW)
                resources.roots['app'] = app.pid
                for _ in range(120):
                    try:
                        if client.session.get(f'http://127.0.0.1:{APP_PORT}/_stcore/health', timeout=1).ok:
                            break
                    except Exception:
                        pass
                    time.sleep(.25)
                context = browser.new_context(viewport={'width': 1440, 'height': 1000})
                page = context.new_page()
                page.goto(f'http://127.0.0.1:{APP_PORT}')
                page.get_by_role('heading', name='Start with the referral.', exact=True).wait_for(timeout=30000)
                report['startup_seconds'].append(time.perf_counter() - start_app)
                store = Store(data / 'data')
                for position, index in enumerate(order):
                    item = freeze['inputs'][index]
                    if position:
                        page.locator('.st-key-nav_new button:visible').click()
                        page.get_by_role('heading', name='Start with the referral.', exact=True).wait_for()
                    before_ids = {row['id'] for row in store.list_cases()}
                    row = {'pass': pass_index, 'position': position + 1, 'case_id': item['case_id'], 'format': item['format'], 'model_cold': position == 0}
                    report['active'] = {'pass': pass_index, 'case_id': item['case_id'], 'started_at': datetime.now(timezone.utc).isoformat()}
                    save(output / 'report.json', report)
                    start = time.perf_counter()
                    wall_start = time.time()
                    try:
                        battery = psutil.sensors_battery()
                        if battery and not battery.power_plugged:
                            raise RuntimeError('AC power was disconnected.')
                        page.locator('input[type=file]').set_input_files(str(DATASET / 'inputs' / item['file']))
                        while True:
                            current = next((c for c in store.list_cases() if c['id'] not in before_ids), None)
                            if current:
                                current = store.get(current['id'])
                                if current['status'] in ('processing_failed', 'interrupted'):
                                    raise RuntimeError('App processing failed; private logs retain the underlying error.')
                                if current['result']:
                                    break
                            if time.perf_counter() - start > 1800:
                                raise TimeoutError('Packet did not reach results within the benchmark watchdog.')
                            time.sleep(.15)
                        page.locator(f'[data-benchmark-case="{current["id"]}"]').wait_for(state='attached', timeout=30000)
                        page.locator('.st-key-details_panel').wait_for(state='visible')
                        page.locator('.st-key-source_panel').wait_for(state='visible')
                        page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                        row['seconds'] = time.perf_counter() - start
                        result = CaseReview.model_validate_json(current['result'])
                        battery = psutil.sensors_battery()
                        if battery and not battery.power_plugged:
                            raise RuntimeError('AC power was disconnected during processing.')
                        docs = store.documents(current['id'])
                        if any(d.status != 'complete' for d in docs):
                            raise ValueError('A document could not be decoded.')
                        validate_evidence(Extraction(document_type='other', candidates=result.facts.candidates), docs)
                        if result.metadata['cache_hits'] != 0 or result.metadata['thinking'] is not False:
                            raise ValueError('Cache or thinking settings invalidated the timing.')
                        expected = keys[item['case_id']]
                        matches = {f: comparison(f, result.facts.values.get(f)) == comparison(f, expected['values'].get(f)) for f in FIELDS}
                        states = {f: result.facts.states.get(f) == expected['states'].get(f, 'not_found') for f in FIELDS}
                        required = load_policy()['required_referral_fields']
                        row.update(success=True, status=result.status, field_matches=matches, state_matches=states,
                            required_correct=sum(matches[f] for f in required), required_total=len(required),
                            false_complete=expected['must_block_complete'] and result.status == 'ready_for_staff_review',
                            metadata=result.metadata)
                        save(data / f'{item["case_id"]}-result.json', result.model_dump())
                    except Exception as exc:
                        row.update(success=False, error_type=type(exc).__name__, error=str(exc).replace(str(ROOT), '<project>').replace(str(Path.home()), '<home>'))
                        row.setdefault('seconds', time.perf_counter() - start)
                    row['resources'] = resources.since(start)
                    observations = [json.loads(line) for line in events.read_text(encoding='utf-8').splitlines()] if events.exists() else []
                    models_seen = [m for event in observations if event['at'] >= wall_start for m in event.get('models', [])]
                    row['model_vram_peak_bytes'] = max((m['size_vram'] for m in models_seen), default=0)
                    report['runs'].append(row)
                    report['summary'] = summarize(report['runs'])
                    report.pop('active', None)
                    save(output / 'report.json', report)
                    print(json.dumps({'profile': args.profile, 'pass': pass_index, 'case': item['case_id'], 'seconds': round(row['seconds'], 3), 'success': row['success'], 'completed': len(report['runs'])}), flush=True)
                context.close()
                stop_owned(app)
                app = None
                app_log.close()
            browser.close()
        report['complete'] = True
        report['summary'] = summarize(report['runs'])
        log.flush()
        runtime_log = (output / 'private-model.log').read_text(encoding='utf-8', errors='replace')
        report['offloaded_layers'] = list(dict.fromkeys(re.findall(r'offloaded (\d+/\d+) layers to GPU', runtime_log)))
        report['inference_threads'] = list(dict.fromkeys(re.findall(r'NumThreads:(\d+)', runtime_log)))
        save(output / 'report.json', report)
    finally:
        resources.stop.set()
        if resources.thread.is_alive():
            resources.thread.join(timeout=3)
        stop_owned(app)
        stop_owned(server)
        client.session.close()
        log.close()


if __name__ == '__main__':
    main()
