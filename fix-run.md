# Medical SDLC 실습 오류 해결

**Actions → 실패한 실행 → 빨간색 단계**를 열고 마지막 오류를 찾으세요. `exit code 1`만 보이면 바로 위 문장을 읽으세요. 같은 요청이 이미 실행 중이면 다시 누르지 마세요.

## 1. 검사가 시작되지 않아요

### `Approve workflows to run`이 보여요

- **Pull requests → 해당 PR → Conversation** 아래쪽에서 검사 대기 안내를 찾습니다. PR은 변경 내용을 검토하고 반영하는 화면입니다.
- 변경 내용을 확인한 뒤 권한자가 **Approve workflows to run**을 누릅니다. 버튼이 없다면 저장소 관리자에게 PR 링크를 보냅니다.
- **Checks**에서 대기 중인 검사가 실행되는지 확인합니다. 이 버튼은 검사만 시작합니다. 연구 결과를 반영하는 **Merge**와 다릅니다.

### `Could not set the status to Backlog`가 떠요

- **Issues → 원래 연구 요청**을 새로고침하고 제목 아래의 `Open` 또는 `Closed`를 봅니다. `Backlog` 문구만으로는 요청이 열렸는지 알 수 없습니다.
- `Open`이면 다시 열 필요가 없습니다. `Closed`이면 댓글 입력창 아래 **Reopen issue**를 누릅니다.
- 계속 `Closed`라면 관리자에게 요청 링크를 보내 Issue를 다시 열어 달라고 요청합니다. 프로젝트 상태를 반복해서 바꾸지 않습니다.

## 2. `/retry`에 반응이 없거나 `Workflow dispatch failed`가 떠요

- **Actions → Research run**에서 요청 직후에 생긴 실행을 확인합니다. `Queued`는 대기 중, `In progress`는 실행 중입니다. 둘 다 다시 누르지 않습니다.
- **Pull requests → Open / Closed**에서 같은 요청의 결과 PR을 찾습니다. `EXISTING`은 열린 결과 PR이나 이미 반영된 결과가 있다는 뜻입니다. 해당 PR에서 이어가고, 기존 결과를 임의로 되돌리지 않습니다.
- **새 실행과 결과가 없고**, 원래 Issue가 `Open`이며 연구 계획 PR이 `Merged`인 경우에만 아래처럼 시작합니다. 결과 브랜치가 이미 만들어졌다면 3번을 먼저 보세요.

### 본 분석을 직접 시작하는 화면

![GitHub Research run 실행 창. 위쪽은 main, review_pr은 빈칸, issue_number는 예시 7이며 실행 요청 오류가 표시된 상태](docs/images/research-run-dispatch.png)

- **Actions → Research run → Run workflow**를 엽니다. `Use workflow from`은 `main`을 선택합니다.
- 첫 번째 칸 **독립 AI 검토만 재시도할 결과 PR 번호**(`review_pr`)는 비워 둡니다. 여기에 번호를 넣으면 본 분석이 아니라 검토만 요청합니다.
- 두 번째 칸 **실행할 승인 계획의 이슈 번호**(`issue_number`)에 원래 연구 요청 번호를 숫자로 입력합니다. 화면의 `7`은 예시이며 계획 PR 번호가 아닙니다.
- **Run workflow**를 한 번 누릅니다. 사진의 빨간 오류가 뜨면 **Retry run**을 바로 누르지 말고 실행 목록을 새로고침합니다.
- 새 실행이 보이면 해당 실행을 열어 `run` 단계가 시작되는지 확인합니다. 계속 목록에 없다면 관리자에게 요청 번호, 시각, 오류 화면을 보냅니다.

## 3. 분석은 끝났는데 결과 PR이 없어요

### `PUBLICATION` 또는 `pull request create failed: GraphQL`

- **Actions → Research run → 실패한 실행 → run**에서 마지막 오류를 봅니다. `new branch` 다음에 `pull request create failed`가 나오면 결과는 저장됐지만 PR 생성 요청에서 오류가 난 것입니다.
- 로그에서 `research/result-…` 이름을 복사합니다. **Pull requests**에서 `is:pr head:복사한이름`으로 검색합니다. 열린 PR과 닫힌 PR을 모두 확인합니다.
- PR이 있으면 새로 만들지 말고 그 PR을 엽니다. 없다면 **Code → 브랜치 선택**에서 같은 이름을 검색해 결과가 남아 있는지 확인합니다.
- 관리자에게 실행 링크, 브랜치 이름, 마지막 오류의 요청 ID를 보냅니다. 관리자는 GitHub 장애 여부와 **Settings → Actions → General → Workflow permissions**에서 PR 생성 허용 여부를 확인합니다. GraphQL 오류만으로 권한 문제라고 단정할 수 없습니다.
- 자동 생성 PR만 인식하는 버전에서는 **Compare & pull request**로 직접 만들지 않습니다. 원인이 해결된 뒤 기존 브랜치를 재사용할 수 있는 실행인지 먼저 확인합니다.

## 4. 논문 해설이나 AI 검토가 결과에 없어요

- **Actions → 선택 논문 AI 딥리서치**에서 `agent`와 `publish_dive`를 따로 확인합니다. 앞 단계만 성공했다면 해설은 작성됐지만 결과에 반영되지 않았을 수 있습니다.
- `이번 실행의 열린 결과 PR이 아닙니다`가 뜨면 **Pull requests → Closed**에서 병합 시각과 실패 시각을 비교합니다. 이전 버전에서는 PR이 먼저 병합되면 해설과 검토 의견을 추가하지 못합니다.
- `반영된 코드 검사 또는 논문 근거를 확인하세요`가 뜨면 **Code → research → analysis → 요청 번호 → paper-dive.json**을 엽니다. `generated_by`가 `placeholder`이면 임시본입니다.
- 이미 병합됐다면 관리자에게 결과 PR과 딥리서치 실행 링크를 함께 보냅니다. 관리자는 **Artifacts → agent → safeoutputs.jsonl**이 남아 있다면 해설 원본을 확인합니다. **Research report rebuild**는 저장된 자료를 다시 묶을 뿐, 누락된 해설을 생성하지 않습니다.

## 5. 웹페이지가 갱신되지 않아요

- **Actions → Research atlas → 최신 실행**을 열고 `snapshot`(화면 생성)과 `deploy`(게시) 중 어디에서 멈췄는지 확인합니다.
- **`snapshot` 실패:** `현재 집계와 사람이 반영한 결과가 다릅니다`는 승인 당시와 현재 결과가 다르다는 뜻입니다. 관리자에게 결과 PR과 이후 변경 또는 되돌리기 기록을 보냅니다. 게시만 반복해도 해결되지 않습니다.
- **`deploy` 실패:** `refs/pull/…/merge` 배포 거부라면 **Actions → Research atlas → Run workflow → main**을 선택해 한 번 실행합니다. `deploy`가 성공한 뒤 기존 웹페이지를 새로고침합니다.
- **결과를 먼저 보려면:** **Actions → Research report rebuild**에서 결과 병합 후 `final`이 성공한 실행을 엽니다. 실행 요약 하단 **Artifacts → `research-report-<요청 번호>`**를 다운로드하고 압축을 풀어 `index.html`을 엽니다. 이 파일은 웹 게시와 별개이며 `final`이 실패했다면 없을 수 있습니다.
