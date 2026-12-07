"""Verify CLI profile, auth cache and a real inference after restarting the deployed services."""
from pathlib import Path
import json,datetime,time,subprocess
from zoneinfo import ZoneInfo
from configure_codex_cli import ROOT,login,api

def main():
    token=login();profile=json.loads((ROOT/'.local-state/codex-cli/profile-test.json').read_text());pid=int(profile['profile_id']);before=api('/api/llm/profiles',token)['profiles'];evidence=json.loads((ROOT/'evidence/latest.json').read_text())
    subprocess.run(['docker','compose','-p','kblife-artex','restart','artex','codex-cli'],cwd=ROOT/'artex-global',capture_output=True,check=True,timeout=60)
    for _ in range(30):
        try:current=api('/api/llm',token);break
        except OSError:time.sleep(1)
    else:raise RuntimeError('artex_restart_failed')
    after=api('/api/llm/profiles',token)['profiles'];selected=next(p for p in after if int(p['id'])==pid);assert selected['is_default'] and current['model']=='gpt-6.2-astra' and len(after)==len(before)
    test=api('/api/llm/test',token,{'provider':'openai','model':'gpt-6.2-astra','base_url':'http://codex-cli:8790/v1','profile_id':pid,'reasoning_effort':'low','streaming':False});assert test.get('ok') and test.get('reply')
    assert json.loads((ROOT/'evidence/latest.json').read_text())==evidence
    result={'checked_at':datetime.datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'domain':'100.119.60.112','status':'passed','profile_id':pid,'profile_survived':True,'existing_admin_session_survived':True,'real_inference_after_restart':test,'public_assessment_run_unchanged':evidence['run_id']};(ROOT/'.local-state/codex-cli/restart-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
