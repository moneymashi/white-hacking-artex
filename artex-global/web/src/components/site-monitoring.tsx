"use client";

import { useCallback, useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { http } from "@/lib/api";

type Site = {
  host: string; name: string; status: string; observed_at: string;
  http_status?: number; tls_verified?: boolean; latency_ms?: number;
  certificate_not_after?: string; headers_present?: Record<string, boolean>; error_stage?: string;
  error_category?: string; method?: string; tls_version?: string;
};
type Snapshot = {
  generated_at: string | null; completed_at?: string; source: string; sites: Site[];
  collector?: { enabled: boolean; heartbeat_at: string; next_run: string; running?: boolean; last_run?: { result: string } };
  history: { observed_at: string; observed: number; total: number; http_ok?: number; method?: string }[];
};
const headers = [
  ["strict-transport-security", "HSTS"], ["content-security-policy", "CSP"],
  ["x-content-type-options", "XCTO"], ["x-frame-options", "XFO"],
];
const labels: Record<string, string> = {
  observed: "HTTP 응답 확보", connection_failed: "연결 실패", tls_verification_failed: "TLS 검증 실패",
  scope_rejected: "범위 검증 거부", dns_scope_rejected: "DNS 범위 검증 거부", incomplete: "점검 미완료",
  not_checked: "미점검", outside_window: "점검 시간 밖", disabled: "미실행",
};
const stages: Record<string, string> = {
  dns: "DNS 조회 단계", tcp: "TCP 연결 단계", tls: "TLS 협상 단계",
  tcp_or_tls: "TCP 연결·TLS 단계", http: "HTTP 응답 단계", body: "본문 수신 단계",
};
const reasons: Record<string, string> = {
  timeout: "시간 초과", refused: "연결 거부", name_not_found: "DNS 이름 없음",
  resolution_failed: "DNS 조회 오류", certificate_verification: "인증서 검증 오류",
  protocol_or_network_error: "네트워크·프로토콜 오류",
};
function hasHTTP(s: Site) {
  return typeof s.http_status === "number" && s.http_status >= 100 && s.http_status <= 599;
}
function resultLabel(s: Site) {
  if (!hasHTTP(s)) return labels[s.status] ?? "미관찰";
  if (s.http_status! >= 500) return "서버 오류 응답";
  if (s.http_status! >= 400) return s.http_status === 403 ? "접근 거부 응답" : "클라이언트 오류 응답";
  return s.http_status! >= 300 ? "리디렉션 응답" : "HTTP 응답 확보";
}
function date(value?: string | null) {
  if (!value) return "—";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString("ko-KR", { timeZone: "Asia/Seoul" });
}

export function SiteMonitoring() {
  const [data, setData] = useState<Snapshot | null>(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const [clock, setClock] = useState(Date.now());
  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const next = await http<Snapshot>("/site-monitoring", { signal });
      if (signal?.aborted) return;
      setData(next); setError(false); setClock(Date.now());
    } catch {
      if (!signal?.aborted) setError(true);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    const timer = setInterval(() => { setClock(Date.now()); void load(controller.signal); }, 60000);
    return () => { controller.abort(); clearInterval(timer); };
  }, [load]);
  const sites = data?.sites ?? [];
  const observed = sites.filter(hasHTTP);
  const httpOK = observed.filter(s => s.http_status !== undefined && s.http_status >= 200 && s.http_status < 400).length;
  const missingHeaders = observed.filter(s => s.headers_present && headers.some(([key]) => !s.headers_present?.[key])).length;
  const stale = data?.generated_at ? clock - new Date(data.generated_at).getTime() > 26 * 3600000 : false;
  const collector = data?.collector;
  const schedulerAlive = collector?.enabled && clock - new Date(collector.heartbeat_at).getTime() < 120000;
  const collectorFailed = collector?.last_run?.result === "collector_failed";
  const metrics = [["점검 대상", sites.length], ["HTTP 응답 확보", observed.length],
    ["HTTP 2xx·3xx", httpOK], ["실패·미관찰", sites.length - observed.length], ["보안 헤더 검토 대상", missingHeaders]];
  return (
    <section aria-labelledby="site-monitoring-title" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id="site-monitoring-title" className="text-base font-semibold">KB라이프 사이트 모니터링</h2>
          <p className="text-xs text-muted-foreground">외부 8개 사이트 · HTTPS 응답·인증서·보안 헤더 관찰</p>
        </div>
        <Button variant="outline" size="sm" disabled={loading} onClick={() => void load()}>{loading ? "불러오는 중…" : "지표 새로고침"}</Button>
      </div>
      {data && <div role="status" className="rounded-md border p-3 text-xs leading-relaxed">
        <p className="font-medium">{schedulerAlive ? collector?.running ? "예약 수집 실행 중" : collectorFailed ? "최근 자동 수집 실행 오류" : "자동 수집 정상 · 매일 07:00 KST" : "자동 수집 상태 확인 필요"}</p>
        <p className="text-muted-foreground">{schedulerAlive ? `다음 수집: ${date(collector?.next_run)} KST` : "수집기의 실행 신호가 없거나 2분 이상 갱신되지 않았습니다. 운영 상태를 확인하세요."}</p>
        {collectorFailed && <p className="text-destructive">수집이 완료되지 않아 마지막 완료 결과를 표시합니다. 수집 서비스 로그를 확인하세요.</p>}
      </div>}
      {error && <p role="alert" className="text-sm text-destructive">지표를 불러오지 못했습니다. 표시 중인 결과가 있으면 이전에 불러온 자료입니다.</p>}
      {stale && <p role="status" className="text-sm text-amber-600 dark:text-amber-400">마지막 점검이 26시간 이상 지났습니다. 예약 수집 상태를 확인하세요.</p>}
      {!data && loading && <p role="status" className="text-sm text-muted-foreground">사이트 점검 결과를 불러옵니다.</p>}
      {data && !data.generated_at && <p className="text-sm text-muted-foreground">저장된 사이트 점검 결과가 없습니다.</p>}
      {data?.generated_at && <>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {metrics.map(([label, value]) => <Card key={label} className="gap-1 py-3"><CardHeader className="pb-0"><CardTitle className="text-xs text-muted-foreground">{label}</CardTitle></CardHeader><CardContent className="text-2xl font-semibold tabular-nums">{value}</CardContent></Card>)}
        </div>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">사이트별 관찰 결과</CardTitle>
            <p className="text-xs text-muted-foreground">시작: {date(data.generated_at)} KST{data.completed_at && ` · 완료: ${date(data.completed_at)} KST`}</p>
            <p className="text-xs text-muted-foreground">화면은 60초마다 저장 결과를 다시 읽습니다. 대상 사이트 재점검은 예약 수집기가 수행합니다.</p>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead><tr className="border-b text-muted-foreground">{["사이트", "관찰 상태", "HTTP", "TLS", "인증서 만료 KST", "소요 시간", "보안 헤더", "점검 시각 KST"].map(h => <th scope="col" className="whitespace-nowrap p-2 font-medium" key={h}>{h}</th>)}</tr></thead>
                <tbody>{sites.map(s => <tr key={s.host} className="border-b last:border-0">
                  <th scope="row" className="p-2 font-normal"><div className="font-medium">{s.name}</div><div className="text-muted-foreground">{s.host}</div></th>
                  <td className="p-2"><span className={hasHTTP(s) && s.http_status! < 400 ? "text-emerald-700 dark:text-emerald-400" : "text-amber-700 dark:text-amber-400"}>{resultLabel(s)}</span>{s.error_stage && <div className="text-muted-foreground">{stages[s.error_stage] ?? s.error_stage}{s.error_category && ` · ${reasons[s.error_category] ?? "수집 오류"}`}</div>}</td>
                  <td className="p-2 tabular-nums"><div>{s.http_status ?? "—"}</div><div className="text-muted-foreground">{s.method ?? ""}</div></td>
                  <td className="whitespace-nowrap p-2">{s.tls_verified === true ? "검증 성공" : s.tls_verified === false || s.status === "tls_verification_failed" ? "검증 실패" : "미확인"}<div className="text-muted-foreground">{s.tls_version}</div></td>
                  <td className="whitespace-nowrap p-2">{date(s.certificate_not_after)}</td>
                  <td className="whitespace-nowrap p-2">{s.latency_ms === undefined ? "—" : `${s.latency_ms} ms`}</td>
                  <td className="p-2">{s.headers_present ? <div className="flex flex-wrap gap-1">{headers.map(([key, label]) => <span key={key} className="whitespace-nowrap rounded border px-1.5 py-0.5">{label}: {s.headers_present?.[key] ? "있음" : "없음"}</span>)}</div> : "미관찰"}</td>
                  <td className="whitespace-nowrap p-2">{date(s.observed_at)}</td>
                </tr>)}</tbody>
              </table>
            </div>
            <p className="mt-3 text-xs text-muted-foreground">HTTP 2xx·3xx는 통신 응답 분류입니다. 로그인·업무 기능과 취약점 조치 완료를 검증한 결과가 아닙니다. 보안 헤더는 관찰한 응답에 한정되며, 리디렉션·오류 페이지는 실제 업무 화면과 다를 수 있습니다.</p>
            <details className="mt-4 text-xs">
              <summary className="cursor-pointer font-medium">최근 점검 이력 {data.history.length}회</summary>
              {data.history.length ? <div className="mt-2 overflow-x-auto"><table className="w-full text-left">
                <thead><tr className="border-b text-muted-foreground">{["수집 시작 KST", "방식", "HTTP 응답", "2xx·3xx", "실패·미관찰"].map(h => <th key={h} className="whitespace-nowrap p-2 font-medium" scope="col">{h}</th>)}</tr></thead>
                <tbody>{data.history.slice().reverse().map((h, i) => <tr key={`${h.observed_at}-${i}`} className="border-b last:border-0"><td className="whitespace-nowrap p-2">{date(h.observed_at)}</td><td className="p-2">{h.method ?? "—"}</td><td className="p-2 tabular-nums">{h.observed}/{h.total}</td><td className="p-2 tabular-nums">{h.http_ok ?? "—"}</td><td className="p-2 tabular-nums">{h.total - h.observed}</td></tr>)}</tbody>
              </table></div> : <p className="mt-2 text-muted-foreground">저장된 점검 이력이 없습니다.</p>}
            </details>
          </CardContent>
        </Card>
      </>}
    </section>
  );
}
