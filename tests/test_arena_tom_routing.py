from experiments.arena_mini import methods
from experiments.arena_mini.run_eng import episodes


class _FakeLLM:
    def __init__(self):
        self.adapters = []

    def chat(self, messages, max_tokens, seed, adapter=None):
        if adapter:
            self.adapters.append(adapter)
        return "```python\ndef solve(value):\n    return value\n```"


def _run_policy(monkeypatch, policy):
    outcomes = iter([
        (False, "AssertionError: first"),
        (False, "AssertionError: second"),
        (True, "ok"),
        (True, "hidden ok"),
    ])
    monkeypatch.setattr(methods, "run_tests", lambda *_: next(outcomes))
    llm = _FakeLLM()
    task = {
        "id": "routing_probe",
        "spec": "实现字符串 str 处理函数 solve",
        "visible_tests": "assert solve('x') == 'x'",
        "hidden_tests": "assert solve('y') == 'y'",
    }
    result = methods.social_moe(
        task, 1, llm,
        flags={
            "adapters": {"coder_a": "expert_a", "coder_b": "expert_b"},
            "tom_reroute_policy": policy,
        },
    )
    return llm.adapters, result


def test_immediate_policy_reroutes_after_first_visible_failure(monkeypatch):
    adapters, result = _run_policy(monkeypatch, "immediate")

    assert adapters[:2] == ["expert_a", "expert_b"]
    assert result["tom_reroute_policy"] == "immediate"


def test_confirmed_policy_retains_once_then_reroutes(monkeypatch):
    adapters, result = _run_policy(monkeypatch, "confirmed_failure")

    assert adapters[:3] == ["expert_a", "expert_a", "expert_b"]
    assert [row["coder"] for row in result["route_history"]] == [
        "coder_a", "coder_a", "coder_b",
    ]


def test_gold_blind_degradation_is_seed_balanced():
    assert methods.Dropout(-4, 91)._failed_actor == "coder_b"
    assert methods.Dropout(-4, 92)._failed_actor == "coder_a"
    assert methods.Dropout(-4, 91).degraded("coder_b")


def test_gold_blind_phase_is_paired_and_novel(monkeypatch):
    monkeypatch.setattr("experiments.arena_mini.run_eng.SEEDS", [91, 92])
    rows = episodes("optimized_external_v3_gold_blind_router")
    assert len(rows) == 24
    assert {row[4]["id"] for row in rows} == {
        "ext09_runs", "ext10_paths", "ext11_windows", "ext12_index",
    }
    assert {row[6] for row in rows} == {-4.0}


def test_v4_transition_phase_is_frozen_and_novel(monkeypatch):
    monkeypatch.setattr("experiments.arena_mini.run_eng.SEEDS", [97, 98])
    rows = episodes("optimized_external_v4_transition_router")
    assert len(rows) == 24
    assert {row[4]["id"] for row in rows} == {
        "ext13_balance_events", "ext14_state_path", "ext15_inventory", "ext16_access_log",
    }
    assert {row[6] for row in rows} == {-4.0}


def test_v5_guarded_transition_phase_is_frozen_and_novel(monkeypatch):
    monkeypatch.setattr("experiments.arena_mini.run_eng.SEEDS", [103, 104])
    rows = episodes("optimized_external_v5_guarded_transition_router")
    assert len(rows) == 24
    assert {row[4]["id"] for row in rows} == {
        "ext17_reservations", "ext18_nested_tx", "ext19_toggle_set", "ext20_workflow",
    }
    assert {row[6] for row in rows} == {-4.0}
