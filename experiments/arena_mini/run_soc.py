"""SOC-Reason-Mini 运行器(单次调用问答,便宜,约 95 题 × 3 方法)。"""
import json
import os
import time
import zlib

from backbone import LLM
from soc_tasks import build_prompt, gen_items, parse_answer

RESULTS = "results/soc_results.jsonl"
METHODS = ["autogen", "generative_agents", "social_moe"]


def main():
    llm = LLM()
    items = gen_items()
    os.makedirs("results", exist_ok=True)
    done = set()
    if os.path.exists(RESULTS):
        with open(RESULTS) as f:
            for line in f:
                try:
                    r = json.loads(line)
                    done.add((r["method"], r["item"]))
                except Exception:
                    pass

    total = len(items) * len(METHODS)
    n = 0
    for method in METHODS:
        for it in items:
            n += 1
            if (method, it["id"]) in done:
                continue
            t0 = time.time()
            # 注意:不能用内建 hash()——它每次进程重启会加盐,断点续跑时缓存会全失效
            stable_seed = zlib.crc32(f"{method}:{it['id']}".encode()) % (2**31)
            text = llm.chat(build_prompt(method, it), max_tokens=384,
                            temperature=0.3, seed=stable_seed)
            pred = parse_answer(text)
            rec = dict(method=method, item=it["id"], kind=it["kind"],
                       answer=it["answer"], pred=pred,
                       correct=(pred == it["answer"]))
            with open(RESULTS, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"[{n}/{total}] {method} {it['id']} pred={pred} "
                  f"ok={rec['correct']} {time.time()-t0:.0f}s", flush=True)
    print(f"[usage] {llm.usage}", flush=True)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
