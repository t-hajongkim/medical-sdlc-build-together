"""STEP 02~06 한국어 상세 PR 본문 및 Issue 댓글 자동 생성기 (고정 부품).

의료진이 원시 JSON 파일을 직접 열지 않고도 PR과 Issue 화면에서
후보 논문 목록, 연구 계획과 한계, 집계와 고정 모델 수치, 논문 딥리서치,
독립 검증 결과를 한눈에 보고 승인(Merge)할 수 있도록 마크다운을 생성한다.
"""


def _esc(val: object) -> str:
    return str(val if val is not None else "—").replace("|", "\\|").replace("\n", " ").strip()


def candidates_pr_body(doc: dict, *, max_rows: int = 20) -> str:
    """STEP 02 후보 논문 수집 PR용 한국어 상세 본문을 생성한다."""
    items = doc.get("candidates") or doc.get("papers") or []
    specialty = doc.get("specialty") or "지정 진료과"
    venues = doc.get("venues") or []
    source = doc.get("source") or "공개 학술 메타데이터"
    collected_at = doc.get("generated_at") or doc.get("collected_at") or "—"
    query = doc.get("query") or ""

    lines = [
        f"## 후보 논문 수집 결과 ({specialty})",
        "",
        f"- **수집 일시:** {collected_at}",
        f"- **출처와 매체:** {source}" + (f" ({', '.join(venues)})" if venues else ""),
        f"- **수집된 후보 수:** {len(items)}편" + (f" (상위 {min(len(items), max_rows)}편 표시)" if len(items) > max_rows else ""),
    ]
    if query:
        lines.append(f"- **검색어:** `{query}`")

    lines += [
        "",
        "### 추천 후보 목록",
        "",
    ]
    if not items:
        lines.append("> 조건에 맞는 후보 논문이 수집되지 않았습니다. 검색 기간이나 매체 설정을 확인해 주세요.")
    else:
        lines += [
            "| 후보 ID | 논문 제목 | 학술지 | 연도 | 우리 데이터 관련성 / 핵심 요약 |",
            "|---|---|---|---:|---|",
        ]
        for idx, item in enumerate(items[:max_rows], 1):
            cid = item.get("id") or item.get("candidate_id") or f"paper-{idx}"
            title = _esc(item.get("title") or "제목 없음")
            url = item.get("url") or item.get("doi") or ""
            title_cell = f"[{title}]({url})" if url.startswith("http") else title
            venue = _esc(item.get("venue") or "—")
            year = _esc(item.get("year") or "—")
            rel = _esc(
                item.get("relevance")
                or item.get("takeaway")
                or item.get("clinical_relevance")
                or item.get("question_candidate")
                or "초록 및 메타데이터 확인 필요"
            )
            lines.append(f"| `{_esc(cid)}` | {title_cell} | {venue} | {year} | {rel} |")

        first = items[0]
        sample_id = first.get("id") or first.get("candidate_id") or "paper-1"
        sample_ref = first.get("url") or first.get("title") or ""
        lines += [
            "",
            "### 다음 단계 (GATE 1: 논문 1편 선택)",
            "",
            "1. 위 표에서 깊게 비교해 볼 논문 1편을 고른 뒤 이 PR을 **Merge**해 주세요.",
            "2. **Issues -> New issue -> `논문 분석 요청 (paper-analysis)`** 양식에 고른 논문의 후보 ID와 링크(또는 제목)를 붙여 넣어 제출하세요.",
            "",
            f"- 입력 예시: 후보 ID `{sample_id}` / 논문 `{sample_ref}`",
        ]

    lines += [
        "",
        "> 참고: 환자 원본 데이터나 요약표에 없는 소규모 교차 분포는 이 단계에서 추정하지 않습니다.",
    ]
    return "\n".join(lines) + "\n"


def plan_pr_body(plan: dict, *, profile: dict | None = None, paper: dict | None = None) -> str:
    """STEP 03 연구 계획(GATE 2) PR용 한국어 상세 본문을 생성한다."""
    ref_paper = plan.get("reference_paper") or (paper or {}).get("title") or "선택 논문"
    paper_url = (paper or {}).get("url") or ""
    abstract = (paper or {}).get("abstract") or ""
    question = plan.get("research_question") or "—"
    unit = plan.get("record_unit") or "—"
    comps = plan.get("comparisons") or []
    metrics = plan.get("metrics") or []
    cohort = plan.get("cohort_criteria") or {}
    inc = cohort.get("inclusion") or []
    exc = cohort.get("exclusion") or []
    planned_model = plan.get("planned_model") or {}
    lims = plan.get("limitations") or []
    cannot = plan.get("cannot_conclude") or []

    lines = [
        "## 연구 계획 검토 요청 (GATE 2)",
        "",
        "이 PR을 **Merge하면 아래 계획이 승인**되어 다음 단계(승인 쿼리 집계, 고정 모델 실행, 논문 딥리서치와 독립 검증)가 진행됩니다.",
        "",
        "### 1. 확정된 임상 질문과 선택 논문",
        "",
        f"- **임상 질문:** {question}",
        f"- **선택 논문:** " + (f"[{_esc(ref_paper)}]({paper_url})" if paper_url.startswith("http") else _esc(ref_paper)),
        f"- **분석 단위:** {unit}",
    ]
    if abstract:
        lines += ["", "<details><summary>선택 논문 공개 초록 보기</summary>", "", f"> {abstract}", "", "</details>"]

    if profile:
        lines += [
            "",
            "### 2. 우리 데이터셋 요약 (승인된 요약표 기준)",
            "",
            "| 항목 | 값 |",
            "|---|---|",
            f"| 기록 수 | {profile.get('n_records', '—')} |",
            f"| 대상자 수 | {profile.get('n_subjects', '—')} |",
            f"| 기록 단위 | {_esc(profile.get('record_unit', unit))} |",
            f"| 최소 숨김 기준 | k = {profile.get('min_cell_size', '—')} |",
        ]

    lines += [
        "",
        "### 3. 비교 조건과 평가지표",
        "",
        "| 비교군 이름 | 기준 열 | 비교 값 |",
        "|---|---|---|",
    ]
    for c in comps:
        vals = ", ".join(str(v) for v in (c.get("values") or []))
        lines.append(f"| {_esc(c.get('name'))} | `{_esc(c.get('column'))}` | {_esc(vals)} |")

    lines += [
        "",
        f"- **평가지표:** {', '.join(metrics) if metrics else '—'}",
        f"- **포함 기준:** {', '.join(inc) if inc else '—'}",
        f"- **제외 기준:** {', '.join(exc) if exc else '없음'}",
    ]
    if planned_model:
        rt = planned_model.get("runtime", "none")
        mname = planned_model.get("name", "미사용")
        sub_txt = " (원 논문 재현이 아닌 기본 기준선 비교)" if planned_model.get("is_substitute") else ""
        lines.append(f"- **고정 모델 설정:** `{mname}` / 실행 환경 `{rt}`{sub_txt}")

    lines += [
        "",
        "### 4. 결론 낼 수 없는 한계 (필수 확인)",
        "",
    ]
    for item in cannot:
        lines.append(f"- **결론 불가:** {item}")
    for item in lims:
        lines.append(f"- **연구 한계:** {item}")

    lines += [
        "",
        "---",
        "- [ ] 임상 질문, 비교 조건, 결론 낼 수 없는 한계를 확인했습니다. (확인 후 **Merge pull request**)",
    ]
    return "\n".join(lines) + "\n"


def result_pr_body(
    analysis: dict,
    *,
    execution: dict | None = None,
    verification: dict | None = None,
    paper_dive: dict | None = None,
    artifact_name: str | None = None,
) -> str:
    """STEP 04~06 연구 결과와 독립 검증(GATE 3) PR용 한국어 상세 본문을 생성한다."""
    verdict = analysis.get("verdict", "—")
    reason = analysis.get("verdict_reason", "")
    disc = analysis.get("disclosure_status") or (execution or {}).get("disclosure_status") or "publishable"
    disc_ko = {
        "publishable": "공개 가능",
        "withheld": "일부 표 공개 보류 (최소 숨김 기준 보호, 정상 결과)",
        "not_run": "미실행",
    }.get(disc, disc)
    k = analysis.get("suppressed_below", "—")

    lines = [
        "## 연구 결과와 독립 검증 보고 (GATE 3)",
        "",
        f"- **데이터 적합성 판정:** `{verdict}` ({reason})",
        f"- **결과 공개 상태:** **{disc_ko}** (최소 숨김 기준 `k={k}` 유지)",
    ]
    if artifact_name:
        lines.append(f"- **비공개 대시보드 묶음:** Actions Artifacts -> `{artifact_name}` (`index.html`)")

    # 1. 승인 쿼리 집계 결과 표
    qrs = analysis.get("query_results") or []
    if qrs:
        lines += ["", "### 1. 승인 쿼리 집계 결과", ""]
        for q in qrs:
            lines.append(f"#### `{q.get('query_name', 'query')}` ({q.get('summary', '')})")
            rows = q.get("rows") or []
            if rows and isinstance(rows[0], dict):
                headers = list(rows[0].keys())
                lines.append("| " + " | ".join(_esc(h) for h in headers) + " |")
                lines.append("|" + "|".join("---" for _ in headers) + "|")
                for r in rows[:20]:
                    lines.append("| " + " | ".join(_esc(r.get(h)) for h in headers) + " |")
            else:
                lines.append("_표시할 집계 행이 없습니다._")
            lines.append("")

    # 2. 고정 모델 기준선 실행 결과
    if execution:
        lines += ["### 2. 고정 모델 실행 결과 (분기 0)", ""]
        st = execution.get("status", "—")
        model = execution.get("model") or {}
        if st == "not_applicable":
            lines.append("- 이 연구는 모델 실행 없이 문헌 딥리서치와 승인 집계만으로 진행했습니다 (`not_applicable`).")
        else:
            sub_note = " (원 논문 재현이 아닌 기준선 비교)" if model.get("is_substitute") else ""
            lines.append(
                f"- **모델:** `{model.get('name', '—')}` v{model.get('version', '—')} / "
                f"실행 환경 `{execution.get('runtime', '—')}`{sub_note}"
            )
            conds = execution.get("conditions") or []
            if conds:
                lines += ["", "| 조건 | 표본 수 (n) | 지표 |", "|---|---:|---|"]
                for c in conds:
                    m = c.get("metrics") or {}
                    m_txt = ", ".join(f"{mk}={mv}" for mk, mv in m.items() if mv is not None) or "—"
                    lines.append(f"| {_esc(c.get('name'))} | {_esc(c.get('n_records'))} | {_esc(m_txt)} |")

    # 3. 논문 딥리서치 (우리에게 있는 것 vs 추가로 필요한 것)
    if paper_dive:
        lines += ["", "### 3. 선택 논문 딥리서치 (우리 데이터에 돌리려면 무엇이 더 필요한가)", ""]
        if paper_dive.get("title"):
            lines.append(f"- **대상 논문:** {_esc(paper_dive.get('title'))}")
        if paper_dive.get("scope"):
            lines.append(f"- **검토 범위:** {_esc(paper_dive.get('scope'))}")
        if paper_dive.get("summary"):
            lines.append(f"- **핵심 요약:** {_esc(paper_dive.get('summary'))}")
        diffs = paper_dive.get("diffs") or []
        if diffs:
            lines += ["", "| 충족 여부 | 우리 데이터와 논문의 차이점 및 추가 필요 요건 |", "|---|---|"]
            for d in diffs:
                mark = "✅ 있음" if d.get("ok") else "❌ 추가 필요"
                lines.append(f"| {mark} | {_esc(d.get('text'))} |")
        reqs = paper_dive.get("requirements") or paper_dive.get("needed_for_reproduction") or []
        if reqs:
            lines += ["", "**이 논문을 우리 데이터에 적용하기 위해 추가로 필요한 것:**"]
            for req in reqs:
                lines.append(f"- {_esc(req)}")

    # 4. 독립 검증 체크리스트
    if verification:
        passed = verification.get("passed", False)
        lines += [
            "",
            f"### 4. 독립 검증 결과: {'PASS (통과)' if passed else 'NEEDS_FIX (수정 필요)'}",
            "",
            "| 항목 | 분류 | 결과 | 상세 |",
            "|---|---|---|---|",
        ]
        for chk in verification.get("checks") or []:
            mark = "통과" if chk.get("passed") else "보류"
            lines.append(
                f"| `{_esc(chk.get('id'))}` | `{_esc(chk.get('category'))}` | {mark} | {_esc(chk.get('detail'))} |"
            )
        blockers = verification.get("blocking_issues") or []
        if blockers:
            lines += ["", "**차단 사유:**"] + [f"- {_esc(b)}" for b in blockers]

    # 5. 해석 한계
    lims = (execution or {}).get("limitations") or []
    if lims:
        lines += ["", "### 5. 해석 한계 (필수 확인)", ""]
        for lim in lims:
            lines.append(f"- {lim}")

    lines += [
        "",
        "> 주의: 이 PR을 Merge하는 것은 검증된 연구 결과의 저장소 반영이며, 실제 진료 사용 승인이 아닙니다.",
    ]
    return "\n".join(lines) + "\n"


def issue_comment_markdown(stage: str, *, pr_number: int | str, pr_url: str = "", summary: str = "") -> str:
    """GATE 2 계획 PR 또는 GATE 3 결과 PR 생성 시 원본 Issue에 달 한국어 안내 댓글을 생성한다."""
    link = f"[PR #{pr_number}]({pr_url})" if pr_url else f"PR #{pr_number}"
    if stage == "plan":
        lines = [
            f"### 연구 계획 검토 요청이 열렸습니다 ({link})",
            "",
            "고르신 논문과 우리 데이터 요약표를 대조해 연구 계획 PR을 작성했습니다.",
        ]
        if summary:
            lines += ["", f"- **요약:** {summary}"]
        lines += [
            "",
            "**다음 행동 (GATE 2):**",
            f"1. {link} 본문에서 비교 조건과 **결론 낼 수 없는 한계**를 확인해 주세요.",
            "2. 내용이 맞으면 **Merge pull request**를 눌러 주세요. 머지하면 승인 쿼리 집계, 고정 모델 실행, 논문 딥리서치와 독립 검증이 시작됩니다.",
        ]
        return "\n".join(lines) + "\n"

    lines = [
        f"### 연구 결과와 독립 검증 PR이 열렸습니다 ({link})",
        "",
        "승인된 계획에 따라 집계, 고정 모델 실행, 논문 딥리서치, 독립 검증을 마쳤습니다.",
    ]
    if summary:
        lines += ["", f"- **요약:** {summary}"]
    lines += [
        "",
        "**다음 행동 (GATE 3):**",
        f"1. {link} 본문에서 핵심 수치 표, 공개 보류 항목, 논문 재현 필요 조건, 독립 검증 체크리스트를 확인해 주세요.",
        "2. 확인이 끝나면 **Merge pull request**를 누르고, Actions 실행 화면 하단 **Artifacts**에서 비공개 `index.html` 대시보드를 내려받아 확인하세요.",
    ]
    return "\n".join(lines) + "\n"
