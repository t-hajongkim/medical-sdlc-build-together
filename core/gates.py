"""실행해도 되는지 판단한다.

- GATE 0: '데이터 연결' 이슈 본문에서 선택과 체크리스트를 읽는다.
  이슈 본문은 사용자가 쓴 글이라 워크플로에서 셸 명령에 직접 넣지 않고 환경 변수로만 받는다.
- 사전 점검(preflight): 모든 런타임 실행의 첫 단계에서 레포 정책을 확인한다.
- setup-check 요약: 복사 직후 점검 결과를 사람이 읽는 표로 만든다.
"""
import re

QUESTION = "### 실제 데이터가 있나요?"
DEMO_MARK = "데모 데이터로 시작"
OWN_MARK = "내 데이터를 연결"

# 이슈 양식(.github/ISSUE_TEMPLATE/connect-data.yml)의 체크박스 문구와 정확히 같아야 한다 (테스트로 확인).
CHECKLIST = (
    "이 레포가 private 이고, 접근할 수 있는 사람을 확인했다",
    "내보낸 파일에서 이름·전화번호·주소를 삭제했다",
    "등록번호 등 연결용 번호는 병원 키로 만든 가명 번호로 바꿨다 (여러 파일이면 같은 키)",
    "생년월일·날짜는 나이·나이 구간·경과 일수로 바꿨다",
    "접속 정보(비밀번호·키)를 채팅·이슈·PR·커밋에 붙여 넣지 않았다",
    "문제가 생기면 접근을 끊는 방법과 담당자를 안다",
)

CHECKBOX = re.compile(r"^- \[([ xX])\] (.+)$")
PAGES_STATES = ("disabled", "enabled", "unknown")


def parse_issue(body: str | None) -> dict:
    lines = [line.strip() for line in (body or "").splitlines()]
    choice = None
    if QUESTION in lines:
        for line in lines[lines.index(QUESTION) + 1:]:
            if not line:
                continue
            if DEMO_MARK in line:
                choice = "demo"
            elif OWN_MARK in line:
                choice = "own"
            break
    ticked = set()
    for line in lines:
        m = CHECKBOX.match(line)
        if m and m.group(1) in "xX":
            ticked.add(m.group(2).strip())
    return {"choice": choice, "ticked": ticked}


def missing_items(result: dict) -> list[str]:
    """정해진 체크리스트 문구 중 체크되지 않은 것. 개수가 아니라 문구로 확인한다."""
    return [label for label in CHECKLIST if label not in result["ticked"]]


def checklist_ok(result: dict) -> bool:
    return not missing_items(result)


def issue_comment(result: dict, number: str | int) -> str:
    if result["choice"] == "demo":
        return (
            "데모 데이터로 시작합니다. `data/data-source.json` 에 데모 설명서를 넣는 PR을 열었습니다.\n\n"
            "PR을 머지하면 선택이 기록되고, 데이터 요약(STEP 01)이 자동으로 실행됩니다."
        )
    if result["choice"] == "own" and not checklist_ok(result):
        left = "\n".join(f"- {label}" for label in missing_items(result))
        return (
            "내 데이터를 연결하려면 연결 전 확인 항목을 **모두** 직접 체크해야 합니다. "
            "아래 항목이 아직 체크되지 않았습니다.\n\n"
            f"{left}\n\n이슈를 편집해 확인하고 체크해 주세요. AI가 대신 확인하지 않습니다."
        )
    if result["choice"] == "own":
        return (
            "확인 감사합니다. 다음 순서로 진행해 주세요.\n\n"
            "1. 가명 처리한 파일을 **기관이 승인한 저장소**에 올립니다. 이 레포에는 올리지 않습니다.\n"
            "2. `data/data-source.example.json` 을 참고해 `data/data-source.json` 을 작성합니다. "
            f"`approval` 에는 `#{number}` 를 적습니다.\n"
            "3. 저장소 위치는 Settings → Variables 에 넣고, 설명서에는 변수 이름만 적습니다. "
            "비밀번호나 키는 어디에도 적지 않습니다 (OIDC).\n"
            "4. PR로 올리면 사람이 확인한 뒤 머지합니다.\n\n"
            "> 현재 단계에서 Azure Blob 연결은 아직 검증 전입니다. 자세한 안내는 `data/README.md`."
        )
    return "선택을 읽지 못했습니다. 이슈 양식의 '실제 데이터가 있나요?' 항목에서 하나를 골라 주세요."


def preflight(source_type: str, *, private: str, pages: str) -> list[str]:
    """런타임 실행 전에 레포 정책을 확인한다. 확인할 수 없으면 안전하다고 가정하지 않는다."""
    if source_type == "demo-postgres":
        return []  # 데모는 합성 데이터라 public 레포와 Pages 를 허용한다
    problems = []
    if private != "true":
        what = "확인할 수 없습니다" if private == "unknown" else "public 입니다"
        problems.append(f"레포 공개 상태를 확인했더니 {what}. 내 데이터는 private 레포에서만 연결할 수 있습니다.")
    if pages == "enabled":
        problems.append("GitHub Pages 가 켜져 있습니다. 내 데이터를 쓸 때는 끄고 결과는 아티팩트로 받습니다.")
    elif pages != "disabled":
        problems.append("GitHub Pages 상태를 확인할 수 없습니다. 안전하다고 가정하지 않고 멈춥니다.")
    return problems


def setup_report(*, demo_ok: bool, chosen: bool, source_type: str, private: str, pages: str,
                 chosen_ok: bool) -> tuple[str, bool]:
    rows, failures = [], []

    rows.append(("데모 연결 (공용 mock)", "✅" if demo_ok else "❌", "복사 직후 바로 쓸 수 있는지"))
    if not demo_ok:
        failures.append("데모 컨테이너 연결에 실패했습니다. Actions 로그의 fetch-data 단계를 확인하세요.")

    if not chosen:
        rows.append(("데이터 선택", "아직 안 함", "Issues → 데이터 연결 (GATE 0) 이슈를 여세요"))
    else:
        is_demo = source_type == "demo-postgres"
        rows.append(("데이터 선택", "데모" if is_demo else f"내 데이터 ({source_type})", "data/data-source.json"))
        rows.append(("선택한 데이터 점검", "✅" if chosen_ok else "❌", "규격 · 레포 정책 · 연결 · 식별 열 검사"))
        if not chosen_ok:
            failures.append("선택한 데이터 점검에 실패했습니다. 로그의 이유를 확인하세요.")
        if not is_demo:
            rows.append(("레포 private", "✅" if private == "true" else "❌", "내 데이터는 private 레포에서만"))
            rows.append(("공개 웹(Pages)", "✅ 꺼짐" if pages == "disabled" else f"❌ {pages}", "결과는 아티팩트로만"))
            failures += preflight(source_type, private=private, pages=pages)

    lines = ["## Setup check", "", "| 항목 | 결과 | 설명 |", "|---|---|---|"]
    lines += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    lines += [
        "",
        "### 화면에서 직접 확인할 것",
        "- [ ] Settings → Actions → General → **Allow GitHub Actions to create and approve pull requests** 체크",
        "      (데이터 선택 PR과 요약표 PR을 자동으로 열기 위해 필요)",
    ]
    if failures:
        lines += ["", "### 실패 이유"] + [f"- {f}" for f in dict.fromkeys(failures)]
    return "\n".join(lines) + "\n", not failures
