"""Auditable v2 replication report for versioned Arena JSONL results.

This intentionally reports uncertainty and missing/failed records instead of
silently treating a partial queue lease as a completed experiment.  It uses
only the standard library so it can run on Linux, WSL, and CI.
"""
import argparse
import json
import math
import os
import random
from collections import defaultdict


def load_jsonl(path):
    rows = []
    if not path or not os.path.exists(path):
        return rows
    with open(path) as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows


def wilson(successes, n, z=1.96):
    """95% Wilson interval for a binary outcome; returns percentages."""
    if not n:
        return None
    p = successes / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * p, 100 * max(0, centre - radius), 100 * min(1, centre + radius)


def bootstrap_mean(values, draws=4000, seed=17):
    if not values:
        return None
    rng = random.Random(seed)
    n = len(values)
    samples = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(draws))
    return sum(values) / n, samples[int(draws * 0.025)], samples[int(draws * 0.975)]


def fmt_ci(ci, suffix="%"):
    if ci is None:
        return "—"
    return f"{ci[0]:.1f}{suffix} [{ci[1]:.1f}, {ci[2]:.1f}]"


def task_success(record):
    """Use hidden-test completion when available, retaining old JSONL auditability."""
    if "generalization_success" in record:
        return bool(record["generalization_success"])
    return bool(record.get("success") and record.get("hidden_pass") is True)


def expert_section(rows):
    valid = [r for r in rows if "error" not in r]
    errors = [r for r in rows if "error" in r]
    by = defaultdict(list)
    for r in valid:
        by[r.get("method", "unknown")].append(r)
    lines = ["## Parameter-isolated expert arm", "",
             f"Records: {len(rows)}; valid: {len(valid)}; retryable/errors: {len(errors)}.", "",
             "| Method | n | Success (Wilson 95% CI) | Message tokens | Blackboard-read tokens | Total artifact flow |",
             "|---|---:|---|---|---|---|"]
    for method in sorted(by):
        rs = by[method]
        success = wilson(sum(task_success(r) for r in rs), len(rs))
        def token_ci(field):
            ci = bootstrap_mean([r.get(field, 0) for r in rs])
            return "—" if ci is None else f"{ci[0]:.0f} [{ci[1]:.0f}, {ci[2]:.0f}]"
        message = token_ci("comm_tokens")
        read = token_ci("blackboard_read_tokens")
        total = bootstrap_mean([
            r.get("comm_tokens", 0) + r.get("blackboard_read_tokens", 0) for r in rs
        ])
        total_s = "—" if total is None else f"{total[0]:.0f} [{total[1]:.0f}, {total[2]:.0f}]"
        lines.append(f"| {method} | {len(rs)} | {fmt_ci(success)} | {message} | {read} | {total_s} |")

    full = {(r["task"], r["seed"]): r for r in by.get("expert_full", [])}
    if full:
        lines += ["", "Paired success delta versus `expert_full` (same task and seed; bootstrap 95% CI):", ""]
        for method in sorted(m for m in by if m != "expert_full"):
            alt = {(r["task"], r["seed"]): r for r in by[method]}
            delta = [int(task_success(alt[k])) - int(task_success(full[k]))
                     for k in sorted(full.keys() & alt.keys())]
            ci = bootstrap_mean(delta)
            if ci:
                lines.append(f"- `{method}`: n={len(delta)}, Δ={100*ci[0]:+.1f}pp "
                             f"[{100*ci[1]:+.1f}, {100*ci[2]:+.1f}]")
    return lines


def soc_section(rows):
    valid = [r for r in rows if "error" not in r]
    by = defaultdict(list)
    for r in valid:
        by[(r.get("method", "unknown"), r.get("kind", "unknown"))].append(r)
    lines = ["## Hard SOC v2", "",
             f"Records: {len(rows)}; valid: {len(valid)}; parser-empty: "
             f"{sum(r.get('pred') is None for r in valid)}.", "",
             "| Method | Kind | n | Accuracy (Wilson 95% CI) |", "|---|---|---:|---|"]
    for (method, kind), rs in sorted(by.items()):
        ci = wilson(sum(bool(r.get("correct")) for r in rs), len(rs))
        lines.append(f"| {method} | {kind} | {len(rs)} | {fmt_ci(ci)} |")
    return lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--expert", default="results/eng_expert_v2.jsonl")
    parser.add_argument("--soc", default="results/soc_v2_2.jsonl")
    parser.add_argument("--output", default="results/REPORT_V2.md")
    args = parser.parse_args()
    lines = ["# Social-Arena-Mini v2 replication report", "",
             "This is a scaled study, not a direct reproduction of the paper's "
             "N=16–512, five-seed tables. Intervals quantify only the observed "
             "Arena samples and do not license extrapolation.", ""]
    lines += expert_section(load_jsonl(args.expert)) + [""]
    lines += soc_section(load_jsonl(args.soc)) + [""]
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
