"""Fail-closed integrity checks for versioned Arena v2/v3 result artifacts."""
import argparse
import hashlib
import json
import os

try:
    from .eng_tasks import TASKS
    from .methods import cng_violates
except ImportError:  # pragma: no cover - direct script use on WSL
    from eng_tasks import TASKS
    from methods import cng_violates


def load_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def validate_expert(rows):
    errors, seen = [], set()
    task_by_id = {task["id"]: task for task in TASKS}
    for index, row in enumerate(rows, 1):
        if "error" in row:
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
        task = task_by_id.get(row["task"])
        if task is None:
            errors.append(f"row {index}: unknown task {row['task']}")
        else:
            expected_overfit = bool(expected_hidden_failure and cng_violates(code, task))
            if bool(row["suspected_test_overfit"]) != expected_overfit:
                errors.append(f"row {index}: inconsistent suspected_test_overfit")
    return errors


def validate_soc(rows, manifest):
    errors, seen = [], set()
    canonical = json.dumps(manifest["items"], ensure_ascii=False, sort_keys=True)
    actual = hashlib.sha256(canonical.encode()).hexdigest()
    if actual != manifest.get("items_sha256"):
        errors.append("manifest items_sha256 mismatch")
    items = {item["id"]: item for item in manifest["items"]}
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
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--expert")
    parser.add_argument("--soc")
    parser.add_argument("--manifest")
    args = parser.parse_args()
    errors = []
    if args.expert:
        errors.extend(validate_expert(load_jsonl(args.expert)))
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
