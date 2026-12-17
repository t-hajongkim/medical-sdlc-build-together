PHASE=execution
DONE="실행 기록에서 마지막으로 통과한 단계를 확인하세요."
NEXT="원인을 해결한 뒤 기존 PR과 실행 기록을 확인하세요. 새 실행은 승인 검증부터 다시 수행합니다."
case "$STAGE" in
  "DenseNet121 CPU 환경 또는 가중치 준비") NEXT="공식 가중치 접근과 무결성, CPU 의존성을 확인하세요. 다른 모델로 자동 대체하지 않습니다." ;;
  "DenseNet121 영상 추론") NEXT="영상 누락과 형식, 가중치 오류를 확인하세요. 모델 변경은 새 승인이 필요합니다." ;;
  "데이터 연결 "*) DONE="실행 승인 확인 완료. 데이터 연결을 한 번 다시 시도했지만 실패했습니다." ;;
esac
if [ "$ANALYZED" = true ]; then
  PHASE=verification
  DONE="승인 조회와 모델 단계 완료. 결과 검증 또는 공개 조건 확인 중 중단했습니다."
fi
if [ "$PUBLISHING" = true ]; then
  PHASE=publication
  DONE="승인 조회, 모델 단계와 결과 검증 완료. 결과 게시 중 중단했습니다."
fi
CODE="${GATE_ERROR%%:*}"
if [ -z "$CODE" ]; then
  case "$STAGE" in
    *묶음*) CODE=BUNDLE ;;
    *) if [ "$PUBLISHING" = true ]; then CODE=PUBLICATION; fi ;;
  esac
fi
case "$CODE" in
  # GATE_GUIDANCE
  *) CODE=UNKNOWN; REASON="원인 미확인"; ACTION="원 Issue와 실행 기록을 확인하세요." ;;
esac
if [ "$RECOVERABLE" = true ]; then
  NEXT="기존 결과 PR이 없고 일시 오류만 해결됐다면 Actions → Re-run failed jobs로 같은 버전의 검증과 게시만 다시 시도하세요. 코드 변경, 보존본 누락 또는 불일치 시에는 원인을 해결한 후 Research run을 새로 실행하세요."
fi
case "$GATE_ERROR" in
  EXISTING:*|ISSUE:*) NEXT="" ;;
  VERSION:*|BINDING:*|CHECKPOINT:*|PRIVACY:*|SCOPE:*|MODEL:*|CHECK:*|EVIDENCE:*|SCHEMA:*|PAPER:*)
    NEXT="현재 결과를 그대로 재사용하지 마세요. 승인 범위와 해당 항목을 확인하고 문제를 해결한 후 Research run을 새로 실행하세요." ;;
esac
MARKER="<!-- research-run-failure:$GITHUB_RUN_ID:$GITHUB_RUN_ATTEMPT:$PHASE -->"
if [ -n "$GITHUB_STEP_SUMMARY" ]; then
  printf '%s\n' "### 연구 실행 중단 · $PHASE / $CODE" "$DONE" "$REASON — $ACTION $NEXT" >> "$GITHUB_STEP_SUMMARY"
fi
POSTED="$(gh api --paginate "repos/$GITHUB_REPOSITORY/issues/$FAIL_ISSUE/comments?per_page=100" \
  --jq '.[] | select(.user.login == "github-actions[bot]") | .body | split("\n")[1]')"
if grep -Fxq "$MARKER" <<< "$POSTED"; then exit 0; fi
printf '%s\n' "### 연구 실행에 실패했습니다" "$MARKER" "<!-- gate-check:$CODE -->" "" \
  "- 진행 상태: $DONE" "- 중단 단계: $STAGE" "- 원인: $REASON" \
  "- 다음 할 일: $ACTION $NEXT" "" "실행 기록: $RUN_URL/attempts/$GITHUB_RUN_ATTEMPT" > "$RUNNER_TEMP/failure.md"
gh issue comment "$FAIL_ISSUE" --repo "$GITHUB_REPOSITORY" --body-file "$RUNNER_TEMP/failure.md"
