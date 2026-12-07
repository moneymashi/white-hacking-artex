import "@testing-library/jest-dom/vitest";
import {cleanup,render,screen} from "@testing-library/react";
import {afterEach,expect,it,vi} from "vitest";
import {AssessmentEvidence} from "./assessment-evidence";
import {http} from "@/lib/api";
vi.mock("@/lib/api",()=>({http:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks()});
it("keeps WAF, diagnostic capture and authenticated testing distinct from an HTTP 200",async()=>{
 vi.mocked(http).mockResolvedValue({status:"complete",date:"20261206",run_id:"20261206T010000-1234abcd",completed_at:new Date().toISOString(),capture_counts:{target_browser_viewports:0,local_diagnostic_pngs:1},sites:[{host:"www.kblife.co.kr",name:"PC",network:{http_status:200,tls_valid:true},browser:{render_status:"access_policy_page",screenshot:"screenshot.png",screenshot_kind:"local_diagnostic_not_target_page",requests_blocked:4,console_errors:2},traffic_ids:["real-id"]}]});
 render(<AssessmentEvidence/>);
 expect(await screen.findByText("접근 정책 차단 화면")).toBeInTheDocument();
 expect(screen.getByText("대상 브라우저 화면 0건 · 로컬 오류 진단 화면 1건")).toBeInTheDocument();
 expect(screen.getByRole("link",{name:"로컬 오류 화면"})).toHaveAttribute("href",expect.stringContaining("run=20261206T010000-1234abcd"));
 expect(screen.getByText(/시험 계정과 정상 대조 자료가 필요/)).toBeInTheDocument();
 expect(screen.queryByText("취약점 없음")).not.toBeInTheDocument();
});
it("shows an evidence load error without inventing empty success",async()=>{
 vi.mocked(http).mockRejectedValue(new Error("integrity"));render(<AssessmentEvidence/>);
 expect(await screen.findByRole("alert")).toHaveTextContent("증적을 불러오지 못했습니다");
 expect(screen.queryByText("대상별 종료 결과 저장 완료")).not.toBeInTheDocument();
});
it("retains observed application errors and HTTP downgrade observations",async()=>{
 vi.mocked(http).mockResolvedValue({status:"complete",date:"20261206",run_id:"20261206T010000-1234abcd",completed_at:new Date().toISOString(),security_observations:[{host:"m.kblife.co.kr",code:"HTTPS_TO_HTTP_LOCATION",http_status:302,redirect_target:"http://www.kblife.co.kr/"}],sites:[{host:"omobile.kblife.co.kr",name:"Mobile",network:{http_status:200,tls_valid:true},browser:{render_status:"application_error_page"},traffic_ids:[]}]});render(<AssessmentEvidence/>);
 expect(await screen.findByText("서비스 오류 안내 화면")).toBeInTheDocument();expect(screen.getByText(/HTTPS 302 응답이/)).toHaveTextContent("정보 전송·유출 여부는 검사하지 않았습니다");
});
