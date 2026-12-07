# 일일 보고서 메일 발송

2026-10-20 00:59 KST에 서버 예약 서비스에서 실제 발송을 확인했다. 받은 메일의 수신자·제목·본문 전체가 보고서 원문과 일치했으며, 같은 보고서를 다시 호출하면 `already_sent`로 중복을 차단했다. 서버 Gmail OAuth 인증과 갱신 토큰 교환도 정상이다.

현재 Google 앱은 사용자가 확인한 **Testing** 상태다. 장기 무인 운영을 완료하려면 브랜딩의 홈페이지·개인정보처리방침 URL을 채우고 `In production`으로 전환한 뒤 서버에서 다시 동의 절차를 진행한다. 현재 토큰으로 발송은 가능하지만 Testing에서 발급한 갱신 토큰에는 7일 제한이 있다. [Google 공식 설명](https://support.google.com/cloud/answer/15549945)

| 항목 | 적용값 |
| --- | --- |
| 보내는 계정 / 받는 주소 | `moneymashi@gmail.com` |
| 제목 | `[KBL-Artex] 취약점 매일배치 결과보고서` |
| 본문 | `docs/report/report_YYYYMMDD.md`의 UTF-8 원문 전체 |
| 실행 시점 | 매일 07시 사전점검 보고서 생성 완료 직후, Asia/Seoul |
| 방식 | Gmail API의 `message/rfc822` 미디어 업로드, gws 암호화 OAuth 저장소 사용 |
| 서버 인증 상태 | `authenticated` — 계정·메일 전송 권한·갱신 토큰 확인 완료 |
| 장기 운영 상태 | Google 앱 Testing → 브랜딩 URL 구성 및 프로덕션 전환 대기 |
| 검증된 메일 ID | `1a154e3565d1a18d` |

본문을 요약하거나 머리말·서명을 덧붙이지 않는다. Markdown 원문을 `text/plain; charset=utf-8`로 보내며, MIME 전송 인코딩을 해제한 본문 바이트가 보고서와 일치하도록 검증했다. 미점검·실패 보고서도 파일 생성이 끝나면 발송 대상으로 처리한다.

## 처리 흐름

`kblife-daily-preflight.service`는 [보고서 생성기](../scripts/kblife_daily_preflight.py)를 `--email` 옵션으로 실행한다. 파일 저장이 끝난 뒤 [메일 발송기](../scripts/kblife_report_mail.py)를 호출한다. 실제 대상 취약점 검사는 아직 비활성 상태다. 현재 메일에는 준비 상태와 미점검 결과가 담긴다.

- 보고서 디렉터리의 날짜 형식 파일만 읽고 보고서 쓰기 잠금이 풀린 뒤 내용을 읽는다.
- 서버 인증 계정이 `moneymashi@gmail.com`인지 확인한다. 인증이 없거나 계정이 다르면 `pending_auth`로 기록하고 보내지 않는다.
- gws가 저장한 암호화 자격증명을 메모리로 읽고 Google 토큰 엔드포인트에서 접근 토큰을 갱신한다. 복호화된 자격증명·접근 토큰·메일 본문은 프로세스 인수나 로그에 넣지 않는다.
- 수신자·제목·파일 경로·원문 해시가 동일한 성공 건은 다시 보내지 않는다. 같은 날 내용이 추가되면 갱신된 전체 원문으로 발송할 수 있다.
- 발송 상태와 Gmail 메시지 ID는 `.local-state/mail/`에 기록한다. 보고서 본문에는 발송 로그를 추가하지 않는다.
- 확정된 HTTP 요청 거절은 `failed`, 타임아웃·서버 오류 등 결과가 불명확한 건은 `unknown`으로 남긴다. 불명확한 건은 Gmail 보낸편지함의 수신자·시간·제목·본문을 확인하기 전까지 재전송하지 않는다.
- 발송 실패로 보고서를 삭제하거나 다시 생성하지 않는다. 과거 미발송 보고서를 자동으로 몰아서 보내지는 않는다.

현재 gws 0.8.0의 `--upload`는 기본 미디어 형식으로 `application/octet-stream`을 사용해 Gmail에서 HTTP 400으로 거절됐다. `mimeType` 메타데이터 지정도 Gmail 메시지 스키마 검증에 막혀, Python 표준 라이브러리로 Gmail의 정식 미디어 업로드 API에 직접 전송하도록 수정했다. 추가 패키지는 설치하지 않았다. [CLI 구현](https://github.com/googleworkspace/cli/blob/v0.8.0/src/executor.rs), [Gmail 전송 API](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/send)

## Google 앱 게시 설정

개인 계정만 사용하는 앱에는 검증 예외가 있지만, 사용자 콘솔에서 요구한 앱 이름·지원 이메일·홈페이지·개인정보처리방침 입력은 별도로 완료해야 한다. `대상 → 앱 게시`와 `브랜딩 게시`는 서로 다른 설정이다. [개인용 앱 검증 예외](https://support.google.com/cloud/answer/13464323?hl=en), [브랜딩 설정](https://support.google.com/cloud/answer/15549049?hl=en)

| 필드 | 준비값 |
| --- | --- |
| 앱 이름 | `KBL-Artex Daily Report` |
| 사용자 지원 이메일 | `moneymashi@gmail.com` |
| 개발자 연락처 | `moneymashi@gmail.com` |
| 홈페이지 URL | 본인 관리 도메인에 실제 공개한 HTTPS 홈페이지 주소 — 미정 |
| 개인정보처리방침 URL | 같은 도메인에 실제 공개한 개인정보처리방침 주소 — 미정 |
| 승인된 도메인 | 위 URL의 등록 가능한 도메인. `https://`, 경로, 포트 제외 — 미정 |

서버의 Tailscale IP, localhost, Gmail 도메인, 소유권을 확인할 수 없는 점검 대상 도메인을 대신 입력하지 않는다. 브랜딩 검증을 신청할 때는 Google Search Console에서 도메인 소유권 확인이 필요하다. 도메인·호스팅은 사용자가 알려주기 전까지 확정하지 않는다. 아직 외부 사이트를 게시하지 않았다.

공개 홈페이지 문안 초안:

> KBL-Artex Daily Report는 운영자가 생성한 점검 보고서를 본인의 Gmail 계정으로 발송하는 개인용 자동화 도구입니다. 보고서는 운영 서버에 저장되며 이 홈페이지에는 공개하지 않습니다. Gmail 연결은 계정 확인과 메일 전송에 사용합니다. 문의: moneymashi@gmail.com. 개인정보처리방침은 같은 사이트의 별도 페이지에서 확인할 수 있습니다.

개인정보처리방침 문안 초안:

> 이 도구는 Google OAuth를 통해 사용자의 이메일 주소와 계정 식별 정보, 메일 전송 권한을 사용합니다. Gmail 받은편지함이나 기존 메일 내용을 읽는 권한은 요청하지 않습니다. 접근 권한은 운영자가 작성한 보고서를 설정된 수신자에게 발송하고 발신 계정을 확인하는 데 사용합니다. OAuth 자격증명은 운영 서버의 암호화 저장소에 보관하며, 메일 전송 시 필요한 토큰은 프로세스 메모리에서 처리합니다. 보고서와 발송 이력은 운영자가 삭제할 때까지 운영 서버에 보관합니다. 발송된 보고서는 Google Gmail과 지정 수신자의 메일함에서 처리·보관됩니다. Google 사용자 데이터를 광고 목적으로 판매하거나 AI 모델 학습에 사용하지 않습니다. 사용자는 Google 계정의 연결된 앱 관리에서 접근 권한을 철회할 수 있고, 운영자에게 서버에 보관된 자격증명·보고서·발송 이력 삭제를 요청할 수 있습니다. 문의 및 삭제 요청: moneymashi@gmail.com.

URL이 준비되면 브랜딩 정보를 저장하고 대상 화면에서 `Publish app`을 눌러 `In production`을 확인한다. 이후 서버에서 아래 명령으로 새 동의 절차를 진행한다. 기존 Testing 토큰이 자동으로 장기 토큰으로 바뀌었다고 가정하지 않는다.

```bash
gws auth login --scopes https://www.googleapis.com/auth/gmail.send
```

CLI는 계정 확인용 `openid`와 이메일 확인 권한도 함께 요청한다. 브라우저가 다른 PC에 있으면 새 세션의 localhost 콜백 포트를 SSH로 전달한다. 인증 정보나 코드를 대화·문서에 복사하지 않는다.

## 검증 및 운영

검증 결과: 단위 테스트 19개 통과, Python 컴파일 통과, systemd 단위 검증 통과, 실제 systemd 서비스 종료 코드 0, Gmail 수신 본문 원문 일치, 중복 발송 차단 확인. 최초 대화 연결 Gmail 발송 ID `1a154cdfadf0d33d`도 중복 방지 기록에 보존했다.

발송 없이 로컬 설정과 MIME 생성만 확인하려면:

```bash
python3 scripts/kblife_report_mail.py docs/report/report_20261020.md --dry-run
```

`--dry-run`은 네트워크·인증·API 수락 여부를 검증하지 않는다. 특정 보고서를 보내거나 확정된 미발송 건을 재시도하려면:

```bash
python3 scripts/kblife_report_mail.py docs/report/report_YYYYMMDD.md
```

운영 상태 확인:

```bash
journalctl --user -u kblife-daily-preflight.service -n 30 --no-pager
systemctl --user status kblife-daily-preflight.timer
```

메일만 중지하려면 [설정 명세](../config/kblife-assessment.json)의 `reporting.email.enabled`를 `false`로 바꾼다. 보고서 생성 예약은 유지된다. 검증 근거는 [메일 발송 검증 기록](kblife-email-verification.json)에 있다.
