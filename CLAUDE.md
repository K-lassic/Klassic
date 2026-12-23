# K-lassic

국악보 변환·편집 서비스를 Linux·Docker 운영 구조로 재구성하는 저장소.

- 서비스: `api/` — 구조와 폴더 담당은 [api/README.md](api/README.md) · 운영 Runbook 은 [api/deploy/README.md](api/deploy/README.md)
- 진행 계획: [docs/API_진행계획.md](docs/API_진행계획.md)
- 기준판 v0.1.1: Git 태그 `v0.1.1` 의 `proto_type/` — 참고만 한다

## 공통 규칙

API·Dockerfile·Compose·배포 코드를 쓰거나 고칠 때는 [docs/API_재구성_작성규칙.md](docs/API_재구성_작성규칙.md) 의 해당 절을 먼저 읽고 따른다. 다르게 해야 하면 이유를 설명하고 확인을 받는다. 아래는 어떤 작업에서든 지킬 것만 적었다.

- 비밀값은 이미지 · 저장소 · 로그 · 소스에 넣지 않는다 — 실행 때 주입하고 문서에는 키 이름만 적는다
- `docker compose down -v` 금지 — 볼륨의 데이터가 지워진다. 이전 이미지도 롤백용으로 지우지 않는다
- Compose 확인은 `docker compose config --no-interpolate`(비밀값이 출력되지 않음), 빠진 필수 값 검사는 `docker compose config -q`
- 포트는 `127.0.0.1` 에만 공개하고, 서비스끼리는 서비스 이름으로 부른다
- 이미지 태그는 버전을 명시한다 — `latest` 금지, 릴리스 태그는 다시 쓰지 않는다
- 배포 뒤에는 컨테이너 이미지 ID 를 이미지와 대조한다 (`up -d` 가 다시 만들지 않는 일이 있었다)
- 버전은 `x.y.z` — x 는 정식 여부(지금 0), y 는 판(1 prototype · 2 재구성), z 는 업데이트 순번
- 커밋 · PR · 이슈 글은 한글, Conventional Commits 의 종류 · 범위만 영어
- 코드에 한국어 설명 주석과 `#이슈번호`, 파일 머리에 「구조에서의 위치」

## 개인 설정

개인별 추가 지침은 저장소 루트의 `CLAUDE.local.md` 에 적는다. Git 에 올라가지 않고, 있으면 이 파일과 함께 자동으로 읽힌다. 비밀값은 여기에도 적지 않는다.
