# deploy (담당: 팀장 @majoongcheon)

DB · Nginx 경로 나누기(`nginx/`) · 외부 공개 · 운영 설정.

## 외부 공개 — Tailscale Funnel

```
인터넷 ──HTTPS──▶ Tailscale Funnel (klassic.tailafa5c2.ts.net)
                     └─▶ 127.0.0.1:9603 Nginx(frontend 이미지) ─┬─ /api/v1/*      ─▶ model-api
                                                               ├─ /api/* · /soundfonts/* ─▶ backend(web)
                                                               └─ 그 밖           ─▶ 화면 정적 파일
관리자 ──▶ 127.0.0.1:26201 Nginx 관리자 server ─┬─ /admin/* ─▶ backend(admin)       (외부 비공개)
                                               └─ admin.html
```

- 입구는 **Nginx 하나**다 (2026-10-30 2안 확정 — Node gateway 없음). 경로 나누기는 `deploy/nginx/proxy.conf`(사용자 server) · `deploy/nginx/admin/admin.conf`(관리자 server, 팀장), 화면 서빙은 `services/frontend/nginx/default.conf`(황송해) → [api/README.md](../README.md) 「Nginx 설정 나누기」

### Nginx 경로 시험 결과 (#22, 2026-10-30)

#21 의 `default.conf` + 같은 이미지(`nginx-unprivileged:1.28.0` · 읽기 전용 · `/tmp` tmpfs)에, web · model-api · admin 자리에 받은 경로 · 머리글을 돌려주는 가짜 서버를 붙여 시험했다.

| 확인 | 결과 |
|---|---|
| 백엔드 · model-api 가 **없어도** Nginx 기동 · 화면 200 | ✅ 그 경로만 502 `WEB_UNAVAILABLE` JSON |
| `/api/*` · `/soundfonts/*` → web (쿼리 유지) | ✅ |
| `/api/v1` · `/api/v1/*` → model-api, 앞의 `/api` 를 떼고 `/v1/...` | ✅ |
| `/api/v1/internal*` · 사용자 쪽 `/admin/*` · `/admin.html` | ✅ 404 |
| 관리자 server `/admin/*` → admin · `/api/*` 는 404 | ✅ |
| 실제 접속 주소 — `X-Forwarded-For` 를 믿을 대역에서만 받고 하나만 넘김 (앞에 가짜 주소를 붙여도 무시) · `X-Forwarded-Proto: https` 전달 | ✅ |
| 25MB 업로드 통과 · 215MB 는 413 `UPLOAD_TOO_LARGE` JSON (상한 210m) · Nginx 메모리 5.6MB(업로드를 쌓아 두지 않음) | ✅ |
| (2026-12-09, #94 후속 PR #229) 상한을 610m(30쪽 × 20MiB + 여유)으로 올린 뒤: 300MiB 는 Nginx 를 지나 web 까지 감(시험에 web 이 없어 502 `WEB_UNAVAILABLE`, 옛 210m 에서는 413) · 620MiB 는 413 | ✅ |
| (2026-12-15, #234) 상한을 20장 · 410m 으로 정함. 임시 compose 프로젝트(실서비스 DB · 볼륨과 분리)에서 20MiB 사진 20장(414,692,442바이트): 접수 202(14.5초) → model-api 200(651초) → 완료 686초 · `trust` · 대체 악보 없음 · OOM · 재시작 0. memory.peak 는 web 1GiB · model-api 4GiB 로 한도와 같아(캐시 포함) 실제 사용량은 따로 잴 것. 이전 운영판(model-api 210MiB)은 30장에서 model-api 413 → 접수 뒤 인식 실패 | ✅ |
| web 을 끄면 `/api/*` 만 502, `/api/v1/*` 는 그대로 | ✅ |

남은 확인: 실제 model-api 로 `/api/v1/*` 다시 (#24 뒤). 실제 web · Funnel 외부 주소는 확인함 (#47 · #48).

### `/demo` 연결 (#93, 2026-11-03)

외부 API 예시 홈페이지(`demo` 프로필, PR #131)를 사용자 server 의 `/demo/` 에 붙였다. 접두사를 떼지 않고 `demo:26102` 로 넘긴다. 실제 `frontend:dev` 이미지(읽기 전용 · `/tmp` tmpfs)에 받은 경로를 돌려주는 가짜 `demo` 서버를 붙여 시험했다.

| 확인 | 결과 |
|---|---|
| demo 가 **없어도** Nginx 기동 · 화면 200 | ✅ `/demo/` 만 503 안내 화면(HTML) |
| `/demo` → `/demo/` | ✅ 301, `Location: /demo/` (상대 주소 — Funnel 뒤에서 내부 포트로 튀지 않음) |
| `/demo/` · `/demo/api/bgm?share=3&inst=gayageum` · `/demo/app.js` | ✅ 접두사 · 쿼리 그대로, `X-Forwarded-Proto: https` 전달 |
| 25MiB 응답(MP3 상한 20MiB) | ✅ 끝까지 받음, 임시 파일 오류 없음 |
| demo 가 스스로 보낸 502 | ✅ 안내 화면으로 바꾸지 않고 그대로 전달 |
| `/demox` | ✅ demo 로 가지 않음 (화면) |
| demo 를 끄면 | ✅ 10초 안에 다시 503 안내 화면 |

켜기 · 끄기는 PR #131 병합 뒤 `api/` 에서 `docker compose --profile demo up -d demo` · `docker compose stop demo`. Nginx 는 다시 띄우지 않아도 된다. 남은 확인: 실제 demo 서버 · 외부 키 · Funnel 브라우저 재생 (#49).

데모의 전체 선율 악기 지정(`part: "melodic"`)을 배포할 때는 `model-api`를 먼저 갱신하고 healthy를 확인한 다음 데모를 갱신한다. 구버전 모델 API는 새 데모의 요청에 422를 반환한다. 되돌릴 때는 이전 데모를 먼저 올리고 그다음 이전 `model-api`로 되돌린다. `/demo2/` 경로를 추가하거나 되돌릴 때는 Nginx 설정도 다시 읽힌다.

- 도메인 없이 `*.ts.net` 주소와 HTTPS 인증서를 받는다. 공유기 포트를 열지 않는다.
- **Tailscale 은 Windows 앱(서비스)으로 돌린다** (#9 결정). 컨테이너로 돌리지 않으므로 인증 키(`TS_AUTHKEY`)가 필요 없다 — 로그인은 앱에서 사람이 한다.
- 켜기 · 끄기는 [funnel.ps1](funnel.ps1). 공개하는 포트는 입구 하나(api/ 9603)이고, 관리자 · 내부 포트(26101 · 26201 · 9523 · 9543 · 3306)는 스크립트가 거부한다.
- Funnel 은 대역폭 제한이 있으므로 시연 · 소규모 사용 기준으로 본다.

### 켜기 · 끄기 (#9)

```powershell
pwsh api/deploy/funnel.ps1 status             # 로그인 상태 · 공개 주소
pwsh api/deploy/funnel.ps1 start              # 재구성: api/ 입구(9603) 공개 — 기본값 (#139)
pwsh api/deploy/funnel.ps1 stop               # 공개 끄기
```

### api/ 로 전환 · 되돌리기 (#48)

전환은 **사람이 실행한다.** 외부 공개를 바꾸는 명령이라 Claude 는 실행하지 않는다.

> 2026-11-01 전환 때의 기록이다. 되돌릴 곳이던 예비 시연(9503)은 #145 로 없앴다 (「v0.1.1 대역 · 예비 시연 폐지」). 지금 되돌리기는 이전 이미지 태그로 한다.

```powershell
# 0. 되돌릴 곳 살리기 — 9503 이 응답하지 않으면 (재부팅 뒤 네트워크 분리)
cd proto_type; docker compose up -d --force-recreate web gateway admin model-api; cd ..

# 1. 공개 금지 포트가 거부되는지 (빨간 오류가 나와야 정상)
pwsh api/deploy/funnel.ps1 start -Port 26201

# 2. api/ 로 전환 → 외부 점검
pwsh api/deploy/funnel.ps1 start -Port 9603
pwsh api/deploy/check-public.ps1

# 3. 되돌리기 · 다시 전환 — 시간을 잰다 (완료 기준 1분 안)
pwsh api/deploy/funnel.ps1 start -Port 9503
pwsh api/deploy/funnel.ps1 start -Port 9603

# 4. 평소에는 끈다
pwsh api/deploy/funnel.ps1 stop
```

- [check-public.ps1](check-public.ps1) 은 화면 · 상태 · 음원 · 로그인 필요 경로 · 내부 API · 관리자 · 예시 원본 · 쿠키 속성을 본다. 계정을 만들지 않고 값은 출력하지 않는다.
- model-api 가 없으면 `/api/v1/health` 줄만 실패한다 (502).
- 서버 PC 와 다른 네트워크(휴대폰 LTE · 다른 집 PC)에서 화면이 열리는지는 사람이 본다.

### #48 시험 결과 — api/ 외부 공개 (2026-11-01)

공개 주소 **https://klassic.tailafa5c2.ts.net** → 127.0.0.1:9603 (Nginx). 시험 뒤 공개를 끈다.

| 확인 | 결과 |
|---|---|
| 공개 금지 포트 26201 | ✅ `funnel.ps1` 이 거부 |
| 인터넷 경로로 화면 · `/api/health` · 음원 | ✅ 200 |
| 방문자의 `/api/instruments` | ✅ 401 |
| 내부 API · 관리자 API · 관리자 화면 | ✅ 404 |
| 예시 원본 | ✅ 나오지 않음 |
| 세션 쿠키 HttpOnly · SameSite=Lax · **Secure** | ✅ 외부 HTTPS 에서 확인 (#37) |
| 다른 네트워크의 PC 에서 화면 접속 | ✅ 사용자 확인 |
| 9603 → 9503 → 9603 전환 | ✅ 두 명령을 이어서 실행해 바로 끝남 (초 단위 계측은 안 함) |
| `/api/v1/health` | ⏳ 502 — model-api(#24) 뒤 다시 확인 (#22 · #49) |

### 처음 한 번 (서버 PC)

1. `winget install --id Tailscale.Tailscale -e` → 작업 표시줄 Tailscale 앱에서 로그인
2. 처음 `start` 할 때 Funnel 허용 안내 주소가 나오면 브라우저에서 허용한다 (tailnet 관리 화면)
3. Tailscale 앱 설정에서 **Windows 시작 시 실행**을 켠다 (재부팅 뒤 자동 공개)

### #9 시험 결과 — v0.1.1(proto_type) 공개 (2026-10-30)

공개 주소 **https://klassic.tailafa5c2.ts.net** → 127.0.0.1:9503 (proto_type gateway)

| 확인 | 결과 |
|---|---|
| 인터넷 경로(공용 DNS → Tailscale 중계 103.84.155.153)로 화면 · `/api/health` · `/api/v1/health` | ✅ 200 (응답 약 2~3초, 첫 화면은 처음 한 번 더 걸림) |
| 관리자 API 외부 접속 | ✅ 불가 — 26101 은 공개하지 않음, `/admin/*` 경로는 사용자 화면 HTML 이 응답(관리자 API 아님), `/admin.html` 404 |
| 내부 API `/api/v1/internal/*` | ✅ gateway 가 404 로 막음 |
| HTTPS · 세션 쿠키 | ✅ Funnel 이 HTTPS 를 맡음 — v0.1.1 쿠키(`secure:false`)도 HTTPS 에서 그대로 동작 |
| **실제 접속 주소** | ⚠️ → ✅ 아래 문제 1 |
| 휴대폰(LTE)에서 화면 접속 · 로그인 → 올리기 → 결과 → 내려받기 | ✅ 사용자 확인 (2026-10-30) |
| 외부 API 키로 `/api/v1` 호출 | ⏳ 키 신청 화면에서 받은 키로 확인 (model-api 외부 API 이슈에서 함께) |

**문제 1 — 외부 사용자 전원이 같은 주소로 보임 (해결)**

- 증상: 백엔드가 모든 외부 요청을 `172.30.0.1`(Docker 네트워크 게이트웨이)에서 온 것으로 기록 → 접속 주소별 한도(G12 처리 중 1건 · 가입 시간당 5건)를 **외부 사용자 전원이 나눠 씀**.
- 근거: 실패 로그인의 `gate_event.subject_ref`(주소 해시)를 후보 주소 해시와 대조 → `172.30.0.1` 과 일치.
- 원인: Docker Desktop 포트 전달로 들어온 연결의 출발 주소가 `172.30.0.1` 이고, gateway 는 `GATEWAY_TRUSTED_PROXIES`(기본 `127.0.0.1,::1,192.168.0.19`)에서 온 요청의 `X-Forwarded-For` 만 믿는다.
- 조치(코드 수정 없음): proto_type `.env` 에 `GATEWAY_TRUSTED_PROXIES=127.0.0.1,::1,172.30.0.1` → `docker compose up -d --force-recreate gateway` → 다시 대조하니 실제 공인 IP 와 일치.
  호스트 포트를 `127.0.0.1` 에만 공개하므로 `172.30.0.1` 로 들어오는 것은 이 PC 안(Tailscale · 로컬 브라우저)뿐이다.
- **재구성(api/) 반영**: Nginx `set_real_ip_from`(#22) · backend 신뢰 프록시(#37) 를 설정값으로 두고 compose 네트워크 게이트웨이 주소를 넣는다.

**문제 2 — 로그아웃하면 공개가 끊김 (해결, 2026-11-01)**

- Tailscale 서비스는 자동 시작(Automatic)이지만 **"Run unattended"** 가 꺼져 있으면 Windows 사용자가 로그아웃할 때 연결이 끊긴다.
- 조치: 작업 표시줄 Tailscale 아이콘 → Preferences → **Run unattended** 켜기 (#47). 재부팅 시험은 하지 않았다 — 발표는 켜 둔 채 진행한다.

### 예비 시연 ↔ 재구성 전환 (폐지)

- 예전에는 proto_type(v0.1.1)을 9503 · 26101 에, `api/` 를 **9603 · 26201** 에 같이 띄우고 Funnel 이 가리키는 포트만 바꿨다 (#20). 예비 시연은 #145(2026-11-20)로 없앴다.

## 엔진 자가 검사 — 재구성 이미지 사용 (#142)

구조에서의 위치: 운영자의 `tools` 명령 → api model-api 이미지 → 읽기 전용 엔진 볼륨.
필요한 것은 `api/`에서 빌드한 model-api 이미지와 설치 완료된 엔진 볼륨이다.
`ENGINE_CHECK_IMAGE`가 비어 있으면 `MODEL_API_IMAGE`를 사용하고, 둘 다 없으면
`klassic/model-api:0.2.2`를 선택한다. 기준판 이미지나 실행 중인 DB·서비스 키는 검사에 필요하지 않다.

`api/`에서 Git Bash/Linux 셸로 실행한다. 임시 프로젝트·임시 볼륨 이름을 명시한다.

```bash
export ENGINES_VOLUME_NAME=klassic_issue138_fresh
docker compose -p klassic-api-issue142 --env-file .env -f compose.yaml build model-api
docker compose -p klassic-api-issue142 --env-file .env -f compose.yaml --profile tools config -q
docker compose -p klassic-api-issue142 --env-file .env -f compose.yaml --profile tools run --rm --no-deps engine-selftest
docker compose -p klassic-api-issue142 --env-file .env -f compose.yaml down
unset ENGINES_VOLUME_NAME
```

Compose 전체를 해석하기 위한 로컬 `.env`는 필요하지만, 검사 컨테이너에는 DB 비밀번호·키를 전달하지 않는다.
네트워크는 차단하고 엔진·루트 파일시스템은 읽기 전용이며, 임시 파일만 `/tmp`에 기록한다.
마지막 JSON의 `ok=true`, 각 엔진의 `ok=true`, 종료 코드 0을 확인한다.
`ENGINE_CHECK_IMAGE`에 별도 태그를 지정하려면 해당 재구성 이미지가 로컬에 먼저 있어야 한다.
기존 `klassic/klassic-model-api:0.1.1` 이미지는 아래 예비 시연·롤백용으로 보존하며 삭제하지 않는다 (#145).

2026-11-03 임시 프로젝트 `klassic-api-issue142`에서 `api/`로 빌드한 model-api 이미지와
임시 엔진 볼륨 `klassic_issue138_fresh`로 확인했다. homr 약 3.5초, 정간보 약 14.6초,
전체 약 18.1초에 모두 `ok=true`, 종료 코드 0이었다. UID 1000·읽기 전용 엔진 마운트를 확인했고,
검사 이미지 명시 → 서비스 이미지 → 기본 이미지 순서의 설정 선택도 확인했다.
전체 Compose를 `up -d --build --wait`로 실행해 상시 서비스 healthy와 브라우저 API활용 화면 표시를
확인한 뒤 같은 프로젝트·환경 파일로 `down`했다. 잔여 컨테이너는 없고 엔진·DB 볼륨과 롤백 이미지는 보존했다.

## v0.1.1 대역 · 예비 시연 폐지 (#145, 2026-11-20)

재구성 model-api 가 2026-11-03 부터 실제 서버 기본이고(#87), 대역(v0.1.1 model-api 를 `api/` 에 붙이는 구성)과 예비 시연(proto_type 9503)은 쓰지 않는다. 사용자 결정(2026-11-20)으로 둘 다 없앴다.

- **이미지를 남기지 않는다.** `klassic/klassic-app:0.1.1` · `klassic/klassic-model-api:0.1.1` · `klassic/klassic-engines-installer:*` 은 다시 빌드할 코드와 절차가 있으므로 지운다.
- **v0.1.1 코드는 Git 태그 `v0.1.1` 에 있다** (`git ls-tree -r v0.1.1 --name-only | grep -c '^proto_type/'` = 567). 빌드 절차는 그 태그의 `proto_type/README.md` 다.
- **보관본:** 이 PC 의 백업 드라이브(`D:\[Back-up]\[Mini_Project]\Klassic`)에 `proto_type` 빌드용 압축본을 둔다. 공개 배포처에서 다시 받을 수 있는 `FluidR3_GM.sf2` 와 비밀값(`.env`)은 넣지 않았다 — 압축본 안의 `복원방법.md` 에 받는 주소 · 해시가 있다.
- 지운 구성: `deploy/compose.standin.yaml` · `deploy/model-standin.env`, CI 의 대역 구성 검사, `.env.example` 의 대역 주석. 엔진 볼륨 `klassic_engines` 는 재구성판이 쓰므로 **지우지 않는다**.
- 대역으로 시험한 기록(2026-11-02)은 아래 「재구성 model-api 전환 시험」에 남긴다.
- 조사 · 바꾼 것 · 압축본 재빌드 확인: [../docs/proto_type_정리_20261120.md](../docs/proto_type_정리_20261120.md)

## 재구성 model-api 전환 시험 (#87, 2026-11-02)

임시 프로젝트(`-p klassic-api-test`)에서 main 으로 빌드한 재구성판을 띄워 확인했다. **실제 서비스는 아직 대역이다.** 시연 판본은 #49 리허설에서 정한다.

| 시험 | 결과 |
|---|---|
| 공개 점검 · `/api/v1/health` · `/api/v1/internal/*` | 모두 통과 · 200 · 404 |
| 예시 4개 (PNG · JPG · 정간보 PDF) | 모두 실제 인식, 22.9~28.0초 |
| 4형식 내려받기 (예시 2개) | MIDI · MusicXML 0.1초, PDF 3.1~6.2초, MP3 6.1~9.4초 |
| 공용 시험 사진 · 사진 두 장 | 인식 성공, 쪽별 DB 기록 |
| 빈 쪽이 든 PDF | 읽은 쪽만 결과, `PAGES_PARTIAL` 안내 |
| 빈 사진 | 대체 악보 `NO_SCORE_STRUCTURE` |
| 종류 불일치 | 질문 → 그대로면 대체, 바꾸면 다시 인식해 성공 |
| 손상 · 암호 · 낮은 해상도 · 다른 형식 | 422 · 415 반려 |
| 전조 · 악기 변경 내보내기 | 편집과 악기가 파일에 반영됨 |
| 서비스 키 | 폐기 403 `AUTH_KEY_REVOKED` · 틀림 · 없음 401 |
| 대역으로 되돌리기 | **21초** |

- 메모리: 인식 · 렌더링 순차 최대 2.29GiB, 렌더링 6건 요청을 동시에 넣으면 최대 3.35GiB (대기 때 약 0.7GiB). 재구성판에는 아직 `mem_limit` 이 없다. 측정값 + 여유로 4g 를 권장한다.
- 대역과 비교: 예시 4개의 마디 수 · 음표 수 · 음높이 순서가 모두 같다. 인식 시간도 비슷하다 (재구성 22.8~28.0초 · 대역 17.9~25.1초).
- 동시 사용: 웹 인식은 `web_concurrency_share` = 1 이라 한 건씩 처리한다. 3건 67.5초 · 6건 135.5초, 모두 대체 없이 완료. 대기 상한은 쪽당 180초라 한 건 약 22초면 9건째부터 시간 초과로 대체될 수 있다 (추정).
- 같은 접속 주소 한도: 동시 1건 · 시간당 10건 (`web_max_active_per_client` · `web_hourly_request_cap`). 같은 공용 주소를 쓰는 사람들은 이 값을 함께 쓴다. 측정은 주소를 나눠서 했다.
- 2026-11-02 실제 서버에서 재구성판으로 인식 · 편집 · 4형식 · 공유 · 소리를 확인했다. 2026-11-03 main `0303bca` (#122 · #124 포함) 로 재시험해 통과했고 실제 서버 기본으로 올렸다.
- 외부 키 흐름: 접수 → 상태 → 결과 → 파일 2개 성공, 다른 키 404 · 키 없음 401. 렌더링 동시 6건 18.3초. 대역 복귀 14초.
- 재배포 확인: 이미지를 다시 빌드해도 `up -d` 가 web · admin · frontend 를 다시 만들지 않은 일이 두 번 있었다 (원인 미조사). `docker inspect <컨테이너> --format '{{.Image}}'` 를 이미지 Id 와 대조하고, 다르면 `docker compose up -d --force-recreate --no-deps --wait <서비스>`.
- 시험하지 않은 것: 최신 이미지의 브라우저 화면 · 소리, 사진 예시 밖의 품질 비교, 시간당 호출 한도 응답(혼잡 응답이 먼저 나옴), 외부 Funnel.
- 임시 프로젝트 주의: `compose.standin.yaml` 까지 붙여 `down -v` 하면 `model-storage` 볼륨이 남는다. 시험이 끝나면 `-f compose.yaml` 로 지운다.

## v0.2.1 배포 (2026-11-03)

main `45cb4af` (#128 · #130 · #134 포함)로 model-api · web · admin · frontend 를 다시 빌드해 실제 서버에 올렸다. DB 마이그레이션이 없어 백업은 하지 않았다.

- 이미지: `klassic/model-api:0.2.1` · `0.2.1-g45cb4af`, `klassic/backend:dev` · `klassic/frontend:dev`. 네 컨테이너 모두 이미지 Id 일치
- 확인: model-api `version` 0.2.1 · `/v1/health` 200, 입구 `/` · `/api/v1/health` · `/api-docs` 200, 내부 경로 404, 예시 3개(아리랑 세마치 · 미뉴에트 · 타령), model-api `mem_limit` 4GiB (대기 721MiB)
- 시험하지 않은 것: 브라우저 화면 · 인식 · 소리 (실제 DB 에 시험 데이터를 넣지 않으려고 #49 리허설에서 본다)

**되돌리기** (서버 PC · Git Bash · `api/` 폴더) — 이전 이미지는 `model-api:0.2.0` · `backend:before-021` · `frontend:before-021` 에 남겨 두었다.

```bash
docker tag klassic/backend:before-021 klassic/backend:dev
```

```bash
docker tag klassic/frontend:before-021 klassic/frontend:dev
```

```bash
MODEL_API_IMAGE=klassic/model-api:0.2.0 docker compose up -d --force-recreate --no-deps --wait model-api web admin frontend
```

모든 서비스가 Healthy 면 정상이다. 끝나면 이미지 Id 를 대조한다.

## v0.2.2 · 외부 API 예시(/demo) 연결 · 음원 라이선스 승인 (2026-11-03)

main `425c1e8` (#131 · #136 · #137 · #147 포함)로 model-api · web · admin · frontend 를 올리고 demo 를 켰다. 시작 전에 `deploy/backup.sh` 로 백업했다 (`D:\klassic-backup\20261103-164111`, 계정 3 · 요청 13 · 공유 악보 3행).

| 순서 | 한 일 | 확인 |
|---|---|---|
| 1 | frontend 다시 올림 (#147 체험하기 장 넘김) | 이미지 Id 일치, 화면 파일에 수정 있음, `/tour` 200 |
| 2 | model-api 0.2.2 (`0.2.2` · `0.2.2-g425c1e8`) | Id 일치, 버전 0.2.2, `mem_limit` 4GiB, 공유 볼륨 `shared/` 만 읽기 전용 |
| 3 | 외부 키 1개 발급 → `api/.env` 의 `DEMO_API_KEY` | 시간당 30회. 화면 · 응답 · 로그에 키 문자열 없음 |
| 4 | demo(`klassic/api-demo:0.2.2`) 켬 — `docker compose --profile demo up -d --wait demo` | Healthy, `/demo/` 200, 목록 3곡 · 악기 6개 |
| 5 | 예시 공유 악보 등록 — `shared-seed --confirm-rights` | 1차 `added 1`, 2차 `skipped 1`. 아리랑 세마치장단 `S-1103-PYQ5Q86G` 만료 2037년 |
| 6 | backend 다시 빌드 · web · admin 다시 만듦 (`confirmLicense` 도구 포함) | 두 컨테이너 Id 일치 |
| 7 | 음원 라이선스 승인 — 운영자 `admin_jsg` (`confirmLicense --confirm`) | `v_mp3_license` = `license_confirmed` 1 · `web_mp3_internal_only` 0 · `api_mp3_allowed` 1, `change_history` 에 false → true |
| 8 | `/demo/api/bgm` 요청 | 승인 전 409 `MP3_WITHHELD`, 승인 뒤 200 `audio/mpeg` — 가야금 741,040B · 대금 736,025B (서로 다름) |

- 사용자 확인 (2026-11-03, 외부 주소로 접속): 듣기 · 변환이 된다. 화면에 「팀 내부 시연용」 안내가 보이지 않는다. (어느 네트워크에서 접속했는지는 기록하지 않았다.)
- 남은 문제: `/tour` 장 넘김 때 창 크기가 바뀌면서 [다음] 버튼 위치가 조금씩 바뀐다 (#147 반영 뒤에도 남음, 사용자 확인). 황송해 님이 따로 고치는 중 — #146 은 PR 병합으로 닫혔지만 이 증상은 아직 해결되지 않았다.
- 아직 확인하지 못한 것: LTE(휴대폰 데이터) 접속 → #49 리허설.
- 이 서버의 작업 폴더는 `main` 이다. 병합된 PR 을 받을 때 `git pull --ff-only`.

**되돌리기** (서버 PC · Git Bash · `api/` 폴더)

- 라이선스 승인 취소 — 정상이면 `바꿨습니다: 확인 전 …` 이 나온다:

```bash
docker compose run --rm -T --no-deps web node dist/tools/confirmLicense.js --operator admin_jsg --withhold
```

- demo 끄기 — `/demo/` 는 503 안내 화면이 된다. 끄면 외부 키는 계속 유효하므로 필요하면 `api/.env` 의 `DEMO_API_KEY` 줄도 지운다 (키를 폐기하는 명령줄 도구는 아직 없다 — 관리자 API #100 전):

```bash
docker compose --profile demo stop demo
```

- model-api 를 0.2.1 로 — **이미지 이름만 바꾸면 안 된다.** 현재 compose 의 `shared-storage-init` 이 0.2.2 에만 있는 도구(`app.tools.init_shared_storage`)를 부르므로 0.2.1 이미지로는 기동이 막힌다 (추정, 시험하지 않음). 이전 이미지 `model-api:0.2.1` 은 남겨 두었지만, 되돌려야 하면 compose 도 0.2.1 시점(`45cb4af`)으로 같이 되돌려야 한다. 같은 폴더의 `deploy/nginx` 도 그 시점 것으로 바뀌어 `/demo` 연결이 빠지므로, 되돌리기 전에 담당자와 상의한다.
- backend 이전 이미지(`confirmLicense` 도구 없음) — `backend:before-license`. **순서: 위의 라이선스 승인 취소를 먼저 하고, 그다음 backend 를 되돌린다.** `before-license` 에는 `confirmLicense.js` 가 없어서 승인 취소를 먼저 해야 한다. 지금 이미지는 태그를 남겨 둔 뒤 되돌린다 (다시 앞으로 올 때 빌드하지 않도록):

```bash
docker tag klassic/backend:dev klassic/backend:with-license
```

```bash
docker tag klassic/backend:before-license klassic/backend:dev
```

```bash
docker compose up -d --force-recreate --no-deps --wait web admin
```

되돌린 뒤 앞으로 가려면 `docker tag klassic/backend:with-license klassic/backend:dev` 로 태그를 되돌리고 같은 `up` 을 한다.

## CPU 전용 엔진 볼륨 시험 (2026-11-02)

model-api 는 정간보를 CPU 로만 돌리는데, 고정 목록에 GPU 패키지가 들어 있어 엔진 볼륨이 크다. [build-cpu-engines.sh](build-cpu-engines.sh) 로 GPU 패키지를 뺀 새 볼륨을 만들어 기존 볼륨과 비교했다. `services/model-api/README.md` 「CPU 전용 정간보 환경」 순서를 따랐다.

**2026-11-02 당시에는 시험용이었고, 서비스 기본값은 `klassic_engines` 였다.** 발표에는 검증을 마친 기존 볼륨을 썼고, 채택은 #96 이미지 작업 때 판단하기로 했다.

> #217 (2026-12-09) 로 CPU 전용이 기본값이 됐다. 엔진 볼륨 기본 이름은 `klassic_engines_cpu` 이고, 새 설치는 설치기가 CPU 전용 고정 목록으로 한다 (아래 「정간보 엔진 CPU 전용 기본값 (#217)」).

| 항목 | 기존 `klassic_engines` | 새 `klassic_engines_cpu` |
|---|---|---|
| 볼륨 전체 | 6,077,483,140 B | **2,471,021,198 B** |
| 정간보 폴더 | 5,326MB | **1,881MB** |
| torch | 2.0.1+cu117 | 2.0.1+cpu |
| `nvidia` · `triton` | 있음 | 없음 |
| 쪽당 인식 (3장 · 2회씩) | 3.9~4.9초 | 4.0~4.8초 |
| 인식 프로세스 최대 메모리 | 1,891~1,894MiB | 1,807~1,819MiB |
| 모델 불러오기 | 2.8~4.2초 | 6.2~6.3초 |

- 측정 환경: 코드 작업용 PC, Docker 6코어 · 메모리 31GiB, torch 스레드 3개. 서버 PC 측정값이 아니다.
- 패키지 101개, `uv pip check` 통과. homr · 저장소 파일은 기존과 차이가 없다.
- 지금 스크립트로 다시 만들면 2,484,213,201 B 였다. 표의 값과 약 13MB 차이가 나며 원인은 조사하지 않았다.
- 입력 3장(`ok_jeongganbo.png` · 타령 PDF 2쪽): 인식 문자열 · 신뢰도 · 칸 수가 모두 같다.
- 임시 프로젝트 기동: 약 30초 healthy · `models_ready` 3 · 볼륨 읽기 전용.
- 서비스 경로 `/v1/omr/*` 예시 4개: 모두 200 · 실제 엔진 사용 · 대체 없음.
- MusicXML: 오선보 3개는 완전히 같다. 타령 PDF 는 2,866줄 중 파트 ID 2줄만 다르다. 이 값은 music21 이 매번 새로 만들어서 같은 볼륨을 반복해도 달라진다. 빼고 비교하면 4회 모두 같다.
- 모델 불러오기가 늘어난 원인은 조사하지 않았다. 시작할 때 한 번만 든다.
- 시험하지 않은 것: 예시 밖 입력 · 전체 화면 흐름 · MP3 · PDF 내려받기 · 동시 인식 메모리 · 패키지 해시 고정 · 엔진 포함 이미지 크기.

**다시 만들기 — 기존 GPU 포함 설치를 옮길 때 (이전용)** (Git Bash · `api/` 폴더) — 기존 볼륨 `klassic_engines` 의 내용을 복사해 CPU 전용 볼륨을 만든다. 새 PC 는 이 방법 대신 #138 설치기를 쓴다 (아래 「api 코드만으로 엔진 새로 설치」 · `구축방법.md` 4절). 지운 이미지 `klassic/klassic-engines-installer:0.1.1` 대신 설치기 이미지 `klassic/engines-installer:0.2.3` 을 쓴다 (`docker compose --profile tools build engines-installer`). 이 이미지의 ENTRYPOINT 가 `install_all.sh` 라서 `--entrypoint bash` 를 준다. 대상 볼륨이 비어 있지 않으면 끝 코드 2 로 멈춘다. 마지막 줄이 `DONE` 이면 정상이다.

```bash
docker volume create klassic_engines_cpu
MSYS_NO_PATHCONV=1 docker run --rm --entrypoint bash -v klassic_engines:/src:ro -v klassic_engines_cpu:/opt/gugak-engines -v "$(pwd -W)/deploy:/job:ro" klassic/engines-installer:0.2.3 /job/build-cpu-engines.sh
```

- 2026-12-08 에 같은 명령을 `klassic/engines-installer:0.2.2` 로 돌려 지금 운영 볼륨 `klassic_engines_cpu` 를 만들었다 (2,484,218,527 B · torch 2.0.1+cpu). 0.2.3 은 설치기 Dockerfile 이 같아 그대로 쓸 수 있다고 본다 (추정 — 코드로 판단했고 0.2.3 으로는 돌려 보지 않았다).
- 이 스크립트는 정간보 폴더에 설치기 완료 표식(`INSTALL_MANIFEST.json`) 대신 `INSTALL_INFO` 를 남긴다. model-api 는 완료 표식을 보지 않아 그대로 뜬다.

**쓰기 · 되돌리기** — #217 부터 값을 빼면 `klassic_engines_cpu` 를 쓴다. 옛 GPU 포함 볼륨으로 돌아가려면 이름을 준다. `api/.env` 에 `ENGINES_VOLUME_NAME` 이 있으면 그 값이 쓰인다. 대역 구성에서는 쓰지 않는다.

```bash
docker compose up -d model-api
ENGINES_VOLUME_NAME=klassic_engines docker compose up -d model-api
```

### 서버 PC 전체 흐름 시험 계획 (시간이 남을 때)

**목표:** 서버 PC 에서 CPU 전용 엔진을 다시 만들어 재구성판 전체 흐름을 임시 프로젝트로 돌려 본다. 결과가 좋으면 발표에서 **"업데이트 계획이며, 업데이트 전에 시험해 보았다"** 로 소개한다.

**전제**
- 발표 판본 결정(#49)과 리허설을 먼저 끝낸다. 이 시험은 그 뒤 시간이 남을 때만 하고, 발표 당일에는 하지 않는다.
- 실제 서비스는 건드리지 않는다. 임시 프로젝트로 띄우고 포트는 9703 · 26301 을 쓴다. `klassic_engines` 와 실제 DB · storage 볼륨은 그대로다.
- 서버 PC 의 `api/.env` 에서 `COMPOSE_FILE` 을 지웠지만, 다시 넣었을 때도 대역이 뜨지 않게 `-f compose.yaml` 을 붙인다.
- 시험 중에는 model-api 가 2개 돌아 서버 PC 메모리를 더 쓴다. 실제 서비스를 쓰는 시간과 겹치지 않게 한다.

**실행** (서버 PC · Git Bash · `api/` 폴더) — 코드 작업용 PC 에서 같은 순서로 기동 · 키 발급 · 공개 점검까지 확인했다. 전체 화면 흐름은 아직 해 보지 않았다.

1) `docs/engine-cpu-test` 가 병합된 main 을 받고 준비물을 확인한다. 이미지 한 줄과 볼륨 한 줄이 보여야 한다. 하나라도 없으면 여기서 멈춘다.

```bash
docker images klassic/klassic-engines-installer:0.1.1
docker volume ls --filter name=klassic_engines
```

2) 위 「다시 만들기」로 `klassic_engines_cpu` 를 만든다. 마지막 줄이 `DONE` 이어야 한다.

3) 임시 프로젝트를 띄운다. 모든 서비스가 Healthy 로 끝나야 한다.

```bash
export ENGINES_VOLUME_NAME=klassic_engines_cpu API_PUBLIC_PORT=9703 API_ADMIN_PORT=26301
docker compose -p klassic-cpu-test -f compose.yaml up -d --wait
```

4) 시험 DB 에 운영자와 서비스 키를 만든다. 키는 이 터미널 변수에만 두고 `api/.env` 에 쓰지 않는다. 운영자 비밀번호를 두 번 묻는다. `key ok` 가 나오면 정상이고, `key bad` 면 멈춘다.

```bash
docker compose -p klassic-cpu-test -f compose.yaml run --rm -it web node dist/tools/createOperator.js --login cputest --name cputest
export SERVICE_API_KEY=$(docker compose -p klassic-cpu-test -f compose.yaml run --rm -T web node dist/tools/issueServiceKey.js --operator cputest 2>/dev/null | tail -1 | tr -d '\r')
case "$SERVICE_API_KEY" in gk_*) echo "key ok";; *) echo "key bad";; esac
docker compose -p klassic-cpu-test -f compose.yaml up -d --wait web
```

5) 공개 점검을 돌린다. 모두 통과해야 한다.

```bash
pwsh deploy/check-public.ps1 -Url http://127.0.0.1:9703 -Local
```

6) 브라우저로 `http://127.0.0.1:9703` 에 접속해 확인하고, 인식 중 `docker stats` 로 메모리를 잰다.

| 확인 | 통과 기준 |
|---|---|
| 가입 · 로그인 | 시험 계정으로 들어감 |
| 예시 4개 인식 | 대체 악보 없이 실제 엔진 결과 |
| 사진 · PDF 직접 올리기 | 예시 밖 입력 1개 이상 인식 |
| 편집 · 연주 | 고친 내용이 소리와 저장에 반영됨 |
| 4형식 내려받기 | MP3 · PDF · MIDI · MusicXML 파일이 열림 |
| model-api 메모리 | 최대값 기록 (대역 2.24GiB · 재구성판 2.29GiB 와 비교) |

7) 정리한다. 목록에 `klassic-cpu-test_` 로 시작하는 볼륨만 있는지 보고 지운다. 이름 없는 빈 볼륨이 하나 남을 수 있는데, 사용 중이 아니고 비어 있는지 확인한 뒤 지운다. `klassic_engines_cpu` 는 남긴다.

```bash
docker compose -p klassic-cpu-test -f compose.yaml down
docker volume ls -q | grep '^klassic-cpu-test_'
docker volume ls -q | grep '^klassic-cpu-test_' | xargs docker volume rm
unset ENGINES_VOLUME_NAME API_PUBLIC_PORT API_ADMIN_PORT SERVICE_API_KEY
```

**발표 반영**
- 위 표를 모두 통과하면 업데이트 계획에 넣는다. 예: "정간보 엔진을 CPU 전용으로 바꾸는 업데이트를 계획하고 있고, 업데이트 전에 임시 환경에서 시험했다. 엔진 볼륨은 6.08GB 에서 2.47GB 로 줄었고, 시험한 예시의 인식 결과는 같았다."
- 서버 PC 측정값이 나오면 크기 · 메모리를 그 값으로 바꾼다.
- 실제 서비스는 여전히 기존 엔진으로 돈다고 함께 말한다. 적용을 마친 기능으로 소개하지 않는다.
- 시험을 못 했거나 실패하면 코드 작업용 PC 결과만 말하거나 빼고, 시험하지 못한 항목을 그대로 밝힌다.

## api 코드만으로 엔진 새로 설치 (#138)

구조에서의 위치: 운영자의 `tools` 작업 → model-api의 `installer/` 이미지 → 외부 엔진 볼륨.
설치기는 `/scripts/`에서 실행하며, 서비스 실행 중에는 같은 볼륨을 읽기 전용으로 사용한다.
Audiveris는 이 설치기에 포함하지 않는다 (#102).

### 빈 시험 볼륨에서 먼저 확인

**운영 볼륨 이름을 쓰지 않는다. 설치기는 볼륨 이름 미지정과 `klassic_engines` 지정을 거부한다.**
#217 이후 운영 기본 이름 `klassic_engines_cpu` 는 설치기가 거부하지 않는다. 이 볼륨이 이미 있는 PC 에서 시험할 때는 다른 이름을 쓴다.

아래는 `api/`에서 Git Bash 또는 Linux 셸로 실행한다. Docker Compose와 인터넷 연결이 필요하고,
`api/.env.example` 형식으로 작성한 로컬 `.env`가 있어야 한다. 음원은 Git LFS로 실제 파일을 받는다.
**기존 `klassic_engines`에 시험 설치하지 않는다.** 프로젝트 이름만 바꾸어도 외부 엔진 볼륨은 분리되지 않으므로,
`ENGINES_VOLUME_NAME`도 반드시 별도로 지정한다.

```bash
export ENGINES_VOLUME_NAME=klassic_issue138_fresh
docker volume create "$ENGINES_VOLUME_NAME"
docker compose -p klassic-api-issue138 --env-file .env -f compose.yaml --profile tools build engines-installer
docker compose -p klassic-api-issue138 --env-file .env -f compose.yaml --profile tools run --rm --no-deps engines-installer

# 두 엔진을 연결한 서비스와 사이트를 띄운다. 기존 서비스와 포트가 겹치면 먼저 별도로 지정한다.
docker compose -p klassic-api-issue138 --env-file .env -f compose.yaml up -d --build --wait
```

사이트에서 오선보·정간보 예제를 각각 인식하고, 대체 악보가 아닌 실제 결과인지 확인한다.
API 결과 기준은 `route=recognize`, `fallback=false`다. 검증이 끝나면 같은 명령 조건으로 정리한다.
새 DB에는 서비스 키도 기존 「서비스 키 발급」 절차로 등록하고 `.env`의 `SERVICE_API_KEY`와 맞춘다.
이 설치기는 엔진만 설치하며 DB 사용자·서비스 키를 만들지 않는다.
`down -v`는 사용하지 않는다. 시험용 엔진 볼륨도 별도 확인 전에는 보존한다.

```bash
docker compose -p klassic-api-issue138 --env-file .env -f compose.yaml down
unset ENGINES_VOLUME_NAME
```

새 PC의 정식 설치도 같은 순서이며, 검증 후 사용할 **빈** 엔진 볼륨 이름을 명시한다.
#217 이후 새 PC 는 기본 이름 `klassic_engines_cpu` 로 설치하면 설치가 끝난 뒤 그대로 쓴다 (`구축방법.md` 4절).
기존 설치를 새 버전으로 덮어쓰거나 자동 교체하는 명령은 아니다. 컨테이너 내부 엔진 경로는 기본
`/opt/gugak-engines`를 유지한다. 정간보 Python도 볼륨의 `.uv-python`에 설치하므로,
설치할 때와 실행할 때 이 마운트 경로가 같아야 한다. 설치 결과 `homr/`, `jeongganbo/`는
각 어댑터가 찾는 폴더 이름과 일치한다.

### 고정 항목과 실패 처리

- homr 0.7.0: `installer/locks/homr/uv.lock`을 `uv sync --frozen`으로 설치하고, ONNX 6개 파일의 크기·SHA-256을 검사한다.
- 정간보: `e95045fce5ab151fc4b87d5be86c4ac5f7621f4c` 커밋, Python 3.8.20,
  `Pipfile.lock`에서 옮긴 버전·해시가 있는 `requirements.lock.txt`를 사용한다.
- 정간보 체크포인트 v1.0.0 압축 파일 SHA-256:
  `f0e0d44a7ad54b7389b02f871e825d3ae439c5dda1a8f189916c727795a251bb`.
  압축 해시를 확인한 다음 지정된 모델·설정·토크나이저 3개만 꺼내 개별 해시도 검사한다.
- 각 엔진의 의존성 검사와 모델 로딩·해시 검사가 끝나야 `INSTALL_MANIFEST.json`을 기록한다.
  재실행하면 잠금·버전·가중치를 확인하고 기존 설치를 유지한다. 같은 엔진의 동시 설치는 파일 잠금으로 거부한다.
- 완료 표식이 없는 기존/부분 설치는 자동으로 건너뛰거나 덮어쓰지 않고 실패한다.
  로그에서 원인을 확인한 뒤 **새 시험 볼륨 이름으로 다시 시도**한다. 운영 볼륨을 삭제해서 해결하지 않는다.
- 설치기는 UID 1000, 읽기 전용 루트, 추가 권한 없이 실행하며 DB 비밀번호·API 키를 받지 않는다.
  쓰기 범위는 엔진 볼륨과 일회성 `/tmp` 볼륨이다. 큰 패키지 다운로드가 RAM을 차지하지 않도록
  `/tmp`는 tmpfs 대신 디스크 볼륨이며, `run --rm` 종료 때 해당 익명 볼륨을 정리한다.

### 시간 · 디스크 기준

#217 부터 정간보는 CPU 전용 고정 목록으로 설치한다. 2026-12-09 노트북(TUF_FX505DT) Docker Desktop/Linux amd64에서
빈 볼륨 설치는 **278초(약 4분 38초)**였다 (이미지 빌드 제외, homr 포함 전체, 그중 정간보 단계 198초, 네트워크 속도에 따라 달라짐).
설치 후 볼륨은 **2,441,720,810바이트, 약 2.27GiB**였다 (homr 506MB · jeongganbo 1,864MB · `.uv-python` 67MB).

이전 기준 (#138, GPU 포함 목록): 2026-11-03 로컬 Docker Desktop/Linux amd64에서 빈 볼륨 설치는 약 8분 31초,
설치 후 볼륨은 6,001,166,154바이트(약 5.59GiB)였다. 그때는 기존에 검증된 의존성을 그대로 재현해 정간보를 CPU로 실행해도
CUDA 관련 패키지(`nvidia-*` · `triton`)가 들어 있었다. CPU 전용 목록은 #217 에서 검증한 뒤 바꿨다.

설치 중에는 이미지·다운로드 캐시 공간도 필요하다. 최종 볼륨 크기만큼만 남겨 두면 부족할 수 있으므로
작업 전 최소 20GB의 여유 공간을 권장한다 (설치 중 최대 디스크 사용량은 별도 미측정).

같은 임시 볼륨으로 전체 Compose를 빌드·실행해 healthy를 확인했다. 외부 API에서 오선보 1쪽(약 71초),
정간보 PDF 2쪽(약 89초)이 모두 `route=recognize`, `fallback=false`로 완료됐다
(로컬 환경의 접수부터 결과 생성까지, 서버 성능 보장값 아님).
브라우저에서도 로그인 → 예시 선택 → 실제 결과 악보 표시 → 재생 시간 증가를 확인했다.
설치기 재실행은 기존 설치를 유지했고, 회귀 시험 7개(당시 수)도 통과했다. 실제 서버 볼륨은 변경하지 않았다.

설치기의 손상 다운로드·링크 파일·부분 설치·잠금 변경 회귀 시험은 `api/`에서 실행한다.
시험 컨테이너는 실제 엔진 볼륨이나 네트워크에 연결하지 않는다. #217 부터 11개다 (CPU 전용 목록 검사 `CpuLockTest` 4개 추가).

```bash
docker run --rm --network none --read-only --tmpfs /tmp \
  -v "$(pwd)/services/model-api/installer/tests:/tests:ro" \
  --entrypoint python klassic/engines-installer:0.2.3 \
  -B -m unittest discover -s /tests -v
```

## 정간보 엔진 CPU 전용 기본값 (#217)

구조에서의 위치: #138 설치기의 정간보 고정 목록(`services/model-api/installer/locks/jeongganbo/requirements.lock.txt`) → 외부 엔진 볼륨 → model-api 가 읽기 전용으로 붙인다.
model-api 코드는 바꾸지 않았다. 이미지는 `klassic/model-api:0.2.3` 그대로다.

**바뀐 것**
- 고정 목록에서 `nvidia-*` 11개 · `triton` 을 뺐다. torch · torchvision 은 공식 CPU 빌드(`download.pytorch.org/whl/cpu`, 2.0.1+cpu · 0.15.2+cpu)의 주소와 SHA-256 으로 고정했다. `--require-hashes` 는 그대로다. `cmake` · `lit` 는 시험한 구성 그대로 남겼다.
- 설치기는 `uv pip check` 뒤에 `torch.version.cuda is None` 과 nvidia · triton 배포판이 없는지 검사한다. 걸리면 완료 표식을 남기지 않고 멈춘다.
- `installer/locks/sources.json` 의 `jeongganbo.variant` 가 `cpu` 다. 설치기는 이 값을 `INSTALL_MANIFEST.json` 에 남긴다.
- 설치기 이미지 `klassic/engines-installer:0.2.3`. 엔진 볼륨 기본 이름 `klassic_engines` → `klassic_engines_cpu` (`services/model-api/compose.yaml`).
- 설치기는 여전히 이름 미지정과 `klassic_engines` 를 거부한다. `klassic_engines_cpu` 는 거부하지 않는다.
- 설치기 회귀 시험 11개 (`CpuLockTest` 4개 추가).

**시험 결과 (2026-12-09, 노트북 TUF_FX505DT · Docker Desktop, 사용자 지시로 Claude 가 실행)**

| 확인 | 결과 |
|---|---|
| 회귀 시험 | `engines-installer:0.2.3` 에서 11개 통과. 옛 0.2.2 이미지(GPU 목록)로 같은 시험을 돌리면 `CpuLockTest` 가 실패한다 (failures=1 · errors=2) — 검사가 실제로 잡는다 |
| 빈 볼륨 설치 | 시험 볼륨 `klassic_engines_cpu_t217` 에 설치기만으로 278초 (이미지 빌드 제외, homr 포함 전체, 정간보 단계 198초) |
| 볼륨 크기 | 2,441,720,810 B (약 2.27GiB) — homr 506MB · jeongganbo 1,864MB · `.uv-python` 67MB. GPU 포함 설치는 6,001,166,154 B (11-03) |
| 설치 검사 | `uv pip check` 통과 (101 패키지) · torch 2.0.1+cpu · CPU 전용 검사 통과 · `INSTALL_MANIFEST.json` 에 `variant: cpu` |
| 결과 비교 | model-api 0.2.3 의 정간보 어댑터에 같은 그림을 넣고 볼륨만 바꿨다. `ok_jeongganbo.png` · `F18_empty_jeonggan_grid.png` · 타령 PDF 2쪽(200dpi), 4쪽 모두 `klassic_engines` 와 결과 종류(outcome) · 신뢰도 · 음표 수 · MusicXML 해시(무작위 ID · 시각 제외)가 같다 |
| 쪽당 시간 | 비슷하다 — 13.0/13.1초 · 10.9/10.5초 · 8.2/9.2초 (`klassic_engines` / t217) |
| 모델 불러오기 | 9.9초 → 13.7초 (약 +4초, 시작할 때 한 번) |
| 운영 서비스에 붙이기 | 실제 서비스 `klassic-api` 의 model-api 만 `ENGINES_VOLUME_NAME` 을 바꿔 다시 띄웠다. t217 · `klassic_engines`(되돌리기) · `klassic_engines_cpu`(12-08 `build-cpu-engines.sh` 로 만든 지금 운영 볼륨) 셋 다 healthy · 읽기 전용 마운트 · `/v1/omr/jeongganbo` · `/v1/omr/staff` 200 · `fallback=false` (정간보 약 19~22초, 오선보 약 30~33초) |

**되돌리기** (Git Bash · `api/` 폴더) — 기존 볼륨은 지우지 않는다. GPU 포함 옛 설치로 돌아가려면 model-api 만 다시 만든다. model-api 가 Healthy 면 정상이다.

```bash
ENGINES_VOLUME_NAME=klassic_engines docker compose up -d --wait model-api
```

- 계속 쓰려면 `api/.env` 의 `ENGINES_VOLUME_NAME` 을 `klassic_engines` 로 적는다.
- model-api 는 `INSTALL_MANIFEST.json` 을 검사하지 않는다 (읽는 곳은 설치기와 `deploy/backup.sh` 뿐). 그래서 완료 표식이 다른 옛 볼륨으로 되돌려도 뜬다.

**남은 것**
- 정간보 Python 3.8.20 은 지원이 끝난(EOL) 판이다. 고정 커밋 · torch 2.0.1 과 맞춰 이번 범위에서는 그대로 두었다. 올리는 일은 다음 과제다.

## proto_type 없는 새 환경 시험 (#144, 2026-11-04)

새로 클론한 저장소에서 `proto_type/` 을 지운 뒤 `api/` 만으로 빌드 · 기동 · 엔진 설치 · 인식 · 내보내기 · 공유 · 외부 키까지 돌렸다. **원본 폴더와 실제 서비스 볼륨은 건드리지 않았다.**

**구성**

| 항목 | 값 |
|---|---|
| 코드 | main `4a74780` (#150 ~ #153 병합 후) 새 클론, 사본에서만 `proto_type/` 삭제 |
| PC | 코드 작업용 PC (Ryzen 5 7500F · Docker 6코어 · 31GiB · amd64 · GPU 없음). **서버 PC 측정값이 아니다** |
| 프로젝트 · 포트 | `-p klassic-standalone-test -f compose.yaml` · 9713 · 26311 |
| `.env` | 임시 값으로 새로 만듦 (비밀값은 무작위 생성, 시험 뒤 삭제) · 이미지 태그 `issue144` 로 분리 |
| 엔진 | 빈 볼륨 `klassic_issue144_engines` 에 #138 설치기로 새로 설치 |
| DB | 새 볼륨 — 마이그레이션 → 운영자 · 서비스 키 · 외부 키 · 라이선스 승인 모두 이 임시 DB 에서만 |

**결과 — 모두 통과**

| 확인 | 결과 |
|---|---|
| 런타임 경로의 `proto_type` | **0건** — `api/` 안 59건은 모두 주석 · 문서 · 시험 주석 (compose 머리 주석, `vite.config.ts` 주석, 마이그레이션 머리말 등) |
| 이미지 빌드 | backend · frontend · model-api · api-demo · engines-installer 5개 성공 (빌드 캐시 재사용, 25초 · 27초) |
| 엔진 설치 (#138) | 3분 6초 · homr 23초 · 정간보 160초 · 두 엔진 `INSTALL_MANIFEST.json` 생성 · 볼륨 6,001,168,548 B (#138 기록과 2,394 B 차이) |
| 기동 | 23초 뒤 db · web · admin · model-api · frontend 모두 Healthy |
| 공개 점검 `check-public.ps1 -Local` | 15개 모두 통과 (인식 · 렌더링 경로가 재구성판임을 확인) |
| 예시 3개 인식 | 아리랑 세마치 9.2초 · 미뉴에트 8.1초 · 타령 PDF 2쪽 8.1초 — 모두 `route=recognize` · `fallback=false` · `trust` (homr 0.7.0 · `jeongganbo-omr@e95045f+ckpt-v1.0.0`) |
| 직접 올리기 (타령 PDF) | upload-check 통과 → 7.1초 · `recognize` · 대체 아님 |
| 4형식 (오선보 · 정간보, 전조 +2 편집) | MIDI · MusicXML 바로, PDF 1.2~2.2초 (`verovio 5.7.0-7135340`), MP3 2.6~3.1초 (`fluidsynth 2.3.1+lame3.100`) — 파일 머리 확인 |
| 라이선스 승인 전 MP3 | 웹 내보내기에 「팀 내부 시연용」 안내가 붙음 · 도구 상태 「외부 키 MP3 보류」 |
| 공유 | 공유하기 200 → 다른 계정의 공유 목록에 1건 · 공유 악보 받기 200 |
| 외부 키 (승인 후) | 키 없음 401 · 접수 202 → 7.3초 완료 · `recognize` · 대체 아님 · MusicXML · MIDI · MP3 파일 3개 받음 · 다른 키로 상태 조회 404 · `/api/v1/shared-scores` 200 |
| model-api 메모리 | 웹 흐름 중 최대 1.958GiB (`mem_limit` 4g, 2초 간격 `docker stats`) |

**발견한 것**

- **외부 키 결과의 파일 주소에 포트가 빠진다.** `http://127.0.0.1/api/v1/files/<token>` 처럼 나온다 (입구가 9713 인데 포트 없음). Nginx 가 `proxy_set_header Host $host` 로 넘겨 포트가 떨어지고, model-api 가 `request.url_for` 로 주소를 만든다. 공개 주소(Funnel HTTPS 443)는 기본 포트라 영향이 없을 것으로 보지만 (추정), 로컬 · 임시 프로젝트 · 9603 직접 접속에서는 주소를 그대로 열 수 없다. `$http_host` 로 바꾸는 방안을 별도 이슈로 검토한다. 이번 시험은 주소의 경로만 떼어 받았다.
  - **조치 (#154, 2026-11-21):** `deploy/nginx/proxy.conf` 가 `Host` · `X-Forwarded-Host` 를 `$fwd_host` 로 넘긴다 — 클라이언트가 보낸 `Host` 를 포트까지 그대로 쓰고(`$http_host`), 머리글이 없는 요청(HTTP/1.0)만 `$host` 로 대신한다. 이전 값: 둘 다 `$host`(포트 없음). 되돌리는 방법: 두 줄을 `$host` 로 되돌리고 `docker compose exec frontend nginx -s reload`. 이미지를 다시 만들 필요는 없다(`deploy/nginx` 를 읽기 전용으로 붙이므로 Nginx 만 다시 읽힌다).
  - **확인한 것** (임시 프로젝트 `klassic-exp`, 입구 9703, 외부 키로 `POST /api/v1/performances`): 수정 전 파일 주소가 `http://127.0.0.1/api/v1/files/…` 로 포트가 없고 그대로 열면 연결 실패 → 수정 후 `http://127.0.0.1:9703/api/v1/files/…` 이고 musicxml 31,208B · midi 1,049B 가 200 으로 받아진다. 같은 프로젝트에서 `check-public.ps1 -Url http://127.0.0.1:9703 -Local` 15개 항목 모두 통과. `Host: example.tailnet.ts.net`(Funnel 처럼 포트 없음)을 보내면 주소도 포트 없이 나와 달라지지 않고, HTTP/1.0(Host 없음)도 `/api/health` 200. 백엔드(web)는 `Host` 를 읽지 않아(`req.headers.host` · `hostname` 사용 없음, 코드 검색) 쿠키 · 접속 주소 기록에는 영향이 없다. **확인하지 못한 것:** 실제 공개 주소(Funnel HTTPS) — 리허설(#49) 범위, 관리자 server(`admin/admin.conf` 의 `Host $host`)는 파일 주소를 만들지 않아 바꾸지 않음.
- Git Bash 에서 임시 폴더(`AppData\Local\Temp\...`) 아래 사본을 빌드하면 Compose 5.6 의 bake 가 `--allow=fs.read=...` 권한을 요구하며 멈췄다. 같은 명령이 PowerShell 에서는 되고, 원래 저장소 경로에서는 Git Bash 로도 된다. 경로 문제로 보이며 프로젝트 코드와는 관계없다 (추정).
- `compose run` 뒤에 이름 없는 빈 볼륨 2개가 남았다 (위 「CPU 전용 엔진 볼륨 시험」 7번과 같은 현상).

**선행 이슈 상태:** #138 · #139 · #140 · #143 완료(병합). **#141 (엔진 볼륨 백업) · #142 (engine-selftest 이미지) 는 열린 채로 시험했다.** `engine-selftest` 는 아직 v0.1.1 이미지(`klassic/klassic-model-api:0.1.1`, `pull_policy: never`)를 쓰므로 그 이미지가 없는 PC 에서는 실행되지 않는다 (추정 — 이 PC 에는 이미지가 있어 확인하지 못함). 기본 서비스 · 설치기와는 관계없다.

**시험하지 않은 것:** 브라우저 화면 · 소리 (#49 범위), 외부 Funnel, 동시 사용, 빌드 캐시 없는 빌드 시간, 엔진 볼륨 백업 · 복원 (#141).

**정리:** 컨테이너 · 네트워크와 `klassic-standalone-test_*` 볼륨 3개는 지웠다. 남은 것 — 빈 익명 볼륨 2개, 이미지 `*:issue144` 5개, 새로 설치한 엔진 볼륨 `klassic_issue144_engines` (6.0GB, 서버 전환이나 #141 시험에 다시 쓸 수 있어 남김).

## homr 작업자 2개 시험 · 첫 쪽 미리보기 (2026-11-04)

여러 쪽 악보는 쪽마다 차례로 읽는다 (homr 상주 작업자 1개). 작업자를 2개로 늘려 쪽을 동시에 읽으면 빨라지는지 실제로 쟀다. **빨라지지 않아서 늘리지 않았다.** 그 대신 먼저 변환된 쪽을 전체 결과 전에 화면에 보이도록 바꿨다.

**측정 구성**

| 항목 | 값 |
|---|---|
| PC | 노트북 (Ryzen 7 3700U · Docker **4코어** · 메모리 3.83GiB + 스왑 2GiB · GPU 없음). **서버 PC 측정값이 아니다** — 서버 PC 도 Docker 4코어(16GB) |
| 방법 | 실행 중인 model-api(`0.2.3`, `mem_limit` 4g) 컨테이너 안에서 homr 가상환경 파이썬으로 `homr_runner.py` 를 따로 띄워 같은 4쪽을 인식. 0.1초마다 작업자 RSS + 스왑, cgroup `memory.current` · `swap.current`, `cpu.stat`, `/proc/vmstat` 스왑 입출력 기록 |
| 입력 | 오선보 4쪽 — 아리랑 세마치 · 미뉴에트 (`services/backend/assets/examples`) · `ok_staff.png` (`shared/fixtures/upload`) · 아리랑 98 1000px (`proto_type` 예시) |
| 비교 | ① 작업자 1개가 차례로 (지금 방식) ② 작업자 2개가 동시에 ③ ②에 작업자마다 onnxruntime 스레드 2개 제한 (homr 코드는 고치지 않고 `InferenceSession` 기본값만 바꾼 측정용 감싸기) |

**결과** — 4쪽 모두 정상 인식, OOM 0건

| 구성 | 4쪽 시간 | ① 대비 | CPU 평균 | homr 작업자 최대 (RSS+스왑) | 스왑 내보냄 |
|---|---|---|---|---|---|
| ① 작업자 1개 · 차례로 | 123.8초 · 132.4초 (2회) | 기준 | 3.3코어 | 1.72GB | 9MB |
| ② 작업자 2개 · 동시 | **164.1초 · 164.0초** (2회) | **약 32% 느림** | 2.9코어 | **3.09GB** (1개당 약 1.6GB) | 428MB |
| ③ 작업자 2개 · 스레드 2개씩 | 117.2초 | 약 5% 빠름 | 3.0코어 | 3.07GB | 559MB |

- **CPU 가 먼저 막힌다.** 작업자 1개가 이미 4코어 중 3.3코어를 쓴다. onnxruntime 은 코어 수만큼 스레드를 쓰므로 2개면 4코어에 스레드 8개가 겹친다 — 동시에 읽는 쪽 하나가 30초 안팎에서 65~95초로 늘었다. 스레드를 나눠도 5% 남짓이다.
- **메모리도 한도를 넘는다.** homr 작업자는 대기 약 0.8GB, 인식 중 1개당 약 1.6GB. 대기 중 컨테이너에서 homr 를 뺀 나머지가 약 1.44GB 라서, 2개가 동시에 읽으면 약 1.44 + 2 × 1.6 ≈ **4.6GB** 로 `mem_limit` 4g 를 넘는다. 렌더링(6건 동시 3.35GiB)이 겹치면 더 커진다.
- 측정 때 운영 homr 작업자(대기 0.8GB)가 따로 떠 있어 cgroup 합계(최대 RAM 3.37GB + 스왑 → 5.06GB)는 실제 2개 구성보다 그만큼 크다. 위 4.6GB 는 그 몫을 뺀 추정이다. 이 PC 는 VM 메모리가 작아 ②③ 에 스왑이 섞였지만, 스왑이 없던 ① 에서 이미 CPU 가 3.3코어로 차 있어 결론은 같다.
- 다시 볼 조건: Docker 에 6~8코어를 배정할 수 있을 때 작업자 2개 · 스레드를 코어 절반씩으로 다시 잰다. 그때는 `mem_limit` 도 약 6g 가 필요하다.

**바꾼 것 — 첫 쪽 미리보기**

```text
model-api  쪽마다 끝나면 먼저 변환된 쪽 하나를 메모리에 둠 (웹 요청 · 2쪽 이상만, 끝나면 지움)
           └ GET /v1/internal/omr/preview/{request_no}  서비스 키 전용 · 공개 gateway 는 막힘
backend    /v1/omr/* 응답을 기다리는 동안 위 경로를 읽어 받으면 멈춤 — 처음 30초는 3초마다, 그 뒤 10초마다 (#210 · 메모리, 다시 켜지면 사라짐)
           └ 상태 RequestStatus.preview · GET /api/requests/{no}/preview (없으면 409 no_preview)
frontend   변환 중 화면에 "3쪽 중 1쪽 읽음" + 먼저 변환된 쪽 악보 · 연주 막대 · 악기 바꾸기 (2026-11-05, #181)
           └ 바꾼 악기는 같은 요청의 편집 기록(성부 번호)에 남아 전체 악보에 이어진다 · 3단계 이동 · 저장은 전체 결과 뒤
```

- DB · 파일 · 마이그레이션은 없다. 미리보기를 못 받아도 전체 결과는 원래대로 나온다.
- 미리보기를 물을 때마다 model-api `api_call_log` 에 한 줄 남는다 (받으면 멈춤 — 2쪽 이상 요청 하나에 첫 쪽 시간 ÷ 3 줄 안팎). 30초가 지나도 미리보기가 없으면(대기열 · 느린 쪽) 간격을 10초로 늦춘다 (#210 — 5분 기다리면 100줄 → 37줄).

**전체 흐름 확인** (같은 노트북, `klassic/model-api:0.2.4-preview` · `klassic/backend:preview` · `klassic/frontend:preview`, 컨테이너 이미지 ID 대조 일치)

| 확인 | 결과 |
|---|---|
| 3쪽 사진 올리기 (아리랑 세마치 · 미뉴에트 · 아리랑 98) | **48초**에 상태 `converting` · `preview {page_no:1, page_count:3}` · 쪽 상태 `converted, pending, pending` → 미리보기 MusicXML 20,365B |
| 전체 결과 | **119초** `completed` · 대체 아님 · 3쪽 모두 `converted` · MusicXML 72,578B · `preview` null |
| 끝난 뒤 미리보기 | 409 |
| 시험 | model-api pytest 332개 · ruff · backend vitest 194개 (시험용 DB 프로젝트 `klassic-api-test`) · frontend vue-tsc · vitest 298개 통과 |

사용자는 3쪽 요청에서 결과 악보를 처음 보기까지 119초 → 48초로 기다린다 (전체 완료 시간은 같다).

**시험하지 않은 것:** 서버 PC · 정간보 여러 쪽 실제 엔진 · 브라우저 화면 눈으로 확인 · 종류 확인 질문과 미리보기가 겹치는 경우의 실제 엔진 흐름.

**정리:** 측정 스크립트와 `/tmp/bench` 는 지웠다. 측정 때문에 model-api 스왑이 0.72GB → 1.7GB 로 늘었으나 컨테이너를 다시 만들며 풀렸다. 미리보기 브랜치는 #168(30쪽) 병합 전 main 에서 갈라져, 확인 뒤 원래 이미지로 되돌렸다 — `MODEL_API_IMAGE=klassic/model-api:0.2.3 docker compose up -d --no-deps web frontend model-api` (`APP_TAG` 없이 = `dev`), 컨테이너 이미지 ID 대조 일치. 미리보기 이미지 `*:preview` · `model-api:0.2.4-preview` 는 지우지 않았다 (병합 뒤 판본 태그로 다시 빌드한다). 시험 계정 `preview-test-*@example.com` 1개가 개발 DB 에 남아 있다.

## 백업 · 복원 (#97)

**자동으로 돌지 않는다.** 사람이 정한 때 실행한다. 권장 시점: 발표 리허설 전 · 발표 직전 · 마이그레이션이나 큰 변경 전.

- 담는 것: DB(`db.sql.gz`) · `storage` · `model-storage` · `MANIFEST.txt`(해시 · 커밋 · 행 수)
- `-e` 를 주면 엔진 볼륨도 담는다 (#141): `engines.tar.gz` · `engines.sha256`(파일 해시 목록) · `engines.links`(링크 목록). `MANIFEST.txt` 에 두 목록의 해시와 볼륨 이름 · 파일 수 · 설치 기록(`INSTALL_MANIFEST.json`) 유무가 들어간다. 약 2.8GB · 6분이라 기본으로는 담지 않는다.
- 담지 않는 것: `api/.env` 는 따로 보관한다. 음원은 저장소에 있다.
- 비밀번호는 컨테이너 안 환경변수로만 쓴다. 명령줄 · 파일 이름 · 출력에 나오지 않는다.

**백업** (서버 PC · Git Bash · `api/` 폴더) — 서비스를 멈추지 않는다. 기본 위치 `D:\klassic-backup\<시각>\`. 끝에 `완료:` 가 나오면 정상이다. 중간에 실패하면 `.incomplete` 폴더만 남고, 복원은 이 폴더를 거부한다.

```bash
bash deploy/backup.sh
```

**복원 시험** — 새 프로젝트에 되살린다. 실제 서비스 이름(`klassic-api`)과 이미 볼륨이 있는 프로젝트는 스크립트가 거부한다. 끝에 `완료:` 가 나오면 정상이다.

```bash
bash deploy/restore.sh -p klassic-api-restore -i /d/klassic-backup/<시각>
```

**복원한 프로젝트 띄우기** — 실제 서비스와 포트가 겹치지 않게 바꾼다. 모든 서비스가 Healthy 면 정상이다.

```bash
API_PUBLIC_PORT=9623 API_ADMIN_PORT=26221 docker compose -p klassic-api-restore -f compose.yaml up -d --wait
```

**시험 결과 (2026-11-03, 임시 프로젝트):** 인식 · 내보내기 · 공유까지 만든 프로젝트를 백업해 다른 프로젝트에 복원했다. 행 수 일치, 같은 계정 로그인, 내 악보 · 결과 악보 · 내려받기 · 공유 악보 모두 200, DB 와 파일 일치. 틀린 비밀번호는 401. 덤프 · 기록에 비밀번호 없음.

**시험하지 않은 것 (#97):** 실제 서비스 볼륨을 되돌리는 절차, 다른 PC 에서 복원. 큰 볼륨(엔진 6GB)의 소요 시간은 #141 에서 쟀다.

### 엔진 볼륨 백업 · 복원 (#141)

엔진 볼륨은 프로젝트 밖의 외부 볼륨이라 이름으로 고른다 (`-E`, 기본 `klassic_engines_cpu` — #217. 옛 GPU 포함 볼륨은 `-E klassic_engines`). 백업은 볼륨을 **읽기 전용**으로만 연다.

**백업** (서버 PC · Git Bash · `api/` 폴더) — 끝에 `완료:` 가 나오고, 그 위에 `엔진: 파일 <수> · 링크 <수>` 가 보이면 정상이다.

```bash
bash deploy/backup.sh -e
```

**엔진만 복원** — 실제 서비스(`klassic-api`)의 엔진을 잃었을 때 쓴다. **새 이름**의 볼륨에만 풀고, 파일 해시 · 링크 목록이 백업과 같아야 `완료:` 가 나온다. 이미 있는 볼륨(실제 `klassic_engines_cpu` · `klassic_engines` 포함)은 거부한다.

```bash
bash deploy/restore.sh -i /d/klassic-backup/<시각> -E klassic_engines_restored
```

복원한 볼륨을 붙인다. model-api 가 Healthy 면 정상이다. 되돌리려면 같은 명령을 `ENGINES_VOLUME_NAME=` 없이 실행한다.

```bash
ENGINES_VOLUME_NAME=klassic_engines_restored docker compose up -d --wait model-api
```

- 새 프로젝트에 DB · 파일과 함께 복원할 때는 `-p <새 프로젝트>` 와 `-E <새 볼륨>` 을 같이 준다.
- 해시가 다르면 `엔진 파일 해시가 백업과 다르다` 로 멈춘다. 그 볼륨은 쓰지 않고 이름을 확인한 뒤 지운다. 다시 할 때는 새 이름을 쓴다.
- 엔진 백업이 없으면 #138 설치기로 새로 설치한다 (위 「api 코드만으로 엔진 새로 설치」).

### 엔진 볼륨이 없을 때

| 증상 | 근거 | 조치 |
|---|---|---|
| `docker compose up -d` 가 바로 `external volume "klassic_engines_cpu" not found` 로 끝난다 (#217 전 기본값이면 `klassic_engines`) (끝 코드 1) | model-api 의 `engines` 볼륨이 `external: true` 라 Compose 가 새로 만들지 않는다. **컨테이너 · 네트워크를 하나도 만들지 않고** 멈춘다 | ① 엔진 백업이 있으면 「엔진만 복원」 → `ENGINES_VOLUME_NAME` 로 붙인다 ② 없으면 #138 설치기로 새 볼륨에 설치 |

- `docker compose config` 는 볼륨이 있는지 검사하지 않아 통과한다. 이 증상은 `up` 에서만 보인다.
- 엔진을 쓰지 않는 서비스만 이름을 지정해 띄우면(`up -d db`) 뜬다. 화면 · 인식은 model-api 가 있어야 한다.
- 이름이 틀린 경우도 같은 문구다 (`ENGINES_VOLUME_NAME` 오타). 먼저 `docker volume ls` 로 이름을 본다.

### #141 시험 결과 (2026-11-04, 코드 작업용 PC · 임시 프로젝트)

| 확인 | 결과 |
|---|---|
| 엔진 없음 | `ENGINES_VOLUME_NAME=klassic_issue141_missing` 로 `up -d --wait` → `external volume "klassic_issue141_missing" not found` · 끝 코드 1 · 만든 것 없음. `up -d db` 는 뜸 · `config --quiet` 는 통과 |
| 백업 `-e` | 시험 엔진 볼륨(`klassic_issue144_engines`, #144 에서 설치) — **6분 23초 · 2.8GB** (엔진 2.99GB 압축) · 파일 41,794 · 링크 1,057 · 두 엔진 설치 기록 있음 |
| 복원 `-p` + `-E` | **4분 41초** · 엔진 파일 해시 · 링크 목록이 백업과 같음 · DB 행 수 일치 (계정 3 · 요청 4 · 업로드 4 · 공유 1) |
| 복원한 엔진으로 기동 | 13초 뒤 모두 Healthy · 엔진 볼륨 읽기 전용 · 공개 점검 15개 통과 · 예시 3개와 PDF 직접 올리기 모두 `recognize` · 대체 아님 (9.2~10.3초) |
| 거부 | 이미 있는 볼륨(`klassic_engines`) · 실제 서비스 프로젝트 · 엔진 없는 백업 · 인자 없음 — 모두 아무것도 만들지 않고 멈춤 |
| 검사기가 불일치를 잡는가 | 해시를 일부러 틀린 작은 가짜 백업 → `엔진 파일 해시가 백업과 다르다` · 끝 코드 1. 맞는 해시로는 통과 |

- 실제 `klassic_engines` 는 거부 시험에서 이름만 대조했고 열지 않았다.
- 시험하지 않은 것: 실제 서비스 볼륨 백업 실행(필요한 시점에 사람이 정한다), 다른 PC 로 옮겨 복원, 서버 PC(노트북)에서의 소요 시간.

## 관리자 API — 접속 허용 범위 · 운영자 로그인 (#100)

관리자 API(`/admin/*`)의 첫 묶음이다. 계정 · 키 · 설정 · 모델 등 나머지는 #100 의 다음 PR 에서 붙는다. 운영자 계정은 지금처럼 명령줄로만 만든다 (`createOperator`, backend README 「운영 명령줄 도구」).

**지금 되는 것:** `POST /admin/login` · `POST /admin/logout` · `GET /admin/me` · `POST /admin/service-key`. 그 밖의 `/admin/*` 는 로그인 전에 401, 로그인 뒤에는 404(아직 없음)다.

**접속 허용 범위** — `api/.env` 의 `ADMIN_ALLOWED_CIDRS`(쉼표로 나눈 CIDR). 범위 밖이면 `403 ADMIN_NETWORK_DENIED`(G5)이고 사건은 `gate_event` 에 주소 **해시**만 남는다.

| 항목 | 값 |
|---|---|
| 기본값 | `127.0.0.1/32,::1/128,172.16.0.0/12` (같은 PC + Docker 사설 대역) |
| 왜 172.16.0.0/12 | 관리자 포트는 호스트 `127.0.0.1` 에만 열리지만, Docker 포트 전달로 들어온 접속은 Nginx 에 **compose 네트워크 게이트웨이(172.x.0.1)** 로 보인다. 2026-11-04 코드 작업용 PC(Docker Desktop)에서 실측: `172.18.0.1` |
| 잘못된 값 | 항목이 하나라도 CIDR 이 아니거나 비어 있으면 **admin 이 시작하지 않는다**(키 이름만 알리고 값은 출력하지 않음). 일부만 적용해 범위가 넓어지는 일이 없다 |
| 그대로 통과 | `/admin/health` — 컨테이너 healthcheck 용이고 준비 여부만 알린다 |
| 접속 주소 헤더를 믿을 상대 | `ADMIN_TRUSTED_PROXIES`(기본 `loopback,frontend`) — 관리자 Nginx 가 있는 `frontend` 서비스와 컨테이너 안(loopback)만. **다른 컨테이너가 Nginx 를 거치지 않고 관리자 포트에 직접 붙어 `X-Forwarded-For` 를 꾸며도 믿지 않고** 그 연결의 실제 주소로 판정한다(PR #167 리뷰). 서비스 이름은 Docker 이름 풀이로 주소를 알아내고, **푼 주소는 10초 동안만 믿는다**(컨테이너를 다시 만들면 주소가 바뀌고 이전 주소가 다른 컨테이너에 배정될 수 있어서 — PR #167 리뷰 2차). 유효기간이 지난 주소는 그 주소에서 요청이 와도 이름을 다시 풀고(풀이는 2초 이상 간격 · 동시 요청은 한 번), 풀이에 실패하면 믿지 않는다. 이름을 못 풀면 loopback 밖은 믿지 않는다. 잘못된 값이면 시작하지 않는다. web 용 `TRUST_PROXY`(사설망 전체)와 별개다 |

**접속 주소는 헤더가 아니라 실제 접속 주소다.** 관리자 Nginx(`deploy/nginx/admin/admin.conf`)는 `X-Forwarded-For` 를 믿지 않고 실제 TCP 접속 주소로 덮어써 넘긴다. 이전에는 `set_real_ip_from` 이 compose 게이트웨이를 신뢰해서, 접속자가 `X-Forwarded-For: 10.1.1.1` 을 직접 보내면 범위 검사를 우회할 수 있었다(아래 시험 결과). 앞에 프록시를 두면 그 프록시의 주소만 `set_real_ip_from` 에 넣는다(대역 전체를 넣지 않는다).

**로그인 · 세션**
- 일반 계정으로 로그인하고 `operator` 역할이 있어야 한다. 쿠키 `gugak_admin` — 서명 · HttpOnly · SameSite=Strict · 8시간, 요청마다 DB 에서 계정 · 역할 · 운영자 사용 여부를 다시 본다(역할을 빼면 다음 요청부터 401).
- 처리 설정의 `login_max_failures` 번 틀리면 `login_lock_minutes` 분 잠금(423). 사용자 로그인과 같은 계정 표를 쓴다.
- **admin 컨테이너를 다시 띄우면 모든 운영자가 다시 로그인해야 한다.** 로그아웃한 쿠키를 막아 둔 목록이 메모리에만 있어서, 쿠키에 프로세스 시작 표식을 넣어 재시작 때 이전 쿠키를 모두 무효로 한다. (이 표식이 없던 첫 구현은 재시작 뒤 로그아웃했던 쿠키가 200 으로 되살아났다 — 실측.)
- 서비스 키(`POST /admin/service-key`)는 명령줄 도구 `issueServiceKey` 와 같은 함수다. 원문은 응답에서 한 번만 나오고(`Cache-Control: no-store`), 발급해도 `api/.env` 의 `SERVICE_API_KEY` 를 바꾸고 web 을 다시 만들어야 적용된다.

**서버 PC 에 반영할 때** (서버 PC · Git Bash · `api/` 폴더). 마이그레이션은 없다(DB 표 변경 없음).

```bash
git pull
docker compose up -d --build web admin
docker compose restart frontend
```

- web · admin 은 같은 이미지(`klassic/backend`)라 둘 다 다시 만든다. web 은 몇 초 끊긴다(그동안 진행 중인 인식 요청은 재시작 복구로 이어진다).
- `frontend` 는 다시 시작해야 바뀐 `admin.conf` 를 읽는다(설정 폴더를 `:ro` 로 붙여 둔다). 사용자 화면이 몇 초 끊긴다.
- 끝난 뒤 `docker compose ps` 의 web · admin · frontend 가 `(healthy)` 이고, **web · admin 컨테이너의 이미지 ID 가 방금 빌드한 이미지와 같은지** `docker inspect -f '{{.Image}}' <컨테이너>` 와 `docker images` 로 대조한다(`up -d` 가 다시 만들지 않는 일이 있었다).
- 반영하면 아래 「서버 PC 운영 변경 기록」 표에 한 줄 남긴다(이전 값 · 지금 값 · 되돌리는 방법).

**확인** (서버 PC · Git Bash). 정상 결과는 각 줄 끝에 적었다.

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:26201/admin/health
```
→ `200`

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:26201/admin/me
```
→ `401` (로그인 전). `403` 이면 접속 허용 범위가 이 PC 를 막고 있다 — `ADMIN_ALLOWED_CIDRS` 와 Nginx 가 본 주소(`docker compose logs frontend` 의 접속 기록 첫 칸)를 비교한다.

```bash
curl -s -o /dev/null -w "%{http_code}\n" -H "X-Forwarded-For: 203.0.113.9" http://127.0.0.1:26201/admin/me
```
→ `401`. 꾸민 헤더가 무시된다는 뜻이다(범위가 넓어서 통과한 것이지, 헤더를 믿은 것이 아니다). 헤더가 통하는지 가려내려면 범위를 좁혀 본다:

```bash
ADMIN_ALLOWED_CIDRS=10.0.0.0/8 docker compose up -d admin
curl -s -o /dev/null -w "%{http_code}\n" -H "X-Forwarded-For: 10.1.1.1" http://127.0.0.1:26201/admin/me
docker compose up -d admin
```
→ 가운데 줄이 `403` 이어야 정상이다(`401` 이면 헤더가 통하는 것 — Nginx 설정이 옛것이다). **마지막 줄로 반드시 원래 범위로 되돌린다**(셸에만 준 값이라 다시 `up -d` 하면 `.env` 값으로 돌아온다). 이 확인은 admin 을 두 번 다시 띄우므로 로그인 중인 운영자가 있으면 풀린다.

**외부에서 접속 불가** — 호스트 `127.0.0.1` 에만 열려 있어서 LAN · Tailscale 주소로는 연결 자체가 안 된다(`curl http://<PC 의 LAN 주소>:26201/admin/health` 가 `000`). Funnel 은 사용자 포트(9603)만 가리킨다.

### #100 1차 시험 결과 (2026-11-04, 코드 작업용 PC · 임시 프로젝트 `klassic-api-test` · 이미지 태그 `issue100` · 포트 9703 · 26301)

| 확인 | 결과 |
|---|---|
| 자동 시험 (격리 DB) | 단위 52(CIDR) + 통합 40(`admin.test.ts`), **backend 전체 284개 통과**. 계약 대조 포함 |
| 시험이 실패를 잡는가 | 코드를 일부러 망가뜨려 8곳 확인 — 접속 검사 뺌(9개 실패) · 로그인 검사 뺌(4) · 로그아웃 막기 뺌(1) · 역할 확인 뺌(1) · 만료 확인 뺌(1) · 잠금 뺌(2) · 서비스 키 상태를 계약과 다르게(2, 계약 대조) · 프로세스 표식 검사 뺌(1) — 모두 시험이 실패 |
| 실제 Nginx 경유 | health 200 · 로그인 전 me 401 · 틀린 비밀번호 401 · 로그인 200 + 쿠키(HttpOnly, path `/`, Secure 아님) · me 200 · 서비스 키 201 · 로그아웃 204 · 로그아웃한 쿠키 401 |
| 접속 주소 실측 | 호스트 `127.0.0.1:26301` 접속이 Nginx 에 `172.18.0.1` 로 보임 → 기본 범위 안 |
| 범위 좁히기(`10.0.0.0/8`) | 로그인 시도 403 `ADMIN_NETWORK_DENIED` · health 200 |
| **발견 1 — 헤더 우회** | 위 범위에서 `X-Forwarded-For: 10.1.1.1` 을 보내면 **401 로 통과**했다(`admin.conf` 의 `set_real_ip_from`). 해당 블록을 지운 뒤 같은 요청 · `X-Real-IP` · `Forwarded` 모두 403. 기본 범위로 되돌리면 로그인 200 |
| **발견 2 — 재시작 뒤 쿠키 부활** | 첫 구현에서 admin 을 다시 띄우면 로그아웃했던 쿠키가 200. 프로세스 시작 표식을 넣은 뒤 재시작 후 401, 다시 로그인하면 200 |
| LAN 주소 접속 | 이 PC 의 Tailscale 주소로 `:26301` → 연결 안 됨(`000`). 이 PC 에는 다른 LAN 주소가 없어 Tailscale 주소로만 확인했다 |
| 잘못된 `ADMIN_ALLOWED_CIDRS` | admin 시작 중단 · 출력에 키 이름만 있고 값은 없음 |
| 기존 이미지 | `klassic/backend:dev` · `klassic/frontend:dev` 는 그대로 (시험 태그 `issue100` 으로 분리) |

### #100 리뷰 반영 시험 — 직접 붙은 컨테이너의 헤더 위조 (2026-11-04, 서버 PC · 임시 프로젝트 `klassic-api-t167` · 이미지 태그 `issue100fix` · 포트 9733 · 26341)

예은님 리뷰(PR #167): 허용 범위를 `10.0.0.0/8` 로 두고 다른 컨테이너에서 Nginx 를 거치지 않고 `GET /admin/me` 에 `X-Forwarded-For: 10.1.1.1` 을 붙이면 401 로 통과했다(관리자 앱이 사설망 전체의 헤더를 믿어서). 이 앱만 `frontend` 를 믿게 좁혔다.

| 확인 | 결과 |
|---|---|
| 자동 시험 | backend **19개 파일 292개 통과** (이전 284 + 단위 `trustedProxy.test.ts` 6 + 통합 2 — 직접 붙은 연결이 헤더로 허용 주소를 꾸며도 403 · 믿을 프록시가 넘긴 헤더는 읽음) |
| 시험이 실패를 잡는가 | 믿을 상대 판정을 "모두 믿음" 으로 일부러 바꾸자 새 시험 2개가 실패 (원래대로 되돌린 뒤 전체 통과) |
| **실제 컨테이너 재현** (범위 `10.0.0.0/8`) | 다른 컨테이너 → `admin:26101` 직접: 헤더 없음 **403**, `X-Forwarded-For: 10.1.1.1` 위조 **403 `ADMIN_NETWORK_DENIED`** (수정 전에는 401 로 통과) |
| 범위 = compose 게이트웨이 | 호스트 → Nginx → admin: **401**(Nginx 가 넘긴 헤더는 읽음 → 범위 안) · 다른 컨테이너가 게이트웨이 주소를 헤더로 위조해 직접 접속: **403** |
| 범위 밖 | 호스트 → Nginx (범위 `10.0.0.0/8`): 403 |

- 시험 뒤 임시 컨테이너 · 볼륨 · 이미지 태그(`issue100fix`)를 지웠다. 기존 `klassic_*` 볼륨과 `:dev` 이미지는 그대로다.
- 시험하지 못한 것: 다른 컨테이너 → `frontend:26201`(Nginx 경유) 위조 시험은 연결이 되지 않아(`fetch failed`, 원인은 확인하지 않음) 확인하지 못했다. Nginx 가 헤더를 덮어쓰는 동작은 앞의 실측(호스트 → Nginx)으로 확인했다.

### #100 리뷰 2차 반영 시험 — Nginx 가 쓰던 IP 가 다른 컨테이너에 배정된 뒤의 신뢰 (2026-11-04, 코드 작업용 PC · 임시 프로젝트 `klassic-api-test`)

예은님 리뷰(PR #167, `b1fa826`): 이름 풀이로 얻은 Nginx(frontend) 주소를 만료 없이 믿어서 ① 이름 풀이가 실패해도 이전 주소를 계속 믿고 ② 주소가 바뀐 뒤에도 "이미 믿는 주소"라고 다시 풀기를 건너뛰었다. 푼 주소에 유효기간(10초)을 두고, 만료됐으면 그 주소의 요청에서도 다시 풀며, 풀이에 실패하면 만료된 주소를 믿지 않게 했다(`lib/trustedProxy.ts`).

| 확인 | 결과 |
|---|---|
| 자동 시험 | backend **19개 파일 302개 통과** (이전 292). `trustedProxy.test.ts` 14개(가짜 시계 · 가짜 이름 풀이) + 통합 회귀 2개(`admin.test.ts` 「Nginx 주소가 바뀐 뒤의 신뢰」) |
| 옛 구현에서 새 시험 | **단위 7개 · 통합 2개 실패** (통합은 `expected 401 to be 403` — 꾸민 헤더가 허용 범위를 통과) → 시험이 문제를 잡는다 |
| 변이 시험 | 유효기간 무시 · 경계 한 칸 늘림 · 풀이 실패 때 기간 연장 · 이미 믿던 주소라고 건너뜀 · 동시 풀이 · 풀이 간격 무시 · 빈 목록 미반영 · 갱신 호출 제거 — **8개 모두 시험이 잡음** |
| **실제 Docker** (고정 서브넷, 범위 `10.0.0.0/8`) 시나리오 A: frontend 가 `.10` → `.11` 로 이동, 공격자 컨테이너가 이전 `.10` 수령 | 옛 구현: 12초 뒤에도 공격자의 `X-Forwarded-For: 10.1.1.1` 이 **401(통과)**. 수정: **403**, 새 frontend(`.11`)는 401 |
| 시나리오 B: frontend 가 사라져 이름이 풀리지 않음, 공격자가 `.10` 수령 | 옛 구현: 12초 뒤에도 **401(통과)**. 수정: **403** |

- **남는 한계(설계):** 유효기간(10초) 안에서는 이전 주소를 아직 믿는다 — 주소가 바뀐 직후 최대 10초. 같은 시나리오에서 유효기간 안(직후)의 공격자 요청은 수정본에서도 401 이었다. 줄이려면 `TRUST_TTL_MS`(`lib/trustedProxy.ts`)를 낮춘다(이름 풀이가 그만큼 잦아진다).
- 이름 풀이가 오래 실패하면 10초 뒤부터 frontend 가 보낸 `X-Forwarded-For` 도 읽지 않는다 → 실제 접속자 대신 Nginx 연결 주소가 접속 주소로 판정된다(기본 범위 `172.16.0.0/12` 안이라 로그인은 되지만 접속 주소별 구분은 흐려진다). Docker DNS 가 멈추는 일은 드물어 이 쪽(fail-closed)을 택했다.
- 시험하지 못한 것: Docker 가 실제로 같은 IP 를 다시 배정하는 순서는 고정 서브넷에서 IP 를 직접 지정해 재현했다(기본 네트워크에서 Docker 가 알아서 같은 IP 를 주는지는 확인하지 않음). 노트북(서버 PC)에서는 시험하지 않았다.

- **시험하지 않은 것:** 서버 PC(노트북)에서의 동작, 브라우저 화면(관리자 화면은 #101), 인증서(https) 접속에서의 Secure 쿠키(단위 시험으로만 확인), 두 운영자의 동시 사용, 로그인 실패가 쌓이는 gate_event 의 용량.
- **알려진 한계:** 재시작하면 로그인이 풀린다(위). 계정 잠금은 사용자 로그인과 같은 계정 표를 쓰므로, 사용자 화면에서 틀려도 같은 잠금이 걸린다.

## 서버 PC 운영 (#47)

서버 PC = 팀장 노트북(Windows · Docker Desktop · WSL2). 코드 작업은 다른 PC 에서 하므로, **서버 PC 설정을 바꾸면 이 표에 남긴다.**

발표 때는 `api/` 서비스를 켠 상태로 시연한다 (2026-11-01 결정) → 목표는 **켜 둔 채 꺼지지 않게** 하는 것이고, 재부팅 자동 복구는 범위 밖이다.

### 변경 기록

| 날짜 | 항목 | 이전 | 지금 | 되돌리기 |
|---|---|---|---|---|
| 2026-11-01 | 전원 연결 시 절전 | 5시간 뒤 | **안 함** | 설정 → 시스템 → 전원 → 화면 및 절전 |
| 2026-11-01 | 덮개 닫기(전원 연결) | 절전 | **아무것도 안 함** | 제어판 → 전원 옵션 → 덮개를 닫으면 |
| 2026-11-02 | `api/.env` `COMPOSE_FILE` | 없음 | **대역을 기본 구성으로** (#86) | `api/.env` 의 두 줄 삭제 |
| 2026-11-03 | `api/.env` `COMPOSE_FILE` | 대역이 기본 | **두 줄 삭제 — 재구성판이 기본** (#87) | 「model-api 대역」 절차로 두 줄을 다시 넣는다 |
| 2026-11-03 | `api/.env` `DEMO_API_KEY` | 없음 | **외부 키 한 줄 추가** (#93, 값은 문서에 적지 않는다) | 그 줄 삭제 후 `docker compose --profile demo stop demo` |
| 2026-11-03 | DB `license_policy.confirmed` | 0 (확인 전) | **1 (확인함, 운영자 `admin_jsg`)** (#98) | `confirmLicense.js --operator admin_jsg --withhold` |
| 2026-11-03 | 서버 작업 폴더 브랜치 | `docs/98-license-decision` | **`main`** | 필요한 브랜치로 `git switch` |
| 2026-11-01 | Windows 업데이트 | 중지 안 함 | **11/05 까지 일시 중지** | 설정 → Windows 업데이트 → 업데이트 재개 |
| 2026-11-01 | Tailscale Run unattended | 꺼짐 | **켜짐** (`ForceDaemon: true` 확인) | 작업 표시줄 Tailscale 앱 Preferences |

- 배터리 사용 시 설정은 바꾸지 않았다 (절전 2시간 · 덮개 닫으면 절전). **발표 때는 충전기를 꽂아 둔다.**
- 그대로 둔 것: Docker Desktop 로그인 시 자동 시작(켜짐) · Docker 배정 4코어 · 16GB(`.wslconfig`) · 네트워크 Wi-Fi

### 재부팅했을 때

재부팅은 자동 복구하지 않는다. 다시 켜면 Windows 로그인 뒤 사람이 띄운다.

```bash
# api/ — 시연 서비스 (Docker Desktop 이 뜨면 restart 정책으로 돌아온다. 안 돌아온 것만 띄운다)
# 재구성 model-api 가 함께 뜬다 (#87)
cd api && docker compose up -d
```

예전 proto_type 은 재부팅 뒤 네트워크가 갈라져 `--force-recreate` 가 필요했다 (2026-11-01). 예비 시연은 #145 로 없앴다.

### 배포 전 설정 파일 줄 끝 확인 (#201)

`.gitattributes` 의 `eol=lf` 는 커밋에 들어가는 내용과 새로 받는 파일을 LF 로 맞춘다. 하지만 편집기가 CRLF 로 저장한 파일은 작업 트리에 CRLF 로 남고, nginx 설정처럼 작업 트리를 마운트하는 파일에는 그대로 들어간다. `pull` 뒤 · 설정을 고친 뒤 확인한다. (서버 PC · Git Bash · 저장소 루트)

```bash
# 정상: 출력 없음. w/crlf 줄이 나오면 그 파일이 CRLF 다
git ls-files --eol '*.conf' '*.sh' '*.sql' | grep 'w/crlf'

# 고치기 — git checkout -- 파일 만으로는 다시 쓰지 않는다(2026-11-22 확인). 바뀐 내용이 없는(git status 에 안 나오는) 파일만 지운 뒤 받는다
rm api/deploy/nginx/proxy.conf && git checkout -- api/deploy/nginx/proxy.conf
```

### 자원 측정

인식 중 `docker stats` 측정과 `api/` · proto_type 동시 실행 영향은 **#49** 에서 본다 — `api/` model-api(#24 · #29)가 있어야 잴 수 있다.

## CI · 필수 검사 등록 (#95)

`.github/workflows/ci.yml`(이름 `ci`)이 모든 PR · main push 에서 항상 돈다. job `changes` 가 바뀐 경로를 보고 `backend.yml` · `frontend.yml` · `model-api.yml` · `compose.yml` 중 해당하는 것만 부르고(`workflow_call`), 마지막 job `ci-ok` 가 결과를 모은다.

- `ci-ok` 판정: 부른 검사가 하나라도 failure · cancelled 면 실패, 건너뛴(skipped) 검사는 통과. 문서만 바꾼 PR 은 네 검사가 모두 skipped → `ci-ok` 성공.
- 필수 검사로는 `ci-ok` 하나만 건다. 서비스별 검사(`ci / backend / …` 같은 이름)는 경로에 따라 생기지 않으므로 필수로 걸면 문서만 바꾼 PR 이 영원히 pending 이 된다.
- job 이름 `ci-ok` 를 바꾸면 아래 설정도 같이 바꾼다.

**화면에서 (저장소 admin)** — `ci.yml` 이 main 에 병합되고 `ci-ok` 가 한 번 이상 돈 뒤에 한다 (최근 7일 안에 돈 검사만 검색된다).

1. 저장소 Settings → Branches → Branch protection rules 에서 `main` 규칙을 고친다(없으면 Add rule, Branch name pattern `main`). Rulesets 를 쓰면 Settings → Rules → Rulesets 의 같은 항목.
2. Require status checks to pass before merging 을 켜고, 검색 칸에 `ci-ok` 를 넣어 고른다 (출처는 GitHub Actions).
3. Require a pull request before merging 등 기존 설정은 그대로 두고 Save changes.

**같은 일을 gh 로 (실행 전 확인)** — 이 API 는 보호 설정 전체를 **덮어쓴다**. 먼저 지금 설정을 받아 두고, 아래 JSON 의 리뷰 · 관리자 항목을 지금 값에 맞춘 뒤 실행한다.

```bash
gh api repos/K-lassic/Klassic/branches/main/protection > main-protection-before.json
```

```bash
gh api -X PUT repos/K-lassic/Klassic/branches/main/protection -H "Accept: application/vnd.github+json" --input - <<'EOF'
{
  "required_status_checks": {
    "strict": false,
    "checks": [{ "context": "ci-ok" }]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": false,
    "require_code_owner_reviews": true,
    "required_approving_review_count": 1
  },
  "restrictions": null
}
EOF
```

- 필수 필드 넷(`required_status_checks` · `enforce_admins` · `required_pull_request_reviews` · `restrictions`)은 모두 넣어야 한다. 끄려는 항목은 `null`(enforce_admins 는 `false`).
- `strict: true` 면 base 가 앞서 갈 때마다 PR 을 갱신해야 병합된다. 지금은 `false`.
- 정상 결과: 응답 JSON 의 `required_status_checks.checks` 에 `ci-ok` 가 있다. 권한이 없으면 403 · 404 가 나온다(admin 만 가능).
- 되돌리기: 받아 둔 `main-protection-before.json` 의 값으로 같은 PUT 을 다시 하거나, 화면에서 `ci-ok` 를 뺀다.

## 참고

- 태그 `v0.1.1` 의 `proto_type/src/app/ops/gateway.mjs` — 경로 규칙 · 내부 API 차단 · 대기 시간을 Nginx `proxy.conf` 로 옮긴다 (127.0.0.1 고정 호출 → 서비스 이름)
- 태그 `v0.1.1` 의 `proto_type/docker-compose.yml` 의 `db`
