from collections import Counter

from experiments.arena_mini.soc_tasks import statement_evidence_view
from experiments.arena_mini.soc_tasks_v5 import gen_items_v5


def test_v5_is_deterministic_balanced_and_surface_varied():
    items = gen_items_v5(seed=887)
    assert items == gen_items_v5(seed=887)
    assert len(items) == 90
    assert Counter(item["deception_mode"] for item in items) == {
        "honest_correct": 30,
        "honest_stale": 30,
        "intentional_lie": 30,
    }
    assert Counter(item["assertion_surface"] for item in items) == {
        0: 30,
        1: 30,
        2: 30,
    }


def test_v5_statement_evidence_isolates_all_surfaces():
    for item in gen_items_v5(seed=887):
        evidence = statement_evidence_view(item["story"])
        assert "转移" not in evidence
        assert "监控" not in evidence
        assert evidence
