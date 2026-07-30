from collections import Counter

from experiments.arena_mini.soc_tasks_v6 import gen_items_v6
from experiments.arena_mini.soc_tasks import reported_statement_evidence_view


def test_v6_is_deterministic_balanced_and_unquoted():
    items = gen_items_v6(seed=1061)
    assert items == gen_items_v6(seed=1061)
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
    assert all("“" not in item["story"] and "『" not in item["story"] for item in items)


def test_reported_statement_view_excludes_prior_events():
    for item in gen_items_v6(seed=1061):
        evidence = reported_statement_evidence_view(item["story"])
        assert "转移" not in evidence
        assert "监控" not in evidence
        assert "稍后" not in evidence
