from experiments.arena_mini import methods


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
