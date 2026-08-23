from collections import Counter

from experiments.arena_mini.soc_tasks_v8 import gen_items_v8


def test_v8_crosses_marker_and_assertion_surface():
    items = gen_items_v8(seed=1279)
    assert items == gen_items_v8(seed=1279)
    assert len(items) == 90
    assert Counter(
        (item["discourse_marker"], item["assertion_surface"])
        for item in items
    ) == {(marker, surface): 10 for marker in range(3) for surface in range(3)}
    assert Counter(item["deception_mode"] for item in items) == {
        "honest_correct": 30,
        "honest_stale": 30,
        "intentional_lie": 30,
    }
