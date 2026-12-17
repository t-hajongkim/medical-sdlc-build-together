[[ "$ID" =~ ^[1-9][0-9]*$ ]]
echo "CHILD_ID=$ID" >> "$GITHUB_ENV"
failure() {
  echo "CHILD_ERROR=$1" >> "$GITHUB_ENV"
  echo "::error::$1"
  exit 1
}
VISIBLE=false
RETRIES=0
DEADLINE=$((SECONDS + 60))
for ((poll=0; poll < POLLS; poll++)); do
  while ! RESULT="$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$ID" --jq '.conclusion // "pending"' 2>&1)"; do
    if [[ "$RESULT" =~ \(HTTP\ ([0-9]{3})\) ]]; then
      CODE="${BASH_REMATCH[1]}"
    else
      failure "실행 상태 API 연결 실패"
    fi
    if [[ "$CODE" == 404 && "$VISIBLE" == false ]]; then
      REASON="실행 등록 확인 지연 (HTTP 404)"
    elif [[ "$CODE" =~ ^(429|5[0-9]{2})$ ]]; then
      REASON="실행 상태 API 일시 오류 (HTTP $CODE)"
    else
      failure "실행 상태 조회 불가 (HTTP $CODE)"
    fi
    if (( RETRIES >= 12 || SECONDS + 5 > DEADLINE )); then
      failure "$REASON: 재조회 한도 도달, 하위 실행 결과 미확인"
    fi
    RETRIES=$((RETRIES + 1))
    echo "$REASON: 같은 실행 $ID 재조회 $RETRIES/12"
    echo "CHILD_RETRIES=$RETRIES" >> "$GITHUB_ENV"
    sleep 5
  done
  VISIBLE=true
  case "$RESULT" in
    success) break ;;
    pending) sleep 15 ;;
    failure|cancelled|timed_out|skipped|action_required|stale|neutral|startup_failure)
      failure "하위 실행 종료: $RESULT" ;;
    *) failure "하위 실행 응답 형식 오류" ;;
  esac
done
[[ "$RESULT" == success ]] || failure "하위 실행 대기 시간 초과"
