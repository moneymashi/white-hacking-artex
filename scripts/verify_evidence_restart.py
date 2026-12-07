"""Local deployment restart acceptance; secrets stay in memory and are never logged."""
import datetime
import json
from pathlib import Path
import subprocess
import time
import urllib.request
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:8787'

def request(path,token=None,payload=None):
    headers={'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    data=json.dumps(payload).encode() if payload else None
    with urllib.request.urlopen(urllib.request.Request(BASE+path,data=data,headers=headers),timeout=8) as response:
        return json.load(response)

def main():
    env={}
    for line in (ROOT/'artex-global/.env').read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            key,value=line.split('=',1);env[key]=value.strip().strip('\"\'')
    token=request('/api/auth/login',payload={'username':env.get('ARTEX_ADMIN_USERNAME','kblife'),'password':env['ARTEX_ADMIN_PASSWORD']})['token']
    before=request('/api/assessment-evidence',token);counts=request('/api/assets/counts',token)
    result={'started_at':datetime.datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'domain':'127.0.0.1','before_run':before['run_id'],'before_asset_counts':counts}
    subprocess.run(['docker','compose','-p','kblife-artex','restart','artex','evidence'],cwd=ROOT/'artex-global',check=True,capture_output=True,timeout=60)
    for _ in range(30):
        try:
            after=request('/api/assessment-evidence',token);break
        except OSError:time.sleep(1)
    else:raise RuntimeError('restart_api_unavailable')
    time.sleep(3)
    status=json.loads((ROOT/'.local-state/monitoring/evidence-status.json').read_text())
    assert after['run_id']==before['run_id']==status['run_id'],'unexpected_duplicate_collection'
    assert request('/api/assets/counts',token)==counts,'asset_counts_changed'
    assert status['status']=='complete','restart_did_not_reuse_sealed_run'
    result.update(status='passed',after_run=after['run_id'],existing_auth_session_survived=True,sealed_run_survived=True,duplicate_collection=False,completed_at=datetime.datetime.now(ZoneInfo('Asia/Seoul')).isoformat())
    (ROOT/'.local-state/deployment/evidence-restart-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
