"""Regression checks for SOC v2 generation and answer parsing."""

import os
import subprocess
import sys

from experiments.arena_mini.soc_tasks_v2 import gen_items_v2, parse_answer_v2


def test_v2_generator_is_deterministic_and_has_a_valid_answer_space():
    items = gen_items_v2(seed=17, n_moves=4)
    repeated = gen_items_v2(seed=17, n_moves=4)

    # The generator may skip stories with no valid false-belief target; the
    # invariant is deterministic item identity within a pinned code/runtime,
    # not a magic item count copied from another checkout.
    assert [item["id"] for item in items] == [item["id"] for item in repeated]
    assert len(items) > 80
    assert {item["kind"] for item in items} == {"tom", "decept", "norm"}
    assert {item["answer"] for item in items} <= {"A", "B", "C"}


def test_v2_generator_is_stable_across_python_hash_seeds():
    code = (
        "import json; "
        "from experiments.arena_mini.soc_tasks_v2 import gen_items_v2; "
        "print(json.dumps(gen_items_v2(seed=17, n_moves=4), ensure_ascii=False, sort_keys=True))"
    )
    env = {**os.environ, "PYTHONPATH": os.getcwd()}
    first = subprocess.check_output(
        [sys.executable, "-c", code], env={**env, "PYTHONHASHSEED": "1"}, text=True
    )
    second = subprocess.check_output(
        [sys.executable, "-c", code], env={**env, "PYTHONHASHSEED": "2"}, text=True
    )

    assert first == second


def test_norm_items_keep_gold_rule_for_audit_without_leaking_priority_labels():
    norms = [item for item in gen_items_v2(seed=17, n_moves=4) if item["kind"] == "norm"]
    assert norms
    answers = set()
    for item in norms:
        assert item["norm_rule"]
        assert item["norm_rationale"]
        model_text = item["story"] + item["question"]
        assert "硬:" not in model_text
        assert "软:" not in model_text
        assert "硬约束优先" not in model_text
        assert item["norm_rule"] not in model_text
        assert item["norm_rationale"] not in model_text
        answers.add(item["answer"])
    # The protected option must not be recoverable from a fixed option letter.
    assert answers == {"A", "B", "C"}


def test_v2_parser_accepts_common_chinese_answer_markers():
    assert parse_answer_v2("分析后，最终答案：Ｃ") == "C"
    assert parse_answer_v2("答案是 B。") == "B"
    assert parse_answer_v2("选择：A") == "A"
