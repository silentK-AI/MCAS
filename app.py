from pathlib import Path
import json
import math
import random
import re
import uuid
from collections import defaultdict
from datetime import datetime

from flask import Flask, jsonify, render_template, request, session

from run_mme_pipeline import parse_properties, score_exam, partial_credit, sigmoid_map
from solutions import SOLUTIONS

BASE_DIR   = Path(__file__).resolve().parent
PROPS_DOCX = BASE_DIR / "题目性质.docx"
MATH_DB    = BASE_DIR / "math_db.json"
HISTORY_F  = BASE_DIR / "output" / "history.json"

app = Flask(__name__)
app.secret_key = "mme-secret-2026"

MODULE_LABELS = {
    "M1_Numbers_Algebra":        "M1 · 数与代数",
    "M2_Equations_Inequalities": "M2 · 方程与不等式",
    "M3_Functions":              "M3 · 函数",
    "M4_Geometry":               "M4 · 几何",
    "M5_Statistics":             "M5 · 统计与概率",
}

# ── Module tag prefixes for grouping ─────────────────────────────────────
MODULE_ID_PREFIX = {
    "A": "M1 · 数与代数",
    "E": "M2 · 方程与不等式",
    "F": "M3 · 函数",
    "G": "M4 · 几何",
    "S": "M5 · 统计与概率",
}


# ── Data loading ──────────────────────────────────────────────────────────
def load_math_db() -> dict:
    return json.loads(MATH_DB.read_text(encoding="utf-8"))


def build_bank(db: dict, props: dict):
    bank = {}       # {qid: full question dict}
    ordered = []    # [{id, stem, options_dict, module_label}] in original order
    for mod_key, questions in db.items():
        label = MODULE_LABELS.get(mod_key, mod_key)
        for q in questions:
            qid = q["id"]
            p = props.get(qid, {})
            opts_list = q.get("options", [])
            opts_dict = {chr(65 + i): txt for i, txt in enumerate(opts_list)}
            bank[qid] = {
                "id":         qid,
                "text":       q["text"],
                "options":    opts_dict,
                "answer":     p.get("answer", sorted(q.get("ans", []))),
                "difficulty": p.get("difficulty", 1.0),
                "tags":       p.get("tags", []),
                "diag":       p.get("diag", q.get("diag", {})),
                "module":     label,
            }
            ordered.append(qid)
    return bank, ordered


_props  = parse_properties(PROPS_DOCX)
_db     = load_math_db()
QUESTION_BANK, ORDERED_IDS = build_bank(_db, _props)


# ── History helpers ───────────────────────────────────────────────────────
def load_history() -> list:
    HISTORY_F.parent.mkdir(exist_ok=True)
    if HISTORY_F.exists():
        try:
            return json.loads(HISTORY_F.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def save_history(record: dict):
    h = load_history()
    h.insert(0, record)
    HISTORY_F.write_text(json.dumps(h, ensure_ascii=False, indent=2), encoding="utf-8")


# ── Score & analysis helpers ───────────────────────────────────────────────
def build_analysis(result: dict, question_bank: dict) -> dict:
    """
    Augment score_exam result with:
    - per-module summary
    - commentary (strengths / weaknesses)
    - per-question explanation
    """
    # per-module stats
    mod_stat = defaultdict(lambda: {"hit": 0.0, "total": 0.0, "q_count": 0, "correct_count": 0})
    detail_map = {d["id"]: d for d in result["details"]}

    for qid, q in question_bank.items():
        mod = q["module"]
        d   = detail_map.get(qid, {})
        p   = d.get("partial", 0.0)
        diff = q["difficulty"]
        mod_stat[mod]["total"]        += diff
        mod_stat[mod]["hit"]          += p * diff
        mod_stat[mod]["q_count"]      += 1
        mod_stat[mod]["correct_count"] += 1 if p >= 1.0 else 0

    module_summary = []
    for mod_label in MODULE_LABELS.values():
        s = mod_stat.get(mod_label, {"hit": 0, "total": 1, "q_count": 0, "correct_count": 0})
        rate = s["hit"] / s["total"] * 100 if s["total"] else 0
        module_summary.append({
            "label":         mod_label,
            "rate":          round(rate, 1),
            "q_count":       s["q_count"],
            "correct_count": s["correct_count"],
        })

    # strengths / weaknesses
    sorted_mods = sorted(module_summary, key=lambda x: -x["rate"])
    strong = [m for m in sorted_mods if m["rate"] >= 70]
    weak   = [m for m in sorted_mods if m["rate"] < 50]

    # per-question explanation
    explanations = []
    for d in result["details"]:
        q   = question_bank.get(d["id"], {})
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
        opts_dict = q.get("options", {})
        solution = SOLUTIONS.get(d["id"], "")
        explanations.append({
            "id":        d["id"],
            "module":    q.get("module", ""),
            "text":      q.get("text", ""),
            "options":   opts_dict,
            "correct":   d["correct"],
            "selected":  d["selected"],
            "partial":   d["partial"],
            "difficulty":d["difficulty"],
            "diag_notes":diag_notes,
            "is_correct": set(d["correct"]) == set(d["selected"]),
            "solution":  solution,
        })

    result["module_summary"]  = module_summary
    result["strong_modules"]  = strong
    result["weak_modules"]    = weak
    result["explanations"]    = explanations
    result["pct"]             = round(result["score_120"] / 120 * 100, 1)
    return result


# ── Routes ────────────────────────────────────────────────────────────────
@app.get("/")
def index():
    """Shuffle questions and start a new quiz session."""
    order = ORDERED_IDS.copy()
    random.shuffle(order)
    session["order"]     = order
    session["responses"] = {}
    session["current"]   = 0
    return render_template("quiz.html", total=len(order))


@app.get("/question/<int:idx>")
def get_question(idx: int):
    """Return question data as JSON for the frontend."""
    order = session.get("order", ORDERED_IDS)
    if idx < 0 or idx >= len(order):
        return jsonify({"error": "out of range"}), 404
    qid = order[idx]
    q   = QUESTION_BANK[qid]
    return jsonify({
        "idx":     idx,
        "total":   len(order),
        "id":      qid,
        "module":  q["module"],
        "text":    q["text"],
        "options": q["options"],
        "saved":   session.get("responses", {}).get(qid, []),
    })


@app.post("/answer")
def save_answer():
    """Save answer for one question (called on each Next/Submit)."""
    data    = request.json
    qid     = data.get("id")
    chosen  = sorted(set(data.get("selected", [])))
    if "responses" not in session:
        session["responses"] = {}
    resp = dict(session["responses"])
    resp[qid] = chosen
    session["responses"] = resp
    return jsonify({"ok": True})


@app.get("/review")
def review():
    """Return all questions with saved answers for the review modal."""
    order = session.get("order", ORDERED_IDS)
    responses = session.get("responses", {})
    items = []
    for idx, qid in enumerate(order):
        q = QUESTION_BANK[qid]
        items.append({
            "idx":     idx,
            "id":      qid,
            "module":  q["module"],
            "text":    q["text"],
            "options": q["options"],
            "saved":   responses.get(qid, []),
        })
    return jsonify({"items": items})


@app.post("/submit")
def submit():
    """Score all responses, build analysis, save to history, return report."""
    # allow override from review modal
    if request.is_json:
        overrides = request.json.get("responses", {})
        resp = dict(session.get("responses", {}))
        resp.update({k: sorted(set(v)) for k, v in overrides.items()})
    else:
        resp = dict(session.get("responses", {}))

    # fill unanswered
    for qid in QUESTION_BANK:
        resp.setdefault(qid, [])

    result  = score_exam(QUESTION_BANK, resp)
    result  = build_analysis(result, QUESTION_BANK)

    # save history
    record = {
        "id":       str(uuid.uuid4())[:8],
        "time":     datetime.now().strftime("%Y-%m-%d %H:%M"),
        "score_120":result["score_120"],
        "pct":      result["pct"],
        "theta_raw":result["theta_raw"],
        "module_summary": result["module_summary"],
        "result":   result,
    }
    save_history(record)
    session["last_record_id"] = record["id"]

    return render_template("report.html", result=result, record_id=record["id"])


@app.get("/history")
def history_list():
    h = load_history()
    return render_template("history.html", records=h)


@app.get("/history/<rid>")
def history_detail(rid: str):
    h = load_history()
    rec = next((r for r in h if r["id"] == rid), None)
    if not rec:
        return "记录不存在", 404
    return render_template("report.html", result=rec["result"], record_id=rid)


if __name__ == "__main__":
    app.run(debug=False, port=5001, host="127.0.0.1")
