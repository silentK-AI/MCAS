from run_mme_pipeline import partial_credit, sigmoid_map


def test_partial_credit_full():
    assert partial_credit({"A", "B"}, {"A", "B"}) == 1.0


def test_partial_credit_penalty():
    assert partial_credit({"A", "B"}, {"A", "C"}) == 0.0


def test_sigmoid_map_midpoint():
    assert sigmoid_map(0.5) == 60.0
