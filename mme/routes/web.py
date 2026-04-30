from __future__ import annotations

from flask import Blueprint, current_app, jsonify, redirect, render_template, request, session

web_bp = Blueprint("web", __name__)


def _question_service():
    return current_app.extensions["question_service"]


def _scoring_service():
    return current_app.extensions["scoring_service"]


def _history_service():
    return current_app.extensions["history_service"]


def _session_service():
    return current_app.extensions["session_service"]


def _student_payload():
    data = request.get_json(silent=True) or request.form or {}
    return {
        "name": (data.get("name") or "").strip(),
        "grade": (data.get("grade") or "").strip(),
        "class_name": (data.get("class_name") or "").strip(),
    }


@web_bp.get("/")
def index():
    return render_template("mode_select.html")


@web_bp.post("/start-quiz")
def start_quiz():
    payload = _session_service().start_standard(_question_service().ordered_ids, _student_payload())
    session.clear()
    session.update(payload)
    return jsonify({"redirect": "/quiz"})


@web_bp.post("/start-adaptive")
def start_adaptive():
    startup_qids = _question_service().adaptive_engine.get_startup_questions()
    payload = _session_service().start_adaptive(startup_qids, _student_payload())
    session.clear()
    session.update(payload)
    return jsonify({"redirect": "/adaptive-quiz"})


@web_bp.get("/quiz")
def quiz_page():
    if session.get("mode") != "standard":
        return redirect("/")
    return render_template("quiz.html", total=len(session.get("order", [])), student=session.get("student", {}))


@web_bp.get("/adaptive-quiz")
def adaptive_quiz_page():
    if session.get("mode") != "adaptive":
        return redirect("/")
    return render_template("adaptive_quiz.html", total=len(_question_service().question_bank), student=session.get("student", {}))


@web_bp.get("/question/<int:idx>")
def get_question(idx: int):
    order = session.get("order", _question_service().ordered_ids)
    if idx < 0 or idx >= len(order):
        return jsonify({"error": "out of range"}), 404
    qid = order[idx]
    q = _question_service().get_question(qid)
    return jsonify({
        "idx": idx,
        "total": len(order),
        "id": qid,
        "module": q["module"],
        "text": q["text"],
        "options": q["options"],
        "saved": session.get("responses", {}).get(qid, []),
    })


@web_bp.post("/answer")
def save_answer():
    data = request.get_json() or {}
    qid = data.get("id")
    chosen = sorted(set(data.get("selected", [])))
    resp = dict(session.get("responses", {}))
    resp[qid] = chosen
    session["responses"] = resp
    return jsonify({"ok": True})


@web_bp.get("/review")
def review():
    order = session.get("order", _question_service().ordered_ids)
    responses = session.get("responses", {})
    items = []
    for idx, qid in enumerate(order):
        q = _question_service().get_question(qid)
        items.append({
            "idx": idx,
            "id": qid,
            "module": q["module"],
            "text": q["text"],
            "options": q["options"],
            "saved": responses.get(qid, []),
        })
    return jsonify({"items": items})


@web_bp.post("/submit")
def submit():
    question_bank = _question_service().question_bank
    if request.is_json:
        overrides = (request.get_json() or {}).get("responses", {})
        resp = dict(session.get("responses", {}))
        resp.update({k: sorted(set(v)) for k, v in overrides.items()})
    else:
        resp = dict(session.get("responses", {}))

    for qid in question_bank:
        resp.setdefault(qid, [])

    result = _scoring_service().score_standard(question_bank, resp)
    record = _history_service().build_record(
        result=result,
        mode="standard",
        n_questions=len(session.get("responses", {})),
        student=session.get("student", {}),
    )
    _history_service().save_record(record)
    session["last_record_id"] = record["id"]
    return render_template("report.html", result=result, record_id=record["id"], student=record.get("student", {}))


@web_bp.get("/adaptive-question/<int:idx>")
def get_adaptive_question(idx: int):
    qids = session.get("adaptive_qids", [])
    if idx < 0 or idx >= len(qids):
        return jsonify({"error": "out of range"}), 404
    qid = qids[idx]
    q = _question_service().get_question(qid)
    return jsonify({
        "idx": idx,
        "total": len(_question_service().question_bank),
        "id": qid,
        "text": q["text"],
        "options": q["options"],
        "saved": session.get("adaptive_responses", {}).get(qid, []),
    })


@web_bp.post("/adaptive-answer")
def save_adaptive_answer():
    data = request.get_json() or {}
    qid = data.get("id")
    chosen = sorted(set(data.get("selected", [])))

    resp = dict(session.get("adaptive_responses", {}))
    resp[qid] = chosen
    session["adaptive_responses"] = resp

    used = set(session.get("adaptive_used_qids", []))
    used.add(qid)
    session["adaptive_used_qids"] = list(used)

    q = _question_service().get_question(qid)
    correct = set(q.get("answer", []))
    is_correct = set(chosen) == correct

    engine = _question_service().adaptive_engine
    tag_errors = dict(session.get("adaptive_tag_errors", {}))
    tag_errors = engine.update_tag_errors(qid, is_correct, tag_errors)
    session["adaptive_tag_errors"] = tag_errors

    module_coverage = dict(session.get("adaptive_module_coverage", {}))
    module = q.get("module", "")
    if module in module_coverage:
        module_coverage[module] += 1
    session["adaptive_module_coverage"] = module_coverage

    theta = engine.estimate_ability(resp)
    se = engine.calculate_standard_error(resp)

    # 追踪 θ 历史轨迹
    theta_history = list(session.get("adaptive_theta_history", []))
    theta_history.append(theta)
    session["adaptive_theta_history"] = theta_history

    should_stop, reason = engine.check_stopping_condition(
        resp, module_coverage, se,
        theta_history=theta_history,
    )
    if should_stop:
        return jsonify({"stop": True, "reason": reason, "theta": theta, "se": se, "n_questions": len(resp)})

    startup_pool = list(session.get("adaptive_startup_pool", []))
    if startup_pool:
        next_qid = startup_pool.pop(0)
        session["adaptive_startup_pool"] = startup_pool
    else:
        next_qid = engine.select_next_question(resp, theta, module_coverage, tag_errors, used)

    if not next_qid:
        return jsonify({"stop": True, "reason": "题库已用尽", "theta": theta, "se": se, "n_questions": len(resp)})

    qids = list(session.get("adaptive_qids", []))
    qids.append(next_qid)
    session["adaptive_qids"] = qids
    return jsonify({"stop": False, "next_idx": len(qids) - 1, "theta": theta, "se": se, "n_questions": len(resp)})


@web_bp.post("/adaptive-submit")
def submit_adaptive():
    resp = dict(session.get("adaptive_responses", {}))
    asked_qids = list(session.get("adaptive_qids", []))
    theta_history = list(session.get("adaptive_theta_history", []))
    result = _scoring_service().score_adaptive(
        _question_service().question_bank,
        asked_qids,
        resp,
        _question_service().adaptive_engine,
        session.get("adaptive_module_coverage", {}),
        theta_history=theta_history,
    )
    record = _history_service().build_record(
        result=result,
        mode="adaptive",
        n_questions=len(asked_qids),
        student=session.get("student", {}),
    )
    _history_service().save_record(record)
    return render_template("report.html", result=result, record_id=record["id"], student=record.get("student", {}))


@web_bp.get("/history")
def history_list():
    return render_template("history.html", records=_history_service().list_records())


@web_bp.get("/history/<rid>")
def history_detail(rid: str):
    rec = _history_service().get_record(rid)
    if not rec:
        return "记录不存在", 404
    return render_template("report.html", result=rec["result"], record_id=rid, student=rec.get("student", {}))
