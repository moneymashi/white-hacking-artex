/* Local deployment acceptance evidence. No credentials or browser state are persisted. */
const fs=require('fs');const path=require('path');const assert=require('assert/strict');
const {safeURL,safeError}=require('./kblife_browser_evidence.cjs');
const root=path.resolve(__dirname,'..');
const env=Object.fromEntries(fs.readFileSync(path.join(root,'artex-global/.env'),'utf8').split(/\r?\n/).filter(x=>x&&x[0]!=='#'&&x.includes('=')).map(x=>{const i=x.indexOf('=');return[x.slice(0,i),x.slice(i+1).replace(/^(["'])(.*)\1$/,'$2')]}));
const base=process.env.ARTEX_REVIEW_URL||'http://100.119.60.112:8787';
const stamp=new Date().toISOString();const date=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()).replaceAll('-','');
const folder=path.join(root,'evidence',date,'deployment-review-'+stamp.replace(/[:.]/g,'-'),new URL(base).hostname);fs.mkdirSync(folder,{recursive:true,mode:0o700});
const logs=[];const report={started_at:stamp,domain:new URL(base).hostname,base_url:base,checks:[],screenshots:[]};
const log=(kind,data={})=>logs.push({at:new Date().toISOString(),domain:report.domain,kind,...data});
(async()=>{
 const pw=require(process.env.ARTEX_PLAYWRIGHT_MODULE||'/home/kblife-ai/.npm/_npx/e41f203b7505f1fb/node_modules/playwright');
 const browser=await pw.chromium.launch({headless:true});const context=await browser.newContext({viewport:{width:1600,height:1200}});
 try{
  const auth=await context.request.post(base+'/api/auth/login',{data:{username:env.ARTEX_ADMIN_USERNAME||'kblife',password:env.ARTEX_ADMIN_PASSWORD}});assert.equal(auth.status(),200,'local admin login');
  const {token}=await auth.json();assert.ok(token);await context.addCookies([{name:'artex_token',value:token,url:base}]);await context.addInitScript(value=>localStorage.setItem('artex_token',value),token);
  const page=await context.newPage();page.on('pageerror',e=>log('page_error',{error:safeError(e.message)}));page.on('requestfailed',r=>log('request_failed',{...safeURL(r.url()),error:safeError(r.failure()?.errorText)}));page.on('console',m=>{if(m.type()==='error')log('console_error',{error:safeError(m.text())})});
  for(const route of ['/dashboard/','/function/assets/','/function/findings/','/function/traffic/']){
   const response=await page.goto(base+route,{waitUntil:'networkidle',timeout:30000});assert.equal(response.status(),200);await page.waitForTimeout(800);
   if(route==='/dashboard/')await page.getByText('실제 점검 증적',{exact:true}).waitFor();
   const name=route.split('/').filter(Boolean).join('-')+'.png';await page.screenshot({path:path.join(folder,name),fullPage:true,mask:[page.locator('input,textarea,select,[contenteditable],iframe')]});
   report.screenshots.push({path:name,url:base+route,captured_at:new Date().toISOString()});report.checks.push({check:'render',path:route,http_status:response.status()});
  }
  const evidenceResponse=await context.request.get(base+'/api/assessment-evidence');assert.equal(evidenceResponse.status(),200);const run=await evidenceResponse.json();report.run_id=run.run_id;
  for(const site of run.sites){for(const name of ['screenshot.png','errors.jsonl','browser.json','network.json']){if(name==='screenshot.png'&&!site.browser.screenshot)continue;const url=base+'/api/assessment-evidence/file?'+new URLSearchParams({date:run.date,run:run.run_id,host:site.host,name});const response=await context.request.get(url);assert.equal(response.status(),200,site.host+' '+name);report.checks.push({check:'authenticated_evidence_file',host:site.host,name,http_status:response.status(),content_type:response.headers()['content-type']});}}
  const fileURL=base+'/api/assessment-evidence/file?'+new URLSearchParams({date:run.date,run:run.run_id,host:run.sites[0].host,name:'screenshot.png'});
  const popup=await context.newPage();const opened=await popup.goto(fileURL);assert.equal(opened.status(),200);assert.equal(opened.headers()['content-type'],'image/png');await popup.close();report.checks.push({check:'browser_cookie_capture_link',http_status:200});
  const anonymous=await browser.newContext();for(const url of [base+'/api/assessment-evidence',fileURL]){const response=await anonymous.request.get(url);assert.equal(response.status(),401);report.checks.push({check:'unauthenticated_denied',url:safeURL(url).url,http_status:response.status()});}
  const staticResponse=await anonymous.request.get(base+'/evidence/'+run.date+'/'+run.run_id+'/'+run.sites[0].host+'/screenshot.png');assert.notEqual(staticResponse.headers()['content-type'],'image/png');report.checks.push({check:'no_static_evidence_exposure',http_status:staticResponse.status()});await anonymous.close();
  for(const route of ['/api/stats','/api/assets/counts','/api/traffic/hosts']){const response=await context.request.get(base+route);assert.equal(response.status(),200);report.checks.push({check:'live_api',path:route,http_status:response.status(),summary:await response.json()});}
  report.status='passed';
 }catch(e){report.status='failed';report.error=safeError(e.message);log('acceptance_error',{error:report.error});process.exitCode=1;}
 finally{await browser.close();report.completed_at=new Date().toISOString();fs.writeFileSync(path.join(folder,'errors.jsonl'),logs.map(x=>JSON.stringify(x)).join('\n')+'\n',{mode:0o600});fs.writeFileSync(path.join(folder,'review.json'),JSON.stringify(report,null,2)+'\n',{mode:0o600});console.log(JSON.stringify({status:report.status,run_id:report.run_id,checks:report.checks.length,screenshots:report.screenshots.length,folder}));}
})();
