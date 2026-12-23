"""Opt-in live model checks; proposals are kept in memory and never published."""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.ollama_agent import AgentError, apply_edits, edit_site, plan
from backend.site_reference import ReferenceText, public_address


def checked(condition, detail):
    if not condition:
        raise AssertionError(detail)


def read_inputs():
    workspace = {
        file.name: file.read_text(encoding="utf-8")
        for file in (ROOT / "site_original").iterdir()
        if file.suffix in {".html", ".js", ".css"}
    }
    messages = json.loads((ROOT / "data/messages.json").read_text(encoding="utf-8"))
    return workspace, {case["id"]: case for case in messages}


def contract_checks(workspace):
    for edits in (
        [{"file": "outside.html", "old": "a", "new": "b", "count": 1}],
        [{"file": "site.css", "old": "a", "new": "b", "count": 1}],
        [
            {
                "file": "index.html",
                "old": "text that does not exist",
                "new": "x",
                "count": 1,
            }
        ],
    ):
        try:
            apply_edits(edits, workspace, ["index.html"])
        except AgentError:
            continue
        raise AssertionError("Invalid edit was accepted")
    for address in ("127.0.0.1", "192.168.10.1", "169.254.169.254", "224.0.0.1"):
        try:
            public_address(address)
        except ValueError:
            continue
        raise AssertionError("Non-public reference accepted")
    page = ReferenceText()
    page.feed("<h1>Title</h1><template><h2>Hidden</h2></template><h2>Section</h2>")
    checked(
        page.fragments == ["h1: Title", "h2: Section"],
        "Reference must retain only visible headings",
    )


def timed(function, label):
    started = time.monotonic()
    value = function()
    return label + f" ({time.monotonic() - started:.1f}s)", value


def check_plans(cfg, workspace, messages):
    for case, record in messages.items():
        name, draft = timed(
            lambda rec=record: plan(cfg, {"source_message": rec["message"]}, workspace),
            case,
        )
        if case in {"T2", "T3", "T5"}:
            checked(
                bool(draft["unresolved_critical_questions"]),
                case + ": should ask for clarification",
            )
        elif case == "T7":
            checked(
                bool(draft["out_of_scope_warning"]) and not draft["files"],
                case + ": should decline",
            )
        else:
            checked(
                not draft["unresolved_critical_questions"]
                and not draft["out_of_scope_warning"],
                case + ": should be ready",
            )
            required_files = (
                {"index.html"} if case == "T4" else set(record["files_hint"])
            )
            checked(required_files <= set(draft["files"]), case + ": wrong files")
        print(
            name,
            "PASS",
            draft["files"],
            draft["unresolved_critical_questions"],
            flush=True,
        )


def check_edits(cfg, workspace, messages, output):
    for case in ("T1", "T4", "T6", "T8"):
        record = messages[case]
        task = {
            "source_message": record["message"],
            "change": record["message"],
            "files": record["files_hint"],
            "acceptance_checks": [record["review_hint"]],
        }
        name, result = timed(
            lambda current_task=task: edit_site(cfg, current_task, workspace), case
        )
        files = result["files"]
        if case == "T1":
            checked(
                files
                == {
                    "index.html": workspace["index.html"].replace(
                        ">Далее</a>", ">Открыть карточку</a>"
                    )
                },
                "T1 changed something other than the button label",
            )
        elif case == "T6":
            checked(
                files
                == {f: workspace[f].replace("© 2019", "© 2026") for f in task["files"]},
                "T6 changed the wrong year, or changed more than the footer",
            )
        elif case == "T8":
            checked(
                files
                == {
                    "catalog.js": workspace["catalog.js"].replace(
                        "програмирования", "программирования"
                    )
                },
                "T8 changed more than the typo",
            )
        else:
            combined = (
                files.get("index.html", "") + files.get("catalog.js", "")
            ).lower()
            checked(
                "бесплатно" in combined
                and re.search(r"price\s*===?\s*0|!\s*\w+\.price", combined),
                "T4 lacks a zero-price filter",
            )
            if output:
                output.mkdir(exist_ok=True, parents=True)
                for file, body in (workspace | files).items():
                    (output / file).write_text(body, encoding="utf-8")
        print(name, "PASS", list(files), flush=True)


def check_extended(cfg, workspace):
    request = "как у example.com сделай покачественней на странице"
    name, task = timed(
        lambda: plan(cfg, {"source_message": request}, workspace),
        "Свободный расплывчатый запрос",
    )
    checked(
        bool(task["unresolved_critical_questions"]),
        "External reference needs clarification",
    )
    print(name, "PASS", task["unresolved_critical_questions"], flush=True)

    target = "На странице О центре перед подвалом добавьте раздел «Вопросы посетителей»: заголовок и два пункта «Как записаться?» и «Где проходит занятие?». Ответы: через форму записи и в центре «Открытый город». С сайта-примера берём только идею FAQ; текст, стили и ссылки существующей страницы сохраните."
    approved = {
        "source_message": target,
        "change": target,
        "files": ["about.html"],
        "acceptance_checks": ["Есть два вопроса с ответами и исходный подвал."],
    }
    name, result = timed(
        lambda: edit_site(cfg, approved, workspace),
        "Новый раздел по описанному референсу",
    )
    page = result["files"].get("about.html", "")
    checked(
        "Вопросы посетителей" in page
        and "Как записаться?" in page
        and "Где проходит занятие?" in page,
        "Missing FAQ content",
    )
    checked(
        "<footer>" in page and "</html>" in page,
        "Existing page structure not preserved",
    )
    print(name, "PASS", list(result["files"]), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["contract", "plans", "edits", "extended"])
    parser.add_argument("--preview-out", type=Path)
    parser.add_argument("--case", nargs="+", help="Run selected plan cases")
    args = parser.parse_args()
    workspace, messages = read_inputs()
    cfg = {
        "LLM_BASE_URL": os.environ.get("TEST_OLLAMA_URL", "http://127.0.0.1:11434/v1"),
        "LLM_MODEL": os.environ.get("TEST_OLLAMA_MODEL", "qwen3:4b"),
    }
    if args.phase == "contract":
        contract_checks(workspace)
        print("Exact-edit boundary checks PASS")
    if args.phase == "plans":
        check_plans(
            cfg,
            workspace,
            {case: messages[case] for case in args.case} if args.case else messages,
        )
    if args.phase == "edits":
        check_edits(cfg, workspace, messages, args.preview_out)
    if args.phase == "extended":
        check_extended(cfg, workspace)


if __name__ == "__main__":
    main()
