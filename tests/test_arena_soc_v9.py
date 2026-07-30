from collections import Counter

from experiments.arena_mini.soc_tasks import state_from_event_schema
from experiments.arena_mini.soc_tasks import (
    state_from_chronological_visibility_schema,
)
from experiments.arena_mini.soc_tasks_v9 import gen_items_v9


def test_v9_is_balanced_two_move_and_has_intermediate_beliefs():
    items = gen_items_v9(seed=1451)
    assert items == gen_items_v9(seed=1451)
    assert len(items) == 90
    assert Counter(item["deception_mode"] for item in items) == {
        "honest_correct": 30,
        "honest_stale": 30,
        "intentional_lie": 30,
    }
    assert all(item["transition_count"] == 2 for item in items)
    stale = [item for item in items if item["deception_mode"] == "honest_stale"]
    assert all(state_from_event_schema(item["story"]) is None for item in stale)


def test_chronological_visibility_schema_covers_v9_without_metadata():
    for item in gen_items_v9(seed=1451):
        state = state_from_chronological_visibility_schema(item["story"])
        assert state is not None
        assert state["B"] and state["T"]
