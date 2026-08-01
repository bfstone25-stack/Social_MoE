import hashlib

from experiments.arena_mini.validate_v2 import (
    validate_expert,
    validate_expert_manifest,
    validate_soc,
)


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


def test_validate_expert_accepts_registered_wording_variant():
    code = "def rle_encode(s):\n    return ''\n"
    row = {
        "phase": "decbus_wording", "method": "social_moe_decbus",
        "task": "eng01_rle_wording", "seed": 9,
        "visible_success": False, "generalization_success": False,
        "hidden_pass": None, "hidden_failure": False,
        "suspected_test_overfit": False, "final_code": code,
        "final_code_sha256": hashlib.sha256(code.encode()).hexdigest(),
    }
    assert validate_expert([row]) == []


def test_validate_soc_checks_manifest_hash_and_record_alignment():
    items = [{"id": "x", "kind": "norm", "answer": "A"}]
    manifest = {"items": items, "items_sha256": hashlib.sha256(
        b'[{"answer": "A", "id": "x", "kind": "norm"}]').hexdigest()}
    assert validate_soc([{"method": "autogen", "item": "x", "kind": "norm", "answer": "A"}], manifest) == []
    assert validate_soc([{"method": "autogen", "item": "x", "kind": "norm", "answer": "B"}], manifest)


def test_validate_expert_manifest_requires_post_hardening_provenance(tmp_path):
    manifest = tmp_path / "expert.manifest.txt"
    manifest.write_text(
        "kind=existing-adapter-eval\n"
        "git_commit=abc123\n"
        "training_started=false\n"
        "code_execution_sandbox=linux-user-mount-net-v1\n"
        "attention_mask=explicit-v1\n"
        "code_extraction=markdown-fence-eof-v2\n"
    )
    assert validate_expert_manifest(manifest) == []
    manifest.write_text("kind=existing-adapter-eval\ntraining_started=false\n")
    assert validate_expert_manifest(manifest)
