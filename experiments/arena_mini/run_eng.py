"""ENG-Auto-Mini 主运行器(断点可续)。

阶段按优先级排:main(Table1) → ablation(Table4) → robust(Table1 Rob 列+恢复时间)。
每个 episode 一行 JSONL;重启自动跳过已完成的,夜里挂机安全。

用法:
  python run_eng.py             # 依次跑全部三个阶段
  python run_eng.py main        # 只跑主表
"""
import json
import os
import sys
import time

try:  # Package import for analysis/CI; direct-script fallback for GPU runs.
    from .backbone import LLM
    from .eng_tasks import TASKS
    from .methods import ABLATIONS, METHODS
except ImportError:  # pragma: no cover - exercised by `python run_eng.py`
    from backbone import LLM
    from eng_tasks import TASKS
    from methods import ABLATIONS, METHODS

# v2: 全部可用环境变量覆盖,供缩放梯队/专家臂复用同一个 runner
#   RESULTS=results/eng_1.5b.jsonl SEEDS=1,2 python run_eng.py main robust
RESULTS = os.environ.get("RESULTS", "results/eng_results.jsonl")
CACHE_PATH = os.environ.get("CACHE_PATH", "cache/llm_cache.jsonl")
SEEDS = [int(s) for s in os.environ.get("SEEDS", "1,2,3").split(",")]
DROPOUT_RATE = 0.25
# expert 阶段:coder 挂参数隔离 LoRA 专家(llm_server 需以 ADAPTERS=... 启动)
EXPERT_ADAPTERS = {"coder_a": "expert_a", "coder_b": "expert_b"}


def load_done():
    done = set()
    if os.path.exists(RESULTS):
        with open(RESULTS) as f:
            for line in f:
                try:
                    r = json.loads(line)
                    # Transport/model failures are not observations.  Keep
                    # their JSONL line for audit, but retry the same episode
                    # on the next bounded GPU lease rather than silently
                    # dropping it from the denominator.
                    if "error" not in r:
                        done.add((r["phase"], r["method"], r["task"], r["seed"]))
                except Exception:
                    pass
    return done


def episodes(phase):
    """生成 (phase, method名, 方法函数, flags, task, seed, dropout) 列表。"""
    eps = []
    if phase == "main":
        for m in ["social_moe", "autogen_sup", "metagpt_pipe", "camel_2a"]:
            for t in TASKS:
                for s in SEEDS:
                    eps.append((phase, m, METHODS[m], None, t, s, 0.0))
    elif phase == "ablation":
        for name, flags in ABLATIONS.items():
            for t in TASKS:
                eps.append((phase, name, METHODS["social_moe"], flags, t, SEEDS[0], 0.0))
    elif phase == "robust":
        for m in ["social_moe", "autogen_sup", "metagpt_pipe", "camel_2a"]:
            for t in TASKS:
                eps.append((phase, m, METHODS[m], None, t, SEEDS[0], DROPOUT_RATE))
    elif phase == "recovery":
        # v2: 确定性掉线(第2轮必掉一次,全方法同刀口),恢复速度可配对比较
        for m in ["social_moe", "autogen_sup", "metagpt_pipe", "camel_2a"]:
            for t in TASKS:
                eps.append((phase, m, METHODS[m], None, t, SEEDS[0], -1))
    elif phase == "expert":
        # v2: 参数隔离专家臂(exp024/025 路线)。对照三配置:
        #   expert_full   = 完整 social_moe + LoRA 专家
        #   expert_wo_tom = 挂专家但关 ToM(假设:真隔离下关 ToM 应当掉分)
        #   expert_wo_rmoe= 挂专家但关 R-MoE 门控
        cfgs = {
            "expert_full": {"adapters": EXPERT_ADAPTERS},
            "expert_wo_tom": {"adapters": EXPERT_ADAPTERS, "tom": False},
            "expert_wo_rmoe": {
                "adapters": EXPERT_ADAPTERS, "rmoe": False,
                "adapter_policy": "random",
            },
        }
        for name, flags in cfgs.items():
            for t in TASKS:
                for s in SEEDS[:2]:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, 0.0))
    elif phase == "expert_tom_confirm":
        # Pre-registered v7 mechanism arm: same adapters/capacity as v6 full,
        # but require two visible failures from the same expert before reroute.
        flags = {
            "adapters": EXPERT_ADAPTERS,
            "tom_reroute_policy": "confirmed_failure",
        }
        for t in TASKS:
            for s in SEEDS[:2]:
                eps.append((
                    phase, "expert_tom_confirmed", METHODS["social_moe"],
                    flags, t, s, 0.0,
                ))
    return eps


def main():
    phases = sys.argv[1:] or ["main", "ablation", "robust"]
    llm = LLM(cache_path=CACHE_PATH)
    done = load_done()
    os.makedirs("results", exist_ok=True)

    for phase in phases:
        eps = episodes(phase)
        print(f"=== phase {phase}: {len(eps)} episodes "
              f"(已完成 {sum(1 for e in eps if (phase, e[1], e[4]['id'], e[5]) in done)}) ===",
              flush=True)
        for i, (ph, mname, fn, flags, task, seed, dr) in enumerate(eps):
            key = (ph, mname, task["id"], seed)
            if key in done:
                continue
            t0 = time.time()
            try:
                res = fn(task, seed, llm, dropout_rate=dr, flags=flags)
            except Exception as e:
                res = dict(success=False, error=str(e)[:300], retryable=True)
            rec = dict(phase=ph, method=mname, task=task["id"], seed=seed,
                       dropout=dr, flags=flags or {}, **res)
            with open(RESULTS, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"[{ph} {i+1}/{len(eps)}] {mname} {task['id']} seed{seed} "
                  f"succ={rec.get('success')} rounds={rec.get('rounds')} "
                  f"comm={rec.get('comm_tokens')} {time.time()-t0:.0f}s", flush=True)
        print(f"[usage] {llm.usage}", flush=True)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
