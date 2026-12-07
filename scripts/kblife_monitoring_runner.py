"""Daily 07:00 KST metadata collector, independent of advisory, mail and ARTEX tasks."""
import argparse
from datetime import datetime, timedelta
import fcntl
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time

from kblife_monitoring import publish_latest
from kblife_public_probe import HOSTS, KST, observe

ROOT = Path(__file__).resolve().parents[1]


def next_run(now):
    target = now.astimezone(KST).replace(hour=7, minute=0, second=0, microsecond=0)
    return target if target > now else target + timedelta(days=1)


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write('\n')
    os.replace(temporary, path)


def collect_once(root=ROOT, reason='manual'):
    folder = root / 'docs/report'
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / '.monitoring-collector.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {'result': 'already_running'}
        started = datetime.now(KST)
        path = folder / f'live_assessment_{started:%Y%m%dT%H%M%S%f}.jsonl'
        results = []
        with path.open('x') as out:
            def emit(row):
                out.write(json.dumps(row, ensure_ascii=False) + '\n')
                out.flush()
            emit({'kind': 'authorization', 'at': started.isoformat(), 'basis': reason,
                  'collector_host': socket.gethostname(), 'hosts': list(HOSTS),
                  'request_limit': 8, 'method': 'HEAD', 'credentials_used': False,
                  'mutations': False})
            for host in HOSTS:
                row = observe(host, emit, authorized_now=True)
                emit(row)
                results.append(row)
                if row.get('http_status') in (429, 503):
                    emit({'kind': 'stopped', 'reason': '429_or_503_backpressure'})
                    break
                time.sleep(1)
            completed = datetime.now(KST).isoformat()
            emit({'kind': 'complete', 'at': completed})
        publish_latest(root)
        observed = sum('http_status' in row for row in results)
        return {'result': 'complete', 'started_at': started.isoformat(), 'completed_at': completed,
                'source': path.name, 'observed': observed, 'total': len(HOSTS)}


def scheduler(root=ROOT):
    state_file = root / '.local-state/monitoring/collector.json'
    due = next_run(datetime.now(KST))
    last = None
    print(json.dumps({'event': 'scheduler_started', 'next_run': due.isoformat()}), flush=True)
    while True:
        now = datetime.now(KST)
        state = {'enabled': True, 'timezone': 'Asia/Seoul', 'schedule': '매일 07:00 KST',
                 'heartbeat_at': now.isoformat(), 'next_run': due.isoformat(), 'last_run': last}
        atomic_json(state_file, state)
        if now >= due:
            state['running'] = True
            atomic_json(state_file, state)
            try:
                result = subprocess.run([sys.executable, str(Path(__file__).resolve()),
                                         '--once', '--reason', 'scheduled'],
                                        capture_output=True, text=True, timeout=60, check=False)
                last = json.loads(result.stdout) if result.returncode == 0 else {'result': 'collector_failed'}
            except (OSError, ValueError, subprocess.TimeoutExpired):
                last = {'result': 'collector_failed'}
            last['finished_at'] = datetime.now(KST).isoformat()
            print(json.dumps({'event': 'collection_finished', **last}), flush=True)
            due = next_run(datetime.now(KST))
            continue
        time.sleep(min(30, max(0.1, (due - now).total_seconds())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--reason', choices=['manual', 'scheduled'], default='manual')
    args = parser.parse_args()
    os.umask(0o077)
    if args.once:
        def timeout(_sig, _frame):
            raise SystemExit(124)
        signal.signal(signal.SIGALRM, timeout)
        signal.alarm(55)
        try:
            print(json.dumps(collect_once(reason=args.reason)), flush=True)
        finally:
            signal.alarm(0)
    else:
        scheduler()


if __name__ == '__main__':
    main()
