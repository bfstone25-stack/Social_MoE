"""SOC-Reason v2 运行器:先 pilot 自校准难度,再全量跑。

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
    from .soc_tasks import build_prompt
except ImportError:  # pragma: no cover - exercised by `python run_soc_v2.py`
    from backbone import LLM
    from soc_tasks_v2 import gen_items_v2, parse_answer_v2
    from soc_tasks import build_prompt

RESULTS = os.environ.get("RESULTS", "results/soc_v2_results.jsonl")
CACHE_PATH = os.environ.get("CACHE_PATH", "cache/llm_cache.jsonl")
MANIFEST_PATH = os.environ.get("MANIFEST_PATH", RESULTS + ".manifest.json")
PARSER_VERSION = "v2.1"
BENCHMARK_VERSION = "v2.3"
EVAL_PROTOCOL_VERSION = os.environ.get(
    "EVAL_PROTOCOL_VERSION", "v2.3-answer-last-unbounded")
ANSWER_FIRST = os.environ.get("ANSWER_FIRST", "0") == "1"
METHODS = ["autogen", "generative_agents", "social_moe"]


def run_item(llm, method, it):
    stable_seed = zlib.crc32(f"{BENCHMARK_VERSION}:{method}:{it['id']}".encode()) % (2**31)
    msgs = build_prompt(method, it, answer_first=ANSWER_FIRST)
    # v2 是三选一,把作答指令里的 A/B 扩成 A/B/C
    msgs[-1]["content"] = msgs[-1]["content"].replace(
        "最终答案: A 或 最终答案: B", "最终答案: A / B / C")
    text = llm.chat(msgs, max_tokens=448, temperature=0.3, seed=stable_seed)
    return parse_answer_v2(text), text


def main():
    llm = LLM(cache_path=CACHE_PATH)
    os.makedirs("results", exist_ok=True)

    # ---- pilot: 用 direct(autogen) 基线校准难度 ----
    for n_moves in (4, 6):
        pilot = gen_items_v2(seed=17, n_moves=n_moves)[:24]
        ok = sum(run_item(llm, "autogen", it)[0] == it["answer"] for it in pilot)
        acc = ok / len(pilot)
        print(f"[pilot] n_moves={n_moves} direct_acc={acc:.2f}", flush=True)
        if acc <= 0.85:
            break
    print(f"[pilot] 选定难度 n_moves={n_moves}", flush=True)

    items = gen_items_v2(seed=17, n_moves=n_moves)
    canonical_items = json.dumps(items, ensure_ascii=False, sort_keys=True)
    manifest = {
        "benchmark": f"SOC-Reason-Mini-{BENCHMARK_VERSION}",
        "benchmark_version": BENCHMARK_VERSION,
        "generator_seed": 17,
        "n_moves": n_moves,
        "n_items": len(items),
        "items_sha256": hashlib.sha256(canonical_items.encode()).hexdigest(),
        "parser_version": PARSER_VERSION,
        "eval_protocol_version": EVAL_PROTOCOL_VERSION,
        "response_protocol": (
            "answer-first-bounded-v1" if ANSWER_FIRST
            else "answer-last-unbounded-v1"
        ),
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
            pred, raw_response = run_item(llm, method, it)
            rec = dict(method=method, item=it["id"], kind=it["kind"],
                       n_moves=n_moves, answer=it["answer"], pred=pred,
                       correct=(pred == it["answer"]),
                       parser_version=PARSER_VERSION,
                       benchmark_version=BENCHMARK_VERSION,
                       eval_protocol_version=EVAL_PROTOCOL_VERSION,
                       norm_rule=it.get("norm_rule"), raw_response=raw_response)
            with open(RESULTS, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"[{n}/{total}] {method} {it['id']} ok={rec['correct']} "
                  f"{time.time()-t0:.0f}s", flush=True)
    print(f"[usage] {llm.usage}", flush=True)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
