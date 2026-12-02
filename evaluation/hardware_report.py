"""Export sanitized native-hardware results, including explicit unmeasured profiles."""
import argparse
import csv
from collections import Counter
from html import escape
import json
from pathlib import Path
import statistics

from .hardware_benchmark import PROFILES, save, summarize

LABELS = {'cpu8': '8GB RAM · CPU', 'cpu16': '16GB RAM · CPU',
          'cpu32': '32GB RAM · CPU', 'gpu32-vram8': '32GB RAM · 8GB VRAM'}


def export(paths, output):
    reports = {}
    for path in paths:
        report = json.loads(Path(path).read_text(encoding='utf-8'))
        if report.get('diagnostic_smoke'):
            raise ValueError('Diagnostic smoke results cannot be published as a full profile.')
        profile = report['profile']
        if profile in reports:
            raise ValueError('Supply one official report for each profile.')
        reports[profile] = report
    if len({r['freeze_sha256'] for r in reports.values()}) > 1:
        raise ValueError('Reports use different frozen code or input revisions.')
    if len({r['model_digest'] for r in reports.values()}) > 1:
        raise ValueError('Reports use different model weights.')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    public = {'version': 1, 'description': 'Physical Windows hardware; five synthetic two-page referrals, three passes. Non-thinking Qwen3 8B Q4_K_M. Arithmetic mean upload-to-render time.', 'profiles': {}}
    flat = []
    lines = ['# Clear Leaf native hardware benchmark', '',
        'Five unique synthetic referrals, three passes per configuration. Three searchable PDFs and two scanned PDFs. '
        'Qwen3 8B Q4_K_M, **non-thinking**; 8,192-token context, 4,096-token output limit and temperature zero. '
        'Each batch starts with an unloaded model. The first packet is model-cold; subsequent packets reuse the loaded model.', '',
        '| Configuration | Completed | Average per referral | Median | Range |',
        '| --- | ---: | ---: | ---: | --- |']
    means = []
    for profile in PROFILES:
        if profile not in reports:
            public['profiles'][profile] = {'status': 'not measured'}
            lines.append(f'| {LABELS[profile]} | Not measured | — | — | — |')
            continue
        report = reports[profile]
        rows = report['runs']
        summary = summarize(rows)
        if not report.get('complete'):
            summary['status'] = 'in progress' if report.get('active') else 'interrupted'
            summary['mean_seconds'] = summary['median_seconds'] = None
        status = f"{summary['completed']}/15"
        if summary['status'] != 'complete':
            status += f" ({summary['status']})"
        average = f"{summary['mean_seconds']:.2f}s" if summary['mean_seconds'] is not None else 'Incomplete'
        median = f"{summary['median_seconds']:.2f}s" if summary['median_seconds'] is not None else '—'
        span = f"{summary['min_seconds']:.2f}–{summary['max_seconds']:.2f}s" if summary['min_seconds'] is not None else '—'
        lines.append(f'| {LABELS[profile]} | {status} | **{average}** | {median} | {span} |')
        quality = {'required_correct': sum(r.get('required_correct', 0) for r in rows),
                   'required_total': sum(r.get('required_total', 0) for r in rows),
                   'field_correct': sum(sum(r.get('field_matches', {}).values()) for r in rows),
                   'field_total': sum(len(r.get('field_matches', {})) for r in rows),
                   'state_correct': sum(sum(r.get('state_matches', {}).values()) for r in rows),
                   'state_total': sum(len(r.get('state_matches', {})) for r in rows),
                   'false_complete': sum(bool(r.get('false_complete')) for r in rows)}
        public['profiles'][profile] = {**report, 'summary': summary, 'quality': quality}
        if summary['mean_seconds'] is not None:
            means.append((profile, summary['mean_seconds']))
        for row in rows:
            flat.append({'profile': profile, 'pass': row['pass'], 'position': row['position'], 'case_id': row['case_id'],
                         'format': row['format'], 'success': row['success'], 'seconds': row['seconds'],
                         'model_cold': row['model_cold'], 'retries': row.get('metadata', {}).get('retries'),
                         'model_vram_bytes': row.get('model_vram_peak_bytes'), 'cpu_seconds': row['resources']['cpu_seconds'],
                         'peak_process_rss_bytes': row['resources']['peak_process_rss_bytes'],
                         'peak_system_used_bytes': row['resources']['peak_system_used_bytes'],
                         'required_correct': row.get('required_correct'), 'required_total': row.get('required_total'),
                         'error_type': row.get('error_type', '')})
    lines += ['', '![Average processing time](hardware-average.svg)', '',
        'The average is the arithmetic mean of all 15 successful upload-to-current-result timings. '
        'It includes decoding/OCR, model requests, repairs, rules, saving and Chromium rendering. '
        'Application startup and human review are separate. An incomplete profile receives no headline average.', '',
        '## Machine and protocol', '']
    for profile, report in reports.items():
        h = report['hardware']
        lines += [f"- **{LABELS[profile]}:** {h['cpu']}; {h['cores']} cores/{h['threads']} logical processors; "
                  f"{h['installed_ram_bytes']/1024**3:.0f} GiB installed, {h['visible_ram_bytes']/1024**3:.2f} GiB Windows-visible RAM; "
                  f"{h['os']} {h['os_version']}; AC power. Ollama {report.get('ollama_version', 'unrecorded')}; "
                  f"Chromium {report['browser_version']}. Inference threads: {', '.join(report.get('inference_threads', []))}. "
                  f"GPU layers: {', '.join(report.get('offloaded_layers', []))}."]
    lines += ['', 'These are complete-machine observations on the hardware named above. '
        'Different CPUs, power limits and memory subsystems affect results. The 8GB and 16GB rows require actual PCs; '
        'earlier software-budget experiments are excluded. No RAM caps or VM hardware are used here.', '',
        '## Per-referral mean across three passes', '',
        '| Case | ' + ' | '.join(LABELS[p] for p in reports) + ' |',
        '| --- | ' + ' | '.join('---:' for _ in reports) + ' |']
    for cid in dict.fromkeys(r['case_id'] for report in reports.values() for r in report['runs']):
        cells = []
        for report in reports.values():
            selected = [r for r in report['runs'] if r['case_id'] == cid]
            cells.append(f"{statistics.mean(r['seconds'] for r in selected):.2f}s" if len(selected) == 3 and all(r['success'] for r in selected) else 'Incomplete')
        lines.append('| ' + cid + ' | ' + ' | '.join(cells) + ' |')
    lines += ['', '## Cold starts and batch totals', '',
        '| Configuration | Model-cold mean (3) | Warm-model mean (12) | Batch totals, passes 1 / 2 / 3 |',
        '| --- | ---: | ---: | --- |']
    for profile, report in reports.items():
        summary = public['profiles'][profile]['summary']
        cold = summary['cold_mean_seconds']
        warm = summary['warm_mean_seconds']
        lines.append(f"| {LABELS[profile]} | {cold:.2f}s | {warm:.2f}s | " +
                     ' / '.join(f'{summary["batch_seconds"][str(p)]:.2f}s' for p in (1, 2, 3)) + ' |'
                     if cold is not None and warm is not None else f'| {LABELS[profile]} | Incomplete | Incomplete | — |')
    lines += ['', '## Accuracy and resources', '']
    for profile, report in reports.items():
        q = public['profiles'][profile]['quality']
        rows = report['runs']
        lines += [f"- **{LABELS[profile]}:** required fields {q['required_correct']}/{q['required_total']}; "
                  f"all fields {q['field_correct']}/{q['field_total']}; information states {q['state_correct']}/{q['state_total']}; "
                  f"false-complete outcomes {q['false_complete']}. Peak owned-process RAM "
                  f"{max((r['resources']['peak_process_rss_bytes'] for r in rows), default=0)/1024**3:.2f} GiB; "
                  f"peak whole-system used RAM {max((r['resources']['peak_system_used_bytes'] for r in rows), default=0)/1024**3:.2f} GiB."]
        mismatches = Counter(f for r in rows for f, correct in r.get('field_matches', {}).items() if not correct)
        if mismatches:
            lines.append('  Field mismatches (count across passes): ' +
                         ', '.join(f'`{field}` ({count})' for field, count in sorted(mismatches.items())) + '.')
        lines.append(f"  Peak observed model VRAM: {max((r.get('model_vram_peak_bytes', 0) for r in rows), default=0)/1024**3:.2f} GiB. "
                     f"Application startup seconds, separate from processing: {', '.join(f'{x:.2f}' for x in report['startup_seconds'])}.")
    lines += ['', 'Accuracy counts include correct absence and use reviewed synthetic packet keys. '
        'The application combines model extraction with explicit-label cross-checking. Source evidence is validated; '
        'OCR or field-assignment errors can remain. Five unique cases do not establish clinical accuracy or tail latency.', '',
        'See [all recorded timings](hardware-timings.csv) and [machine-readable results](hardware-results.json). '
        'Private logs and isolated case storage remain outside public artifacts.', '']
    lines += ['## Reproduction', '',
        'Use the same frozen application, local model resources, pinned Tesseract and benchmark Chromium. '
        'Install `requirements-benchmark.txt` and the Chromium revision specified by Playwright before disconnecting networking. '
        'The benchmark itself uses local resources. Connect AC power, close unrelated workloads and keep normal Windows memory management enabled.', '',
        '```powershell',
        r'.venv\Scripts\python.exe -m evaluation.hardware_benchmark --profile cpu32 --preflight-only --output work\preflight',
        r'.venv\Scripts\python.exe -m evaluation.hardware_benchmark --profile cpu32 --output work\new-cpu32-run',
        r'.venv\Scripts\python.exe -m evaluation.hardware_benchmark --profile gpu32-vram8 --output work\new-gpu32-run',
        '```', '',
        'Each output directory must be new. The runner validates physical DIMMs, model and source hashes, isolates case storage, '
        'rejects extraction-cache hits and verifies model GPU allocation. It records every packet failure. '
        'The report JSON identifies the exact freeze and model digests.', '']
    save(output / 'hardware-results.json', public)
    if flat:
        with (output / 'hardware-timings.csv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(flat[0]))
            writer.writeheader()
            writer.writerows(flat)
    (output / 'README.md').write_text('\n'.join(lines), encoding='utf-8')
    maximum = max((m for _, m in means), default=1)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="330" viewBox="0 0 900 330"><rect width="900" height="330" fill="#f6f8f6"/><g font-family="Segoe UI,Arial,sans-serif" fill="#22352e"><text x="24" y="35" font-size="21">Mean upload-to-results time — 15 runs per measured profile</text>']
    for index, profile in enumerate(PROFILES):
        y = 85 + index * 60
        value = dict(means).get(profile)
        svg.append(f'<text x="24" y="{y+20}" font-size="15">{escape(LABELS[profile])}</text>')
        if value is None:
            svg.append(f'<text x="300" y="{y+20}" font-size="14">Not measured / incomplete</text>')
        else:
            width = value / maximum * 440
            svg.append(f'<rect x="300" y="{y}" width="{width:.2f}" height="28" rx="3" fill="#245b45"/><text x="{315+width:.2f}" y="{y+20}" font-size="14">{value:.2f}s</text>')
    svg.append('</g></svg>')
    (output / 'hardware-average.svg').write_text(''.join(svg), encoding='utf-8')
    return public


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', nargs='+', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = export(args.reports, args.output)
    print(json.dumps({p: r.get('summary', r) for p, r in result['profiles'].items()}, indent=2))
