from __future__ import annotations

from pathlib import Path

from mme.config import QUESTION_BANK_PATH
from mme.utils.json_io import read_json


def validate_question_bank(path: Path = QUESTION_BANK_PATH) -> list[str]:
    data = read_json(path)
    errors: list[str] = []
    seen = set()
    for item in data.get("questions", []):
        qid = item.get("id")
        if not qid:
            errors.append("存在缺少 id 的题目")
            continue
        if qid in seen:
            errors.append(f"重复题号：{qid}")
        seen.add(qid)
        options = item.get("options", {})
        answer = item.get("answer", [])
        if len(options) < 2:
            errors.append(f"{qid}: 选项数量不足")
        if not answer:
            errors.append(f"{qid}: 缺少答案")
        for opt in answer:
            if opt not in options:
                errors.append(f"{qid}: 答案 {opt} 不存在于选项中")
        if not item.get("tags"):
            errors.append(f"{qid}: 缺少知识标签")
        if not item.get("solution"):
            errors.append(f"{qid}: 缺少题解")
        difficulty = item.get("difficulty")
        if not isinstance(difficulty, (int, float)) or not (0.1 <= float(difficulty) <= 10):
            errors.append(f"{qid}: 难度值异常 {difficulty}")
        for key in item.get("diag", {}).keys():
            if key != "none" and key not in options:
                errors.append(f"{qid}: 诊断选项 {key} 不存在")
    return errors


def main() -> None:
    errors = validate_question_bank()
    if errors:
        print("题库校验失败：")
        for err in errors:
            print("-", err)
        raise SystemExit(1)
    print("题库校验通过")


if __name__ == "__main__":
    main()
