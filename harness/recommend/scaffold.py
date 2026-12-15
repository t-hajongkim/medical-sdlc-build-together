"""기본 실행 틀 중 추천 단계만 D-036으로 조립한다."""
import argparse
import json
from pathlib import Path

from harness.core.scaffold import _collect_schedule, scaffold_workflows as base_scaffold


def scaffold_workflows(config_path: str | Path, *, root: str | Path = ".") -> list[str]:
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    template = Path(__file__).with_name("research-collect.yml.in").read_text(encoding="utf-8")
    created = base_scaffold(config_path, root=root)
    workflow = Path(root) / ".github/workflows/research-collect.yml"
    workflow.write_text(template.replace("__SCHEDULE__", _collect_schedule(config)), encoding="utf-8")
    form = Path(root) / ".github/ISSUE_TEMPLATE/paper-analysis.yml"
    text = form.read_text(encoding="utf-8").replace(
        "후보 논문 PR 표의 첫 번째 열(`openalex:...` 또는 `arxiv:...`)을 그대로 붙여 넣으세요.",
        "후보 PR에 표시된 ID(예시 openalex:W123, pubmed:123, arxiv:2501.12345)를 확인하세요.",
    ).replace("후보 논문 PR 표에서", "후보 PR에서")
    question = config.get("research_question")
    if question:
        text = text.replace(f'value: "{question}"', f"value: {json.dumps(question, ensure_ascii=False)}")
    form.write_text(text, encoding="utf-8")
    return created


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config")
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    print(*scaffold_workflows(args.config, root=args.root), sep="\n")
