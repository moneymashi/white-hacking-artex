/* Real browser evidence. No credentials, HAR, DOM snapshots or response bodies are persisted. */
const fs = require('fs');
const path = require('path');
const http = require('http');
const net = require('net');

function safeURL(raw) {
  try { const u=new URL(raw); return {url:`${u.protocol}//${u.host}${u.pathname.replace(/[A-Za-z0-9_=-]{24,}|[0-9]{8,}/g,'[redacted-path-value]')}`,query_present:!!u.search}; }
  catch {return {url:'[invalid-or-non-network-url]',query_present:false};}
}
function safeError(value) {
  return String(value).replace(/https?:\/\/[^\s)"']+/g, s=>safeURL(s).url)
    .replace(/(token|password|authorization|cookie|secret|session|api_key)\s*[:=]\s*("[^"]*"|'[^']*'|[^\s,;]+)/gi,'$1=[redacted]')
    .replace(/\b[A-Za-z0-9_=-]{40,}\b/g,'[redacted-long-value]')
    .replace(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/gi,'[redacted-email]').slice(0,500);
}
function permit(raw,method,hosts) {
  try {const u=new URL(raw);return u.protocol==='https:' && (!u.port||u.port==='443') && hosts.includes(u.hostname) && ['GET','HEAD'].includes(method) && !u.username && !u.password;}
  catch {return false;}
}
function connectTarget(authority,targets) {
  const m=/^([a-z0-9.-]+):443$/.exec(authority);
  return m&&targets.find(t=>t.host===m[1]&&t.dns_public&&t.addresses.length)?targets.find(t=>t.host===m[1]&&t.dns_public):null;
}
async function bounded(promise,ms,label) {
 let timer;try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(label)),ms)})]);}finally{clearTimeout(timer);}
}
async function main() {
 const job=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
 let pw,selectedModule; for(const module of ['playwright','/usr/lib/node_modules/playwright','/usr/local/lib/node_modules/playwright',process.env.ARTEX_PLAYWRIGHT_MODULE].filter(Boolean)) {try {pw=require(module);selectedModule=module;break}catch{}}
 if(!pw)throw new Error('Playwright module unavailable');
 const browser=await pw.chromium.launch({headless:true,args:['--disable-background-networking','--disable-component-update','--disable-sync','--disable-quic','--proxy-bypass-list=<-loopback>','--force-webrtc-ip-handling-policy=disable_non_proxied_udp']});
 const tool={browser:browser.version(),playwright:require(path.join(path.dirname(require.resolve(selectedModule)),'package.json')).version};
 // This runner uses only explicitly resolved public hosts supplied by the parent.
 try {for(const target of job.targets) {
  const folder=path.join(job.output_dir,target.host);fs.mkdirSync(folder,{recursive:true,mode:0o700});
  fs.writeFileSync(path.join(folder,'errors.jsonl'),'');
  const events=[];let dropped=0,admitted=0,blocked=0,observed=0,networkObserved=0,nonNetworkObserved=0,active=0,peakActive=0,closing=false,egressStopped=false,connects=0,tlsBytes=0;
  const inFlight=new Set();
  const log=(kind,more={})=>{if(events.length<300){const event={at:new Date().toISOString(),run_id:job.run_id,domain:target.host,kind,...more};events.push(event);fs.appendFileSync(path.join(folder,'errors.jsonl'),JSON.stringify(event)+'\n');}else dropped++;};
  const result={run_id:job.run_id,probe_id:`${job.run_id}:browser:${target.host}`,connection_route:"browser_via_connect_guard",domain:target.host,requested_url:`https://${target.host}/`,started_at:new Date().toISOString(),tool,viewport:{width:1440,height:1000},locale:'ko-KR',tls_policy:'default_browser_verification',authenticated:false};
  const guard=http.createServer((req,res)=>{blocked++;log('policy_blocked',{...safeURL(req.url),reason:'unencrypted_http_proxy_request',remote_request_sent:false});res.writeHead(403);res.end();});
  const guardSockets=new Set();const resourceTypes={};const protocolCounts={};
  const stopEgress=reason=>{if(!egressStopped){egressStopped=true;blocked++;log('policy_blocked',{reason,remote_connection_closed:true});for(const socket of guardSockets)socket.destroy();}};guard.on('connection',socket=>{guardSockets.add(socket);socket.on('close',()=>guardSockets.delete(socket));});
  guard.on('connect',(req,client,head)=>{
   const target=connectTarget(req.url,job.targets);
   if(!target||egressStopped){blocked++;log('policy_blocked',{reason:'connect_scope_rejected',remote_request_sent:false});client.end('HTTP/1.1 403 Forbidden\r\n\r\n');return}
   connects++;const upstream=net.connect({host:target.addresses[0],port:443});
   const countBytes=chunk=>{tlsBytes+=chunk.length;if(tlsBytes>16*1024*1024)stopEgress('encrypted_transport_byte_budget');};upstream.on('data',countBytes);client.on('data',countBytes);
   upstream.on('connect',()=>{client.write('HTTP/1.1 200 Connection Established\r\n\r\n');if(head.length)upstream.write(head);upstream.pipe(client);client.pipe(upstream);});
   upstream.on('error',()=>client.destroy());client.on('error',()=>upstream.destroy());client.on('close',()=>upstream.destroy());
  });
  await new Promise(r=>guard.listen(0,'127.0.0.1',r));
  const context=await browser.newContext({proxy:{server:'http://127.0.0.1:'+guard.address().port},viewport:result.viewport,locale:'ko-KR',timezoneId:'Asia/Seoul',serviceWorkers:'block',acceptDownloads:false,ignoreHTTPSErrors:false});
  const page=await context.newPage();page.setDefaultTimeout(10000);
  const release=req=>{if(inFlight.delete(req))active--;};
  context.on('request',req=>{observed++;let protocol='invalid';try{protocol=new URL(req.url()).protocol}catch{}protocolCounts[protocol]=(protocolCounts[protocol]||0)+1;resourceTypes[req.resourceType()]=(resourceTypes[req.resourceType()]||0)+1;if(['http:','https:'].includes(protocol)){networkObserved++;if(networkObserved>job.max_requests)stopEgress('network_request_observation_budget');}else nonNetworkObserved++;if(req.resourceType()==='document')log('document_request',{...safeURL(req.url()),method:req.method(),redirected_from:req.redirectedFrom()?safeURL(req.redirectedFrom().url()).url:null});});
  context.on('requestfinished',release);
  context.on('requestfailed',req=>{release(req);if(closing)return;log('request_failed',{...safeURL(req.url()),method:req.method(),error:safeError(req.failure()?.errorText||'unknown')});});
  context.on('page',p=>{if(p!==page&&!closing){log('popup_blocked');void p.close();}});
  page.on('dialog',d=>{log('dialog_dismissed',{dialog_type:d.type()});void d.dismiss();});
  page.on('download',d=>{log('download_blocked');void d.cancel();});
  page.on('pageerror',e=>log('page_error',{error:safeError(e.message)}));
  page.on('console',m=>{if(m.type()==='error'||m.type()==='warning')log('console_'+m.type(),{error:safeError(m.text()),location:safeURL(m.location().url||'').url});});
  await context.routeWebSocket('**',ws=>{log('websocket_blocked',safeURL(ws.url()));ws.close();});
  await context.route('**/*',async route=>{
   const req=route.request();let reason='';
   if(egressStopped)reason='egress_stopped';
   else if(!job.targets.find(t=>{try{return t.host===new URL(req.url()).hostname}catch{return false}})?.dns_public)reason='dns_not_public';
   else if(!permit(req.url(),req.method(),job.hosts))reason='outside_scope_or_method';
   else if(admitted>=job.max_requests)reason='request_budget';
   if(reason){blocked++;log('policy_blocked',{...safeURL(req.url()),method:req.method(),reason});return route.abort('blockedbyclient');}
   admitted++;
   while(active>=3&&!closing)await new Promise(r=>setTimeout(r,50));
   if(closing)return route.abort('aborted');
   active++;peakActive=Math.max(peakActive,active);inFlight.add(req);
   try {await route.continue();}catch{release(req);}
  });
  page.on('response',async response=>{
   const req=response.request();const remote=response.url().startsWith('https:');
   if(req.resourceType()==='document'||response.status()>=400)log(remote?'http_response':'local_guard_response',{...safeURL(response.url()),method:req.method(),status:response.status(),resource_type:req.resourceType()});
   if(req.resourceType()==='document'&&remote){const headers=await response.allHeaders();const observation={...safeURL(response.url()),method:req.method(),status:response.status(),observed_at:new Date().toISOString()};if(headers.location){try{observation.redirect_target=safeURL(new URL(headers.location,response.url()).href).url}catch{observation.redirect_target='[invalid-location]'}}(result.document_responses??=[]).push(observation);}
  });
  try {
   if(!target.dns_public)throw new Error('DNS address is missing or outside the approved public address scope');
   const response=await page.goto(result.requested_url,{waitUntil:'domcontentloaded',timeout:25000});
   if(response){
    result.http_status=response.status();result.navigation_response_url=safeURL(response.url()).url;if(new URL(response.url()).protocol!=='https:'){result.proxy_policy_response=true;delete result.http_status;}
    result.tls=await response.securityDetails();
    const h=await response.allHeaders();
    result.headers_present=Object.fromEntries(['strict-transport-security','content-security-policy','x-content-type-options','x-frame-options'].map(k=>[k,!!h[k]]));
   }
   if(result.proxy_policy_response){delete result.headers_present;delete result.tls;}
   await page.waitForTimeout(1800);
   const visible=await page.locator('body').innerText({timeout:3000}).catch(e=>{result.text_observation_error=safeError(e.message);return ''});result.visible_text_length=visible.length;result.render_status=result.proxy_policy_response?'blocked_unencrypted_redirect':visible.length<2000&&/contrary to the Web firewall security policies have been blocked|request rejected/i.test(visible)?'access_policy_page':/일시적인 오류로 인해 현재 서비스 이용이 원활하지 않습니다/.test(visible)?'application_error_page':visible.length?'page_loaded':'page_content_unclassified';if(result.render_status==='access_policy_page')result.access_policy_basis='visible_block_message_match';
  }catch(e){result.render_status='navigation_error';result.error=safeError(e.message);log('navigation_error',{error:result.error});}
  try {
   // No logged-in context is used; additionally mask all input controls and frames.
   const masks=[page.locator('input,textarea,select,[contenteditable],iframe')];
   await page.screenshot({path:path.join(folder,'screenshot.png'),fullPage:false,mask:masks,animations:'disabled',timeout:10000});
   result.screenshot='screenshot.png';result.screenshot_kind=result.proxy_policy_response?'local_policy_response':'target_browser_viewport';result.mask_status='playwright_controls_and_frames_masked';
  }catch(e){result.screenshot_error=safeError(e.message);log('screenshot_retry_cdp',{error:result.screenshot_error});
   try {const cdp=await context.newCDPSession(page);await bounded(cdp.send('Page.stopLoading'),2000,'stop_loading_timeout');await bounded(page.locator('input,textarea,select,[contenteditable],iframe').evaluateAll(es=>es.forEach(e=>e.style.visibility='hidden')),3000,'mask_timeout');const masked=await bounded(page.locator('input,textarea,select,[contenteditable],iframe').evaluateAll(es=>es.every(e=>getComputedStyle(e).visibility==='hidden')),3000,'mask_verification_timeout');if(!masked)throw new Error('capture_mask_failed');await bounded(cdp.send('Emulation.setScriptExecutionDisabled',{value:true}),2000,'script_disable_timeout');const shot=await bounded(cdp.send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false}),5000,'cdp_capture_timeout');fs.writeFileSync(path.join(folder,'screenshot.png'),Buffer.from(shot.data,'base64'));result.screenshot='screenshot.png';result.screenshot_kind='browser_cdp_after_timeout';}catch(f){log('screenshot_error',{error:safeError(f.message)});closing=true;const diagnosticContext=await browser.newContext({viewport:result.viewport,serviceWorkers:'block'});await diagnosticContext.route('**/*',r=>r.abort());const diagnostic=await diagnosticContext.newPage();await diagnostic.setContent('<html lang=ko><body><h1>브라우저 오류 증적</h1><p>'+target.host+'</p><p>원격 페이지 캡처를 완료하지 못했습니다. 원인과 시각은 같은 실행의 errors.jsonl 및 browser.json을 확인하십시오.</p></body></html>');await diagnostic.screenshot({path:path.join(folder,'screenshot.png'),timeout:5000});result.screenshot='screenshot.png';result.screenshot_kind='local_diagnostic_not_target_page';await diagnosticContext.close();}
  }
  if(result.screenshot_kind==='browser_cdp_after_timeout')result.mask_status='hidden_controls_and_frames_verified';
  if(result.screenshot_kind==='local_diagnostic_not_target_page')result.mask_status='local_diagnostic_has_no_remote_content';
  result.final_url=safeURL(page.url()).url;
  if(result.screenshot_kind==='local_policy_response')result.mask_status='local_guard_response_has_no_remote_body';
  result.capture_at=new Date().toISOString();result.finished_at=new Date().toISOString();result.requests_observed=observed;result.network_requests_observed=networkObserved;result.non_network_requests_observed=nonNetworkObserved;result.request_protocol_counts=protocolCounts;result.request_resource_types=resourceTypes;result.peak_active_intercepted_requests=peakActive;result.transport={connect_attempts:connects,encrypted_bytes_observed:tlsBytes,byte_budget:16*1024*1024,egress_stopped:egressStopped};result.requests_admitted=admitted;result.requests_blocked=blocked;result.dropped_events=dropped;
  result.console_errors=events.filter(e=>e.kind==='console_error'||e.kind==='page_error').length;
  result.network_errors=events.filter(e=>e.kind==='request_failed'&&!e.error?.includes('ERR_BLOCKED_BY_CLIENT')).length;
  result.observation_limitations=blocked?['Some requests were blocked by the approved scope/method/request-budget policy; rendering differences are not site failures.']:[];
  log('capture_finished',{render_status:result.render_status,requests_admitted:admitted,requests_blocked:blocked});
  closing=true;for(const socket of guardSockets)socket.destroy();guard.closeAllConnections();await new Promise(r=>guard.close(r));
  fs.writeFileSync(path.join(folder,'errors.jsonl'),events.map(e=>JSON.stringify(e)).join('\n')+'\n',{mode:0o600});
  fs.writeFileSync(path.join(folder,'browser.json'),JSON.stringify(result,null,2)+'\n',{mode:0o600});
  console.log(JSON.stringify({domain:target.host,render_status:result.render_status,http_status:result.http_status,screenshot:!!result.screenshot,requests:admitted,blocked}));await bounded(context.close(),5000,'context_close_timeout').catch(()=>{});
 }}finally{await browser.close();}
}
module.exports={safeURL,safeError,permit,connectTarget};
if(require.main===module)main().catch(e=>{console.error(safeError(e.message));process.exit(1)});
