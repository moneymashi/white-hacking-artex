"""Actual public-page assessment and durable date/domain evidence, no exploit or login actions."""
import argparse
from datetime import datetime, timedelta
import fcntl
import hashlib
import http.client
import ipaddress
import json
import os
import re
from pathlib import Path
import signal
import socket
import sqlite3
import ssl
import subprocess
import sys
import time
import uuid

from kblife_public_probe import HOSTS, KST, observe
from kblife_monitoring_runner import atomic_json

ROOT = Path(__file__).resolve().parents[1]
LOADED_SOURCE_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_manifest(folder):
    folder=folder.resolve()
    doc=json.loads((folder/'manifest.json').read_text())
    if doc['run_id']!=folder.name or doc['date']!=folder.parent.name or {s['host'] for s in doc['sites']}!=set(HOSTS) or len(doc['sites'])!=8:
        raise ValueError('manifest_identity_or_scope_failed')
    for item in doc['artifacts']:
        path=folder/item['path']
        if path.is_symlink() or not path.resolve().is_relative_to(folder) or '..' in Path(item['path']).parts or Path(item['path']).is_absolute():
            raise ValueError('artifact_path_rejected')
        if path.stat().st_size!=item['bytes'] or digest(path)!=item['sha256']:
            raise ValueError('artifact_integrity_failed')
    return doc


def capture_proxy_head(host, run_id):
    proxy_host=os.environ.get('ARTEX_EVIDENCE_PROXY_HOST','artex')
    ca=Path(os.environ.get('ARTEX_EVIDENCE_PROXY_CA','/proxy-ca.pem'))
    conn=None
    try:
        context=ssl.create_default_context(cafile=str(ca))
        conn=http.client.HTTPSConnection(proxy_host,8788,context=context,timeout=8)
        conn.set_tunnel(host,443)
        conn.request('HEAD','/',headers={'User-Agent':'KBLife-Evidence/1.0',
                                         'X-Artex-Evidence-Run':run_id,'Connection':'close'})
        response=conn.getresponse()
        return {'capture_path':'ARTEX recording proxy','method':'HEAD','status':response.status,
                'proxy_ca_verified':True,'body_retained_in_evidence':False}
    except (OSError,ssl.SSLError,http.client.HTTPException) as err:
        return {'capture_path':'ARTEX recording proxy','error_category':type(err).__name__}
    finally:
        if conn:conn.close()


def recorded_ids(run_id):
    file=Path(os.environ.get('ARTEX_EVIDENCE_TRAFFIC_INDEX','/traffic-index/index.sqlite'))
    try:
        with sqlite3.connect(f'file:{file}?mode=ro',uri=True,timeout=5) as db:
            rows=db.execute('SELECT e.id,e.host,e.method,e.status,e.ts FROM exchanges e JOIN exchange_bodies b ON b.id=e.id WHERE b.req_head LIKE ? ORDER BY e.ts',('%'+run_id+'%',)).fetchall()
        return [{'id':r[0],'host':r[1],'method':r[2],'status':r[3],'native_ts':r[4]} for r in rows]
    except (sqlite3.Error,OSError):
        return []


def collect(root=ROOT):
    start=datetime.now(KST)
    monotonic_start=time.monotonic()
    run_id=f'{start:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}'
    folder=root/'evidence'/f'{start:%Y%m%d}'/run_id
    folder.mkdir(parents=True,mode=0o700)
    scope={'hosts':list(HOSTS),'schemes':['https'],'ports':[443],'methods':['GET','HEAD'],
           'max_intercepted_requests_per_browser_site':80,'max_concurrent_intercepted_requests':3,
           'encrypted_transport_byte_budget_per_site':16777216,'close_guard_after_observed_network_requests':80,
           'limits_note':'Playwright intercepted requests and observed network event stop guard; redirect and browser internal network behavior are separately logged, not certified by these limits',
           'authenticated':False,'response_body_files':False,'new_host_discovery':False,
           'forms_submitted':False,'external_resources':'block_outside_exact_approved_hosts'}
    scope_hash=hashlib.sha256(json.dumps(scope,sort_keys=True).encode()).hexdigest()
    atomic_json(folder/'scope.json',scope)
    state={'run_id':run_id,'date':f'{start:%Y%m%d}','started_at':start.isoformat(),'status':'running'}
    atomic_json(root/'.local-state/monitoring/evidence-status.json',state)
    targets=[]
    for host in HOSTS:
        directory=folder/host;directory.mkdir(mode=0o700)
        addresses=[];dns_error=None
        try:
            addresses=sorted({r[4][0] for r in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)})
        except OSError as error:dns_error=type(error).__name__
        public=bool(addresses) and all(ipaddress.ip_address(ip).is_global for ip in addresses)
        row=observe(host,lambda _:None,authorized_now=True)
        row.update(run_id=run_id,probe_id=f'{run_id}:direct-head:{host}',connection_route='direct',addresses=addresses,dns_public=public,dns_error=dns_error)
        row['proxy_traffic']=capture_proxy_head(host,run_id) if public else {'error_category':'dns_scope_rejected'}
        row['proxy_traffic'].update(probe_id=f'{run_id}:proxy-head:{host}',observed_at=datetime.now(KST).isoformat())
        atomic_json(directory/'network.json',row)
        targets.append({'host':host,'dns_public':public,'addresses':addresses})
        time.sleep(1)
    job={'run_id':run_id,'hosts':list(HOSTS),'targets':targets,'max_requests':80,'output_dir':str(folder)}
    atomic_json(folder/'browser-job.json',job)
    browser_source=(root/'scripts/kblife_browser_evidence.cjs').read_bytes()
    browser_snapshot=folder/'browser-collector.cjs'
    browser_snapshot.write_bytes(browser_source)
    try:
        process=subprocess.run(['node',str(browser_snapshot),str(folder/'browser-job.json')],
                               capture_output=True,text=True,timeout=480,check=False)
        browser_result={'returncode':process.returncode,'domain_summaries':process.stdout.splitlines()[-8:]}
        if process.returncode:
            browser_result['error']='browser_process_failed'
            browser_result['error_detail']=re.sub(r'https?://[^\s]+','[url-redacted]',process.stderr)[-3000:]
    except (OSError,subprocess.TimeoutExpired) as error:
        browser_result={'error':type(error).__name__}
    atomic_json(folder/'browser-run.json',browser_result)
    traffic=recorded_ids(run_id)
    atomic_json(folder/'traffic-index.json',{'run_id':run_id,'exchanges':traffic})
    sites=[]
    config=json.loads((root/'config/kblife-assessment.json').read_text())
    names={r['host']:r['name'] for r in config['scope']['candidate_hosts']}
    for host in HOSTS:
        network=json.loads((folder/host/'network.json').read_text())
        path=folder/host/'browser.json'
        browser=json.loads(path.read_text()) if path.exists() else {'render_status':'collector_error','error':'browser_process_did_not_complete'}
        if not (folder/host/'errors.jsonl').exists():
            (folder/host/'errors.jsonl').write_text(json.dumps({'run_id':run_id,'domain':host,'kind':'collector_error','error':browser.get('error')})+'\n')
        sites.append({'host':host,'name':names.get(host,host),'network':network,'browser':browser,
                      'traffic_ids':[x['id'] for x in traffic if x['host'].split(':')[0]==host]})
    artifacts=[]
    for file in sorted(folder.rglob('*')):
        if file.is_file() and file.name not in ('manifest.json','COMPLETE.json','browser-job.json'):
            artifacts.append({'path':str(file.relative_to(folder)),'bytes':file.stat().st_size,'sha256':digest(file)})
    screenshots=sum('screenshot' in row['browser'] for row in sites)
    target_screenshots=sum('screenshot' in row['browser'] and row['browser'].get('screenshot_kind') not in ('local_diagnostic_not_target_page','local_policy_response') for row in sites)
    diagnostic_screenshots=sum(row['browser'].get('screenshot_kind')=='local_diagnostic_not_target_page' for row in sites)
    policy_screenshots=sum(row['browser'].get('screenshot_kind')=='local_policy_response' for row in sites)
    security_observations=[]
    for site in sites:
        for response in site['browser'].get('document_responses',[]):
            if 300<=response.get('status',0)<400 and response.get('redirect_target','').startswith('http:'):
                security_observations.append({'host':site['host'],'code':'HTTPS_TO_HTTP_LOCATION','status':'observed_configuration','response_url':response['url'],'http_status':response['status'],'redirect_target':response['redirect_target'],'observed_at':response['observed_at'],'evidence_path':site['host']+'/browser.json','impact':'Plaintext follow-up, sensitive transfer and exploitability were not tested; guard blocked HTTP forwarding.'})
    manifest={'schema_version':1,'run_id':run_id,'date':f'{start:%Y%m%d}',
              'started_at':start.isoformat(),'completed_at':datetime.now(KST).isoformat(),
              'status':'complete' if screenshots==8 else 'partial','scope_hash':scope_hash,
              'completion_meaning':'All target termination outcomes and available artifacts sealed; not a security or application success verdict',
              'duration_seconds':round(time.monotonic()-monotonic_start,3),
              'capture_counts':{'targets':8,'png_files':screenshots,'target_browser_viewports':target_screenshots,'local_diagnostic_pngs':diagnostic_screenshots,'local_policy_response_pngs':policy_screenshots},
              'collector_source_sha256':LOADED_SOURCE_SHA256,
              'browser_collector_source_sha256':hashlib.sha256(browser_source).hexdigest(),
              'collector_build':'evidence-20261206.2','settings':{'navigation_timeout_ms':25000,'screenshot_timeout_ms':10000,'viewport':[1440,1000],'locale':'ko-KR','timezone':'Asia/Seoul'},
              'assessment_kind':'public_read_only_baseline','sites':sites,'artifacts':artifacts,
              'confirmed_vulnerabilities':[],'security_observations':security_observations,
              'coverage':{'public_dns_tls_http':'performed','public_browser_pages':'performed',
                          'authenticated_authorization':'not_executed_missing_test_accounts_and_fixtures',
                          'historical_24_cases':'not_retested_without_current_reproducers_and_controls'}}
    atomic_json(folder/'manifest.json',manifest)
    check_manifest(folder)
    atomic_json(folder/'COMPLETE.json',{'run_id':run_id,'manifest_sha256':digest(folder/'manifest.json'),
                                      'status':manifest['status']})
    latest={'date':manifest['date'],'run_id':run_id,'manifest_sha256':digest(folder/'manifest.json')}
    atomic_json(root/'evidence/latest.json',latest)
    atomic_json(root/'.local-state/monitoring/evidence-status.json',{**state,'status':manifest['status'],'completed_at':manifest['completed_at']})
    ingest=Path('/app/evidence-ingest')
    if ingest.exists():
        imported=subprocess.run([str(ingest),str(folder/'manifest.json')],capture_output=True,text=True,timeout=45,check=False)
        atomic_json(root/'.local-state/monitoring/ingest-result.json',{'returncode':imported.returncode,'summary':imported.stdout.strip(),'error':'database_import_failed' if imported.returncode else None})
    print(json.dumps({'run_id':run_id,'date':manifest['date'],'status':manifest['status'],
                      'screenshots':screenshots,'capture_counts':manifest['capture_counts'],'native_traffic':len(traffic)}),flush=True)
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once',action='store_true')
    args=parser.parse_args()
    os.umask(0o077)
    lockfile=ROOT/'.local-state/monitoring/.evidence.lock'
    with lockfile.open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.once:
            collect();return
        # Reuse today's sealed run only when both deployed collectors exactly match.
        initial_required=True
        try:
            latest=json.loads((ROOT/'evidence/latest.json').read_text())
            folder=ROOT/'evidence'/latest['date']/latest['run_id']
            previous=check_manifest(folder)
            seal=json.loads((folder/'COMPLETE.json').read_text())
            initial_required=not (previous['status']=='complete' and previous['date']==datetime.now(KST).strftime('%Y%m%d') and digest(folder/'manifest.json')==latest['manifest_sha256']==seal['manifest_sha256'] and previous.get('collector_source_sha256')==LOADED_SOURCE_SHA256 and previous.get('browser_collector_source_sha256')==digest(ROOT/'scripts/kblife_browser_evidence.cjs'))
        except (OSError,ValueError,KeyError):
            pass
        while True:
            heartbeat={'enabled':True,'heartbeat_at':datetime.now(KST).isoformat(),'schedule':'07:05 Asia/Seoul'}
            atomic_json(ROOT/'.local-state/monitoring/evidence-worker.json',heartbeat)
            try:
                if initial_required:collect()
                initial_required=True
            except Exception as error:
                atomic_json(ROOT/'.local-state/monitoring/evidence-status.json',{'status':'collector_error','error_category':type(error).__name__,'failed_at':datetime.now(KST).isoformat()})
                print(json.dumps({'status':'collector_error','error_category':type(error).__name__}),flush=True)
            now=datetime.now(KST);due=now.replace(hour=7,minute=5,second=0,microsecond=0)
            if due<=now:due+=timedelta(days=1)
            while datetime.now(KST)<due:
                atomic_json(ROOT/'.local-state/monitoring/evidence-worker.json',
                            {**heartbeat,'heartbeat_at':datetime.now(KST).isoformat(),'next_run':due.isoformat()})
                time.sleep(min(30,(due-datetime.now(KST)).total_seconds()))


if __name__=='__main__':main()
