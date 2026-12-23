"""#234 업로드 기준값이 서로 같은지 검사한다.

구조에서의 위치: 저장소 파일만 읽는 시험 — api/deploy/nginx/proxy.conf(Nginx 본문 상한) ·
api/shared/upload-rules.json(쪽 수 · 파일당 크기) · model-api compose.yaml · .env.example · app/config.py(본문 상한 기본값).
서버 · DB 를 부르지 않는다. 웹 작업자가 모든 쪽을 한 요청으로 model-api 에 보내므로(services/requestWorker.ts)
Nginx 와 model-api 의 본문 상한이 다르면 접수(202) 뒤 인식이 413 으로 실패한다 — #234 에서 실제로 확인한 문제.
기준: 본문 상한 = max_pages × 사진 max_bytes + 10MiB 여유.
"""
import json
import re
from pathlib import Path

from app.config import Config

MIB = 1024 * 1024
MODEL_API = Path(__file__).resolve().parents[1]
API = MODEL_API.parents[1]


def _expected_body_bytes() -> int:
    rules = json.loads((API / "shared" / "upload-rules.json").read_text(encoding="utf-8"))
    return rules["max_pages"] * rules["kinds"]["image"]["max_bytes"] + 10 * MIB


def test_upload_rules_page_limit_is_20():
    # #234 안내 상한은 20장 · 20쪽 (DB CHECK 제약은 여유로 30)
    rules = json.loads((API / "shared" / "upload-rules.json").read_text(encoding="utf-8"))
    assert rules["max_pages"] == rules["max_files"] == 20


def test_nginx_body_limit_matches_rules():
    conf = (API / "deploy" / "nginx" / "proxy.conf").read_text(encoding="utf-8")
    sizes = re.findall(r"^client_max_body_size\s+(\d+)m;", conf, flags=re.M)
    assert sizes, "proxy.conf 에 client_max_body_size 가 없다"
    assert [int(s) * MIB for s in sizes] == [_expected_body_bytes()]


def test_model_api_body_limit_matches_rules():
    expected = _expected_body_bytes()
    assert Config().max_body_bytes == expected
    compose = (MODEL_API / "compose.yaml").read_text(encoding="utf-8")
    assert re.search(r"MAX_REQUEST_BODY_BYTES:\s*\$\{MAX_REQUEST_BODY_BYTES:-(\d+)\}", compose).group(1) == str(expected)
    env_example = (MODEL_API / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^MAX_REQUEST_BODY_BYTES=(\d+)$", env_example, flags=re.M).group(1) == str(expected)
