from validate_question_bank import validate_question_bank


def test_question_bank_validates_cleanly():
    assert validate_question_bank() == []
