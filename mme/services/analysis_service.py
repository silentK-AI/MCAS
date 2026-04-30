from __future__ import annotations

from collections import defaultdict
from typing import Dict, List

from mme.constants import MODULE_LABELS, MODULE_ORDER
from solutions import SOLUTIONS


def build_analysis(result: dict, question_bank: Dict[str, dict]) -> dict:
    mod_stat = defaultdict(lambda: {"hit": 0.0, "total": 0.0, "q_count": 0, "correct_count": 0})
    detail_map = {d["id"]: d for d in result["details"]}

    for qid, q in question_bank.items():
        mod = q["module"]
        d = detail_map.get(qid, {})
        p = d.get("partial", 0.0)
        diff = q["difficulty"]
        mod_stat[mod]["total"] += diff
        mod_stat[mod]["hit"] += p * diff
        mod_stat[mod]["q_count"] += 1
        mod_stat[mod]["correct_count"] += 1 if p >= 1.0 else 0

    module_summary: List[dict] = []
    for mod_label in MODULE_ORDER:
        s = mod_stat.get(mod_label, {"hit": 0, "total": 1, "q_count": 0, "correct_count": 0})
        rate = s["hit"] / s["total"] * 100 if s["total"] else 0
        module_summary.append({
            "label": mod_label,
            "rate": round(rate, 1),
            "q_count": s["q_count"],
            "correct_count": s["correct_count"],
        })

    sorted_mods = sorted(module_summary, key=lambda x: -x["rate"])
    strong = [m for m in sorted_mods if m["rate"] >= 70]
    weak = [m for m in sorted_mods if m["rate"] < 50]

    explanations = []
    for d in result["details"]:
        q = question_bank.get(d["id"], {})
        correct = set(d["correct"])
        selected = set(d["selected"])
        wrong_opts = selected - correct
        missed_opts = correct - selected
        diag = q.get("diag", {})
        diag_notes = []
        for opt in sorted(wrong_opts):
            if opt in diag:
                diag_notes.append(f"选了 {opt}：{diag[opt]}")
        for opt in sorted(missed_opts):
            diag_notes.append(f"漏选 {opt}")
        if not diag_notes and "none" in diag:
            diag_notes.append(diag["none"])
        explanations.append({
            "id": d["id"],
            "module": q.get("module", ""),
            "text": q.get("text", ""),
            "options": q.get("options", {}),
            "correct": d["correct"],
            "selected": d["selected"],
            "partial": d["partial"],
            "difficulty": d["difficulty"],
            "diag_notes": diag_notes,
            "is_correct": set(d["correct"]) == set(d["selected"]),
            "solution": q.get("solution") or SOLUTIONS.get(d["id"], ""),
        })

    result["module_summary"] = module_summary
    result["strong_modules"] = strong
    result["weak_modules"] = weak
    result["explanations"] = explanations
    result["pct"] = round(result["score_120"] / 120 * 100, 1)
    result["study_actions"] = build_study_actions(module_summary, result.get("error_causes", []), result.get("radar", []))
    return result


def build_study_actions(module_summary: List[dict], error_causes: List[dict], radar: List[dict]) -> List[str]:
    actions: List[str] = []
    weak = [m for m in module_summary if m["rate"] < 50]
    if weak:
        top = weak[0]
        actions.append(f"优先补强 {top['label']}，建议先复盘基础定义、典型题型与易错边界。")
    elif module_summary:
        actions.append("整体掌握较稳定，建议通过综合题与限时训练保持状态。")

    if error_causes:
        actions.append(f"重点纠正高频错因：{error_causes[0]['cause']}，做题时先检查概念条件与符号变化。")

    low_tags = sorted(radar, key=lambda x: x["value"])[:2]
    if low_tags:
        actions.append("建议围绕以下能力标签做专项练习：" + "、".join(tag["tag"] for tag in low_tags) + "。")

    return actions[:3]
