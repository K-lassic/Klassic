# #95 필수 검사 ci-ok 가 실패한 PR 의 병합을 막는지 보는 시험용 파일 — 병합하지 않는다.
#   구조에서의 위치: pytest 가 모으는 tests/test_*.py. 다른 코드가 부르지 않고, 아무것도 저장하지 않는다.
#   시험 PR 을 닫으면 이 파일도 사라진다(main 에 들어가지 않음).


def test_ci_gate_passes_for_control():
    # 대조: 통과하면 ci-ok 통과 → 병합 상태 CLEAN 이 되는지 본다 (#95)
    assert True
