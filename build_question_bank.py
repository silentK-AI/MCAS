from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from mme.config import DATA_DIR, MATH_DB, OVERRIDE_F, PROPS_DOCX
from mme.constants import MODULE_LABELS
from mme.utils.json_io import write_json
from run_mme_pipeline import parse_properties
from solutions import SOLUTIONS
import json


def load_question_overrides() -> dict:
    if not OVERRIDE_F.exists():
        return {}
    try:
        data = json.loads(OVERRIDE_F.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if data and isinstance(next(iter(data.values())), str):
        return {}
    return data if isinstance(data, dict) else {}


def build_question_bank() -> dict:
    db = json.loads(MATH_DB.read_text(encoding="utf-8"))
    props = parse_properties(PROPS_DOCX)
    overrides = load_question_overrides()
    questions: List[dict] = []

    for mod_key, items in db.items():
        module_label = MODULE_LABELS.get(mod_key, mod_key)
        for item in items:
            qid = item["id"]
            p = props.get(qid, {})
            question = {
                "id": qid,
                "module_key": mod_key,
                "module": module_label,
                "text": item["text"],
                "options": {chr(65 + i): txt for i, txt in enumerate(item.get("options", []))},
                "answer": sorted(p.get("answer", item.get("ans", []))),
                "difficulty": float(p.get("difficulty", 1.0)),
                "tags": p.get("tags", []),
                "diag": p.get("diag", item.get("diag", {})),
                "solution": SOLUTIONS.get(qid, ""),
            }
            fix = overrides.get(qid, {})
            if isinstance(fix, dict):
                if isinstance(fix.get("text"), str):
                    question["text"] = fix["text"]
                if isinstance(fix.get("options"), list) and len(fix["options"]) >= 2:
                    question["options"] = {chr(65 + i): txt for i, txt in enumerate(fix["options"])}
                if isinstance(fix.get("answer"), list):
                    question["answer"] = sorted(fix["answer"])
                if "difficulty" in fix:
                    try:
                        question["difficulty"] = float(fix["difficulty"])
                    except Exception:
                        pass
                if isinstance(fix.get("tags"), list):
                    question["tags"] = fix["tags"]
                if isinstance(fix.get("diag"), dict):
                    question["diag"] = fix["diag"]
            questions.append(question)

    payload = {
        "meta": {
            "version": 1,
            "question_count": len(questions),
            "source": [str(MATH_DB.name), str(PROPS_DOCX.name), str(OVERRIDE_F.name)],
        },
        "questions": questions,
    }
    return payload


def main() -> None:
    payload = build_question_bank()
    write_json(DATA_DIR / "question_bank.json", payload)
    print(f"已生成统一题库：{DATA_DIR / 'question_bank.json'}，共 {payload['meta']['question_count']} 题")


if __name__ == "__main__":
    main()
