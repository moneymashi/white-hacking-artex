"""Publish sanitized existing observations for the authenticated ARTEX dashboard."""
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile

from kblife_public_probe import HOSTS

HEADERS = ('strict-transport-security', 'content-security-policy',
           'x-content-type-options', 'x-frame-options')
FIELDS = ('observed_at', 'http_status', 'certificate_not_after', 'error_stage', 'error_category',
          'latency_ms', 'method', 'tls_version')


def normalize(rows, names, timestamp):
    latest = {r['host']: r for r in rows if r.get('host') in HOSTS}
    sites = []
    for host in HOSTS:
        row = latest.get(host, {})
        status = row.get('status', 'not_checked')
        if status in ('started', 'collecting'):
            status = 'incomplete'
        site = {'host': host, 'name': names.get(host, host), 'status': status,
                'observed_at': row.get('observed_at', timestamp)}
        site.update({key: row[key] for key in FIELDS if key in row})
        if isinstance(row.get('tls_verified', row.get('tls_valid')), bool):
            site['tls_verified'] = row.get('tls_verified', row.get('tls_valid'))
        if row.get('http_status') is not None and isinstance(row.get('headers_present'), dict):
            site['headers_present'] = {key: bool(row['headers_present'].get(key)) for key in HEADERS}
        sites.append(site)
    return sites


def read_evidence(path):
    if path.suffix == '.jsonl':
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        auth = next((r for r in rows if r.get('kind') == 'authorization'), {})
        complete = next((r for r in reversed(rows) if r.get('kind') == 'complete'), None)
        if not auth or not complete:
            return None
        return auth['at'], complete['at'], [r for r in rows if 'host' in r]
    doc = json.loads(path.read_text())
    rows = doc.get('observations', [])
    if not rows or not any(r.get('status') not in ('outside_window', 'setup_only', 'disabled', 'not_checked') for r in rows):
        return None
    return doc['generated_at'], doc.get('completed_at', doc['generated_at']), rows


def publish_latest(root):
    root = Path(root)
    config = json.loads((root / 'config/kblife-assessment.json').read_text())
    names = {x['host']: x['name'] for x in config['scope']['candidate_hosts']}
    folder = root / 'docs/report'
    evidence = []
    for path in [*folder.glob('live_assessment_*.jsonl'), *folder.glob('evidence_*_*.json')]:
        try:
            result = read_evidence(path)
            if result:
                stamp, completed, rows = result
                parsed = datetime.fromisoformat(completed)
                if parsed.tzinfo is None or datetime.fromisoformat(stamp).tzinfo is None:
                    continue
                evidence.append((parsed, stamp, path.name,
                                 normalize(rows, names, stamp), completed))
        except (OSError, ValueError, KeyError, TypeError):
            continue  # A partial/malformed evidence file must not replace a valid snapshot.
    if not evidence:
        return None
    evidence.sort(key=lambda x: x[0])
    _, stamp, source, sites, completed = evidence[-1]
    snapshot = {'schema_version': 1, 'generated_at': stamp, 'source': source,
                'completed_at': completed,
                'sites': sites, 'history': [
                    {'observed_at': item[1], 'completed_at': item[4],
                     'observed': sum(isinstance(s.get('http_status'), int) for s in item[3]),
                     'http_ok': sum(200 <= s.get('http_status', 0) < 400 for s in item[3]),
                     'method': next((s.get('method') for s in item[3] if s.get('method')), 'HEAD'),
                     'total': len(HOSTS)} for item in evidence[-30:]]}
    dest = root / '.local-state/monitoring'
    dest.mkdir(parents=True, exist_ok=True)
    # Atomic replacement; ARTEX mounts the directory, not a replaceable file inode.
    with tempfile.NamedTemporaryFile(mode='w', dir=dest, delete=False) as out:
        tmp = Path(out.name)
        json.dump(snapshot, out, ensure_ascii=False, indent=2)
        out.write('\n')
    os.replace(tmp, dest / 'sites.json')
    return snapshot


if __name__ == '__main__':
    result = publish_latest(Path(__file__).resolve().parents[1])
    print(json.dumps({'published': result is not None,
                      'generated_at': result['generated_at'] if result else None}))
