# ARTEX LLM 연결 설정

설정일: 2026-10-20 (Asia/Seoul). 사용자 지정 서버를 ARTEX 기본 LLM으로 연결했다.

## Codex CLI 연결 가능 여부

호스트에 `codex-cli 0.163.0`이 설치되어 있다. 다만 현재 ARTEX `v0.3.15-global.1`의 LLM provider는 `anthropic`, `openai`, `openai-responses`이며 CLI 호출 provider는 없다. 확인 근거는 [`agent/provider.go`](../artex-global/agent/provider.go)의 `ConfigFrom`/`NewProvider`와 LLM 설정 화면이다.

Codex에는 `codex exec`, SDK, app-server 연동 수단이 있지만, ARTEX에 사용하려면 별도 통합 구현이 필요하다. CLI 실행 결과를 ARTEX의 모델 응답·스트리밍·tool call 규약에 맞추는 작업이므로 단순 Base URL 변경으로 연결되지 않는다. [OpenAI 공식 통합 안내](https://developers.openai.com/blog/codex-as-a-platform).

사용자가 제시한 대안인 OpenAI 호환 서버를 연결했다. Codex 로그인 파일이나 토큰은 읽거나 복사하지 않았다.

## 저장·활성화한 프로필

설정 화면: <http://127.0.0.1:8787/system/llm>

| 필드 | 설정값 |
| --- | --- |
| 프로필 이름 | `KB라이프 로컬 Qwen3.8-27B` |
| 프로필 ID | `1` |
| 형식 | `OpenAI` (`openai`, Chat Completions) |
| Base URL | `http://100.119.60.112:8002/v1` |
| 모델 ID | `qwen38-27b` |
| 기본 프로필 | 활성화 |
| API Key 필드 | `local-no-auth` — 비밀이 아닌 자리표시자 |
| 스트리밍 | 활성화 |
| 문맥 크기 | `60 K` = ARTEX 내부 계산상 60,000토큰 |
| 최대 출력 | `8192`토큰, `max_tokens` 필드 |
| Thinking / Reasoning effort | 비워 둠; 별도 옵션을 전송하지 않음 |
| LLM 요청 상한 | 초당 1회, 분당 20회 (초기 운영값) |
| 별도 프록시 / 세션 헤더 | 없음 |
| 다른 모델로 자동 전환 | 비활성화 유지 |

사용자가 준 `/v1/models`는 모델 목록 조회 주소다. Base URL에는 `/models`를 제외한 `/v1`까지 저장했다. 모델 목록에서 `qwen38-27b`와 `qwen`은 동일한 `/models/Qwen3.8-27B-FP8` root 및 `max_model_len=61440`을 보고했다. 구체적인 모델 ID인 `qwen38-27b`를 선택하고 ARTEX의 기본 200K 문맥 가정을 60K로 낮췄다.

모델 목록 조회는 Authorization 없이 성공했고, 생성 요청은 공개 자리표시자 `local-no-auth`로 성공했다. ARTEX는 키 필드가 비어 있으면 연결 테스트를 거부하므로 이 값을 넣었다. 실제 OpenAI/Anthropic 비밀키는 사용하지 않았다. 서버의 인증 설정을 변경할 경우 이 프로필의 키도 갱신해야 한다.

프로필은 ARTEX PostgreSQL에 저장되며 `.env`의 `OPENAI_API_KEY`를 사용하는 방식이 아니다. 해당 환경 변수가 비어 있어도 DB의 활성 프로필로 동작한다. LLM 요청 상한은 모델 서버에 보내는 호출 수이며, 대상 웹서비스의 HTTP 요청 속도를 제한하는 설정은 아니다.

## 확인한 동작

- ARTEX 자체 연결 테스트: 실제 모델 응답 `OK` 확인.
- 저장된 프로필 ID로 연결 테스트: 키를 다시 보내지 않고 DB 저장값으로 성공.
- ARTEX 컨테이너에서 모델 서버 접근 및 SSE 스트리밍 성공.
- 합성 함수 `artex_connection_probe`의 자동 tool call, JSON 인수 및 tool call ID 확인.
- 합성 tool 결과를 반환한 다음 `연결 확인 완료`라는 한국어 답변 확인.
- 프로필이 기본값으로 활성화되었고 모델 목록 조회도 성공.

합성 함수는 API 메시지 형식만 검증했다. 함수 코드를 실행하거나 명령·파일·외부 대상에 접근하지 않았다. 최초 연결 테스트는 약 2.2초였으며 성능 보장값은 아니다. 저장 후 최종 결과는 [artex-llm-verification.json](artex-llm-verification.json)에 기록했다.

현재 검증으로 확인한 것은 연결과 프로토콜 호환성이다. 전체 에이전트 실행, 긴 문맥 처리, 취약점 분석 품질은 별도 검증이 필요하다. KB라이프 보고서나 고객 데이터는 모델에 전달하지 않았고, 대상 점검 작업·일일 일정도 생성하지 않았다.

다음 설정 단계는 현재 점검 범위와 시간대 확정이다. 테스트 계정·데이터를 연결한 뒤 고정 회귀 시나리오를 검증하고 실제 일일 실행을 등록한다.
