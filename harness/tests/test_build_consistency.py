"""D-021/D-022 Build-time Input/Output 고정, 기본 데모 모델, 공통 실행 검증 테스트."""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from harness.core.capability import check_build_time_target
from harness.core.gates import verify_approved_execution
from harness.recommend.papers import resolve_search_plan
from harness.recommend import scaffold
from harness.core.query import check_publishability, load_query
from harness.demo_model.baseline import MODEL_NAME, run_demo_baseline
from harness.demo_model.prepare_build import prepare_build
from harness.tests.conftest import ROOT as REPO_ROOT

FIXTURES = REPO_ROOT / "harness" / "tests" / "fixtures"


def _read_text(path: Path) -> str:
    raw = str(path.resolve())
    if os.name == "nt" and not raw.startswith("\\\\?\\"):
        raw = "\\\\?\\" + raw
    return Path(raw).read_text(encoding="utf-8")

SECRET_PATTERNS = [
    re.compile(r"(?:api[_-]?key|secret|password|token)\s*=\s*['\"][^'\"$]{8,}['\"]", re.IGNORECASE),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"AccountKey=[A-Za-z0-9+/=]{20,}"),
]


def test_check_build_time_target_none():
    verdict = check_build_time_target("none")
    assert verdict["model_mode"] == "literature-only"
    assert verdict["ready"] is True
    assert verdict["requires_converter_script"] is False


def test_check_build_time_target_cpu():
    verdict = check_build_time_target("github-actions-cpu", env={"github-actions-cpu": True})
    assert verdict["model_mode"] == "fixed-model"
    assert verdict["ready"] is True
    assert verdict["requires_converter_script"] is True


def test_check_build_time_target_foundry_ready_and_missing():
    ready = check_build_time_target("azure-ai-foundry", env={"azure-ai-foundry": True})
    assert ready["model_mode"] == "fixed-model"
    assert ready["ready"] is True
    assert ready["requires_converter_script"] is True

    missing = check_build_time_target("azure-ai-foundry", env={"azure-ai-foundry": False})
    assert missing["model_mode"] == "fixed-model"
    assert missing["ready"] is False
    assert "AZURE_FOUNDRY_ENDPOINT" in missing["guidance"]


def test_check_build_time_target_unknown():
    verdict = check_build_time_target("gpu-cluster")
    assert verdict["ready"] is False
    assert verdict["model_mode"] == "unknown"


def test_foundry_preflight_is_not_execution(demo_build, monkeypatch):
    from harness.foundry import preflight

    root = demo_build.parent.parent
    cfg = {"fixed_model": {"target": "azure-ai-foundry", "name": "risk", "version": "v1"},
           "query_name": "approved"}
    settings = {"deployment": "risk-gpu", "model": "risk", "version": "v1", "gpu": True,
                "invoke_allowed": True, "transfer_approved": True, "inputs": {"age": "integer"},
                "output": "binary"}
    spec = json.loads((root / "data/data-source.json").read_text(encoding="utf-8"))
    monkeypatch.delenv("AZURE_FOUNDRY_ENDPOINT", raising=False)
    with pytest.raises(ValueError, match="주소"):
        preflight(cfg["fixed_model"], settings, spec)
    monkeypatch.setenv("AZURE_FOUNDRY_ENDPOINT", "https://risk.eastus.inference.ml.azure.com/score")
    assert preflight(cfg["fixed_model"], settings, spec) == {"configuration": "checked", "executable": False}
    for change in ({"gpu": "yes"}, {"invoke_allowed": False}, {"transfer_approved": None},
                   {"version": "v2"}, {"inputs": {"age": "number"}}, {"inputs": {"patient_key": "string"}},
                   {"inputs": {"findings_label": "string"}}, {"output": "text"}, {"extra": "unexpected"}):
        with pytest.raises(ValueError):
            preflight(cfg["fixed_model"], settings | change, spec)
    demo_build.write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(ValueError, match="호출"):
        scaffold.scaffold_workflows(demo_build, root=root)
    assert not (root / scaffold.RUN).exists()
    with pytest.raises(ValueError, match="호출"):
        scaffold.standard_run(cfg)


def test_d021_guidance_consistency():
    decisions = _read_text(REPO_ROOT / "research" / "specs" / "decisions.md")
    builder = _read_text(REPO_ROOT / ".github" / "agents" / "medical-sdlc-builder.agent.md")
    reviewer = _read_text(REPO_ROOT / ".github" / "agents" / "medical-sdlc-reviewer.agent.md")
    build_model = _read_text(REPO_ROOT / ".github" / "skills" / "build-model" / "SKILL.md")
    copilot_inst = _read_text(REPO_ROOT / ".github" / "copilot-instructions.md")
    blueprint = _read_text(REPO_ROOT / "harness" / "contracts" / "research-workflow-blueprint.md")

    assert "## D-021" in decisions
    assert "## D-022" in decisions
    assert "## D-023" in decisions
    assert "## D-024" in decisions
    assert "## D-025" in decisions
    assert "scaffold-workflows" in builder and "scaffold-workflows" in blueprint
    assert "단일 파이프라인" in builder
    assert "한 화면에 결정 하나" in builder
    assert "안녕" in builder and "안녕" in copilot_inst
    assert "[skip ci]" in builder and "[skip ci]" in copilot_inst
    assert "check-target" in builder and "check-target" in build_model
    assert "prepare_model_input.sh" in build_model
    assert "paper-analysis.yml" in reviewer and "research-*.yml" in reviewer
    assert "pr-body" in reviewer
    for token in ("verify-execution", "check-publish", "bundle", "upload-artifact", "pr-body", "issue-comment"):
        assert token in blueprint


def test_public_demo_guidance():
    for path in (".github/copilot-instructions.md", ".github/agents/medical-sdlc-builder.agent.md",
                 ".github/agents/medical-sdlc-reviewer.agent.md", ".github/skills/connect-data/SKILL.md",
                 "harness/build-protocol.md", "README.md", "instructions.md",
                 "instructions-build.md", "instructions-run.md"):
        text = _read_text(REPO_ROOT / path)
        for rule in ("Public", "demo-postgres", "Private", "Internal", "Pages", "Artifact"):
            assert rule in text, (path, rule)
        for conflict in ("실습과 실데이터 모두 Private", "내 비공개 저장소", "Private 복사본에서만",
                         "01-02-create-private-repository.png", "run-07-private-artifact.png"):
            assert conflict not in text, (path, conflict)
    for path in (".github/copilot-instructions.md", ".github/agents/medical-sdlc-builder.agent.md"):
        text = _read_text(REPO_ROOT / path)
        for rule in ("has_pages=false", "404", "미확인", "외부", "원본", "승인"):
            assert rule in text, (path, rule)


def test_build_reuses_sources_without_browsing():
    builder = _read_text(REPO_ROOT / ".github/agents/medical-sdlc-builder.agent.md")
    questions, assembly = builder.split("## 최종 승인 후에만 실행", 1)
    assert "웹 검색이나 URL 접속 없이" in questions
    assert "기존 분야도 실제 수집 목록과 공개 출처 링크를 대조" not in questions
    assert assembly.index("새로 추가를 요청한 출처만") < assembly.index("검색 설정을 저장")
    for path in (".github/skills/build-research/SKILL.md", ".github/agents/medical-sdlc-reviewer.agent.md"):
        text = _read_text(REPO_ROOT / path)
        assert "최종 승인 후" in text and "URL 재승인" in text and "재접속" in text
        for rule in ("공식 링크", "Web Fetch", "본문 검증"):
            assert rule in text, (path, rule)


def test_builder_creates_one_draft_with_structured_github_fields_after_approval():
    builder = _read_text(REPO_ROOT / ".github/agents/medical-sdlc-builder.agent.md")
    assembly = builder.split("## 최종 승인 후에만 실행", 1)[1].split("2. **완료 직전", 1)[0]
    assert assembly.index("열린 PR과 닫힌 PR") < assembly.index("create_pull_request")
    for rule in ("열린 PR은 재사용", "첫 시도부터", "GitHub PR 전용 도구", "한 번만 생성",
                 "draft=true", "`title`", "`body`", ".github/pull_request_template.md",
                 "셸 명령을 사용하지 않습니다", "전용 도구 미지원", "생성을 재시도하지"):
        assert rule in assembly, rule
    assert "action_required" in builder and "테스트 실패가 아닙니다" in builder


def test_plain_status_guidance_reaches_all_clinician_messages():
    for path in (".github/copilot-instructions.md", "harness/build-protocol.md",
                 ".github/agents/medical-sdlc-builder.agent.md",
                 ".github/agents/medical-sdlc-reviewer.agent.md",
                 ".github/agents/medical-sdlc-run.agent.md"):
        text = _read_text(REPO_ROOT / path)
        assert "explain-plainly" in text and "첫 사용" in text, path

    skill = _read_text(REPO_ROOT / ".github/skills/explain-plainly/SKILL.md")
    glossary = skill.split("## 용어 치환표")[1].split("\n## ")[0]
    for term in ("Merge", "Branch", "main", "SHA", "HEAD", "불일치", "checkout", "local",
                 "remote", "commit", "push", "Draft PR", "CI", "회귀 검사", "합성 입력",
                 "CANNOT_JUDGE", "NEEDS_FIX", "conflict", "restore"):
        assert term in glossary, term
    examples = [line for line in skill.splitlines() if line.startswith("> ")]
    assert len(examples) >= 3
    for line in examples:
        assert not any(term in line for term in ("SHA", "HEAD", "Merge", "main", "로컬", "합성 입력"))


def test_builder_prefers_interactive_choices_without_implicit_consent():
    for path in (".github/agents/medical-sdlc-builder.agent.md", ".github/copilot-instructions.md",
                 ".github/skills/explain-plainly/SKILL.md", "harness/build-protocol.md"):
        text = _read_text(REPO_ROOT / path)
        assert "ask_user" in text and "단일 선택" in text and "지원하지 않을 때만" in text, path
    builder = _read_text(REPO_ROOT / ".github/agents/medical-sdlc-builder.agent.md")
    assert "기본 선택 없이" in builder and "글자 하나, 침묵, 보류" in builder


def test_first_model_question_matches_build_guide():
    choices = ("A. ZeroR", "B. DenseNet121", "C. Self-hosted", "D. 모델 없음")
    for path in (".github/agents/medical-sdlc-builder.agent.md", "instructions-build.md",
                 ".github/skills/define-requirements/SKILL.md"):
        text = _read_text(REPO_ROOT / path)
        positions = [text.index(choice) for choice in choices]
        assert positions == sorted(positions), path
        assert "CPU" in text[positions[1]:positions[2]] and "영상" in text[positions[1]:positions[2]], path
        assert "Azure Foundry GPU" in text[positions[2]:positions[3]] and "점검" in text[positions[2]:positions[3]], path


def test_builder_reuses_ready_python():
    result = subprocess.run([sys.executable, "-m", "harness.builder_python"], cwd=REPO_ROOT,
                            check=True, text=True, capture_output=True)
    assert Path(result.stdout.strip()) == Path(sys.executable)


def test_builder_rechecks_isolated_python_after_install(tmp_path, monkeypatch):
    from harness import builder_python

    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            return subprocess.CompletedProcess(args, 1)
        assert kwargs["check"]
        if len(calls) == 4:
            raise subprocess.CalledProcessError(1, args)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(builder_python.tempfile, "mkdtemp", lambda **kwargs: str(tmp_path))
    monkeypatch.setattr(builder_python.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        builder_python.prepare()
    probe, create, install, verify = calls
    assert create[1:3] == ["-m", "venv"]
    assert Path(install[0]).is_relative_to(tmp_path)
    assert install[1:5] == ["-m", "pip", "install", "-r"]
    assert Path(install[-1]).name == "requirements-dev.txt"
    assert verify == [install[0], *probe[1:]]


def test_build_plan_approval_precedes_assembly():
    for path in (".github/copilot-instructions.md", ".github/agents/medical-sdlc-builder.agent.md",
                 "harness/build-protocol.md", "instructions-build.md"):
        text = _read_text(REPO_ROOT / path)
        for rule in ("임시 합의", "Mermaid", "최종 승인", "매일", "09:00", "추가 채팅 없이"):
            assert rule in text, (path, rule)
    builder = _read_text(REPO_ROOT / ".github/agents/medical-sdlc-builder.agent.md")
    order = ["**데이터 확인", "**진료과", "**연구 목적과 비교 기준", "**첫 모델 질문",
             "## 종합 계획", "**학술지", "**수집 주기", "```mermaid", "이 계획대로 조립해 주세요"]
    positions = [builder.index(label) for label in order]
    assert positions == sorted(positions)
    questions = builder.split("## Build-time 질문 순서")[1].split("## 종합 계획")[0]
    assert len([s for s in questions.splitlines() if s.startswith(("2. ", "3. ", "4. "))]) == 3
    assert "5. " not in questions and "자료 구성만" in questions and "직접 입력" in questions
    for phrase in ("학술지 수정", "주기 변경", "기타 수정", "변경 부분만", "재선택", "기존 Draft", "다시 묻지"):
        assert phrase in builder
    assert builder.index("```mermaid") < builder.index("이 계획대로 조립해 주세요") < builder.index(
        "python -m harness.builder_python") < builder.index("check-target")
    assert "python -m harness.recommend.scaffold research/config.json" in builder
    for skill in ("define-requirements", "build-model", "build-research", "build-analysis", "build-report"):
        text = _read_text(REPO_ROOT / ".github" / "skills" / skill / "SKILL.md")
        assert "최종 승인" in text and "세션" in text, skill
    reviewer = _read_text(REPO_ROOT / ".github" / "agents" / "medical-sdlc-reviewer.agent.md")
    approval = next(line for line in reviewer.splitlines() if "D-035" in line)
    assert "재승인" in approval and "NEEDS_FIX" in approval and "CANNOT_JUDGE" in approval


def test_build_protocol_example_preserves_search_and_schedule(demo_build):
    protocol = _read_text(REPO_ROOT / "harness" / "build-protocol.md")
    config = json.loads(protocol.split("```json\n", 1)[1].split("```", 1)[0])
    demo_build.write_text(json.dumps(config), encoding="utf-8")
    root = demo_build.parent.parent
    prepare_build(root)
    saved = json.loads(_read_text(demo_build))
    plan = resolve_search_plan(saved)
    for key, field in (("extra_keywords", "keywords"), ("extra_venues", "journals"),
                       ("extra_conferences", "conferences")):
        assert config[key] and set(config[key]) <= set(plan[field])
    collect = _read_text(root / ".github" / "workflows" / "research-collect.yml")
    assert saved["collect_schedule"] == "0 0 * * *"
    assert yaml.load(collect, Loader=yaml.BaseLoader)["on"]["schedule"] == [{"cron": saved["collect_schedule"]}]
    issue = _read_text(root / ".github" / "ISSUE_TEMPLATE" / "paper-analysis.yml")
    assert config["research_question"] in issue


def test_research_shell_scripts_follow_safety_rules():
    """Build-time 에 생성된 research/scripts/*.sh 와 기본 데모 .sh 가 안전 규칙을 지키는지 검사한다."""
    candidates = []
    for folder in (REPO_ROOT / "research" / "scripts", REPO_ROOT / "harness" / "demo_model"):
        if folder.exists():
            candidates.extend(folder.glob("*.sh"))

    assert candidates, "기본 데모 .sh 스크립트가 harness/demo_model/ 에 있어야 합니다."
    for script in candidates:
        text = script.read_text(encoding="utf-8")
        assert "set -euo pipefail" in text, f"{script.name} 에 'set -euo pipefail' 이 필요합니다."
        for pat in SECRET_PATTERNS:
            assert not pat.search(text), f"{script.name} 에 비밀 값 하드코딩 의심 패턴이 있습니다."


def test_builtin_demo_model_runs_and_matches_execution_contract():
    result = run_demo_baseline(
        FIXTURES / "tiny-source.json",
        label_col="complication",
        positive_label="none",
        group_col="sex",
        group_values=["F", "M"],
        file_path=str(FIXTURES / "tiny.csv"),
        study_id="demo-surgery-sex-complication",
    )
    schema = json.loads(
        _read_text(REPO_ROOT / "harness" / "contracts" / "execution-result.schema.json")
    )
    errors = list(Draft202012Validator(schema).iter_errors(result))
    assert errors == [], f"기본 데모 모델 출력이 계약을 위반함: {errors}"
    assert result["runtime"] == "github-actions-cpu"
    assert result["model"]["name"] == MODEL_NAME
    assert result["model"]["is_substitute"] is True
    assert result["study_id"] == "demo-surgery-sex-complication"
    assert result["disclosure_status"] == "publishable"
    assert "suppressed_below" not in result


@pytest.fixture
def demo_build(tmp_path):
    demo = tmp_path / "data" / "demo"
    demo.mkdir(parents=True)
    shutil.copyfile(REPO_ROOT / "data" / "demo" / "data-source.json", demo / "data-source.json")
    shutil.copyfile(demo / "data-source.json", tmp_path / "data" / "data-source.json")
    config = tmp_path / "research" / "config.json"
    config.parent.mkdir()
    return config


def test_build_preflight_detects_manual_label_step_before_run(demo_build):
    root = demo_build.parent.parent
    cfg = {"specialty": "영상의학과", "comparison_preset": "sex", "research_question": "성별로 비교합니다.",
           "fixed_model": {"name": "none", "target": "none"}}
    demo_build.write_text(json.dumps(cfg), encoding="utf-8")
    prepare_build(root)
    scaffold.check_build(root)
    run = root / ".github/workflows/research-run.yml"
    original = _read_text(run)
    marker = "          python -m harness.recommend.result_review label"
    line = original[:original.index(marker)].count("\n") + 1
    changed = original.replace(marker, "          python label_code_checks.py\n" + marker, 1)
    run.write_text(changed, encoding="utf-8")
    with pytest.raises(ValueError, match=rf"research-run.yml:{line}.*harness.recommend.scaffold"):
        scaffold.check_build(root)
    assert _read_text(run) == changed
    run.write_text(original.rstrip("\n"), encoding="utf-8")
    with pytest.raises(ValueError, match="research-run.yml:"):
        scaffold.check_build(root)
    run.unlink()
    with pytest.raises(ValueError, match="research-run.yml"):
        scaffold.check_build(root)


def test_build_preflight_checks_approved_demo_inputs(demo_build):
    root = demo_build.parent.parent
    cfg = {"comparison_preset": "view", "research_question": "촬영 방향 비교",
           "fixed_model": {"name": MODEL_NAME, "target": "github-actions-cpu"}}
    demo_build.write_text(json.dumps(cfg), encoding="utf-8")
    prepare_build(root)
    scaffold.check_build(root)
    saved = json.loads(_read_text(demo_build))
    for key, value in (("comparison", {"column": "age"}), ("fixed_model", {"name": "none", "target": "github-actions-cpu"})):
        demo_build.write_text(json.dumps(saved | {key: value}), encoding="utf-8")
        with pytest.raises(ValueError, match="config.json"):
            scaffold.check_build(root)
    demo_build.write_text(json.dumps(saved), encoding="utf-8")
    (root / "research/queries/demo_cohort_by_view.sql").write_text("SELECT 1", encoding="utf-8")
    with pytest.raises(ValueError, match="demo_cohort_by_view.sql"):
        scaffold.check_build(root)


@pytest.mark.parametrize(("preset", "column", "expected"), [
    ("age", "age", [("0-39", 2), ("40-79", 2), ("80+", 1)]),
    ("sex", "sex", [("F", 2), ("M", 2)]),
    ("view", "view_position", [("AP", 2), ("PA", 2)]),
])
def test_demo_build_prepares_matching_query_model_and_workflow(demo_build, preset, column, expected):
    original = {"specialty": "영상의학과", "comparison_preset": preset,
                "fixed_model": {"target": "github-actions-cpu", "name": MODEL_NAME}}
    demo_build.write_text(json.dumps(original), encoding="utf-8")
    root = demo_build.parent.parent
    prepare_build(root)

    cfg = json.loads(_read_text(demo_build))
    assert cfg["comparison"]["column"] == column
    assert cfg["comparison"]["values"] == [row[0] for row in expected]
    assert "min_cell_size" not in cfg
    assert cfg["specialty"] == original["specialty"]
    query = load_query(cfg["query_name"], root / "research" / "queries")
    with sqlite3.connect(":memory:") as db:
        db.execute("ATTACH DATABASE ':memory:' AS llm")
        db.execute("CREATE TABLE llm.hospital (age integer, sex text, view_position text)")
        db.executemany("INSERT INTO llm.hospital VALUES (?, ?, ?)", [
            (0, "F", "AP"), (39, "M", "PA"), (40, "F", "PA"), (79, "M", "AP"),
            (80, None, None), (-1, "X", "OTHER"), (None, None, None),
        ])
        assert db.execute(query).fetchall() == expected

    wrapper = root / "research" / "scripts" / "prepare_model_input.sh"
    run_steps = yaml.safe_load(_read_text(root / ".github" / "workflows" / "research-run.yml"))["jobs"]["run"]["steps"]
    assert any(step.get("id") == "query" and cfg["query_name"] in step["run"] for step in run_steps)
    assert any(step.get("id") == "model" and wrapper.name in step["run"] for step in run_steps)
    model_step = next(step for step in run_steps if step.get("id") == "model")
    assert "steps.fetch_first.outputs.file" in model_step["env"]["DATA_FILE"]
    assert f"GROUP_COL={column}" in _read_text(wrapper)
    if preset == "age":
        assert "GROUP_AGE_BANDS=1" in _read_text(wrapper)

    before = {file: file.read_bytes() for file in [demo_build, wrapper, *root.rglob("*.yml"), *root.rglob("*.sql")]}
    prepare_build(root)
    assert all(file.read_bytes() == data for file, data in before.items())


def test_planned_densenet_does_not_generate_zeror(demo_build):
    root = demo_build.parent.parent
    config = {"comparison_preset": "age", "fixed_model": {"target": "github-actions-cpu", "name": "DenseNet121"}}
    demo_build.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="기준선 또는 모델 미적용"):
        prepare_build(root)
    assert json.loads(_read_text(demo_build)) == config
    assert not (root / "research" / "scripts" / "prepare_model_input.sh").exists()


def test_pinned_densenet_requires_pixels_and_a_distinct_run(demo_build):
    from harness.demo_model import densenet as dense

    root = demo_build.parent.parent
    cfg = {"comparison_preset": "view", "research_question": "촬영 방향별 소견 점수 비교",
           "fixed_model": {"target": "github-actions-cpu", "name": dense.NAME}}
    demo_build.write_text(json.dumps(cfg), encoding="utf-8")
    profile = root / dense.PROFILE
    profile.parent.mkdir(parents=True)
    image = {"name": "image_data", "role": "image", "withheld": "image", "missing_rate": 1}
    doc = {"source": "demo-postgres:llm.hospital", "n_records": 272, "record_unit": "흉부 X선 영상 1장",
           "columns": [image, {"name": "view_position", "role": "subgroup", "missing_rate": 0,
                               "distribution": {"AP": 88, "PA": 184}}]}
    profile.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="영상"):
        prepare_build(root)
    image["missing_rate"] = 0
    profile.write_text(json.dumps(doc), encoding="utf-8")
    prepare_build(root)
    scaffold.check_build(root)
    script = root / "research/scripts/prepare_model_input.sh"
    assert "harness.demo_model.densenet" in _read_text(script) and "baseline" not in _read_text(script)
    run = yaml.safe_load(_read_text(root / scaffold.RUN))["jobs"]
    assert "probing verify" in str(run["resolve"])
    assert run["run"]["runs-on"] == "ubuntu-latest"
    steps = run["run"]["steps"]
    assert "requirements-densenet.txt" in str(steps) and "verify_dense" in str(steps)
    script.write_text("echo baseline", encoding="utf-8")
    with pytest.raises(ValueError, match="프리셋"):
        scaffold.check_build(root)


def test_demo_build_does_not_use_demo_assets_for_other_sources_or_models(demo_build):
    root = demo_build.parent.parent
    config = {"comparison_preset": "age", "fixed_model": {"target": "azure-ai-foundry", "name": "custom"}}
    demo_build.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="기준선 또는 모델 미적용"):
        prepare_build(root)
    config["fixed_model"] = {"target": "none", "name": "none"}
    demo_build.write_text(json.dumps(config), encoding="utf-8")
    source = root / "data" / "data-source.json"
    shutil.copyfile(FIXTURES / "tiny-source.json", source)
    with pytest.raises(ValueError, match="GATE 0"):
        prepare_build(root)
    assert not (root / "research" / "queries").exists()
    shutil.copyfile(root / "data" / "demo" / "data-source.json", source)
    prepare_build(root)
    assert not (root / "research" / "scripts").exists()
    assert "not_applicable" in _read_text(root / ".github" / "workflows" / "research-run.yml")


def test_demo_build_keeps_custom_work_and_drops_old_threshold(demo_build):
    root = demo_build.parent.parent
    config = {"comparison_preset": "view", "min_cell_size": 2,
              "fixed_model": {"target": "github-actions-cpu", "name": MODEL_NAME}}
    demo_build.write_text(json.dumps(config), encoding="utf-8")
    script = root / "research" / "scripts" / "prepare_model_input.sh"
    script.parent.mkdir()
    script.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    with pytest.raises(ValueError, match="덮어쓰지 않습니다"):
        prepare_build(root)
    assert json.loads(_read_text(demo_build)) == config
    assert not (root / "research" / "queries").exists()

    script.unlink()
    prepare_build(root)
    assert "min_cell_size" not in json.loads(_read_text(demo_build))
    run_wf = _read_text(root / ".github" / "workflows" / "research-run.yml")
    assert "--min-cell-size" not in run_wf and "suppressed_below" not in run_wf


def test_demo_baseline_groups_age_boundaries_and_reports_small_groups(tmp_path):
    spec = json.loads(_read_text(FIXTURES / "tiny-source.json"))
    age = next(c for c in spec["columns"] if c["name"] == "age")
    age["bins"] = [0, 40, 80, None]
    spec_path = tmp_path / "source.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    csv = tmp_path / "demo.csv"
    csv.write_text(
        "patient_hash,age,complication\nTEST-A,0,none\nTEST-B,39,none\n"
        "TEST-C,40,other\nTEST-D,79,other\nTEST-E,80,none\nTEST-F,-1,none\nTEST-G,,none\n",
        encoding="utf-8",
    )
    result = run_demo_baseline(spec_path, label_col="complication", positive_label="none",
                               group_col="age", group_age_bands=True, file_path=str(csv))
    assert [(c["name"], c["n_records"]) for c in result["conditions"]] == [
        ("전체", 7), ("age=0-39", 2), ("age=40-79", 2), ("age=80+", 1),
    ]
    assert result["conditions"][2]["metrics"]["accuracy"] == 0.0
    # D-031: 1건짜리 그룹도 지표를 계산한다. 음성이 없으면 특이도만 계산하지 않는다.
    assert result["conditions"][3]["metrics"] == {
        "accuracy": 1.0, "positive_rate": 1.0, "sensitivity": 1.0, "specificity": None,
    }
    assert result["disclosure_status"] == "publishable"


def test_check_publishability_reports_all_rows():
    assert check_publishability([])["disclosure_status"] == "not_run"

    rows = [{"group": "AP", "n": 1}, {"group": "PA", "n": 20}]
    ok = check_publishability(rows)
    assert ok["disclosure_status"] == "publishable"
    assert ok["safe_rows"] == rows
    assert ok["withheld_count"] == 0


def test_verify_approved_execution_checks_lineage_and_policy():
    demo_spec = {
        "type": "demo-postgres",
        "demo": {"image": "ghcr.io/hy2219/medical-sdlc-db@sha256:" + "a" * 64},
    }
    assert verify_approved_execution(
        demo_spec,
        plan_id="cxr-no-finding",
        merge_sha="0764021",
        private="true",
        pages="disabled",
        expected_demo_image=demo_spec["demo"]["image"],
    ) == []

    bad = verify_approved_execution(
        demo_spec,
        plan_id="",
        merge_sha="not-a-sha",
        private="true",
        pages="disabled",
        expected_demo_image="ghcr.io/hy2219/medical-sdlc-db@sha256:" + "b" * 64,
    )
    assert len(bad) == 3


def test_dashboard_template_handles_withheld_safely():
    html = (REPO_ROOT / "site" / "dashboard.template.html").read_text(encoding="utf-8")
    assert "disclosure_status" in html
    assert "표 공개 보류 안내" in html
    assert "suppressed_below" not in html


def test_cli_verify_execution_and_check_publish(tmp_path, capsys):
    from harness.core.__main__ import main as cli_main

    cli_main([
        "verify-execution",
        str(FIXTURES / "tiny-source.json"),
        "--plan-id", "surgery-sex-complication",
        "--merge-sha", "a1db8ab",
        "--private", "true",
        "--pages", "disabled",
    ])
    assert "OK 승인 실행 검증" in capsys.readouterr().out

    rows_file = tmp_path / "rows.json"
    rows_file.write_text(json.dumps({"rows": [{"group": "AP", "n": 1}, {"group": "PA", "n": 10}]}), encoding="utf-8")
    cli_main(["check-publish", str(rows_file)])
    out = json.loads(capsys.readouterr().out)
    assert out["disclosure_status"] == "publishable"
    assert out["withheld_count"] == 0
    # 예전 실행 틀이 넘기는 --min-cell-size 는 받되 무시한다.
    cli_main(["check-publish", str(rows_file), "--min-cell-size", "5"])
    assert json.loads(capsys.readouterr().out) == out


def test_generated_research_workflows_have_no_empty_stubs_or_missing_fetch_data():
    """Build Together 로 생성된 research-*.yml 이 필수 단계를 빠뜨리지 않았는지 CI 에서 자동 검사한다."""
    wf_dir = REPO_ROOT / ".github" / "workflows"
    if (REPO_ROOT / "research/config.json").exists() or any(
        (wf_dir / f"research-{name}.yml").exists() for name in ("collect", "plan", "run", "report")
    ):
        scaffold.check_build(REPO_ROOT)
    collect = wf_dir / "research-collect.yml"
    if collect.is_file():
        txt = _read_text(collect)
        assert "candidates = []" not in txt, "research-collect.yml 에 빈 후보 스텁(candidates = [])을 둘 수 없습니다."
        assert "pr-body" in txt, "research-collect.yml 에 한국어 PR 본문 생성(pr-body)이 필요합니다."
    run_wf = wf_dir / "research-run.yml"
    if run_wf.is_file():
        txt = _read_text(run_wf)
        assert "./.github/actions/fetch-data" in txt, "research-run.yml 에 fetch-data 가 빠져 DB 연결이 실패합니다."
        assert "upload-artifact" in txt, "research-run.yml 에 아티팩트 업로드가 필요합니다."
        assert "pr-body" in txt and "issue-comment" in txt, "research-run.yml 에 pr-body 와 issue-comment 연결이 필요합니다."
