"""Idempotently register and test the local Codex CLI profile without logging secrets."""
import datetime
import json
from pathlib import Path
import urllib.request
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:8787'
NAME='Codex CLI · gpt-6.2-astra'
def login():
    env={}
    for line in (ROOT/'artex-global/.env').read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            k,v=line.split('=',1);env[k]=v.strip().strip('\"\'')
    return api('/api/auth/login',payload={'username':env.get('ARTEX_ADMIN_USERNAME','kblife'),'password':env['ARTEX_ADMIN_PASSWORD']})['token']
def api(path,token=None,payload=None):
    headers={'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    data=json.dumps(payload).encode() if payload is not None else None
    with urllib.request.urlopen(urllib.request.Request(BASE+path,data=data,headers=headers),timeout=100) as r:return json.load(r)
def main():
    token=login();profiles=api('/api/llm/profiles',token)['profiles']
    profile={'name':NAME,'format':'openai','model':'gpt-6.2-astra','base_url':'http://codex-cli:8790/v1','api_key':(ROOT/'.local-state/codex-cli/bridge.token').read_text().strip(),'reasoning_effort':'low','streaming':False,'pool_exclude':True,'rate_per_second':0.1,'rate_per_minute':6,'max_tokens':0,'retry':{'connect':{'attempts':1},'empty':{'attempts':1},'stream':{'attempts':1}}}
    found=next((p for p in profiles if p['name']==NAME and p.get('base_url')==profile['base_url']),None)
    if found:profile['id']=int(found['id'])
    saved=api('/api/llm/profiles',token,profile);pid=saved['id']
    test=api('/api/llm/test',token,{'provider':'openai','model':profile['model'],'base_url':profile['base_url'],'profile_id':pid,'reasoning_effort':'low','streaming':False})
    report={'at':datetime.datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'domain':'100.119.60.112','profile_id':pid,'name':NAME,'model':profile['model'],'base_url':profile['base_url'],'streaming':False,'previous_active_profile_ids':[p['id'] for p in profiles if p.get('is_default')],'connection_test':test}
    p=ROOT/'.local-state/codex-cli/profile-test.json';p.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False));assert test.get('ok') and test.get('reply'), 'real CLI connection test failed'
if __name__=='__main__':main()
