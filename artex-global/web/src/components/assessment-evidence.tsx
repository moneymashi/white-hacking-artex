"use client";
import {useEffect,useState} from "react";
import {http} from "@/lib/api";
import {Card,CardContent,CardHeader,CardTitle} from "@/components/ui/card";

type Site={host:string;name:string;network:{http_status?:number;tls_valid?:boolean};browser:{render_status:string;console_errors?:number;network_errors?:number;requests_blocked?:number;screenshot?:string;screenshot_kind?:string};traffic_ids:string[]};
type Run={status:string;date:string;run_id:string;completed_at:string;sites:Site[];capture_counts?:{target_browser_viewports:number;local_diagnostic_pngs:number;local_policy_response_pngs?:number};security_observations?:{host:string;code:string;http_status:number;redirect_target:string}[]};
const label:Record<string,string>={page_loaded:"공개 화면 관찰",empty_page_observed:"표시 텍스트 미관찰",page_content_unclassified:"표시 텍스트 미관찰 · 캡처 확인",application_error_page:"서비스 오류 안내 화면",access_policy_page:"접근 정책 차단 화면",blocked_unencrypted_redirect:"HTTP 이동 차단",navigation_error:"탐색 오류",collector_error:"수집기 오류"};
export function AssessmentEvidence(){
 const [run,setRun]=useState<Run|null>(null);const [error,setError]=useState(false);
 useEffect(()=>{let live=true;const load=()=>http<Run>("/assessment-evidence").then(x=>{if(live){setRun(x);setError(false)}}).catch(()=>{if(live)setError(true)});void load();const timer=setInterval(load,60000);return()=>{live=false;clearInterval(timer)}},[]);
 const link=(host:string,name:string)=>`/api/assessment-evidence/file?date=${run?.date}&run=${run?.run_id}&host=${encodeURIComponent(host)}&name=${name}`;
 return <Card>
  <CardHeader><CardTitle className="text-base">실제 점검 증적</CardTitle><p className="text-xs text-muted-foreground">비로그인 공개 페이지의 실제 관찰·오류·캡처와 Artex 기록 프록시 트래픽입니다.</p></CardHeader>
  <CardContent className="space-y-3">
   {error&&<p role="alert" className="text-sm text-destructive">증적을 불러오지 못했습니다. 수집 서비스와 증적 저장소를 확인하세요.</p>}
   {!run&&!error&&<p className="text-sm text-muted-foreground">증적 실행을 확인합니다.</p>}
   {run?.status==="no_evidence"&&<p className="text-sm text-muted-foreground">아직 완료된 증적 실행이 없습니다.</p>}
   {run?.run_id&&<><p className="text-xs text-muted-foreground">실행 {run.run_id} · {new Date(run.completed_at).toLocaleString("ko-KR",{timeZone:"Asia/Seoul"})} KST · {run.status==="complete"?"대상별 종료 결과 저장 완료":"일부 증적 수집 실패"}</p>
    {Date.now()-Date.parse(run.completed_at)>26*60*60*1000&&<p role="alert" className="text-sm text-destructive">최근 증적이 26시간 이상 지났습니다. 현재 상태로 해석하지 마세요.</p>}
    {run.capture_counts&&<p className="text-xs text-muted-foreground">대상 브라우저 화면 {run.capture_counts.target_browser_viewports}건 · 로컬 오류 진단 화면 {run.capture_counts.local_diagnostic_pngs}건{(run.capture_counts.local_policy_response_pngs??0)>0&&` · 로컬 정책 차단 화면 ${run.capture_counts.local_policy_response_pngs}건`}</p>}
    <div className="overflow-x-auto"><table className="w-full text-left text-xs">
     <thead><tr className="border-b text-muted-foreground">{["도메인","HTTP / TLS","브라우저 관찰","오류 / 정책 차단","실측 트래픽","증적 파일"].map(x=><th scope="col" key={x} className="whitespace-nowrap p-2 font-medium">{x}</th>)}</tr></thead>
     <tbody>{run.sites.map(s=><tr className="border-b last:border-0" key={s.host}>
      <th scope="row" className="p-2 font-normal"><div className="font-medium">{s.name}</div><div className="text-muted-foreground">{s.host}</div></th>
      <td className="whitespace-nowrap p-2">{s.network.http_status??"응답 없음"} / {s.network.tls_valid?"검증 성공":"검증 근거 없음"}</td>
      <td className="p-2">{label[s.browser.render_status]??s.browser.render_status}</td>
      <td className="p-2 tabular-nums">{(s.browser.console_errors??0)+(s.browser.network_errors??0)} / {s.browser.requests_blocked??0}</td>
      <td className="p-2 tabular-nums">{s.traffic_ids.length}건</td>
      <td className="p-2"><div className="flex flex-wrap gap-3">{s.browser.screenshot&&<a className="underline underline-offset-2" href={link(s.host,"screenshot.png")} target="_blank" rel="noreferrer">{s.browser.screenshot_kind==="local_diagnostic_not_target_page"?"로컬 오류 화면":"캡처"}</a>}<a className="underline underline-offset-2" href={link(s.host,"errors.jsonl")} target="_blank" rel="noreferrer">오류 JSON</a><a className="underline underline-offset-2" href={link(s.host,"browser.json")} target="_blank" rel="noreferrer">브라우저 JSON</a><a className="underline underline-offset-2" href={link(s.host,"network.json")} target="_blank" rel="noreferrer">통신 JSON</a></div></td>
     </tr>)}</tbody>
    </table></div>
    <a className="inline-block text-xs underline underline-offset-2" href={link("","manifest.json")} target="_blank" rel="noreferrer">실행 명세·SHA-256 해시 보기</a>
    {run.security_observations?.filter(o=>o.code==="HTTPS_TO_HTTP_LOCATION").map(o=><p key={o.host+o.redirect_target} className="text-xs text-amber-700 dark:text-amber-400">통신 설정 관찰: {o.host}의 HTTPS {o.http_status} 응답이 {o.redirect_target} 이동을 지시했습니다. 수집기가 HTTP 후속 통신을 차단했으며, 정보 전송·유출 여부는 검사하지 않았습니다.</p>)}
    <p className="text-xs text-muted-foreground">증적 저장 완료는 업무 기능·권한 검증 완료를 뜻하지 않습니다. HTTP 200이어도 접근 정책 차단 화면일 수 있습니다. 인증·권한 회귀는 승인된 시험 계정과 정상 대조 자료가 필요합니다.</p>
   </>}
  </CardContent>
 </Card>
}
