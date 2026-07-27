import hashlib

from experiments.arena_mini.validate_v2 import validate_expert, validate_soc


def test_validate_expert_detects_hash_and_outcome_mismatch():
    row = {
        "phase": "expert", "method": "expert_full", "task": "eng01_rle", "seed": 1,
        "visible_success": True, "generalization_success": True, "hidden_pass": True,
        "hidden_failure": False, "suspected_test_overfit": False,
        "final_code": "def rle_encode(s):\n    return ''\n",
        "final_code_sha256": "bad",
    }
    errors = validate_expert([row])
    assert any("sha256" in error for error in errors)


def test_validate_soc_checks_manifest_hash_and_record_alignment():
    items = [{"id": "x", "kind": "norm", "answer": "A"}]
    manifest = {"items": items, "items_sha256": hashlib.sha256(
        b'[{"answer": "A", "id": "x", "kind": "norm"}]').hexdigest()}
    assert validate_soc([{"method": "autogen", "item": "x", "kind": "norm", "answer": "A"}], manifest) == []
    assert validate_soc([{"method": "autogen", "item": "x", "kind": "norm", "answer": "B"}], manifest)
