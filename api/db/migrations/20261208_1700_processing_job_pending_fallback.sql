-- =============================================================================
-- #105 종류를 묻는 동안 받아 둔 대체 이유를 DB 에 남긴다
--
--   구조에서의 위치: web 인식 작업자(services/backend/src/services/requestWorker.ts)가 종류 불일치 응답을 받으면
--     여기에 대체 이유를 적고(인식 성공이면 NULL) awaiting_type_answer 로 묻는다. 답(그대로) · 감시 마감 때 이 값으로 끝낸다.
--   전에는 메모리(Map)에만 있어 web 이 다시 켜지면 사라졌고, 결과 파일이 없으니 원래 이유(no_structure · distrust 등) 대신
--     recognition_failed 로 끝났다. 값의 범위는 score_request.fallback_reason(chk_request_fallback)과 같다.
--   model-api 는 이 칸을 읽거나 쓰지 않는다(processing_job 행은 model-api 가 만든다).
-- =============================================================================

ALTER TABLE `processing_job`
  ADD COLUMN `pending_fallback_reason` varchar(20) DEFAULT NULL AFTER `type_answer`,
  ADD CONSTRAINT `chk_job_pending_fallback` CHECK (`pending_fallback_reason` is null or `pending_fallback_reason` in ('recognition_failed','timeout','engine_stopped','user_request','no_structure','distrust'));
