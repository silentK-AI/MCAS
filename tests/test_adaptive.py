from adaptive_engine import AdaptiveEngine


def sample_bank():
    return {
        "Q1": {"id": "Q1", "answer": ["A"], "difficulty": 2.0, "irt_a": 1.0, "irt_b": -1.0, "tags": ["t1"], "module": "M1 · 数与代数"},
        "Q2": {"id": "Q2", "answer": ["B"], "difficulty": 3.0, "irt_a": 1.2, "irt_b": 0.0, "tags": ["t1"], "module": "M1 · 数与代数"},
        "Q3": {"id": "Q3", "answer": ["C"], "difficulty": 4.0, "irt_a": 1.0, "irt_b": 1.0, "tags": ["t2"], "module": "M2 · 方程与不等式"},
    }


def test_estimate_ability_increases_when_correct():
    engine = AdaptiveEngine(sample_bank())
    low = engine.estimate_ability({"Q1": []})
    high = engine.estimate_ability({"Q1": ["A"], "Q2": ["B"]})
    assert high > low


def test_stopping_condition_after_enough_questions():
    engine = AdaptiveEngine(sample_bank())
    responses = {f"Q{i}": ["A"] for i in range(1, 4)}
    # 小题库时达到上限即停止
    stop, _ = engine.check_stopping_condition(
        responses, {"M1 · 数与代数": 5, "M2 · 方程与不等式": 5},
        0.2, theta_history=[0.1] * 20, max_questions=3,
    )
    assert stop is True


def test_startup_questions_cover_modules():
    engine = AdaptiveEngine(sample_bank())
    startup = engine.get_startup_questions()
    modules = {engine.question_bank[qid]["module"] for qid in startup}
    assert len(modules) == 2  # 2 个模块各 1 题


def test_eap_returns_reasonable_theta():
    engine = AdaptiveEngine(sample_bank())
    # 全部答对
    theta_all_correct = engine.estimate_ability({"Q1": ["A"], "Q2": ["B"], "Q3": ["C"]})
    # 全部答错
    theta_all_wrong = engine.estimate_ability({"Q1": ["B"], "Q2": ["A"], "Q3": ["A"]})
    assert theta_all_correct > theta_all_wrong
    assert theta_all_correct > 0
    assert theta_all_wrong <= 0  # 选项级计分，单选错1个仍有50%正确判断，θ 接近 0


def test_standard_error_decreases_with_more_questions():
    engine = AdaptiveEngine(sample_bank())
    se1 = engine.calculate_standard_error({"Q1": ["A"]})
    se3 = engine.calculate_standard_error({"Q1": ["A"], "Q2": ["B"], "Q3": ["C"]})
    assert se3 < se1


def test_select_next_question_returns_valid_qid():
    engine = AdaptiveEngine(sample_bank())
    used = {"Q1"}
    qid = engine.select_next_question(
        {"Q1": ["A"]}, 0.0,
        {"M1 · 数与代数": 1, "M2 · 方程与不等式": 0},
        {}, used,
    )
    assert qid is not None
    assert qid not in used
