from collections import Counter

from experiments.arena_mini.soc_tasks_v7 import gen_items_v7


def test_v7_is_deterministic_balanced_and_marker_novel():
    items = gen_items_v7(seed=1237)
    assert items == gen_items_v7(seed=1237)
    assert len(items) == 90
    assert Counter(item["deception_mode"] for item in items) == {
        "honest_correct": 30,
        "honest_stale": 30,
        "intentional_lie": 30,
    }
    assert Counter(item["discourse_marker"] for item in items) == {
        0: 30,
        1: 30,
        2: 30,
    }
    assert all("稍后，" not in item["story"] for item in items)
