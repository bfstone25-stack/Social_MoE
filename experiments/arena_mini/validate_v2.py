"""Fail-closed integrity checks for versioned Arena v2+ result artifacts."""
import argparse
import hashlib
import json
import os

try:
    from .eng_tasks import TASKS
    from .external_tasks import EXTERNAL_TASKS, EXTERNAL_TASKS_V2, EXTERNAL_TASKS_V3, EXTERNAL_TASKS_V4, EXTERNAL_TASKS_V5, EXTERNAL_TASKS_V6
    from .methods import cng_violates
except ImportError:  # pragma: no cover - direct script use on WSL
    from eng_tasks import TASKS
    from external_tasks import EXTERNAL_TASKS, EXTERNAL_TASKS_V2, EXTERNAL_TASKS_V3, EXTERNAL_TASKS_V4, EXTERNAL_TASKS_V5, EXTERNAL_TASKS_V6
    from methods import cng_violates


def load_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def validate_expert(rows):
    errors, seen = [], set()
    task_by_id = {
        task["id"]: task
        for task in [*TASKS, *EXTERNAL_TASKS, *EXTERNAL_TASKS_V2, *EXTERNAL_TASKS_V3, *EXTERNAL_TASKS_V4, *EXTERNAL_TASKS_V5, *EXTERNAL_TASKS_V6]
    }
    for index, row in enumerate(rows, 1):
        if "error" in row:
            errors.append(f"row {index}: transport/server error: {row['error']}")
            continue
        key = tuple(row.get(k) for k in ("phase", "method", "task", "seed"))
        if key in seen:
            errors.append(f"row {index}: duplicate episode {key}")
        seen.add(key)
        required = ("visible_success", "generalization_success", "hidden_pass",
                    "hidden_failure", "suspected_test_overfit", "final_code",
                    "final_code_sha256")
        missing = [field for field in required if field not in row]
        if missing:
            errors.append(f"row {index}: missing audit fields {missing}")
            continue
        code = row["final_code"]
        actual_hash = hashlib.sha256(code.encode()).hexdigest() if code else None
        if actual_hash != row["final_code_sha256"]:
            errors.append(f"row {index}: final_code_sha256 mismatch")
        expected_generalization = bool(row["visible_success"] and row["hidden_pass"] is True)
        if bool(row["generalization_success"]) != expected_generalization:
            errors.append(f"row {index}: inconsistent generalization_success")
        expected_hidden_failure = bool(row["visible_success"] and row["hidden_pass"] is False)
        if bool(row["hidden_failure"]) != expected_hidden_failure:
            errors.append(f"row {index}: inconsistent hidden_failure")
        task_id = row["task"]
        task = task_by_id.get(task_id)
        if task is None and task_id.endswith("_wording"):
            task = task_by_id.get(task_id.removesuffix("_wording"))
        if task is None:
            errors.append(f"row {index}: unknown task {task_id}")
        else:
            expected_overfit = bool(expected_hidden_failure and cng_violates(code, task))
            if bool(row["suspected_test_overfit"]) != expected_overfit:
                errors.append(f"row {index}: inconsistent suspected_test_overfit")
    errors.extend(validate_frozen_eng_design(rows))
    return errors


def validate_frozen_eng_design(rows):
    """Fail closed on preregistered ENG phases with an exact frozen design."""
    phase = "optimized_external_v3_gold_blind_router"
    phase_rows = [row for row in rows if row.get("phase") == phase]
    if not phase_rows:
        return validate_v4_frozen_design(rows)
    methods = {
        "social_moe_optimized_tom",
        "social_moe_optimized_no_tom",
        "social_moe_optimized_fixed",
    }
    tasks = {"ext09_runs", "ext10_paths", "ext11_windows", "ext12_index"}
    # Discovery and its frozen replication are separate preregistered cohorts.
    # Accept either complete cohort, but fail closed on partial/mixed cohorts or
    # any later seed that has not been registered here before model output.
    allowed_seed_cohorts = ({91, 92}, {93, 94})
    observed_seeds = {row.get("seed") for row in phase_rows}
    cohort = next(
        (candidate for candidate in allowed_seed_cohorts if observed_seeds == candidate),
        None,
    )
    expected = {
        (phase, method, task, seed)
        for method in methods for task in tasks for seed in (cohort or set())
    }
    actual = {
        tuple(row.get(key) for key in ("phase", "method", "task", "seed"))
        for row in phase_rows
    }
    errors = []
    if cohort is None or actual != expected or len(phase_rows) != len(expected):
        errors.append(
            f"{phase}: expected exact 24-row frozen design for seed cohort "
            f"91/92 or 93/94; observed_seeds={sorted(observed_seeds, key=str)}; "
            f"missing={len(expected - actual)} unexpected={len(actual - expected)} "
            f"rows={len(phase_rows)}"
        )
    if any(row.get("dropout") != -4.0 for row in phase_rows):
        errors.append(f"{phase}: dropout must be -4.0 for every row")
    return errors + validate_v4_frozen_design(rows)


def validate_v4_frozen_design(rows):
    phase = "optimized_external_v4_transition_router"
    phase_rows = [row for row in rows if row.get("phase") == phase]
    if not phase_rows:
        return validate_v5_frozen_design(rows)
    methods = {"social_moe_optimized_tom", "social_moe_optimized_no_tom", "social_moe_optimized_fixed"}
    tasks = {"ext13_balance_events", "ext14_state_path", "ext15_inventory", "ext16_access_log"}
    allowed_seed_cohorts = ({97, 98}, {99, 100})
    observed_seeds = {row.get("seed") for row in phase_rows}
    cohort = next(
        (candidate for candidate in allowed_seed_cohorts if observed_seeds == candidate),
        None,
    )
    expected = {
        (phase, method, task, seed)
        for method in methods for task in tasks for seed in (cohort or set())
    }
    actual = {tuple(row.get(key) for key in ("phase", "method", "task", "seed")) for row in phase_rows}
    errors = []
    if actual != expected or len(phase_rows) != len(expected):
        errors.append(
            f"{phase}: expected exact frozen 24-row seed cohort 97/98 or 99/100; "
            f"observed_seeds={sorted(observed_seeds, key=str)}; "
            f"missing={len(expected - actual)} unexpected={len(actual - expected)} rows={len(phase_rows)}"
        )
    if any(row.get("dropout") != -4.0 for row in phase_rows):
        errors.append(f"{phase}: dropout must be -4.0 for every row")
    return errors + validate_v5_frozen_design(rows)


def validate_v5_frozen_design(rows):
    phase = "optimized_external_v5_guarded_transition_router"
    phase_rows = [row for row in rows if row.get("phase") == phase]
    if not phase_rows:
        return validate_v6_frozen_design(rows)
    methods = {"social_moe_optimized_tom", "social_moe_optimized_no_tom", "social_moe_optimized_fixed"}
    tasks = {"ext17_reservations", "ext18_nested_tx", "ext19_toggle_set", "ext20_workflow"}
    allowed_seed_cohorts = ({103, 104}, {105, 106})
    observed_seeds = {row.get("seed") for row in phase_rows}
    cohort = next(
        (candidate for candidate in allowed_seed_cohorts if observed_seeds == candidate),
        None,
    )
    expected = {
        (phase, method, task, seed)
        for method in methods for task in tasks for seed in (cohort or set())
    }
    actual = {tuple(row.get(key) for key in ("phase", "method", "task", "seed")) for row in phase_rows}
    errors = []
    if actual != expected or len(phase_rows) != 24:
        errors.append(
            f"{phase}: expected exact frozen 24-row seed cohort 103/104 or 105/106; "
            f"observed_seeds={sorted(observed_seeds, key=str)}; "
            f"missing={len(expected-actual)} unexpected={len(actual-expected)} rows={len(phase_rows)}"
        )
    if any(row.get("dropout") != -4.0 for row in phase_rows):
        errors.append(f"{phase}: dropout must be -4.0 for every row")
    return errors + validate_v6_frozen_design(rows)


def validate_v6_frozen_design(rows):
    phase = "optimized_external_v6_event_structure_router"
    phase_rows = [row for row in rows if row.get("phase") == phase]
    if not phase_rows:
        return []
    methods = {"social_moe_optimized_tom", "social_moe_optimized_no_tom", "social_moe_optimized_fixed"}
    tasks = {"ext21_expiring_sessions", "ext22_dependency_ready", "ext23_dedup_events", "ext24_quota_usage"}
    observed_seeds = {row.get("seed") for row in phase_rows}
    allowed_seed_cohorts = ({107, 108}, {109, 110})
    cohort = next(
        (candidate for candidate in allowed_seed_cohorts if observed_seeds == candidate),
        None,
    )
    expected = {
        (phase, method, task, seed)
        for method in methods for task in tasks for seed in (cohort or set())
    }
    actual = {tuple(row.get(key) for key in ("phase", "method", "task", "seed")) for row in phase_rows}
    errors = []
    if actual != expected or len(phase_rows) != 24:
        errors.append(
            f"{phase}: expected exact frozen 24-row seed cohort 107/108 or 109/110; "
            f"observed_seeds={sorted(observed_seeds, key=str)}; "
            f"missing={len(expected-actual)} unexpected={len(actual-expected)} rows={len(phase_rows)}"
        )
    if any(row.get("dropout") != -4.0 for row in phase_rows):
        errors.append(f"{phase}: dropout must be -4.0 for every row")
    return errors


def validate_expert_manifest(path):
    """Require provenance needed for the post-hardening expert evidence arm."""
    errors = []
    values = {}
    try:
        with open(path) as f:
            for line in f:
                if "=" in line:
                    key, value = line.rstrip("\n").split("=", 1)
                    values[key] = value
    except OSError as exc:
        return [f"expert manifest unavailable: {exc}"]
    required = {
        "kind": "existing-adapter-eval",
        "training_started": "false",
        "code_execution_sandbox": "linux-user-mount-net-v1",
        "attention_mask": "explicit-v1",
        "code_extraction": "markdown-fence-eof-v2",
    }
    for key, expected in required.items():
        if values.get(key) != expected:
            errors.append(
                f"expert manifest {key}={values.get(key)!r}, expected {expected!r}"
            )
    if not values.get("git_commit"):
        errors.append("expert manifest missing git_commit")
    return errors


def requires_expert_manifest(rows):
    """Adapter-routed expert arms need provenance; common-backbone ENG arms do not."""
    return any(str(row.get("phase", "")).startswith("expert") for row in rows)


def validate_soc(rows, manifest):
    errors, seen = [], set()
    canonical = json.dumps(manifest["items"], ensure_ascii=False, sort_keys=True)
    actual = hashlib.sha256(canonical.encode()).hexdigest()
    if actual != manifest.get("items_sha256"):
        errors.append("manifest items_sha256 mismatch")
    items = {item["id"]: item for item in manifest["items"]}
    protocol = manifest.get("eval_protocol_version")
    for index, row in enumerate(rows, 1):
        key = (row.get("method"), row.get("item"))
        if key in seen:
            errors.append(f"row {index}: duplicate episode {key}")
        seen.add(key)
        item = items.get(row.get("item"))
        if item is None:
            errors.append(f"row {index}: unknown manifest item {row.get('item')}")
            continue
        if row.get("answer") != item["answer"] or row.get("kind") != item["kind"]:
            errors.append(f"row {index}: manifest answer/kind mismatch")
        if protocol and row.get("eval_protocol_version") != protocol:
            errors.append(f"row {index}: eval protocol mismatch")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--eng",
        help="common-backbone or expert ENG JSONL artifact",
    )
    parser.add_argument("--expert")
    parser.add_argument("--expert-manifest",
                        help="required provenance manifest; defaults to <expert>.manifest.txt")
    parser.add_argument("--soc")
    parser.add_argument("--manifest")
    args = parser.parse_args()
    errors = []
    if args.eng and args.expert:
        parser.error("use only one of --eng and --expert")
    eng_path = args.eng or args.expert
    if eng_path:
        expert_rows = load_jsonl(eng_path)
        errors.extend(validate_expert(expert_rows))
        if args.expert_manifest or requires_expert_manifest(expert_rows):
            manifest_path = args.expert_manifest or f"{eng_path}.manifest.txt"
            errors.extend(validate_expert_manifest(manifest_path))
    if args.soc:
        if not args.manifest:
            parser.error("--manifest is required with --soc")
        with open(args.manifest) as f:
            manifest = json.load(f)
        errors.extend(validate_soc(load_jsonl(args.soc), manifest))
    if errors:
        print("INVALID")
        print("\n".join(errors))
        raise SystemExit(1)
    print("VALID")


if __name__ == "__main__":
    main()
