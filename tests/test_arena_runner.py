"""Checkpoint semantics for resumable Arena GPU evaluation."""

import json

from experiments.arena_mini import run_eng


def test_load_done_retries_transport_errors(tmp_path, monkeypatch):
    path = tmp_path / "eng.jsonl"
    records = [
        {"phase": "main", "method": "social_moe", "task": "eng01", "seed": 1,
         "success": True},
        {"phase": "main", "method": "social_moe", "task": "eng02", "seed": 1,
         "success": False, "error": "LLM server unreachable"},
    ]
    path.write_text("".join(json.dumps(record) + "\n" for record in records))
    monkeypatch.setattr(run_eng, "RESULTS", str(path))

    assert run_eng.load_done() == {("main", "social_moe", "eng01", 1)}


def test_expert_rmoe_ablation_uses_random_adapter_control(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [1, 2])
    episodes = run_eng.episodes("expert")
    flags = {method: flags for _, method, _, flags, *_ in episodes}
    assert flags["expert_full"]["adapters"] == run_eng.EXPERT_ADAPTERS
    assert flags["expert_wo_rmoe"]["adapter_policy"] == "random"
    assert flags["expert_wo_rmoe"]["rmoe"] is False


def test_confirmed_tom_arm_is_same_capacity_and_pre_registered_policy(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [1, 2])
    episodes = run_eng.episodes("expert_tom_confirm")

    assert len(episodes) == 24
    assert {episode[1] for episode in episodes} == {"expert_tom_confirmed"}
    for _, _, _, flags, *_ in episodes:
        assert flags["adapters"] == run_eng.EXPERT_ADAPTERS
        assert flags["tom_reroute_policy"] == "confirmed_failure"


def test_v6_event_structure_arm_is_paired_and_frozen(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [107, 108])
    episodes = run_eng.episodes("optimized_external_v6_event_structure_router")
    assert len(episodes) == 24
    assert {episode[1] for episode in episodes} == {
        "social_moe_optimized_tom", "social_moe_optimized_no_tom",
        "social_moe_optimized_fixed",
    }
    assert {episode[4]["id"] for episode in episodes} == {
        "ext21_expiring_sessions", "ext22_dependency_ready",
        "ext23_dedup_events", "ext24_quota_usage",
    }
    assert {episode[5] for episode in episodes} == {107, 108}
    assert {episode[6] for episode in episodes} == {-4.0}


def test_recovery_uses_all_frozen_seeds(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [2, 3, 4])
    episodes = run_eng.episodes("recovery")

    assert len(episodes) == 4 * 12 * 3
    assert {episode[5] for episode in episodes} == {2, 3, 4}
    assert {episode[6] for episode in episodes} == {-1}


def test_strict_recovery_forces_first_implementation_dropout(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [5, 6])
    episodes = run_eng.episodes("recovery_strict")

    assert len(episodes) == 4 * 12 * 2
    assert {episode[5] for episode in episodes} == {5, 6}
    assert {episode[6] for episode in episodes} == {-2}


def test_strict_recovery_tom_ablation_changes_only_tom(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [5, 6])
    episodes = run_eng.episodes("recovery_strict_wo_tom")

    assert len(episodes) == 12 * 2
    assert {episode[1] for episode in episodes} == {"social_moe_wo_tom"}
    assert {episode[3]["tom"] for episode in episodes} == {False}
    assert {episode[5] for episode in episodes} == {5, 6}
    assert {episode[6] for episode in episodes} == {-2}


def test_strict_tom_replication_is_paired_same_capacity(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [7, 8])
    episodes = run_eng.episodes("recovery_strict_tom_replication")

    assert len(episodes) == 2 * 12 * 2
    assert {episode[1] for episode in episodes} == {
        "social_moe_full", "social_moe_wo_tom"}
    flags = {episode[1]: episode[3] for episode in episodes}
    assert flags == {
        "social_moe_full": None,
        "social_moe_wo_tom": {"tom": False},
    }
    assert {episode[5] for episode in episodes} == {7, 8}
    assert {episode[6] for episode in episodes} == {-2}


def test_persistent_recovery_has_static_failover_control(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [9, 10])
    episodes = run_eng.episodes("recovery_persistent")

    assert len(episodes) == 3 * 12 * 2
    flags = {episode[1]: episode[3] for episode in episodes}
    assert flags["social_moe_tom"] is None
    assert flags["social_moe_wo_tom"] == {"tom": False}
    assert flags["social_moe_static_failover"] == {
        "tom": False, "static_failover": True}
    assert {episode[6] for episode in episodes} == {-3}


def test_persistent_wording_stress_keeps_tests_but_changes_specs(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [13, 14])
    episodes = run_eng.episodes("recovery_persistent_wording")

    assert len(episodes) == 3 * 12 * 2
    stressed = run_eng.wording_stress_tasks()
    assert all(task["id"].endswith("_wording") for task in stressed)
    assert {task["spec"] for task in stressed}.isdisjoint(
        {task["spec"] for task in run_eng.TASKS})
    for original, paraphrase in zip(run_eng.TASKS, stressed):
        assert paraphrase["visible_tests"] == original["visible_tests"]
        assert paraphrase["hidden_tests"] == original["hidden_tests"]
    assert {episode[6] for episode in episodes} == {-3}


def test_expert_wording_stress_preserves_three_adapter_arms(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [5, 6])
    episodes = run_eng.episodes("expert_wording")

    assert len(episodes) == 3 * 12 * 2
    assert {episode[1] for episode in episodes} == {
        "expert_full", "expert_wo_tom", "expert_wo_rmoe"}
    assert all(episode[4]["id"].endswith("_wording") for episode in episodes)
    assert {episode[6] for episode in episodes} == {0.0}


def test_pure_adapter_routing_control_keeps_personas_enabled(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [7, 8])
    episodes = run_eng.episodes("expert_routing_control")

    assert len(episodes) == 3 * 12 * 2
    flags = {episode[1]: episode[3] for episode in episodes}
    assert flags["expert_routed"] == {"adapters": run_eng.EXPERT_ADAPTERS}
    assert flags["expert_random_adapter"]["adapter_policy"] == "random"
    assert flags["expert_swapped_adapter"]["adapter_policy"] == "swapped"
    assert all("rmoe" not in value for value in flags.values())


def test_decbus_wording_control_changes_only_transport(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [9, 10])
    episodes = run_eng.episodes("decbus_wording")

    assert len(episodes) == 2 * 12 * 2
    flags = {episode[1]: episode[3] for episode in episodes}
    assert flags == {
        "social_moe_decbus": None,
        "social_moe_broadcast": {"decbus": False},
    }
    assert all(episode[4]["id"].endswith("_wording") for episode in episodes)


def test_decbus_failure_stress_freezes_transport_pair(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [13, 14])
    episodes = run_eng.episodes("decbus_failure_stress")

    assert len(episodes) == 2 * 12 * 2
    assert {episode[1] for episode in episodes} == {
        "social_moe_decbus", "social_moe_broadcast"}
    assert all(episode[3] == {"decbus": False} for episode in episodes
               if episode[1] == "social_moe_broadcast")
    assert all(episode[3] is None for episode in episodes
               if episode[1] == "social_moe_decbus")
    assert all(episode[6] == -3.0 for episode in episodes)
    assert all(episode[4]["id"].endswith("_wording") for episode in episodes)


def test_camel_external_stress_is_paired_and_unmodified(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [15, 16])
    episodes = run_eng.episodes("camel_external_stress")

    assert len(episodes) == 2 * 12 * 2
    assert {episode[1] for episode in episodes} == {"social_moe", "camel_2a"}
    assert all(episode[3] is None for episode in episodes)
    assert all(episode[6] == -3.0 for episode in episodes)
    assert all(episode[4]["id"].endswith("_wording") for episode in episodes)


def test_camel_external_clean_removes_only_failure(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [17, 18])
    episodes = run_eng.episodes("camel_external_clean")

    assert len(episodes) == 2 * 12 * 2
    assert {episode[1] for episode in episodes} == {"social_moe", "camel_2a"}
    assert all(episode[3] is None for episode in episodes)
    assert all(episode[6] == 0.0 for episode in episodes)
    assert all(episode[4]["id"].endswith("_wording") for episode in episodes)


def test_tom_clean_control_changes_only_tom(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [19, 20])
    episodes = run_eng.episodes("tom_clean_control")

    assert len(episodes) == 2 * 12 * 2
    flags = {episode[1]: episode[3] for episode in episodes}
    assert flags == {
        "social_moe_tom": None,
        "social_moe_wo_tom": {"tom": False},
    }
    assert all(episode[6] == 0.0 for episode in episodes)
    assert all(episode[4]["id"].endswith("_wording") for episode in episodes)


def test_rmoe_persona_clean_control_changes_only_personas(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [21, 22])
    episodes = run_eng.episodes("rmoe_persona_clean_control")

    assert len(episodes) == 2 * 12 * 2
    flags = {episode[1]: episode[3] for episode in episodes}
    assert flags == {
        "social_moe_personas": None,
        "social_moe_generic": {"rmoe": False},
    }
    assert all(episode[6] == 0.0 for episode in episodes)
    assert all(episode[4]["id"].endswith("_wording") for episode in episodes)


def test_persona_camel_frozen_has_three_paired_arms(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [23, 24])
    episodes = run_eng.episodes("persona_camel_frozen")

    assert len(episodes) == 3 * 12 * 2
    flags = {episode[1]: episode[3] for episode in episodes}
    assert flags == {
        "social_moe_personas": None,
        "social_moe_generic": {"rmoe": False},
        "camel_2a": None,
    }
    assert all(episode[6] == 0.0 for episode in episodes)
    assert all(episode[4]["id"].endswith("_wording") for episode in episodes)


def test_external_v2_persistent_reroute_ablation_is_paired(monkeypatch):
    monkeypatch.setattr(run_eng, "SEEDS", [83, 84])
    episodes = run_eng.episodes(
        "optimized_external_v2_persistent_reroute_ablation")

    assert len(episodes) == 3 * len(run_eng.EXTERNAL_TASKS_V2) * 2
    flags = {episode[1]: episode[3] for episode in episodes}
    assert flags == {
        "social_moe_optimized_tom": {
            "rmoe": False, "planner": False, "critic": False},
        "social_moe_optimized_no_tom": {
            "rmoe": False, "planner": False, "critic": False,
            "tom": False},
        "social_moe_optimized_static": {
            "rmoe": False, "planner": False, "critic": False,
            "tom": False, "static_failover": True},
    }
    assert {episode[5] for episode in episodes} == {83, 84}
    assert {episode[6] for episode in episodes} == {-3.0}
    assert {episode[4]["id"] for episode in episodes} == {
        task["id"] for task in run_eng.EXTERNAL_TASKS_V2}
