> **보관 문서 — 2026-12-06 운영 중단**
> 아래 샘플 40건은 감사용 원본 보존 후 운영 DB에서 제거되었습니다. 생성 CLI도 비활성화되었습니다. 현행 절차는 `docs/kblife-evidence-operations.md`를 따릅니다. 아래의 이전 등록 명령은 실행하지 않습니다.

# ARTEX 점검 입력 안내와 샘플 40건

취약점 메뉴에는 **미검증 시나리오 20건**, 자산 메뉴에는 **가상 자산 20건**을 등록한다. 실제 KB라이프 사이트에서 발견한 결함이 아니다. 모든 시나리오는 `pending`이고 실제 재현·트래픽 증거는 없다. 샘플의 심각도는 상황이 입증될 때의 예시이며 확인된 취약점 집계에 넣지 않는다.

샘플 그룹은 `[샘플] 보험 서비스 점검 입력 예시`, 데이터 묶음은 `artex-training-20261205`다. 문서용 `example.test`와 `192.0.2.0/24`만 사용하며 외부 자동 점검 대상으로 설정하지 않았다.

## 실제 점검 전에 채울 내용

| 구분 | 필요한 입력 |
| --- | --- |
| 자산 | 자산명·유형, 실제 도메인/IP/URL, 포트·프로토콜, API 메서드·경로·파라미터, 소유 조직·담당자, 운영/시험 환경, 중요도·취급 정보, 버전·SBOM, 인증 방식, 연계 서비스 |
| 범위·실행 조건 | 승인된 호스트·경로·메서드, 제외 대상, 시간대, 요청량·동시성·재시도 상한, 테스트 계정 A/B·역할표·합성 객체, 중단·복구 연락처 |
| 취약점 후보 | 제목·분류, 연결 자산, 가정 심각도와 영향 조건, 사전조건, 검증 목표·정상 대조·거절 대조, 재현 시각·배포 버전, 실제 관찰 증거·트래픽 ID, 보완·완료 기준·담당자·재점검 결과 |
| 트래픽 | 연결 작업·자산, 요청 시각·메서드·정규화 URL, 마스킹한 헤더와 합성 본문, 응답 코드·소요 시간·필요한 응답 증거, 정상/거절 대조 여부·추적 ID |

취약점 상태는 후보 등록 → 검토 중 → 재현 증거가 확보된 경우에만 확인됨 → 보완·재검증 순서로 관리한다. 200 응답·보안 헤더 부재·공개 취약 버전 일치만으로 확인됨 처리하지 않는다.

## 트래픽이 표시되려면

트래픽은 목록에 제목을 입력하는 방식이 아니라 실제 승인된 시험 요청을 ARTEX 기록 프록시로 통과시켜 수집한다. 현재 프록시는 서버의 `127.0.0.1:8788`에 게시된다. ARTEX 작업 도구의 프록시 경로 또는 별도의 시험 브라우저를 연결하고, HTTPS를 기록할 시험 환경에는 프록시 CA를 올바르게 신뢰하도록 구성해야 한다. 실제 고객 쿠키·토큰·응답 개인정보를 보고서나 샘플에 넣지 않는다.

사이트 모니터링 수집기는 별도 메타데이터 수집 경로이므로 그 8개 HEAD 결과가 ARTEX 작업 트래픽으로 자동 등록되지는 않는다. 이번 요청에서는 가상 트래픽을 실측처럼 만들거나 자동 점검 작업을 실행하지 않았다. 실제 통합 시험에는 접근 가능한 시험 환경과 위 범위·계정·자료가 필요하다.

## 등록할 가상 자산 20건

| ID | 유형 | 이름 | 예시 식별값 |
| --- | --- | --- | --- |
| A01 | root_domain | [샘플] 예시 보험 서비스 루트 | `example.test` |
| A02 | subdomain | [샘플] 고객 포털 | `portal.kblife.example.test` |
| A03 | subdomain | [샘플] 모바일 웹 | `m.kblife.example.test` |
| A04 | subdomain | [샘플] 고객 업무 API | `api.kblife.example.test` |
| A05 | subdomain | [샘플] 인증·세션 | `id.kblife.example.test` |
| A06 | subdomain | [샘플] 관리자 콘솔 | `admin.kblife.example.test` |
| A07 | ip | [샘플] 예시 웹 프런트 호스트 | `192.0.2.10` |
| A08 | ip | [샘플] 예시 API 호스트 | `192.0.2.20` |
| A09 | app | [샘플] Android 고객 앱 | `org.example.kblife.training.android` |
| A10 | app | [샘플] iOS 고객 앱 | `org.example.kblife.training.ios` |
| A11 | service | [샘플] 고객 포털 HTTPS | `https://portal.kblife.example.test/` |
| A12 | service | [샘플] 모바일 웹 HTTPS | `https://m.kblife.example.test/` |
| A13 | service | [샘플] 고객 업무 API HTTPS | `https://api.kblife.example.test/` |
| A14 | service | [샘플] 인증 서비스 HTTPS | `https://id.kblife.example.test/` |
| A15 | endpoint | [샘플] 계약 단건 조회 | `https://api.kblife.example.test/v1/contracts/{contract_id}` |
| A16 | endpoint | [샘플] 청구 단건 조회 | `https://api.kblife.example.test/v1/claims/{claim_id}` |
| A17 | endpoint | [샘플] 고객 프로필 변경 | `https://api.kblife.example.test/v1/profile` |
| A18 | endpoint | [샘플] 시험 세션 발급 | `https://id.kblife.example.test/v1/sessions` |
| A19 | endpoint | [샘플] 증빙 첨부 | `https://api.kblife.example.test/v1/attachments` |
| A20 | endpoint | [샘플] 증빙 다운로드 | `https://api.kblife.example.test/v1/files/{file_id}` |

각 자산의 `extra`에는 담당 조직 예시·환경·업무 목적·중요도·합성 데이터 정책·실제 실행 전 필수 입력이 있다. 서비스의 실제 응답 코드·기술 버전·개방 포트는 관찰하지 않았으므로 채워 넣지 않았다.

## 등록할 미검증 취약점 시나리오 20건

| ID | 제목 | 가정 심각도 | 연결 자산 | 완료 기준 |
| --- | --- | --- | --- | --- |
| V01 | [샘플·미검증] V01 타 고객 계약 조회 권한 누락 | high | A15, A13 | 자기 계약 정상 조회와 타인 계약 거절 모두 통과 |
| V02 | [샘플·미검증] V02 일반 계정의 관리자 기능 접근 | high | A06, A13 | 역할별 허용·거절 대조 시험 통과 |
| V03 | [샘플·미검증] V03 추가 인증 단계 검증 누락 | high | A14, A18 | 단계 생략·만료·재사용 거절, 정상 인증 성공 |
| V04 | [샘플·미검증] V04 프로필의 수정 금지 속성 변경 | high | A17 | 금지 속성 변경 0건, 허용 필드 변경 정상 |
| V05 | [샘플·미검증] V05 중요 업무 중복 처리 통제 누락 | high | A16, A13 | 같은 요청의 업무 효과 1회, 필수 승인 생략 불가 |
| V06 | [샘플·미검증] V06 조회·내보내기 자원 제한 부족 | medium | A13 | 한도 초과 통제 응답과 정상 요청 처리 모두 확인 |
| V07 | [샘플·미검증] V07 원격 자료 목적지 검증 누락 | high | A13 | 승인한 모의 목적지만 연결, 그 외 모두 거절 |
| V08 | [샘플·미검증] V08 폐기 API·배포 목록 불일치 | medium | A13, A01 | 승인 목록과 활성 경로 일치 및 예외 만료일 기록 |
| V09 | [샘플·미검증] V09 검색 입력과 질의 구조 혼합 | high | A13 | 예상 결과 외 조회·질의 구조 변화 없음 |
| V10 | [샘플·미검증] V10 고객 메모 출력 인코딩 누락 | medium | A11, A12 | 저장·조회 경로 모두 비실행 문자열로 표시 |
| V11 | [샘플·미검증] V11 정보 변경 CSRF 방어 누락 | medium | A17, A11 | 정상 변경 성공, 외부 출처 변경 거절 |
| V12 | [샘플·미검증] V12 세션 쿠키 보호 속성 누락 | medium | A14, A18 | 로그인·갱신·로그아웃 전 과정 정책 준수 |
| V13 | [샘플·미검증] V13 로그아웃 후 세션 재사용 | high | A18, A14 | 회수 범위의 기존 인증 수단 무효, 새 로그인 정상 |
| V14 | [샘플·미검증] V14 TLS·인증서 수명 관리 누락 | medium | A11, A12, A14 | 유효 인증서 검증 성공, 금지 구성 거절 |
| V15 | [샘플·미검증] V15 콘텐츠·프레임 보안 정책 검토 | medium | A11, A12 | 정상 화면 유지와 모의 비허용 자원 차단 확인 |
| V16 | [샘플·미검증] V16 CORS 허용 출처 범위 과다 | high | A13, A17 | 임의 출처 반사 없음, 허용·거절 대조 성공 |
| V17 | [샘플·미검증] V17 첨부 파일 형식·저장 검증 부족 | high | A19 | 비허용 파일과 무권한 다운로드 거절 |
| V18 | [샘플·미검증] V18 다운로드 저장소 경계 검증 누락 | high | A20 | 경계 밖 접근 거절, 권한 있는 정상 다운로드 성공 |
| V19 | [샘플·미검증] V19 오류 응답·로그의 민감정보 | medium | A13, A17 | 외부 오류에 추적 ID만 제공, 민감 표식 노출 0건 |
| V20 | [샘플·미검증] V20 의존성·지원 종료 관리 누락 | medium | A09, A10, A13 | 영향 평가와 재빌드·기능 대조 증거 완비 |

각 항목의 상세 보고서에는 사전조건·검증 목표·정상 대조·수집할 증거·보완책·완료 기준·공개 참고 링크를 기재했다. 보고서의 미수집 증거를 실제 트래픽으로 교체하고 담당자가 검토하기 전에는 확인됨 상태로 올리지 않는다.

## 자료와 등록 방식

- 원본 카탈로그: `config/artex-sample-catalog.json` (40개 항목과 출처, 전체 보고서)
- 검증·SQL 생성: `python scripts/artex_sample_catalog.py --sql .local-state/deployment/import-sample-catalog.sql`
- 생성한 SQL은 로컬 Artex PostgreSQL에서 트랜잭션으로 등록한다. 같은 묶음을 다시 실행해도 중복을 만들지 않는다. 기존 실제 자료는 수정하지 않는다.
- 공개 표준과 교육 예시의 개념을 보험 업무의 합성 시나리오로 새로 작성했다. 외부 사례의 발견 사실·개인정보·재현 증거를 복제한 자료가 아니다.

## 공개 참고 자료

- [OWASP WSTG v4.2](https://wstg.owasp.org/v4.2/4-Web_Application_Security_Testing/)
- [OWASP API Security Top 10 2023](https://api-security.owasp.org/editions/2023/en/0x11-t10/)
- [OWASP Juice Shop 공개 교육 사례](https://owasp.org/projects/juice-shop)
- [NIST SP 1800-5 IT Asset Management](https://csrc.nist.gov/pubs/sp/1800/5/final)
- [RFC 2606: 시험용 도메인](https://www.rfc-editor.org/info/rfc2606/)
- [RFC 5737: 문서용 IPv4](https://www.rfc-editor.org/info/rfc5737/)
