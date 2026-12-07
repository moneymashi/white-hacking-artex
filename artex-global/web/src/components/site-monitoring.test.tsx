import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SiteMonitoring } from "./site-monitoring";
import { http } from "@/lib/api";

vi.mock("@/lib/api", () => ({ http: vi.fn() }));
afterEach(() => { cleanup(); vi.resetAllMocks(); });

describe("SiteMonitoring", () => {
  it("shows a failed observation without inventing HTTP or header values", async () => {
    vi.mocked(http).mockResolvedValue({ generated_at: new Date().toISOString(), source: "test", history: [],
      sites: [{host: "www.kblife.co.kr", name: "PC", status: "connection_failed", observed_at: new Date().toISOString(), error_stage: "tcp_or_tls"}] });
    render(<SiteMonitoring />);
    expect(await screen.findByText("TCP 연결·TLS 단계")).toBeInTheDocument();
    expect(screen.getByText("연결 실패")).toBeInTheDocument();
    expect(screen.getByText("미확인")).toBeInTheDocument();
    expect(screen.queryByText("검증 성공")).not.toBeInTheDocument();
    expect(http).toHaveBeenCalledWith("/site-monitoring", expect.objectContaining({signal: expect.any(AbortSignal)}));
  });
  it("marks old observations stale", async () => {
    vi.mocked(http).mockResolvedValue({generated_at:"2020-01-01T00:00:00Z",source:"test",sites:[],history:[]});
    render(<SiteMonitoring />);
    expect(await screen.findByText(/26시간 이상/)).toBeInTheDocument();
  });
  it("shows fetch errors instead of an empty success", async () => {
    vi.mocked(http).mockRejectedValue(new Error("offline"));
    render(<SiteMonitoring />);
    expect(await screen.findByRole("alert")).toHaveTextContent("불러오지 못했습니다");
  });
  it("distinguishes error HTTP responses, TLS failures and missing schedule", async () => {
    vi.mocked(http).mockResolvedValue({ generated_at: new Date().toISOString(), source: "test", history: [],
      sites: [{host:"www.kblife.co.kr",name:"PC",status:"observed",http_status:403,tls_verified:true},
              {host:"m.kblife.co.kr",name:"Mobile",status:"observed",http_status:500,tls_verified:true},
              {host:"id.kblife.co.kr",name:"ID",status:"connection_failed",tls_verified:false}] });
    render(<SiteMonitoring />);
    expect(await screen.findByText("접근 거부 응답")).toBeInTheDocument();
    expect(screen.getByText("서버 오류 응답")).toBeInTheDocument();
    expect(screen.getByText("검증 실패")).toBeInTheDocument();
    expect(screen.getByText("자동 수집 상태 확인 필요")).toBeInTheDocument();
    expect(screen.getByText("저장된 점검 이력이 없습니다.")).toBeInTheDocument();
  });
  it("shows a fresh collector heartbeat and readable history", async () => {
    vi.mocked(http).mockResolvedValue({generated_at:new Date().toISOString(),source:"test",sites:[],
      collector:{enabled:true,heartbeat_at:new Date().toISOString(),next_run:"2026-12-06T07:00:00+09:00"},
      history:[{observed_at:new Date().toISOString(),observed:8,total:8,http_ok:8,method:"HEAD"}]});
    render(<SiteMonitoring />);
    expect(await screen.findByText("자동 수집 정상 · 매일 07:00 KST")).toBeInTheDocument();
    expect(screen.getByText("8/8")).toBeInTheDocument();
    expect(screen.getByText("HEAD")).toBeInTheDocument();
  });
});
