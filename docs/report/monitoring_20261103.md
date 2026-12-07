# KB라이프 사이트 점검 결과

2026-11-03 22:59:39~23:00:16 KST에 지정 외부 8개 호스트를 HTTPS 443으로 점검했다. 로그인과 상태 변경 없이 공개 페이지 GET만 시도했으며, HTTP 응답은 확보하지 못했다.

| 대상 | 결과 | 실패 단계 |
| --- | --- | --- |
| www.kblife.co.kr | 연결 실패 | TCP 연결 또는 TLS |
| m.kblife.co.kr | 연결 실패 | TCP 연결 또는 TLS |
| omobile.kblife.co.kr | 연결 실패 | TCP 연결 또는 TLS |
| id.kblife.co.kr | 연결 실패 | TCP 연결 또는 TLS |
| www.sfa.kblife.co.kr | DNS 조회 실패 | DNS |
| www.kbgoldenlife.co.kr | 연결 실패 | TCP 연결 또는 TLS |
| m.kbgoldenlife.co.kr | 연결 실패 | TCP 연결 또는 TLS |
| sfa-ftr.kblife.co.kr | 연결 실패 | TCP 연결 또는 TLS |

이 실행 환경에서 수집이 실패했다. 사이트 자체 장애, 국가 제한, 방화벽 차단 중 어느 원인인지는 이 결과만으로 확정할 수 없다. TLS 인증서·HTTP 상태·보안 헤더·쿠키·HTML 정책과 과거 취약점의 수정 여부는 미확인이다. 신규 취약점을 등록하지 않았다.

근거: `live_assessment_20261103T225939.jsonl`. 대시보드의 사이트 모니터링 영역은 이 자료를 정규화한 저장 결과를 표시한다. 다음 단계는 점검 서버의 승인된 출발지와 대상 접근 정책, `www.sfa.kblife.co.kr`의 현재 DNS/대상명을 확인한 뒤 동일 범위로 다시 점검하는 것이다.
