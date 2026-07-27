"""SOC-Reason v2 运行器:先 pilot 自校准难度,再全量跑。

v1 教训:题太易,三方法全 100%,失去区分度。
v2 流程:24 题 pilot 用 direct 基线测难度 → 若 acc>0.85 升到 6 步移动的更难档 →
全量 100 题 × 3 方法。断点续跑同 v1。
"""
import json
import os
import time
import zlib

from backbone import LLM
from soc_tasks_v2 import gen_items_v2, parse_answer_v2
from soc_tasks import build_prompt   # 三种脚手架沿用 v1(机制不变,题变难)

RESULTS = "results/soc_v2_results.jsonl"
METHODS = ["autogen", "generative_agents", "social_moe"]


def run_item(llm, method, it):
    stable_seed = zlib.crc32(f"v2:{method}:{it['id']}".encode()) % (2**31)
    msgs = build_prompt(method, it)
    # v2 是三选一,把作答指令里的 A/B 扩成 A/B/C
    msgs[-1]["content"] = msgs[-1]["content"].replace(
        "最终答案: A 或 最终答案: B", "最终答案: A / B / C")
    text = llm.chat(msgs, max_tokens=448, temperature=0.3, seed=stable_seed)
    return parse_answer_v2(text)


def main():
    llm = LLM()
    os.makedirs("results", exist_ok=True)

    # ---- pilot: 用 direct(autogen) 基线校准难度 ----
    for n_moves in (4, 6):
        pilot = gen_items_v2(seed=17, n_moves=n_moves)[:24]
        ok = sum(run_item(llm, "autogen", it) == it["answer"] for it in pilot)
        acc = ok / len(pilot)
        print(f"[pilot] n_moves={n_moves} direct_acc={acc:.2f}", flush=True)
        if acc <= 0.85:
            break
    print(f"[pilot] 选定难度 n_moves={n_moves}", flush=True)

    items = gen_items_v2(seed=17, n_moves=n_moves)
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
            pred = run_item(llm, method, it)
            rec = dict(method=method, item=it["id"], kind=it["kind"],
                       n_moves=n_moves, answer=it["answer"], pred=pred,
                       correct=(pred == it["answer"]))
            with open(RESULTS, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"[{n}/{total}] {method} {it['id']} ok={rec['correct']} "
                  f"{time.time()-t0:.0f}s", flush=True)
    print(f"[usage] {llm.usage}", flush=True)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
