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
