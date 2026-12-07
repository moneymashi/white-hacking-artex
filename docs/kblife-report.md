# KB라이프생명 2026 전자금융기반시설 모의해킹 결과 정리 (웹 / 모바일)

> 원문: SK쉴더스 작성 결과보고서 v1.0 (2026-07-31)
> - 2026년 KB라이프 ISMS 최초심사 인증 컨설팅_웹(WEB)_결과보고서_v1.0.docx
> - 2026년 KB라이프 ISMS 최초심사 인증 컨설팅_모바일(MOBILE)_결과보고서_v1.0.docx
> 본 문서는 원문 내용을 요약한 것이며, 테스트 계정/고객 식별값(고객ID, 직원번호, 성명 등)은 의도적으로 제외함.

---

## 1. 수행 개요

| 구분 | 웹(WEB) | 모바일(MOBILE) |
| --- | --- | --- |
| 수행기간 | 2026.07.06 ~ 2026.08.07 (5주, 09:00~18:00) | 2026.07.06 ~ 2026.08.07 (5주, 09:00~18:00) |
| 수행기관 | SK쉴더스 | SK쉴더스 |
| 진단기준 | 전자금융기반시설 보안 취약점 평가기준(2026-01호) | 전자금융기반시설 보안 취약점 평가기준(2026-01호) |
| 진단항목 수 | 48개 (WEB-FIN / WEB-SER) | 56개 (MOB-FIN / MOB-SER) |
| 대상 수 | 웹 서비스 9개 | 앱 서비스 4개 (AOS 2, iOS 2) |
| 발견 취약점 | 16건 | 16건 (Android, iOS 각각 산출, 고유 항목 8건) |
| 주요 도구 | BurpSuite, Wireshark, nmap | BurpSuite, Wireshark, Python, Notepad++, apktool, dex2jar, jd-gui, IDA |

---

## 2. 대상 사이트

### 2.1 웹(WEB) - 9개

| No | 구분 | 대상명 | URL | 비고 | 발견 건수 |
| --- | --- | --- | --- | --- | --- |
| 1 | 외부 | 홈페이지/사이버센터(PC) | www.kblife.co.kr |  | 2 |
| 2 | 외부 | 홈페이지/모바일센터 | m.kblife.co.kr |  | 3 |
| 3 | 외부 | 옴니청약 | omobile.kblife.co.kr |  | 2 |
| 4 | 외부 | 본인인증 | id.kblife.co.kr |  | 1 |
| 5 | 외부 | LAS(PC) | www.sfa.kblife.co.kr | 원문 대상표는 `.fo.kr`로 표기 | 2 |
| 6 | 외부 | 골든라이프(PC) | www.kbgoldenlife.co.kr |  | 0 |
| 7 | 외부 | 골든라이프(MO) | m.kbgoldenlife.co.kr |  | 1 |
| 8 | 내부 | 홈페이지 통합관리자 | tadmin.kblife.co.kr | 개발망 | 4 |
| 9 | 내부 | 골든라이프 관리자 | goldenadm-dev1.kblife.co.kr | 개발망 | 1 |
|  |  | 합계 |  |  | 16 |

### 2.2 모바일(MOBILE) - 4개

| No | OS | 대상명 | URL | 발견 건수 |
| --- | --- | --- | --- | --- |
| 1 | AOS | 모바일센터 앱 | m.kblife.co.kr | 3 |
| 2 | iOS | 모바일센터 앱 | m.kblife.co.kr | 3 |
| 3 | AOS | LAS(태블릿용 SFA) | sfa-ftr.kblife.co.kr | 5 |
| 4 | iOS | LAS(태블릿용 SFA) | sfa-ftr.kblife.co.kr | 5 |
|  |  | 합계 |  | 16 |

---

## 3. 취약점 유형별 집계

### 3.1 웹(WEB)

| 취약점 유형 | 취약점ID | 위험도 | 건수 |
| --- | --- | --- | --- |
| 단말기 브라우저 영역 내에서의 중요정보 노출 방지 | WEB-SER-024 | 5 | 7 |
| 부적절한 이용자 인가 | WEB-SER-003 | 5 | 4 |
| 크로스 사이트 스크립팅(XSS) | WEB-SER-041 | 4 | 4 |
| 시스템 운영정보 노출 방지 | WEB-SER-031 | 4 | 1 |
| 합계 |  |  | 16 |

### 3.2 모바일(MOBILE) - Android, iOS 각각 산출

| 취약점 유형 | 취약점ID | 위험도 | 건수 |
| --- | --- | --- | --- |
| 불충분한 이용자 인증 | MOB-SER-019 | 4 | 4 |
| 화면 내 중요정보 평문노출 방지 | MOB-SER-020 | 5 | 4 |
| 시스템 운영정보 노출 여부 | MOB-SER-031 | 4 | 4 |
| 부적절한 이용자 인가 | MOB-SER-003 | 5 | 2 |
| 이용자 인증정보 재사용 방지 | MOB-SER-004 | 5 | 2 |
| 합계 |  |  | 16 |

---

## 4. 사이트별 검토내용 및 보완사항 - 웹(WEB)

### 4.1 홈페이지/사이버센터(PC) - www.kblife.co.kr

| No | 진단항목 | 위험도 | 검토내용 | 발생위치 | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| W-1 | 단말기 브라우저 영역 내 중요정보 노출 | 5 | 계약내용 조회 시 JS 응답 변조로 화면상 마스킹된 주민등록번호 평문 확인 가능. 부적절한 이용자 인가와 연계 시 타인 주민등록번호 확인 가능 | /res/pc/js/insurance-contract/contractInquireDetail.js | 주민등록번호 등 중요정보는 클라이언트로 전달하지 않고 서버측 처리(서버측 마스킹) 후 결과만 전달 |
| W-2 | XSS | 4 | 보험계약증명서 미리보기(출력) 시 파라미터에 스크립트 삽입 및 실행 가능 | /oz/ePageSaferViewer.do | JS 특수문자 제거 또는 HTML Entity 치환 로직 구현 |

### 4.2 홈페이지/모바일센터 - m.kblife.co.kr

| No | 진단항목 | 위험도 | 검토내용 | 발생위치 | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| W-3 | 단말기 브라우저 영역 내 중요정보 노출 (1) | 5 | 계약내용 조회 시 화면에 표출되지 않는 주민등록번호 평문 확인 가능 | /m/insurance-contract/inquireContractDetail1_new.do (ownerRsdn) | 중요정보 클라이언트 미전달, 서버측 처리 |
| W-4 | 단말기 브라우저 영역 내 중요정보 노출 (2) | 5 | KB금융그룹 서비스 &gt; 자산조회 접근 시 응답 패킷에 CI 평문 노출, 이후 세션객체 응답에도 CI 노출 | /custmer-common/API/searchPartyCiValue.do (ciNo), /com/getSessionObject.do (ci) | CI 응답 제거, 세션객체 응답 필드 최소화 |
| W-5 | XSS | 4 | 보험계약증명서 미리보기(출력) 시 스크립트 삽입 및 실행 가능 | /mobile-view/movileViewer.do (ozNm) | JS 특수문자 제거 또는 HTML Entity 치환 |

### 4.3 옴니청약 - omobile.kblife.co.kr

| No | 진단항목 | 위험도 | 검토내용 | 발생위치 | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| W-6 | 단말기 브라우저 영역 내 중요정보 노출 | 5 | 모바일 청약 '고객 정보동의' 단계 응답 패킷에 운전면허번호 평문 노출 | /omni/service/OMN0002 (licenseNumber) | 중요정보 클라이언트 미전달, 서버측 처리 |
| W-7 | 부적절한 이용자 인가 | 5 | 고객ID 파라미터(customerId) 변조 시 타 고객 정보 조회 가능 | /omni/service/OMN0002 (publishNumber) | 타 고객 ID 요청 차단을 위한 파라미터 유효성(소유자) 검증 |

### 4.4 본인인증 - id.kblife.co.kr

| No | 진단항목 | 위험도 | 검토내용 | 발생위치 | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| W-8 | 단말기 브라우저 영역 내 중요정보 노출 | 5 | 보안키패드 입력값(주민등록번호 뒷자리)이 common.js 내 복호화 함수와 응답 암호문/직원코드를 이용해 클라이언트에서 복호화 가능 | /SysMicro/common/common/getVirtualPadDecrypt.cmd (decryptWord2, agentNo) | 복호화 로직의 클라이언트 노출 제거, 서버측 복호화 및 결과만 전달 |

### 4.5 LAS(PC) - www.sfa.kblife.co.kr

| No | 진단항목 | 위험도 | 검토내용 | 발생위치 | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| W-9 | 단말기 브라우저 영역 내 중요정보 노출 | 5 | 고객등록/검색 &gt; 신청서 발행 시 응답 패킷에 중요정보 평문 노출 (요약표/Step: 주민등록번호, 점검내용: 운전면허번호로 원문 상이) | /cbh-bip/gateway-backend/cbh-cmn/cmn/common/retrieve-prsp-cust-info (custIdntfcNo) | 중요정보 클라이언트 미전달, 서버측 처리 |
| W-10 | 부적절한 이용자 인가 | 5 | 전자/모바일 옴니진행현황 조회 시 FP ID 파라미터 변조로 타 FP 진행현황 조회 가능 | /act/mo (__REQ_JSON_OBJECT, iFpIdSel) | 세션의 FP ID 기준 서버측 권한 검증, 타 FP ID 요청 차단 |

### 4.6 골든라이프(PC) - www.kbgoldenlife.co.kr

- 기간 내 도출된 취약점 없음

### 4.7 골든라이프(MO) - m.kbgoldenlife.co.kr

| No | 진단항목 | 위험도 | 검토내용 | 발생위치 | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| W-11 | 시스템 운영정보 노출 방지 | 4 | 프런트 번들 JS 내 개발/검증 서버 정보 확인 가능 | /assets/entries/src_pages_index.DShsalgl.js | 운영 배포 빌드에서 개발/검증 서버 정보 제거(환경별 빌드 분리) |

### 4.8 홈페이지 통합관리자 - tadmin.kblife.co.kr (개발망)

| No | 진단항목 | 위험도 | 검토내용 | 발생위치 | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| W-12 | 단말기 브라우저 영역 내 중요정보 노출 | 5 | 채용관리 &gt; 채용상담 목록 조회 시 응답 패킷에 CI 평문 노출 | /counselling/list.do (ciNo) | CI 응답 제거, 서버측 처리 |
| W-13 | 부적절한 이용자 인가 | 5 | 주석 처리된 버튼 복원만으로 권한 없는 통합관리자 등록/상세/수정/삭제 가능 | /uss/umt/EgovMberInsert.do, EgovMberSelectUpdtView.do, EgovMberSelectUpdt.do, EgovMberDelete.do | 화면(버튼 숨김) 통제가 아닌 서버측 기능 권한 검증 적용 |
| W-14 | XSS (1) | 4 | 공지사항 수정 시 첨부파일명 파라미터에 스크립트 삽입, 재열람 시 실행(저장형) | /blbd/updateBlbd.do (board-notice0) | 입력/출력 시 HTML Entity 치환, 파일명 검증 |
| W-15 | XSS (2) | 4 | 통합관리자 등록 시 중복아이디 검색 파라미터에 스크립트 삽입 및 실행 | /uss/umt/EgobldDpltCnfirm.do (checkId) | 입력값 검증 및 HTML Entity 치환 |

### 4.9 골든라이프 관리자 - goldenadm-dev1.kblife.co.kr (개발망)

| No | 진단항목 | 위험도 | 검토내용 | 발생위치 | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| W-16 | 부적절한 이용자 인가 | 5 | '완료' 처리된 상담 건을 주석 버튼 복원 및 답변 파라미터 변조로 수정 가능(오류 응답에도 실제 반영됨) | /gateway-backend/chn-sla/consult/saveConsultDetail (cnslAnsContn) | 상담 상태(완료) 기준 서버측 수정 차단 검증 |

---

## 5. 사이트별 검토내용 및 보완사항 - 모바일(MOBILE)

### 5.1 모바일센터 앱 - m.kblife.co.kr (AOS / iOS)

| No | 진단항목 | 위험도 | 검토내용 | 발생위치(원문) | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| M-1 | 이용자 인증정보 재사용 방지 | 5 | 바이오 인증(FIDO) 성공 응답을 재사용하여, 잘못된 인증번호의 휴대폰 인증 응답을 fido/login 결과로 치환 시 로그인 및 계약자 메뉴(보험계약자 변경 등) 접근 가능. 휴대폰 인증 시 제한되는 서비스 우회 | /insurance-contract/contractInquireDetail.do (원문 표기: www.kblife.co.kr) | 인증 결과는 서버측에서 판단, nonce/Challenge-Response 및 timestamp 기반 일회성 검증, 인증수단별 세션 권한 구분 |
| M-2 | 화면 내 중요정보 평문노출 방지 (1) | 5 | 계약내용 조회 시 화면에 표출되지 않는 주민등록번호 평문 확인 가능 | /m/insurance-contract/inquireContractDetail1_new.do (ownerRsdn) | 중요정보 클라이언트 미전달, 서버측 처리 |
| M-3 | 화면 내 중요정보 평문노출 방지 (2) | 5 | KB금융그룹 내 자산조회 접근 시 응답 패킷 및 세션객체에 CI 평문 노출 | /custmer-common/API/searchPartyCiValue.do (ciNo), /com/getSessionObject.do (ci) | CI 응답 제거, 세션객체 응답 필드 최소화 |

### 5.2 LAS(태블릿용 SFA) - sfa-ftr.kblife.co.kr (AOS / iOS)

| No | 진단항목 | 위험도 | 검토내용 | 발생위치 | 보완사항 |
| --- | --- | --- | --- | --- | --- |
| M-4 | 부적절한 이용자 인가 | 5 | 설계 보고서 작성 시 URL 내 설계번호 변조로 타 FP 계약자의 설계 내용 조회 가능 | /gateway/chn-sfa/api/plan/detail/{설계번호} | 설계번호-담당 FP 소유관계 서버측 검증 |
| M-5 | 불충분한 이용자 인증 (1) | 4 | 로그인 시 직원번호(empno) 파라미터 변조 및 메뉴 응답(RSLT_DATA) 조작으로 타 직원 권한 로그인 및 해당 직원 고객 정보 조회 가능 | /gateway/chn-stc/login-passwd-temp (empno), /gateway/chn-stc/agent-menu/get-app-agent-menu (RSLT_DATA) | 인증 주체를 서버 세션 기준으로 확정, 메뉴/권한은 서버에서 산출 및 검증 |
| M-6 | 불충분한 이용자 인증 (2) | 4 | 존재하지 않는 운전면허번호로 실명인증 시도 후 응답 status(500 -&gt; 200) 변조로 인증 완료 및 다음 단계 진행 가능 | /gateway/chn-sfa/api/identify/chkIndentifyCard (status) | 실명인증 결과를 서버에서 보관/검증하고 다음 단계 진입 시 서버측 플로우 통제 |
| M-7 | 시스템 운영정보 노출 여부 (1) | 4 | 번들 JS 소스코드 내 개발망 URL 확인 가능 | /bundel.4b600fffdeeffe160aef4.js | 운영 배포 시 개발 환경 정보 제거 |
| M-8 | 시스템 운영정보 노출 여부 (2) | 4 | 활동내역 수정 시 DB(SQL) 에러 메시지 노출 | /gateway/chn-sfa/api/activity/update/{활동ID} | 예외처리 추가, 공통 에러 응답 적용(상세 에러 미전달) |

---

## 6. 공통 보완 방향 (원문 보안대책 요약)

| 취약점 유형 | 해당 건 | 핵심 보완 방향 |
| --- | --- | --- |
| 부적절한 이용자 인가 | W-7, W-10, W-13, W-16, M-4 | 페이지/기능별 권한 매트릭스 작성 및 전 페이지 서버측 권한 체크, 히든필드/파라미터 값을 그대로 신뢰하지 않고 DB 재조회 또는 검증, 민감 데이터 접근 시 재인증 |
| 중요정보 노출 (브라우저/화면) | W-1, W-3, W-4, W-6, W-8, W-9, W-12, M-2, M-3 | 서버측 마스킹(클라이언트 마스킹 금지), 화면에 필요한 데이터만 전송, 비식별화(삭제/범주화/마스킹) |
| XSS | W-2, W-5, W-14, W-15 | `&lt; &gt; ' " ( ) /` 전체 HTML Entity 치환, 게시판 허용 태그는 White List 복구(이벤트 핸들러 제외), DOM XSS 클라이언트 검증, XSS 라이브러리(OWASP ESAPI, lucy-xss-filter 등), WAF |
| 시스템 운영정보 노출 | W-11, M-7, M-8 | 운영 배포 전 개발 정보/주석 제거, 전체 에러코드 대상 커스텀 에러 페이지, 예외처리 추가, (Apache) ServerTokens Prod / ServerSignature Off |
| 이용자 인증정보 재사용 | M-1 | 가변 nonce 기반 Challenge-Response, TLS, 세션 만료 최소화 및 IP 포함 암호화, timestamp 기반 일회성 검증 |
| 불충분한 이용자 인증 | M-5, M-6 | 인증 처리 Server Side 구현, 단계별 플로우 통제, ACL 관리, 공통 권한 체크 모듈, 재인증 시 다른 factor/channel 사용 |

### 웹/모바일 중복 항목

- m.kblife.co.kr의 주민등록번호 노출(ownerRsdn)과 CI 노출(searchPartyCiValue.do, getSessionObject.do)은 웹 보고서(W-3, W-4)와 모바일 보고서(M-2, M-3)에 동일 발생위치로 중복 기재됨. 조치는 1회로 처리 가능하나, 이행점검 시 양쪽 보고서 항목을 함께 종결 처리해야 함.

---

## 7. 보고서 자체 보완(정정) 필요사항

원문 대조 중 확인된 표기/정합성 이슈로, SK쉴더스에 정정 요청 또는 확인이 필요한 항목임.

### 7.1 웹(WEB) 보고서

| No | 위치 | 내용 | 요청사항 |
| --- | --- | --- | --- |
| 1 | 1.4 수행 대상 | LAS(PC) URL이 `www.sfa.kblife.fo.kr`로 표기(목차는 `.co.kr`) | 도메인 정정 |
| 2 | 3.3.5 LAS(PC) 중요정보 노출 | 점검내용은 '운전면허번호', 요약표 및 Step 2는 '주민등록번호'로 상이 | 노출 정보 종류 확인 및 통일 |
| 3 | 3.3.7 골든라이프(MO) | Step 1이 'KB금융그룹 서비스 &gt; 자산조회 메뉴 접근'으로 기재되어 발생위치(번들 JS 내 서버정보)와 맞지 않음. 조치방법도 중요정보 노출 문구를 그대로 사용 | 재현 절차 및 조치방법 정정 |
| 4 | 3.3.9 골든라이프 관리자 | 발생위치 도메인이 `goldeadm-dev1.kbilfe.co.kr`로 오타. 파라미터명도 표(cnslAnsContn)와 Step(cnslAnwContn) 상이 | 도메인/파라미터명 정정 |
| 5 | 3.3.3 옴니청약 부적절한 이용자 인가 | 발생위치 파라미터는 publishNumber, 재현 Step은 customerId 변조로 상이. Step 3 누락(Step 2 다음 Step 4) | 파라미터 및 Step 번호 정정 |
| 6 | 1.2 수행 일정 | 수행기간이 08.07까지인데 보고서 작성일은 07.31 | 최종본 일자/버전 확인 |
| 7 | 바닥글 | 페이지 표기(예: 21 / 45, 2 / 45) 불일치 | 페이지 필드 갱신 |

### 7.2 모바일(MOBILE) 보고서

| No | 위치 | 내용 | 요청사항 |
| --- | --- | --- | --- |
| 1 | 4.4 화면 내 중요정보 평문노출 여부 | 제목과 달리 취약점ID가 MOB-SER-046, 본문/보안대책이 SSRF 내용으로 기재됨. 해당 항목(MOB-SER-020, 위험도 5)의 점검기준/보안대책 부재 | MOB-SER-020 기준 내용으로 전면 교체 |
| 2 | 3.3.1 이용자 인증정보 재사용 방지 | 발생위치가 `www.kblife.co.kr/insurance-contract/contractInquireDetail.do`로 기재되나, 재현은 m.kblife.co.kr의 /api/user-gate/fido/login, /api/user-gate/nice/login 기준 | 실제 발생 엔드포인트로 정정 |
| 3 | 3.2 수행결과 요약 | 대상명이 'LSA(태블릿용 SFA)'로 오타 | 'LAS'로 정정 |
| 4 | 목차 | 모바일센터 앱과 LAS 모두 '3.3.1'로 번호 중복 | 3.3.2로 정정 |
| 5 | 3.3.1 이용자 인증정보 재사용 방지 | 조치방법이 '서버 사이드 스크립트 구현'의 일반 문구로, 4.2 보안대책(nonce, 일회성 검증)과 연결되지 않음 | 조치방법 구체화 |
| 6 | 3.3.2 불충분한 이용자 인증 (1) | Step 1 계정번호와 Step 3 변조 전 empno 값이 서로 다르게 기재 | 값 확인 및 정정 |
| 7 | 바닥글 | 페이지 표기(예: 3 / 21, 26 / 21) 불일치 | 페이지 필드 갱신 |

---

## 8. 조치 우선순위 제안

| 우선순위 | 대상 | 근거 |
| --- | --- | --- |
| 1 | M-1, M-5, M-6 (인증 우회/재사용) | 인증 자체가 우회되어 타인 권한 획득 또는 실명인증 무력화로 이어짐 |
| 2 | W-7, W-10, M-4, W-1 (타인 정보 조회 + 주민등록번호 노출 연계) | 위험도 5, 고객 개인정보 대량 유출 경로 |
| 3 | W-3, W-4, W-6, W-8, W-9, W-12, M-2, M-3 (중요정보 평문 노출) | 위험도 5, 서버측 마스킹 공통 적용으로 일괄 조치 가능 |
| 4 | W-13, W-16 (관리자 기능 권한 미검증) | 위험도 5, 개발망이나 운영 관리자 화면 동일 구조 여부 확인 필요 |
| 5 | W-2, W-5, W-14, W-15 (XSS) | 위험도 4, 공통 필터/라이브러리 적용 |
| 6 | W-11, M-7, M-8 (운영정보 노출) | 위험도 4, 빌드/배포 및 에러처리 정비 |

> 우선순위는 원문 위험도와 취약점 영향범위를 기준으로 정리한 제안이며, 원문 보고서에 명시된 우선순위는 아님.
