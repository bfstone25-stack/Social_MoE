import hashlib
import json
import sys

from experiments.arena_mini.validate_v2 import (
    main,
    requires_expert_manifest,
    validate_expert,
    validate_expert_manifest,
    validate_frozen_eng_design,
    validate_soc,
)


def test_eng_cli_alias_validates_common_backbone_artifact(tmp_path, monkeypatch, capsys):
    code = "def merge_intervals(items):\n    return []\n"
    artifact = tmp_path / "eng.jsonl"
    artifact.write_text(json.dumps({
        "phase": "optimized_external_v2_persistent_reroute_ablation",
        "method": "social_moe_optimized_tom",
        "task": "ext05_merge_intervals",
        "seed": 85,
        "visible_success": False,
        "generalization_success": False,
        "hidden_pass": None,
        "hidden_failure": False,
        "suspected_test_overfit": False,
        "final_code": code,
        "final_code_sha256": hashlib.sha256(code.encode()).hexdigest(),
    }) + "\n")
    monkeypatch.setattr(sys, "argv", ["validate_v2.py", "--eng", str(artifact)])

    main()

    assert capsys.readouterr().out.strip() == "VALID"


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


def test_validate_expert_rejects_transport_error_rows():
    errors = validate_expert([{
        "phase": "optimized_external_v2_persistent_reroute_ablation",
        "method": "social_moe_optimized_tom", "task": "extv2_01_interval",
        "seed": 85, "error": "endpoint unavailable",
    }])
    assert any("transport/server error" in error for error in errors)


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


def test_validate_expert_accepts_v3_external_task():
    code = "def run_lengths(xs):\n    return []\n"
    row = {
        "phase": "optimized_external_v3_gold_blind_router",
        "method": "social_moe_optimized_tom", "task": "ext09_runs", "seed": 91,
        "visible_success": False, "generalization_success": False,
        "hidden_pass": None, "hidden_failure": False,
        "suspected_test_overfit": False, "final_code": code,
        "final_code_sha256": hashlib.sha256(code.encode()).hexdigest(),
    }
    errors = validate_expert([row])
    assert any("expected exact 24-row frozen design" in error for error in errors)


def test_v3_frozen_design_requires_exact_cartesian_rows():
    def cohort_rows(seeds):
        return [
            {
                "phase": "optimized_external_v3_gold_blind_router",
                "method": method, "task": task, "seed": seed, "dropout": -4.0,
            }
            for method in (
                "social_moe_optimized_tom",
                "social_moe_optimized_no_tom",
                "social_moe_optimized_fixed",
            )
            for task in ("ext09_runs", "ext10_paths", "ext11_windows", "ext12_index")
            for seed in seeds
        ]

    rows = cohort_rows((91, 92))
    assert validate_frozen_eng_design(rows) == []
    assert validate_frozen_eng_design(cohort_rows((93, 94))) == []
    rows.pop()
    assert validate_frozen_eng_design(rows)
    assert validate_frozen_eng_design(cohort_rows((91, 94)))
    assert validate_frozen_eng_design(cohort_rows((95, 96)))


def test_v4_transition_design_requires_frozen_seed_cohort():
    def cohort_rows(seeds):
        return [
            {
                "phase": "optimized_external_v4_transition_router",
                "method": method, "task": task, "seed": seed, "dropout": -4.0,
            }
            for method in (
                "social_moe_optimized_tom", "social_moe_optimized_no_tom",
                "social_moe_optimized_fixed",
            )
            for task in (
                "ext13_balance_events", "ext14_state_path", "ext15_inventory",
                "ext16_access_log",
            )
            for seed in seeds
        ]

    rows = cohort_rows((97, 98))
    assert validate_frozen_eng_design(rows) == []
    assert validate_frozen_eng_design(cohort_rows((99, 100))) == []
    rows.pop()
    assert validate_frozen_eng_design(rows)
    assert validate_frozen_eng_design(cohort_rows((97, 100)))
    assert validate_frozen_eng_design(cohort_rows((101, 102)))


def test_v5_guarded_transition_design_requires_exact_cohort():
    rows = [
        {"phase": "optimized_external_v5_guarded_transition_router", "method": method,
         "task": task, "seed": seed, "dropout": -4.0}
        for method in ("social_moe_optimized_tom", "social_moe_optimized_no_tom", "social_moe_optimized_fixed")
        for task in ("ext17_reservations", "ext18_nested_tx", "ext19_toggle_set", "ext20_workflow")
        for seed in (103, 104)
    ]
    assert validate_frozen_eng_design(rows) == []
    replication = [{**row, "seed": row["seed"] + 2} for row in rows]
    assert validate_frozen_eng_design(replication) == []
    assert validate_frozen_eng_design(rows[:-1])
    assert validate_frozen_eng_design(rows[:12] + replication[12:])


def test_v6_event_structure_design_requires_exact_frozen_cohort():
    rows = [
        {"phase": "optimized_external_v6_event_structure_router", "method": method,
         "task": task, "seed": seed, "dropout": -4.0}
        for method in ("social_moe_optimized_tom", "social_moe_optimized_no_tom", "social_moe_optimized_fixed")
        for task in ("ext21_expiring_sessions", "ext22_dependency_ready", "ext23_dedup_events", "ext24_quota_usage")
        for seed in (107, 108)
    ]
    assert validate_frozen_eng_design(rows) == []
    replication = [{**row, "seed": row["seed"] + 2} for row in rows]
    assert validate_frozen_eng_design(replication) == []
    assert validate_frozen_eng_design(rows[:-1])
    assert validate_frozen_eng_design(rows[:12] + replication[12:])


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


def test_manifest_scope_distinguishes_adapter_and_common_backbone_arms():
    assert requires_expert_manifest([{"phase": "expert_wording"}])
    assert not requires_expert_manifest([
        {"phase": "optimized_external_v2_persistent_reroute_ablation"}
    ])
