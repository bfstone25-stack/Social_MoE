from experiments.arena_mini.report_v2 import (
    bootstrap_mean,
    eng_section,
    expert_section,
    soc_section,
    task_success,
    wilson,
)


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


def test_eng_section_uses_hidden_success_and_only_paired_comparisons():
    rows = [
        {"phase": "main", "method": "social_moe", "task": "a", "seed": 1,
         "success": True, "visible_success": True, "generalization_success": True,
         "comm_tokens": 10, "blackboard_read_tokens": 2, "recovery_rounds": None},
        {"phase": "main", "method": "autogen_sup", "task": "a", "seed": 1,
         "success": True, "visible_success": True, "generalization_success": False,
         "comm_tokens": 8, "blackboard_read_tokens": 0, "recovery_rounds": None},
        # This unpaired record must not inflate the paired delta denominator.
        {"phase": "main", "method": "autogen_sup", "task": "b", "seed": 1,
         "success": True, "visible_success": True, "generalization_success": True,
         "comm_tokens": 8, "blackboard_read_tokens": 0, "recovery_rounds": None},
    ]
    report = "\n".join(eng_section(rows))
    assert "Generalization success" in report
    assert "| main | social_moe | 1 | 100.0%" in report
    assert "| main | autogen_sup | 2 | 50.0%" in report
    assert "`main` / `autogen_sup` vs `social_moe`: n=1, Δ=-100.0pp" in report


def test_soc_section_uses_same_item_intersection_for_paired_effects():
    rows = [
        {"method": "social_moe", "item": "x", "kind": "tom", "correct": True},
        {"method": "autogen", "item": "x", "kind": "tom", "correct": False},
        # A different item must not count in the paired denominator.
        {"method": "autogen", "item": "y", "kind": "tom", "correct": True},
    ]
    report = "\n".join(soc_section(rows))
    assert "| autogen | tom | 2 | 50.0%" in report
    assert "`social_moe` vs `autogen` / `tom`: n=1, Δ=+100.0pp" in report


def test_soc_section_reports_pre_registered_cognitive_subtypes():
    rows = [
        {"method": "social_moe", "item": "x", "kind": "tom", "correct": True,
         "query_type": "third_order"},
        {"method": "autogen", "item": "x", "kind": "tom", "correct": False,
         "query_type": "third_order"},
    ]
    report = "\n".join(soc_section(rows))

    assert "Accuracy by pre-registered cognitive subtype" in report
    assert "| social_moe | third_order | 1 | 100.0%" in report


def test_expert_section_surfaces_partial_completion():
    report = "\n".join(expert_section([
        {"method": "expert_full", "task": "a", "seed": 1,
         "generalization_success": True, "comm_tokens": 1,
         "blackboard_read_tokens": 0},
    ], expected_per_method=24))
    assert "Completion" in report
    assert "| expert_full | 1/24 |" in report
