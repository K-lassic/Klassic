# #95 필수 검사 ci-ok 가 실패한 PR 의 병합을 막는지 보는 시험용 파일 — 병합하지 않는다.
#   구조에서의 위치: pytest 가 모으는 tests/test_*.py. 다른 코드가 부르지 않고, 아무것도 저장하지 않는다.
#   시험 PR 을 닫으면 이 파일도 사라진다(main 에 들어가지 않음).


def test_ci_gate_fails_on_purpose():
    # 일부러 실패시켜 model-api 검사 → ci-ok 실패 → 병합 막힘을 확인한다 (#95)
    assert False, "ci-ok 차단 시험용 실패 (#95)"
