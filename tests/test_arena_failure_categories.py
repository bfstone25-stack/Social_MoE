from experiments.arena_mini.methods import _failure_category


def test_failure_category_distinguishes_visible_syntax_and_sandbox_errors():
    assert _failure_category(False, "SyntaxError: invalid syntax", False, None) == "visible_syntax_error"
    assert _failure_category(False, "SANDBOX_UNAVAILABLE", False, None) == "visible_sandbox_error"
    assert _failure_category(False, "AssertionError", False, None) == "visible_test_failure"


def test_failure_category_keeps_hidden_failure_separate():
    assert _failure_category(True, "", True, "AssertionError") == "hidden_test_failure"
    assert _failure_category(True, "", False, None) is None
