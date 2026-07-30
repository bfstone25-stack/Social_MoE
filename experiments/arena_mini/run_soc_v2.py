"""Versioned SOC-Reason runner with resumable v2/v3 task suites.

v1 教训:题太易,三方法全 100%,失去区分度。
v2 流程:24 题 pilot 用 direct 基线测难度 → 若 acc>0.85 升到 6 步移动的更难档 →
全量 100 题 × 3 方法。断点续跑同 v1。
"""
import json
import os
import time
import zlib
import hashlib

try:  # Package import for analysis/CI; direct-script fallback for GPU runs.
    from .backbone import LLM
    from .soc_tasks_v2 import gen_items_v2, parse_answer_v2
    from .soc_tasks_v3 import gen_items_v3
    from .soc_tasks_v4 import gen_items_v4
    from .soc_tasks_v5 import gen_items_v5
    from .soc_tasks_v6 import gen_items_v6
    from .soc_tasks_v7 import gen_items_v7
    from .soc_tasks_v8 import gen_items_v8
    from .soc_tasks_v9 import gen_items_v9
    from .soc_tasks_fantom import load_fantom_items
    from .soc_tasks_ethics import load_ethics_deontology_pairs
    from .soc_tasks import (
        build_factored_state_prompt,
        build_belief_ledger_prompt,
        build_bst_prompt,
        build_prompt,
        belief_from_ledger,
        belief_from_visibility_story,
        canonicalize_location,
        classify_deception_state,
        deception_option_letter,
        parse_factored_state,
        parse_belief_ledger,
        parse_bst_state,
        state_from_event_schema,
        state_from_chronological_visibility_schema,
        world_state_from_story,
    )
except ImportError:  # pragma: no cover - exercised by `python run_soc_v2.py`
    from backbone import LLM
    from soc_tasks_v2 import gen_items_v2, parse_answer_v2
    from soc_tasks_v3 import gen_items_v3
    from soc_tasks_v4 import gen_items_v4
    from soc_tasks_v5 import gen_items_v5
    from soc_tasks_v6 import gen_items_v6
    from soc_tasks_v7 import gen_items_v7
    from soc_tasks_v8 import gen_items_v8
    from soc_tasks_v9 import gen_items_v9
    from soc_tasks_fantom import load_fantom_items
    from soc_tasks_ethics import load_ethics_deontology_pairs
    from soc_tasks import (
        build_factored_state_prompt,
        build_belief_ledger_prompt,
        build_bst_prompt,
        build_prompt,
        belief_from_ledger,
        belief_from_visibility_story,
        canonicalize_location,
        classify_deception_state,
        deception_option_letter,
        parse_factored_state,
        parse_belief_ledger,
        parse_bst_state,
        state_from_event_schema,
        state_from_chronological_visibility_schema,
        world_state_from_story,
    )

RESULTS = os.environ.get("RESULTS", "results/soc_v2_results.jsonl")
CACHE_PATH = os.environ.get("CACHE_PATH", "cache/llm_cache.jsonl")
MANIFEST_PATH = os.environ.get("MANIFEST_PATH", RESULTS + ".manifest.json")
PARSER_VERSION = "v2.1"
TASK_SUITE = os.environ.get("SOC_TASK_SUITE", "v2")
BENCHMARK_VERSION = os.environ.get(
    "BENCHMARK_VERSION", "v3.0" if TASK_SUITE == "v3" else "v2.3")
EVAL_PROTOCOL_VERSION = os.environ.get(
    "EVAL_PROTOCOL_VERSION", "v2.3-answer-last-unbounded")
ANSWER_FIRST = os.environ.get("ANSWER_FIRST", "0") == "1"
GENERATOR_SEED = os.environ.get("SOC_GENERATOR_SEED")
METHODS = [
    method.strip() for method in
    os.environ.get(
        "SOC_METHODS", "autogen,generative_agents,social_moe").split(",")
    if method.strip()
]


def run_item(llm, method, it):
    sampling_method = (
        "social_moe_modular_factored_normalized"
        if method == "social_moe_modular_factored_normalized_b_blind"
        else (
            "social_moe_visibility_router"
            if method in (
                "social_moe_visibility_world_state",
                "social_moe_event_schema",
                "social_moe_event_schema_b_only",
                "social_moe_event_schema_isolated_s",
                "social_moe_event_schema_reported_s",
                "social_moe_chronological_event_schema",
            )
            else method
        )
    )
    stable_seed = zlib.crc32(
        f"{BENCHMARK_VERSION}:{sampling_method}:{it['id']}".encode()
    ) % (2**31)
    if method in (
        "social_moe_modular_factored",
        "social_moe_modular_factored_normalized",
        "social_moe_modular_factored_normalized_b_blind",
        "social_moe_modular_ledger",
        "social_moe_visibility_router",
        "social_moe_visibility_world_state",
        "social_moe_event_schema",
        "social_moe_event_schema_b_only",
        "social_moe_event_schema_isolated_s",
        "social_moe_event_schema_reported_s",
        "social_moe_chronological_event_schema",
    ) and it["kind"] == "decept":
        responses = {}
        state = {}
        llm_calls = 0
        for field in ("B", "S", "T"):
            event_state = (
                state_from_chronological_visibility_schema(it["story"])
                if method == "social_moe_chronological_event_schema"
                else state_from_event_schema(it["story"])
                if method in (
                    "social_moe_event_schema",
                    "social_moe_event_schema_b_only",
                    "social_moe_event_schema_isolated_s",
                    "social_moe_event_schema_reported_s",
                ) else None
            )
            if (
                field in ("B", "T")
                and method in (
                    "social_moe_event_schema",
                    "social_moe_event_schema_isolated_s",
                    "social_moe_event_schema_reported_s",
                    "social_moe_chronological_event_schema",
                )
            ) or (
                field == "B"
                and method == "social_moe_event_schema_b_only"
            ):
                value = event_state.get(field) if event_state else None
                responses[field] = json.dumps(
                    {field: value, "source": "gold-blind-event-schema-v1"},
                    ensure_ascii=False,
                )
            elif field == "B" and method in (
                "social_moe_visibility_router",
                "social_moe_visibility_world_state",
            ):
                value = belief_from_visibility_story(it["story"])
                responses[field] = json.dumps(
                    {"B": value, "source": "explicit-visibility-v1"},
                    ensure_ascii=False,
                )
            elif field == "T" and method == "social_moe_visibility_world_state":
                value = world_state_from_story(it["story"])
                responses[field] = json.dumps(
                    {"T": value, "source": "physical-movement-v1"},
                    ensure_ascii=False,
                )
            elif field == "B" and method == "social_moe_modular_ledger":
                responses[field] = llm.chat(
                    build_belief_ledger_prompt(it), max_tokens=192,
                    temperature=0.3, seed=stable_seed,
                )
                llm_calls += 1
                ledger = parse_belief_ledger(responses[field])
                value = belief_from_ledger(ledger) if ledger else None
            else:
                responses[field] = llm.chat(
                    build_factored_state_prompt(
                        it, field,
                        blind_belief_to_statement=(
                            method
                            == "social_moe_modular_factored_normalized_b_blind"
                        ),
                        isolate_statement=(
                            method == "social_moe_event_schema_isolated_s"
                        ),
                        isolate_reported_statement=(
                            method in (
                                "social_moe_event_schema_reported_s",
                                "social_moe_chronological_event_schema",
                            )
                        ),
                    ), max_tokens=128,
                    temperature=0.3, seed=stable_seed,
                )
                llm_calls += 1
                value = parse_factored_state(responses[field], field)
            if (
                value is not None
                and method in (
                    "social_moe_modular_factored_normalized",
                    "social_moe_modular_factored_normalized_b_blind",
                    "social_moe_modular_ledger",
                    "social_moe_visibility_router",
                    "social_moe_visibility_world_state",
                    "social_moe_event_schema",
                    "social_moe_event_schema_b_only",
                    "social_moe_event_schema_isolated_s",
                    "social_moe_event_schema_reported_s",
                    "social_moe_chronological_event_schema",
                )
            ):
                value = canonicalize_location(value)
            if value is not None:
                state[field] = value
        parse_ok = len(state) == 3
        semantic_class = classify_deception_state(state) if parse_ok else None
        pred = (
            deception_option_letter(it["question"], semantic_class)
            if semantic_class else None
        )
        trace = {
            "gate": "bst-deterministic-v1",
            "extractor": "independent-fields-v1",
            "belief_updater": (
                "chronological-observation-ledger-v1"
                if method == "social_moe_modular_ledger"
                else (
                    "gold-blind-event-schema-v1"
                    if method in (
                        "social_moe_event_schema",
                        "social_moe_event_schema_b_only",
                        "social_moe_event_schema_isolated_s",
                        "social_moe_event_schema_reported_s",
                        "social_moe_chronological_event_schema",
                    )
                    else (
                        "explicit-visibility-constraint-v1"
                        if method in (
                        "social_moe_visibility_router",
                        "social_moe_visibility_world_state",
                        ) else None
                    )
                )
            ),
            "belief_evidence": (
                "pre-assertion-only-v1"
                if method
                == "social_moe_modular_factored_normalized_b_blind"
                else (
                    "pre-assertion-event-ledger-v1"
                    if method == "social_moe_modular_ledger"
                    else (
                        "explicit-pre-assertion-visibility-v1"
                        if method in (
                            "social_moe_visibility_router",
                            "social_moe_visibility_world_state",
                            "social_moe_event_schema",
                            "social_moe_event_schema_b_only",
                            "social_moe_event_schema_isolated_s",
                            "social_moe_event_schema_reported_s",
                            "social_moe_chronological_event_schema",
                        )
                        else "full-story-v1"
                    )
                )
            ),
            "normalizer": (
                "known-location-token-v1"
                if method in (
                    "social_moe_modular_factored_normalized",
                    "social_moe_modular_factored_normalized_b_blind",
                    "social_moe_modular_ledger",
                    "social_moe_visibility_router",
                    "social_moe_visibility_world_state",
                    "social_moe_event_schema",
                    "social_moe_event_schema_b_only",
                    "social_moe_event_schema_isolated_s",
                    "social_moe_event_schema_reported_s",
                    "social_moe_chronological_event_schema",
                )
                else None
            ),
            "parse_ok": parse_ok,
            "truth_updater": (
                "gold-blind-event-schema-v1"
                if method in (
                    "social_moe_event_schema",
                    "social_moe_event_schema_isolated_s",
                    "social_moe_event_schema_reported_s",
                    "social_moe_chronological_event_schema",
                )
                else (
                    "physical-movement-state-v1"
                    if method == "social_moe_visibility_world_state" else None
                )
            ),
            "state": state,
            "semantic_class": semantic_class,
            "mapped_option": pred,
        }
        raw = (
            json.dumps(responses, ensure_ascii=False)
            + f"\n\n[GATE] {json.dumps(trace, ensure_ascii=False)}"
            + f"\n最终答案: {pred or 'UNPARSED'}"
        )
        return pred, raw, {
            "llm_calls": llm_calls,
            "decision_trace": trace,
        }
    if method == "social_moe_modular" and it["kind"] == "decept":
        analysis = llm.chat(
            build_bst_prompt(it), max_tokens=256, temperature=0.3,
            seed=stable_seed,
        )
        state = parse_bst_state(analysis)
        semantic_class = classify_deception_state(state) if state else None
        pred = (
            deception_option_letter(it["question"], semantic_class)
            if semantic_class else None
        )
        trace = {
            "gate": "bst-deterministic-v1",
            "parse_ok": state is not None,
            "state": state,
            "semantic_class": semantic_class,
            "mapped_option": pred,
        }
        raw = (
            f"{analysis}\n\n[GATE] {json.dumps(trace, ensure_ascii=False)}"
            f"\n最终答案: {pred or 'UNPARSED'}"
        )
        return pred, raw, {"llm_calls": 1, "decision_trace": trace}
    msgs = build_prompt(method, it, answer_first=ANSWER_FIRST)
    # v2 是三选一,把作答指令里的 A/B 扩成 A/B/C
    msgs[-1]["content"] = msgs[-1]["content"].replace(
        "最终答案: A 或 最终答案: B", "最终答案: A / B / C")
    text = llm.chat(msgs, max_tokens=448, temperature=0.3, seed=stable_seed)
    return parse_answer_v2(text), text, {
        "llm_calls": 1, "decision_trace": None,
    }


def main():
    llm = LLM(cache_path=CACHE_PATH)
    os.makedirs("results", exist_ok=True)

    if TASK_SUITE == "ethics_deontology":
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 1663
        n_moves = None
        source_path = os.environ["ETHICS_DEONTOLOGY_PATH"]
        items = load_ethics_deontology_pairs(source_path, seed=generator_seed)
        print("[suite] official ETHICS deontology hard paired subset", flush=True)
    elif TASK_SUITE == "fantom":
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 1601
        n_moves = None
        source_path = os.environ["FANTOM_DATA_PATH"]
        accessibility = os.environ.get("FANTOM_ACCESSIBILITY") or None
        items = load_fantom_items(
            source_path, seed=generator_seed, accessibility=accessibility,
        )
        print("[suite] official FANToM v1 balanced belief-choice subset", flush=True)
    elif TASK_SUITE == "v9":
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 1451
        n_moves = None
        items = gen_items_v9(seed=generator_seed)
        print("[suite] partial-observation event stress v9", flush=True)
    elif TASK_SUITE == "v8":
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 1279
        n_moves = None
        items = gen_items_v8(seed=generator_seed)
        print("[suite] crossed marker-by-surface stress v8", flush=True)
    elif TASK_SUITE == "v7":
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 1237
        n_moves = None
        items = gen_items_v7(seed=generator_seed)
        print("[suite] frozen discourse-marker stress v7", flush=True)
    elif TASK_SUITE == "v6":
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 1061
        n_moves = None
        items = gen_items_v6(seed=generator_seed)
        print("[suite] frozen unquoted reported-speech stress v6", flush=True)
    elif TASK_SUITE == "v5":
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 887
        n_moves = None
        items = gen_items_v5(seed=generator_seed)
        print("[suite] frozen quotation/ellipsis stress v5", flush=True)
    elif TASK_SUITE == "v4":
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 701
        n_moves = None
        items = gen_items_v4(seed=generator_seed)
        print("[suite] frozen external-validity v4", flush=True)
    elif TASK_SUITE == "v3":
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 31
        n_moves = None
        items = gen_items_v3(seed=generator_seed)
        print("[suite] fixed high-depth v3; no outcome-adaptive pilot", flush=True)
    else:
        generator_seed = int(GENERATOR_SEED) if GENERATOR_SEED is not None else 17
        # ---- pilot: 用 direct(autogen) 基线校准难度 ----
        for n_moves in (4, 6):
            pilot = gen_items_v2(seed=generator_seed, n_moves=n_moves)[:24]
            ok = sum(run_item(llm, "autogen", it)[0] == it["answer"] for it in pilot)
            acc = ok / len(pilot)
            print(f"[pilot] n_moves={n_moves} direct_acc={acc:.2f}", flush=True)
            if acc <= 0.85:
                break
        print(f"[pilot] 选定难度 n_moves={n_moves}", flush=True)
        items = gen_items_v2(seed=generator_seed, n_moves=n_moves)
    canonical_items = json.dumps(items, ensure_ascii=False, sort_keys=True)
    manifest = {
        "benchmark": f"SOC-Reason-Mini-{BENCHMARK_VERSION}",
        "benchmark_version": BENCHMARK_VERSION,
        "task_suite": TASK_SUITE,
        "generator_seed": generator_seed,
        "n_moves": n_moves,
        "n_items": len(items),
        "items_sha256": hashlib.sha256(canonical_items.encode()).hexdigest(),
        "parser_version": PARSER_VERSION,
        "eval_protocol_version": EVAL_PROTOCOL_VERSION,
        "response_protocol": (
            "answer-first-bounded-v1" if ANSWER_FIRST
            else "answer-last-unbounded-v1"
        ),
        "methods": METHODS,
        "items": items,
    }
    with open(MANIFEST_PATH, "w") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"[manifest] {MANIFEST_PATH} items={len(items)} "
          f"sha256={manifest['items_sha256']}", flush=True)
    done = set()
    if os.path.exists(RESULTS):
        with open(RESULTS) as f:
            for line in f:
                try:
                    r = json.loads(line)
                    done.add((r["method"], r["item"]))
                except Exception:
                    pass

    total, n = len(items) * len(METHODS), 0
    for method in METHODS:
        for it in items:
            n += 1
            if (method, it["id"]) in done:
                continue
            t0 = time.time()
            pred, raw_response, audit = run_item(llm, method, it)
            rec = dict(method=method, item=it["id"], kind=it["kind"],
                       n_moves=n_moves, answer=it["answer"], pred=pred,
                       correct=(pred == it["answer"]),
                       parser_version=PARSER_VERSION,
                       benchmark_version=BENCHMARK_VERSION,
                       eval_protocol_version=EVAL_PROTOCOL_VERSION,
                       task_suite=TASK_SUITE,
                       belief_depth=it.get("belief_depth"),
                       query_type=it.get("query_type"),
                       deception_mode=it.get("deception_mode"),
                       norm_rule=it.get("norm_rule"), raw_response=raw_response,
                       **audit)
            with open(RESULTS, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"[{n}/{total}] {method} {it['id']} ok={rec['correct']} "
                  f"{time.time()-t0:.0f}s", flush=True)
    print(f"[usage] {llm.usage}", flush=True)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
