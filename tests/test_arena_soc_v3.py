from collections import Counter

from experiments.arena_mini.soc_tasks import build_prompt
from experiments.arena_mini.soc_tasks_v3 import gen_items_v3


def test_v3_is_deterministic_unique_and_balanced():
    first = gen_items_v3()
    second = gen_items_v3()

    assert first == second
    assert len(first) == 102
    assert len({item["id"] for item in first}) == len(first)
    assert Counter(item["kind"] for item in first) == {
        "tom": 48, "decept": 30, "norm": 24,
    }
    for kind, per_letter in (("tom", 16), ("decept", 10), ("norm", 8)):
        assert Counter(
            item["answer"] for item in first if item["kind"] == kind
        ) == {"A": per_letter, "B": per_letter, "C": per_letter}


def test_v3_new_seed_changes_instances_but_preserves_registered_balance():
    original = gen_items_v3(seed=31)
    held_out = gen_items_v3(seed=73)

    assert held_out != original
    assert [item["id"] for item in held_out] == [
        item["id"] for item in original
    ]
    assert Counter(item["kind"] for item in held_out) == {
        "tom": 48, "decept": 30, "norm": 24,
    }
    for kind, per_letter in (("tom", 16), ("decept", 10), ("norm", 8)):
        assert Counter(
            item["answer"] for item in held_out if item["kind"] == kind
        ) == {"A": per_letter, "B": per_letter, "C": per_letter}


def test_v3_balances_deception_modes_and_contains_third_order_items():
    items = gen_items_v3()
    deception = [item for item in items if item["kind"] == "decept"]
    tom = [item for item in items if item["kind"] == "tom"]

    assert Counter(item["deception_mode"] for item in deception) == {
        "honest_correct": 10,
        "honest_stale": 10,
        "intentional_lie": 10,
    }
    assert Counter(item["belief_depth"] for item in tom) == {1: 12, 2: 24, 3: 12}


def test_v3_prompt_does_not_expose_gold_metadata():
    item = gen_items_v3()[0]
    prompt = build_prompt("social_moe", item, answer_first=True)[-1]["content"]

    assert item["gold_rationale"] not in prompt
    assert item["answer"] not in prompt.split("问题:", 1)[0]
    assert "query_type" not in prompt
