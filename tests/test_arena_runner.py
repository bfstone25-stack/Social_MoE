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
