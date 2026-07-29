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


def expert_section(rows, expected_per_method=24):
    valid = [r for r in rows if "error" not in r]
    errors = [r for r in rows if "error" in r]
    by = defaultdict(list)
    for r in valid:
        by[r.get("method", "unknown")].append(r)
    lines = ["## Parameter-isolated expert arm", "",
             f"Records: {len(rows)}; valid: {len(valid)}; retryable/errors: {len(errors)}.", "",
             "| Method | Completion | Success (Wilson 95% CI) | Message tokens | Blackboard-read tokens | Total artifact flow |",
             "|---|---|---|---|---|---|"]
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
        completion = f"{len(rs)}/{expected_per_method}" if expected_per_method else str(len(rs))
        lines.append(f"| {method} | {completion} | {fmt_ci(success)} | {message} | {read} | {total_s} |")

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


def eng_section(rows, title="ENG baseline / recovery arms"):
    """Report bare-backbone ENG results using the same hidden-test denominator.

    The expert arm has a deliberately separate table because it has a fixed
    ``expert_full`` reference.  Main, robust, and recovery jobs share the
    normal runner, so this generic section keeps their outcome definition and
    communication accounting comparable without pretending their phases are
    interchangeable.
    """
    valid = [r for r in rows if "error" not in r]
    errors = [r for r in rows if "error" in r]
    by = defaultdict(list)
    for r in valid:
        by[(r.get("phase", "unknown"), r.get("method", "unknown"))].append(r)
    lines = [f"## {title}", "",
             f"Records: {len(rows)}; valid: {len(valid)}; retryable/errors: {len(errors)}.", "",
             "| Phase | Method | n | Generalization success (Wilson 95% CI) | Visible CI success | Total artifact flow | Recovery rounds |",
             "|---|---|---:|---|---|---|---|"]
    for (phase, method), rs in sorted(by.items()):
        generalized = wilson(sum(task_success(r) for r in rs), len(rs))
        visible = wilson(sum(bool(r.get("visible_success", r.get("success"))) for r in rs), len(rs))
        total = bootstrap_mean([
            r.get("comm_tokens", 0) + r.get("blackboard_read_tokens", 0) for r in rs
        ])
        total_s = "—" if total is None else f"{total[0]:.0f} [{total[1]:.0f}, {total[2]:.0f}]"
        recovery_values = [r["recovery_rounds"] for r in rs if r.get("recovery_rounds") is not None]
        recovery = bootstrap_mean(recovery_values)
        recovery_s = "—" if recovery is None else f"{recovery[0]:.1f} [{recovery[1]:.1f}, {recovery[2]:.1f}]"
        lines.append(
            f"| {phase} | {method} | {len(rs)} | {fmt_ci(generalized)} | "
            f"{fmt_ci(visible)} | {total_s} | {recovery_s} |"
        )

    # Within a phase, compare exactly paired task/seed episodes.  This avoids
    # treating a partially resumed queue job as a complete method comparison.
    for phase in sorted({phase for phase, _ in by}):
        reference = {(r["task"], r["seed"]): r for r in by.get((phase, "social_moe"), [])}
        if not reference:
            continue
        comparisons = []
        for (candidate_phase, method), rs in sorted(by.items()):
            if candidate_phase != phase or method == "social_moe":
                continue
            candidate = {(r["task"], r["seed"]): r for r in rs}
            delta = [int(task_success(candidate[key])) - int(task_success(reference[key]))
                     for key in sorted(reference.keys() & candidate.keys())]
            ci = bootstrap_mean(delta)
            if ci:
                comparisons.append(
                    f"- `{phase}` / `{method}` vs `social_moe`: n={len(delta)}, "
                    f"Δ={100 * ci[0]:+.1f}pp [{100 * ci[1]:+.1f}, {100 * ci[2]:+.1f}]"
                )
        if comparisons:
            lines += ["", f"Paired generalization deltas in `{phase}`:", ""] + comparisons
    return lines


def soc_section(rows):
    valid = [r for r in rows if "error" not in r]
    by = defaultdict(list)
    for r in valid:
        by[(r.get("method", "unknown"), r.get("kind", "unknown"))].append(r)
    lines = ["## Hard SOC", "",
             f"Records: {len(rows)}; valid: {len(valid)}; parser-empty: "
             f"{sum(r.get('pred') is None for r in valid)}.", "",
             "| Method | Kind | n | Accuracy (Wilson 95% CI) |", "|---|---|---:|---|"]
    for (method, kind), rs in sorted(by.items()):
        ci = wilson(sum(bool(r.get("correct")) for r in rs), len(rs))
        lines.append(f"| {method} | {kind} | {len(rs)} | {fmt_ci(ci)} |")

    # All methods answer the same manifest items.  Report only completed
    # intersections so a resumable queue lease cannot manufacture a method
    # advantage through a different subset of questions.
    reference = {(r["item"], r.get("kind", "unknown")): r
                 for r in valid if r.get("method") == "social_moe"}
    comparisons = []
    for method in sorted({r.get("method", "unknown") for r in valid} - {"social_moe"}):
        candidate = {(r["item"], r.get("kind", "unknown")): r
                     for r in valid if r.get("method") == method}
        for kind in sorted({key[1] for key in reference.keys() & candidate.keys()}):
            keys = sorted(key for key in reference.keys() & candidate.keys() if key[1] == kind)
            delta = [int(bool(reference[key].get("correct"))) -
                     int(bool(candidate[key].get("correct"))) for key in keys]
            ci = bootstrap_mean(delta)
            if ci:
                comparisons.append(
                    f"- `social_moe` vs `{method}` / `{kind}`: n={len(delta)}, "
                    f"Δ={100 * ci[0]:+.1f}pp [{100 * ci[1]:+.1f}, {100 * ci[2]:+.1f}]"
                )
    if comparisons:
        lines += ["", "Paired accuracy deltas (same manifest items):", ""] + comparisons
    subtype_rows = [
        r for r in valid if r.get("query_type") or r.get("deception_mode")
    ]
    if subtype_rows:
        subtype_by = defaultdict(list)
        for r in subtype_rows:
            subtype = r.get("query_type") or r.get("deception_mode")
            subtype_by[(r.get("method", "unknown"), subtype)].append(r)
        lines += [
            "", "Accuracy by pre-registered cognitive subtype:", "",
            "| Method | Subtype | n | Accuracy (Wilson 95% CI) |",
            "|---|---|---:|---|",
        ]
        for (method, subtype), rs in sorted(subtype_by.items()):
            ci = wilson(sum(bool(r.get("correct")) for r in rs), len(rs))
            lines.append(
                f"| {method} | {subtype} | {len(rs)} | {fmt_ci(ci)} |"
            )
    return lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--expert", default="results/eng_expert_v6.jsonl")
    parser.add_argument(
        "--expert-extra", action="append", default=[],
        help="additional expert JSONL arm to merge into the paired expert table",
    )
    parser.add_argument("--expert-expected-per-method", type=int, default=24,
                        help="planned episodes per expert method; 24 = 12 tasks × 2 seeds")
    parser.add_argument("--eng", action="append", default=[],
                        help="bare-backbone ENG JSONL (repeatable: main, recovery, robust)")
    parser.add_argument("--soc", default="results/soc_v2_3.jsonl")
    parser.add_argument(
        "--soc-extra", action="append", default=[],
        help="additional SOC JSONL arm to merge into the paired SOC table",
    )
    parser.add_argument("--output", default="results/REPORT_V2.md")
    args = parser.parse_args()
    lines = ["# Social-Arena-Mini v2 replication report", "",
             "This is a scaled study, not a direct reproduction of the paper's "
             "N=16–512, five-seed tables. Intervals quantify only the observed "
             "Arena samples and do not license extrapolation.", ""]
    expert_rows = load_jsonl(args.expert)
    for path in args.expert_extra:
        expert_rows.extend(load_jsonl(path))
    lines += expert_section(
        expert_rows, expected_per_method=args.expert_expected_per_method
    ) + [""]
    for path in args.eng:
        lines += eng_section(load_jsonl(path), title=f"ENG results: {os.path.basename(path)}") + [""]
    soc_rows = load_jsonl(args.soc)
    for path in args.soc_extra:
        soc_rows.extend(load_jsonl(path))
    lines += soc_section(soc_rows) + [""]
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
