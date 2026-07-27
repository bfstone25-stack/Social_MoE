from experiments.arena_mini.report_v2 import bootstrap_mean, task_success, wilson


def test_wilson_handles_empty_and_binary_edges():
    assert wilson(0, 0) is None
    zero = wilson(0, 4)
    one = wilson(4, 4)
    assert zero[0] == 0 and zero[1] == 0 and zero[2] > 0
    assert one[0] == 100 and one[2] == 100 and one[1] < 100


def test_bootstrap_mean_is_deterministic_and_bounded():
    first = bootstrap_mean([0, 1, 1, 0], draws=500)
    assert first == bootstrap_mean([0, 1, 1, 0], draws=500)
    assert first[1] <= first[0] <= first[2]


def test_task_success_requires_hidden_test_when_using_legacy_records():
    assert task_success({"success": True, "hidden_pass": True})
    assert not task_success({"success": True, "hidden_pass": False})
    assert not task_success({"success": True, "hidden_pass": None})
    assert task_success({"success": False, "hidden_pass": True, "generalization_success": True})
