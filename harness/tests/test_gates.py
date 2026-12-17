"""실행해도 되는지 판단 (core/gates.py): GATE 0, 사전 점검, setup-check 요약."""
import shutil
import subprocess

import pytest
import yaml

from harness.core import gates
from harness.tests.conftest import ROOT


def _body(choice, labels):
    boxes = "\n".join(f"- [{'X' if label in labels else ' '}] {label}" for label in gates.CHECKLIST)
    return f"### 실제 데이터가 있나요?\n\n{choice}\n\n### 연결 전 확인\n\n{boxes}\n"


OWN = "예 — 가명 처리한 내 데이터를 연결"
DEMO = "아니요 — 데모 데이터로 시작 (합성 데이터, 설정 불필요)"


def test_demo_choice():
    result = gates.parse_issue(_body(DEMO, []))
    assert result["choice"] == "demo"
    assert "PR" in gates.issue_comment(result, 7)


def test_public_demo_form_uses_gate0_without_private_checklist():
    forms = ROOT / ".github/ISSUE_TEMPLATE"
    form = yaml.safe_load((forms / "00-public-demo.yml").read_bytes())
    original = yaml.safe_load((forms / "connect-data.yml").read_bytes())
    assert form["title"].startswith(original["title"])
    assert form["labels"] == original["labels"] == ["connect-data"]
    field, = [item for item in form["body"] if item["type"] != "markdown"]
    assert field["type"] == "dropdown" and field["id"] == "mode"
    assert field["validations"]["required"] and "default" not in field["attributes"]
    choice, = field["attributes"]["options"]
    assert choice == DEMO
    body = f"### {field['attributes']['label']}\n\n"
    assert gates.parse_issue(body)["choice"] is None
    result = gates.parse_issue(body + choice)
    assert result == {"choice": "demo", "ticked": set()}
    assert not gates.checklist_ok(result)
    for path in ("README.md", "instructions-build.md", ".github/skills/connect-data/SKILL.md"):
        assert form["name"] in (ROOT / path).read_text(encoding="utf-8")


def test_own_choice_needs_every_exact_item():
    partial = gates.parse_issue(_body(OWN, gates.CHECKLIST[:5]))
    assert partial["choice"] == "own" and not gates.checklist_ok(partial)
    assert gates.CHECKLIST[5] in gates.issue_comment(partial, 7)
    full = gates.parse_issue(_body(OWN, gates.CHECKLIST))
    assert gates.checklist_ok(full)
    assert "#7" in gates.issue_comment(full, 7)


def test_unrelated_checked_items_do_not_pass():
    """리뷰에서 재현된 문제: 무관한 체크 6개로도 통과했다."""
    body = f"### 실제 데이터가 있나요?\n\n{OWN}\n\n" + "\n".join("- [x] unrelated" for _ in range(6))
    assert not gates.checklist_ok(gates.parse_issue(body))


def test_checklist_matches_issue_form():
    form = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE/connect-data.yml").read_text(encoding="utf-8"))
    boxes = next(b for b in form["body"] if b["type"] == "checkboxes")
    assert tuple(o["label"] for o in boxes["attributes"]["options"]) == gates.CHECKLIST
    options = next(b for b in form["body"] if b["type"] == "dropdown")["attributes"]["options"]
    assert any(gates.DEMO_MARK in o for o in options) and any(gates.OWN_MARK in o for o in options)


def test_unreadable_choice():
    result = gates.parse_issue("아무 내용")
    assert result["choice"] is None
    assert "읽지 못했습니다" in gates.issue_comment(result, 1)


def test_gate0_workflow_checks_repository_permissions():
    workflow = (ROOT / ".github/workflows/gate0-connect.yml").read_text(
        encoding="utf-8"
    )

    assert "getCollaboratorPermissionLevel" in workflow
    assert "context.payload.issue.user.login" in workflow
    assert "context.payload.sender.login" in workflow
    assert "['admin', 'maintain', 'write']" in workflow
    assert "needs: check-access" in workflow
    assert "needs.check-access.outputs.allowed == 'true'" in workflow
    assert "github.event.issue.author_association" not in workflow


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js 필요")
def test_gate0_checks_both_users_and_denies_lookup_failures():
    workflow = yaml.safe_load((ROOT / ".github/workflows/gate0-connect.yml").read_bytes())
    script = workflow["jobs"]["check-access"]["steps"][0]["with"]["script"]
    program = "async function check(context, github, core) {\n" + script + "\n}\n" + """
const assert = require('node:assert/strict');
async function run(author, sender) {
  const context = {repo: {owner:'org', repo:'demo'}, payload: {
    issue: {user:{login:'a'}, author_association:'CONTRIBUTOR'}, sender:{login:'b'}}};
  const repos = {async getCollaboratorPermissionLevel({username}) {
    const permission = {a:author, b:sender}[username];
    if (!permission) throw Error('lookup failed');
    return {data:{permission}};
  }};
  const outputs = {};
  await check(context, {rest:{repos}}, {info(){}, setFailed(){}, setOutput(k,v){outputs[k]=v}});
  return outputs.allowed;
}
(async () => {
  for (const role of ['admin','maintain','write']) assert.equal(await run(role,role),'true');
  assert.equal(await run('read','admin'),'false');
  assert.equal(await run('write','read'),'false');
  await assert.rejects(run('admin',null), /lookup failed/);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    subprocess.run([shutil.which("node")], input=program.encode(), check=True)


def test_preflight_allows_demo_anywhere():
    assert gates.preflight("demo-postgres", private="false", pages="disabled") == []
    assert gates.preflight("demo-postgres", private="false", pages="enabled") == []


@pytest.mark.parametrize("private,pages,ok", [
    ("true", "disabled", True),
    ("false", "disabled", False),
    ("unknown", "disabled", False),
    ("true", "enabled", False),
    ("true", "unknown", False),  # 확인할 수 없으면 안전하다고 가정하지 않는다
])
def test_preflight_for_own_data(private, pages, ok):
    assert (gates.preflight("azure-blob", private=private, pages=pages) == []) is ok


def test_setup_report_before_choice_passes_with_guidance():
    text, ok = gates.setup_report(demo_ok=True, chosen=False, source_type="", private="false",
                                  pages="enabled", chosen_ok=False)
    assert ok and "GATE 0" in text


def test_setup_report_own_data_uses_preflight_rules():
    _, ok = gates.setup_report(demo_ok=True, chosen=True, source_type="azure-blob", private="true",
                               pages="unknown", chosen_ok=True)
    assert not ok
    _, ok = gates.setup_report(demo_ok=True, chosen=True, source_type="azure-blob", private="true",
                               pages="disabled", chosen_ok=True)
    assert ok


def test_setup_report_demo_failure_fails():
    _, ok = gates.setup_report(demo_ok=False, chosen=False, source_type="", private="unknown",
                               pages="unknown", chosen_ok=False)
    assert not ok


def test_setup_report_skips_demo_when_using_internal_runner():
    text, ok = gates.setup_report(demo_ok=False, chosen=False, source_type="", private="unknown",
                                  pages="unknown", chosen_ok=False, demo_checked=False)
    assert ok and "건너뜀" in text


def test_fetch_data_action_runs_preflight_before_connecting():
    """사전 점검이 setup-check 에만 있지 않고 모든 실행의 첫 단계에 있어야 한다."""
    action = (ROOT / ".github/actions/fetch-data/action.yml").read_text(encoding="utf-8")
    assert action.index("python -m harness.core preflight") < action.index("python -m harness.core check")
    assert "python -m harness.data_access acquire" in action
    # composite action에서 vars를 쓰면 Actions가 action 자체를 불러오지 못한다.
    assert "vars." not in action
    workflow = (ROOT / ".github/workflows/runtime-profile.yml").read_text(encoding="utf-8")
    assert "./.github/actions/fetch-data" in workflow
    assert "DATA_FILE: ${{ steps.data.outputs.file }}" in workflow
    assert "id-token: write" in workflow
    setup_check = (ROOT / ".github/workflows/setup-check.yml").read_text(encoding="utf-8")
    assert "fromJSON(vars.MEDICAL_DATA_RUNNER" in setup_check
    assert "demo-checked" in setup_check
    for caller in (workflow, setup_check):
        for name in ("DATA_LOCAL_PATH", "DATA_STORAGE_ACCOUNT", "AZURE_CLIENT_ID"):
            assert f"{name}: ${{{{ vars.{name} }}}}" in caller


def test_progress_markdown_tracks_completed_and_not_applicable_stages(tmp_path):
    empty_md = gates.progress_markdown(tmp_path)
    assert "(0/7)" in empty_md
    assert "[대기] STEP 00" in empty_md

    (tmp_path / "data").mkdir(parents=True)
    (tmp_path / "data" / "data-source.json").write_text("{}", encoding="utf-8")
    (tmp_path / "research" / "analysis" / "_profile").mkdir(parents=True)
    (tmp_path / "research" / "analysis" / "_profile" / "data-profile.json").write_text("{}", encoding="utf-8")
    (tmp_path / "research" / "analysis" / "12").mkdir(parents=True)
    (tmp_path / "research" / "analysis" / "12" / "execution-result.json").write_text(
        '{"status": "not_applicable"}', encoding="utf-8"
    )

    md = gates.progress_markdown(tmp_path)
    assert "(3/7)" in md
    assert "[완료] STEP 00" in md
    assert "[완료] STEP 01" in md
    assert "[미적용] STEP 05~06" in md
