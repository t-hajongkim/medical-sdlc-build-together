"""STEP 01 요약표(data-profile.json)와 의사용 표를 만든다.

이 요약표가 이후 단계 AI가 보는 데이터의 전부다.
- 숨길 역할(식별 정보, 대상자 번호, 자유 텍스트, 영상, 날짜)은 처음부터 세지 않는다.
- 숫자 열은 설명서의 구간으로만 센다. 최솟값·최댓값은 내보내지 않는다 (극단값 하나가 한 사람일 수 있다).
- 건수가 최소 칸 미만인 범주는 이름까지 숨기고 '기타'로 묶는다. 역할을 잘못 분류해도 이름이 나가지 않게 하기 위해서다.
"""
from datetime import datetime, timezone

from harness.core.spec import describe_source, subject_key

WITHHOLD_BY_ROLE = {
    "identifier": "identifier",
    "subject_key": "identifier",
    "free_text": "free_text",
    "image": "image",
    "date": "date",
}
WITHHOLD_BY_TYPE = {"binary": "image", "date": "date"}
MAX_CATEGORIES = 30       # 공개하는 범주가 이보다 많으면 열 전체를 숨긴다
MAX_DISTINCT_SCAN = 1000  # 고유값이 이보다 많으면 범주를 세지 않고 숨긴다


def _cell(n: int, k: int) -> int | str:
    return n if n >= k else f"<{k}"


def _bin_labels(edges: list, integer: bool) -> list[str]:
    labels = []
    for lo, hi in zip(edges, edges[1:]):
        lo_s = str(int(lo)) if integer else str(lo)
        if hi is None:
            labels.append(f"{lo_s}+")
        elif integer:
            top = int(hi) - 1
            labels.append(lo_s if top == int(lo) else f"{lo_s}-{top}")
        else:
            labels.append(f"[{lo},{hi})")
    return labels


def _categories(counts: dict[str, int], k: int) -> dict[str, int | str]:
    shown = sorted(((v, c) for v, c in counts.items() if c >= k), key=lambda vc: (-vc[1], vc[0]))
    small = [c for c in counts.values() if c < k]
    dist: dict[str, int | str] = dict(shown)
    if small:
        dist[f"기타 ({len(small)}개 항목)"] = _cell(sum(small), k)
    return dist


def _column(source, col: dict, n: int, k: int) -> dict:
    name, role, ctype = col["name"], col["role"], col["type"]
    entry = {"name": name, "role": role, "missing_rate": round(source.missing(name) / n, 4) if n else 0.0}
    if col.get("description"):
        entry["description"] = col["description"]

    reason = WITHHOLD_BY_ROLE.get(role) or WITHHOLD_BY_TYPE.get(ctype)
    if reason:
        entry["withheld"] = reason
    elif ctype in ("integer", "number"):
        if "bins" not in col:
            entry["withheld"] = "no_bins"
        else:
            counts, outside = source.bin_counts(name, col["bins"])
            labels = _bin_labels(col["bins"], ctype == "integer")
            dist = {label: _cell(c, k) for label, c in zip(labels, counts)}
            if outside:
                dist["범위 밖"] = _cell(outside, k)
            entry["distribution"] = dist
    else:
        sep = col.get("multi_value_sep")
        if not sep and source.count_distinct(name) > MAX_DISTINCT_SCAN:
            entry["withheld"] = "too_many_values"
        else:
            dist = _categories(source.category_counts(name, sep), k)
            if len(dist) > MAX_CATEGORIES:
                entry["withheld"] = "too_many_values"
            else:
                entry["distribution"] = dist

    if col.get("not_identifier_reason"):
        entry["note"] = f"식별 정보 아님으로 표시됨: {col['not_identifier_reason']}"
    return entry


def profile(source, spec: dict, *, generated_at: str | None = None) -> dict:
    k = spec["min_cell_size"]
    n = source.count()
    result = {
        "source": describe_source(spec),
        "record_unit": spec["record_unit"],
        "n_records": n,
        "n_subjects": source.count_distinct(subject_key(spec)),
        "suppressed_below": k,
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "columns": [_column(source, col, n, k) for col in spec["columns"]],
    }
    data_hash = source.sha256()
    if data_hash:
        result["data_sha256"] = data_hash
    return result


def same_content(old: dict, new: dict) -> bool:
    """생성 시각만 다르면 같은 요약표로 본다 (불필요한 PR 방지)."""
    def without_time(doc: dict) -> dict:
        return {key: value for key, value in doc.items() if key != "generated_at"}

    return without_time(old) == without_time(new)


# ---- 의사용 표 (요약표 PR 본문) ----

ROLE_KO = {
    "subject_key": "대상자 번호(가명)", "identifier": "식별 정보", "label": "정답 라벨",
    "subgroup": "하위군", "outcome": "결과", "free_text": "자유 텍스트",
    "image": "영상", "date": "날짜", "other": "기타",
}
WITHHELD_KO = {
    "identifier": "숨김 · 식별 정보", "free_text": "숨김 · 자유 텍스트", "image": "숨김 · 영상",
    "date": "숨김 · 날짜", "too_many_values": "숨김 · 값 종류가 너무 많음",
    "no_bins": "숨김 · 구간이 정해지지 않은 숫자",
}
ROLE_ORDER = ["label", "outcome", "subgroup", "other", "subject_key", "identifier", "free_text", "image", "date"]
MAX_SHOWN = 12


def _md(text) -> str:
    return str(text).replace("|", "\\|")


def _dist_text(dist: dict) -> str:
    items = list(dist.items())
    shown = " · ".join(f"{_md(k)} {v}" for k, v in items[:MAX_SHOWN])
    if len(items) > MAX_SHOWN:
        shown += f" · … 외 {len(items) - MAX_SHOWN}개"
    return shown


def summary_markdown(profile_doc: dict) -> str:
    k = profile_doc["suppressed_below"]
    cols = sorted(profile_doc["columns"],
                  key=lambda c: ROLE_ORDER.index(c["role"]) if c["role"] in ROLE_ORDER else 99)
    lines = [
        "## 우리 데이터 요약 (STEP 01)",
        "",
        f"- 원천: `{profile_doc['source']}`",
        f"- 기록 **{profile_doc['n_records']}**건 (기록 1건 = {profile_doc['record_unit']}) · "
        f"대상자 **{profile_doc['n_subjects']}**명",
        f"- {k}건 미만인 칸은 `<{k}` 로 가렸고, {k}건 미만인 범주는 이름까지 숨기고 '기타'로 묶었습니다.",
        "",
        "| 열 | 역할 | 의미 | 결측 | 분포 또는 숨긴 이유 |",
        "|---|---|---|---|---|",
    ]
    for c in cols:
        detail = WITHHELD_KO[c["withheld"]] if "withheld" in c else _dist_text(c["distribution"])
        if c.get("note"):
            detail += f" <br>_{_md(c['note'])}_"
        lines.append(
            f"| `{c['name']}` | {ROLE_KO.get(c['role'], c['role'])} | {_md(c.get('description', '—'))} | "
            f"{c['missing_rate'] * 100:.1f}% | {detail} |"
        )
    lines += [
        "",
        "### 확인해 주세요",
        "",
        "이 표가 이후 단계에서 AI가 보는 데이터의 **전부**입니다. 머지하기 전에 아래를 확인해 주세요.",
        "",
        "- [ ] **기록 1건**의 단위가 맞나요? (영상 1장인지, 환자 1명인지, 수술 1건인지)",
        "- [ ] **정답 라벨**과 **결과**로 표시된 열, 그리고 그 **의미**가 맞나요?",
        "- [ ] **하위군**(비교에 쓸 열)이 맞나요? 빠진 열은 없나요?",
        "- [ ] 숨겨야 할 정보가 **분포**로 나와 있지 않나요?",
        "- [ ] '식별 정보 아님'으로 표시된 열의 이유가 맞나요?",
        "",
        "역할이나 의미가 틀렸다면 `data/data-source.json` 을 고치는 PR을 올려 주세요. 요약표는 다시 만들어집니다.",
        "",
        "> 알려진 한계: 칸을 가려도 전체 수에서 다른 칸을 빼면 가린 값을 짐작할 수 있는 경우가 있습니다. "
        "실데이터에서는 기관 검토 항목입니다.",
    ]
    return "\n".join(lines) + "\n"
