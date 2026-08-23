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
    from .external_tasks import EXTERNAL_TASKS, EXTERNAL_TASKS_V2, EXTERNAL_TASKS_V3, EXTERNAL_TASKS_V4, EXTERNAL_TASKS_V5, EXTERNAL_TASKS_V6
    from .methods import ABLATIONS, METHODS
except ImportError:  # pragma: no cover - exercised by `python run_eng.py`
    from backbone import LLM
    from eng_tasks import TASKS
    from external_tasks import EXTERNAL_TASKS, EXTERNAL_TASKS_V2, EXTERNAL_TASKS_V3, EXTERNAL_TASKS_V4, EXTERNAL_TASKS_V5, EXTERNAL_TASKS_V6
    from methods import ABLATIONS, METHODS

# v2: 全部可用环境变量覆盖,供缩放梯队/专家臂复用同一个 runner
#   RESULTS=results/eng_1.5b.jsonl SEEDS=1,2 python run_eng.py main robust
RESULTS = os.environ.get("RESULTS", "results/eng_results.jsonl")
CACHE_PATH = os.environ.get("CACHE_PATH", "cache/llm_cache.jsonl")
SEEDS = [int(s) for s in os.environ.get("SEEDS", "1,2,3").split(",")]
DROPOUT_RATE = 0.25
# expert 阶段:coder 挂参数隔离 LoRA 专家(llm_server 需以 ADAPTERS=... 启动)
EXPERT_ADAPTERS = {"coder_a": "expert_a", "coder_b": "expert_b"}

WORDING_STRESS_SPECS = {
    "eng01_rle": "Write rle_encode(s: str) -> str. Emit each maximal character run as the character followed by its count; aaabbc becomes a3b2c1. Empty input maps to an empty string.",
    "eng02_brackets": "Provide balanced(s: str) -> bool. Ignore non-bracket characters and accept only correctly nested and matched (), [], and {} pairs.",
    "eng03_roman": "Create roman_to_int(s: str) -> int, including the standard subtractive pairs IV, IX, XL, XC, CD, and CM.",
    "eng04_intervals": "Define merge_intervals(iv) for [start, end] pairs. Coalesce overlaps and return the result ordered by start.",
    "eng05_movavg": "Implement moving_average(nums, k). Return each width-k mean as a float rounded to two decimals; return [] when the sequence is shorter than k.",
    "eng06_csv": "Implement csv_split(line: str) -> list for one CSV row. Commas inside double-quoted fields are data, and enclosing quotes must be removed.",
    "eng07_anagram": "Build group_anagrams(words). Sort words inside each group, then sort groups by their first word; return list[list[str]].",
    "eng08_passwd": "Define validate_password(p: str) -> bool. Require length at least eight plus uppercase, lowercase, digit, and one character from !@#$%^&*.",
    "eng09_flatten": "Write flatten(d: dict) -> dict. Recursively flatten nested dictionaries and join path components with dots.",
    "eng10_base": "Implement int_to_base(n: int, b: int) -> str for nonnegative n and bases 2 through 16, using lowercase alphabetic digits.",
    "eng11_lcp": "Create longest_common_prefix(strs) -> str. Return the shared starting substring of every item, or an empty string for an empty list.",
    "eng12_duration": "Implement parse_duration(s: str) -> int. Convert an optional ordered h/m/s expression such as 1h30m15s to seconds; omitted units and empty input are allowed.",
}

NOVEL_WORDING_SPECS = {
    "eng01_rle": "Compress a text value with run-length encoding in rle_encode: replace every consecutive block by its symbol and decimal block size. Preserve block order; the zero-length case returns ''.",
    "eng02_brackets": "balanced must scan arbitrary text while considering only round, square, and curly delimiters. Return true exactly when closing delimiters match the most recent unmatched opener.",
    "eng03_roman": "roman_to_int receives a conventional Roman numeral and returns its integer value. Handle both additive notation and the six usual subtractive combinations.",
    "eng04_intervals": "merge_intervals accepts a collection of two-element closed ranges. Sort them and combine any ranges that intersect, producing ascending disjoint ranges.",
    "eng05_movavg": "moving_average should slide a window of size k across nums and emit two-decimal floating means. No complete window means an empty result.",
    "eng06_csv": "csv_split parses one comma-separated record. A field surrounded by double quotes may contain commas; output field values without those surrounding quotes.",
    "eng07_anagram": "group_anagrams partitions the input strings by character multiset. Canonically order members within each partition and order partitions using their first member.",
    "eng08_passwd": "validate_password accepts only strings of eight or more characters containing at least one uppercase letter, lowercase letter, decimal digit, and symbol drawn from !@#$%^&*.",
    "eng09_flatten": "flatten converts a nested dictionary into a single-level mapping. Recursively concatenate ancestor keys and leaf keys with '.' separators.",
    "eng10_base": "int_to_base renders a nonnegative integer in radix b, where 2 <= b <= 16. Digits above nine use lowercase a through f.",
    "eng11_lcp": "longest_common_prefix finds the maximal prefix shared by every string. An empty collection has prefix ''.",
    "eng12_duration": "parse_duration reads a possibly empty duration made from optional hour, minute, and second quantities in h-m-s order, then returns total seconds.",
}


def wording_stress_tasks():
    tasks = []
    for task in TASKS:
        clone = dict(task)
        clone["spec"] = WORDING_STRESS_SPECS[task["id"]]
        clone["id"] = task["id"] + "_wording"
        tasks.append(clone)
    return tasks


def novel_wording_tasks():
    tasks = []
    for task in TASKS:
        clone = dict(task)
        clone["spec"] = NOVEL_WORDING_SPECS[task["id"]]
        clone["id"] = task["id"] + "_novel_wording"
        tasks.append(clone)
    return tasks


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
        # v2+: 确定性掉线(第2轮必掉一次,全方法同刀口),按全部冻结种子
        # 配对比较。单种子可由调用方显式设置 SEEDS=1 保持兼容。
        for m in ["social_moe", "autogen_sup", "metagpt_pipe", "camel_2a"]:
            for t in TASKS:
                for s in SEEDS:
                    eps.append((phase, m, METHODS[m], None, t, s, -1))
    elif phase == "recovery_strict":
        # 每个 episode 都在首轮真正的代码实现角色处注入一次掉线，避免
        # 简单任务在第 2 轮故障发生前结束造成的幸存者偏差。
        for m in ["social_moe", "autogen_sup", "metagpt_pipe", "camel_2a"]:
            for t in TASKS:
                for s in SEEDS:
                    eps.append((phase, m, METHODS[m], None, t, s, -2))
    elif phase == "recovery_strict_wo_tom":
        # 与 recovery_strict 的 Social-MoE 满配臂保持容量、任务和掉线点
        # 一致，只关闭 ToM 信念更新/重路由，用于配对机制归因。
        for t in TASKS:
            for s in SEEDS:
                eps.append((
                    phase, "social_moe_wo_tom", METHODS["social_moe"],
                    {"tom": False}, t, s, -2,
                ))
    elif phase == "recovery_strict_tom_replication":
        # 新冻结种子上的同容量配对复验；调用方不得复用发现集 seeds 5/6。
        for name, flags in (
                ("social_moe_full", None),
                ("social_moe_wo_tom", {"tom": False})):
            for t in TASKS:
                for s in SEEDS:
                    eps.append((
                        phase, name, METHODS["social_moe"], flags, t, s, -2,
                    ))
    elif phase == "recovery_persistent":
        # 持久单专家故障：比较信念驱动重路由、无重路由、静态切换。
        for name, flags in (
                ("social_moe_tom", None),
                ("social_moe_wo_tom", {"tom": False}),
                ("social_moe_static_failover",
                 {"tom": False, "static_failover": True})):
            for t in TASKS:
                for s in SEEDS:
                    eps.append((
                        phase, name, METHODS["social_moe"], flags, t, s, -3,
                    ))
    elif phase == "recovery_persistent_wording":
        for name, flags in (
                ("social_moe_tom", None),
                ("social_moe_wo_tom", {"tom": False}),
                ("social_moe_static_failover",
                 {"tom": False, "static_failover": True})):
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((
                        phase, name, METHODS["social_moe"], flags, t, s, -3,
                    ))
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
    elif phase == "expert_wording":
        cfgs = {
            "expert_full": {"adapters": EXPERT_ADAPTERS},
            "expert_wo_tom": {"adapters": EXPERT_ADAPTERS, "tom": False},
            "expert_wo_rmoe": {
                "adapters": EXPERT_ADAPTERS, "rmoe": False,
                "adapter_policy": "random",
            },
        }
        for name, flags in cfgs.items():
            for t in wording_stress_tasks():
                for s in SEEDS[:2]:
                    eps.append((
                        phase, name, METHODS["social_moe"], flags, t, s, 0.0,
                    ))
    elif phase == "expert_routing_control":
        # Pure adapter-routing controls: personas, ToM, Dec-Bus, CNG, and
        # adapter capacity are identical; only adapter assignment changes.
        cfgs = {
            "expert_routed": {"adapters": EXPERT_ADAPTERS},
            "expert_random_adapter": {
                "adapters": EXPERT_ADAPTERS, "adapter_policy": "random"},
            "expert_swapped_adapter": {
                "adapters": EXPERT_ADAPTERS, "adapter_policy": "swapped"},
        }
        for name, flags in cfgs.items():
            for t in wording_stress_tasks():
                for s in SEEDS[:2]:
                    eps.append((
                        phase, name, METHODS["social_moe"], flags, t, s, 0.0,
                    ))
    elif phase == "decbus_wording":
        # Same bare backbone and mechanisms; only topic/blackboard transport
        # versus broadcast transcript differs.
        for name, flags in (
                ("social_moe_decbus", None),
                ("social_moe_broadcast", {"decbus": False})):
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((
                        phase, name, METHODS["social_moe"], flags, t, s, 0.0,
                    ))
    elif phase == "decbus_failure_stress":
        # Frozen transport comparison under persistent loss of the initially
        # selected implementation expert.  ToM/failover is identical in arms.
        for name, flags in (
                ("social_moe_decbus", None),
                ("social_moe_broadcast", {"decbus": False})):
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((
                        phase, name, METHODS["social_moe"], flags, t, s, -3.0,
                    ))
    elif phase == "camel_external_stress":
        # Consumer-scale external baseline: unchanged full Social-MoE versus
        # CAMEL under new wording and persistent implementation-role failure.
        for name in ("social_moe", "camel_2a"):
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((
                        phase, name, METHODS[name], None, t, s, -3.0,
                    ))
    elif phase == "camel_external_clean":
        # Clean external-validity control for the failure-stress comparison.
        for name in ("social_moe", "camel_2a"):
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((
                        phase, name, METHODS[name], None, t, s, 0.0,
                    ))
    elif phase == "tom_clean_control":
        # Diagnose clean-condition over-routing: keep all mechanisms and
        # capacity fixed, changing only ToM belief updates/coder switching.
        for name, flags in (
                ("social_moe_tom", None),
                ("social_moe_wo_tom", {"tom": False})):
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((
                        phase, name, METHODS["social_moe"], flags, t, s, 0.0,
                    ))
    elif phase == "rmoe_persona_clean_control":
        # Pure role-persona control on the bare backbone; no adapters are
        # attached, so only specialized versus generic role prompts differ.
        for name, flags in (
                ("social_moe_personas", None),
                ("social_moe_generic", {"rmoe": False})):
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((
                        phase, name, METHODS["social_moe"], flags, t, s, 0.0,
                    ))
    elif phase == "persona_camel_frozen":
        # Frozen replication of the persona control plus CAMEL external anchor.
        configs = (
            ("social_moe_personas", METHODS["social_moe"], None),
            ("social_moe_generic", METHODS["social_moe"], {"rmoe": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, 0.0))
    elif phase == "generic_camel_transient_stress":
        # Frozen crossover test after clean parity: compare generic-persona
        # Social-MoE with CAMEL when the first implementation actor fails once.
        # This is milder than persistent-role loss and tests recovery without
        # making clean generation quality irrelevant.
        configs = (
            ("social_moe_generic", METHODS["social_moe"], {"rmoe": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, -2.0))
    elif phase == "generic_camel_clean_replication":
        # Independent clean replication of the parity observed on seeds 23/24.
        configs = (
            ("social_moe_generic", METHODS["social_moe"], {"rmoe": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, 0.0))
    elif phase == "generic_tom_clean_control":
        # After generic personas reached near-parity with CAMEL, isolate whether
        # clean-condition ToM updates justify their communication overhead.
        configs = (
            ("social_moe_generic_tom", {"rmoe": False}),
            ("social_moe_generic_no_tom", {"rmoe": False, "tom": False}),
        )
        for name, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, 0.0))
    elif phase == "generic_planner_clean_control":
        # Pure communication-cost control: retain generic personas, Dec-Bus,
        # ToM, critic and CNG; remove only the up-front planner generation.
        configs = (
            ("social_moe_generic_planner", {"rmoe": False}),
            ("social_moe_generic_no_planner", {"rmoe": False, "planner": False}),
        )
        for name, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, 0.0))
    elif phase == "planner_camel_frozen":
        # Frozen replication of planner removal, with CAMEL as an external
        # quality/communication anchor on the same unseen seeds.
        configs = (
            ("social_moe_generic_planner", METHODS["social_moe"], {"rmoe": False}),
            ("social_moe_generic_no_planner", METHODS["social_moe"], {"rmoe": False, "planner": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, 0.0))
    elif phase == "no_planner_critic_clean_control":
        # With planner removal frozen as a communication win, isolate whether
        # failure-only critic calls add enough repair value to justify cost.
        configs = (
            ("social_moe_no_planner_critic", {"rmoe": False, "planner": False}),
            ("social_moe_no_planner_no_critic", {"rmoe": False, "planner": False, "critic": False}),
        )
        for name, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, 0.0))
    elif phase == "critic_camel_frozen":
        # Frozen replication of critic removal with CAMEL as external anchor.
        configs = (
            ("social_moe_no_planner_critic", METHODS["social_moe"], {"rmoe": False, "planner": False}),
            ("social_moe_no_planner_no_critic", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, 0.0))
    elif phase == "no_planner_critic_failure_stress":
        # Crossover stress: critic removal saves clean-condition communication,
        # but may become harmful when persistent role loss forces repairs.
        configs = (
            ("social_moe_no_planner_critic", {"rmoe": False, "planner": False}),
            ("social_moe_no_planner_no_critic", {"rmoe": False, "planner": False, "critic": False}),
        )
        for name, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, -3.0))
    elif phase == "optimized_camel_failure_stress":
        # External stress gate for the clean-cost-optimized Social-MoE arm.
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, -3.0))
    elif phase == "optimized_camel_transient_stress":
        # Intermediate-severity external gate: one implementation-actor loss,
        # using the clean-cost-optimized Social-MoE configuration.
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in wording_stress_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, -2.0))
    elif phase == "optimized_camel_novel_wording_transient":
        # External wording-validity gate: unseen paraphrases and unseen seeds,
        # with the same single implementation-actor loss preregistered above.
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in novel_wording_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, -2.0))
    elif phase == "optimized_camel_novel_wording_clean":
        # Paired clean control for the novel-wording transient-failure gate.
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in novel_wording_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, 0.0))
    elif phase == "optimized_camel_novel_wording_dropout":
        # Stochastic stress distinct from deterministic actor loss: each role
        # can be unavailable per round at the frozen 25% dropout rate.
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in novel_wording_tasks():
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, DROPOUT_RATE))
    elif phase == "optimized_camel_external_clean":
        # Pre-registered distribution shift: new APIs and hidden edge cases,
        # evaluated clean before any failure-stress follow-up.
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in EXTERNAL_TASKS:
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, 0.0))
    elif phase == "optimized_camel_external_dropout":
        # Success successor for the external clean gate: same frozen new-task
        # distribution under independently sampled 25% role dropout.
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in EXTERNAL_TASKS:
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, DROPOUT_RATE))
    elif phase == "optimized_external_dropout_tom_ablation":
        # Mechanism successor: isolate ToM/rerouting inside the optimized
        # configuration on the frozen external distribution and stress rate.
        configs = (
            ("social_moe_optimized_tom", {"rmoe": False, "planner": False, "critic": False}),
            ("social_moe_optimized_no_tom", {"rmoe": False, "planner": False, "critic": False, "tom": False}),
        )
        for name, flags in configs:
            for t in EXTERNAL_TASKS:
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, DROPOUT_RATE))
    elif phase == "optimized_external_persistent_reroute_ablation":
        # Negative-successor for the stochastic-dropout no-op: persistent
        # actor loss can accumulate evidence, separating belief rerouting from
        # no rerouting and a fixed failover rule on the external tasks.
        configs = (
            ("social_moe_optimized_tom", {"rmoe": False, "planner": False, "critic": False}),
            ("social_moe_optimized_no_tom", {"rmoe": False, "planner": False, "critic": False, "tom": False}),
            ("social_moe_optimized_static", {"rmoe": False, "planner": False, "critic": False, "tom": False, "static_failover": True}),
        )
        for name, flags in configs:
            for t in EXTERNAL_TASKS:
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, -3.0))
    elif phase == "optimized_camel_external_persistent":
        # External baseline anchor for the replicated persistent-failure
        # mechanism result; same frozen tasks and failure schedule.
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in EXTERNAL_TASKS:
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, -3.0))
    elif phase == "optimized_camel_external_transient":
        # Severity-curve successor: one transient actor loss on the same
        # frozen external distribution, between clean/dropout and persistent.
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in EXTERNAL_TASKS:
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, -2.0))
    elif phase == "optimized_camel_external_v2_clean":
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in EXTERNAL_TASKS_V2:
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, 0.0))
    elif phase == "optimized_camel_external_v2_transient":
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in EXTERNAL_TASKS_V2:
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, -2.0))
    elif phase == "optimized_camel_external_v2_persistent":
        configs = (
            ("social_moe_optimized", METHODS["social_moe"], {"rmoe": False, "planner": False, "critic": False}),
            ("camel_2a", METHODS["camel_2a"], None),
        )
        for name, method, flags in configs:
            for t in EXTERNAL_TASKS_V2:
                for s in SEEDS:
                    eps.append((phase, name, method, flags, t, s, -3.0))
    elif phase == "optimized_external_v2_persistent_reroute_ablation":
        # Cross-distribution mechanism gate after the V2 persistent-failure
        # Social-MoE/CAMEL advantage replicated: isolate belief rerouting from
        # no rerouting and a fixed failover rule without changing tasks.
        configs = (
            ("social_moe_optimized_tom", {"rmoe": False, "planner": False, "critic": False}),
            ("social_moe_optimized_no_tom", {"rmoe": False, "planner": False, "critic": False, "tom": False}),
            ("social_moe_optimized_static", {"rmoe": False, "planner": False, "critic": False, "tom": False, "static_failover": True}),
        )
        for name, flags in configs:
            for t in EXTERNAL_TASKS_V2:
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, -3.0))
    elif phase == "optimized_external_v3_gold_blind_router":
        configs = (
            ("social_moe_optimized_tom", {"rmoe": False, "planner": False, "critic": False}),
            ("social_moe_optimized_no_tom", {"rmoe": False, "planner": False, "critic": False, "tom": False}),
            ("social_moe_optimized_fixed", {"rmoe": False, "planner": False, "critic": False, "tom": False, "gold_blind_fixed": True}),
        )
        for name, flags in configs:
            for t in EXTERNAL_TASKS_V3:
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, -4.0))
    elif phase == "optimized_external_v4_transition_router":
        configs = (
            ("social_moe_optimized_tom", {"rmoe": False, "planner": False, "critic": False}),
            ("social_moe_optimized_no_tom", {"rmoe": False, "planner": False, "critic": False, "tom": False}),
            ("social_moe_optimized_fixed", {"rmoe": False, "planner": False, "critic": False, "tom": False, "gold_blind_fixed": True}),
        )
        for name, flags in configs:
            for t in EXTERNAL_TASKS_V4:
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, -4.0))
    elif phase == "optimized_external_v5_guarded_transition_router":
        configs = (
            ("social_moe_optimized_tom", {"rmoe": False, "planner": False, "critic": False}),
            ("social_moe_optimized_no_tom", {"rmoe": False, "planner": False, "critic": False, "tom": False}),
            ("social_moe_optimized_fixed", {"rmoe": False, "planner": False, "critic": False, "tom": False, "gold_blind_fixed": True}),
        )
        for name, flags in configs:
            for t in EXTERNAL_TASKS_V5:
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, -4.0))
    elif phase == "optimized_external_v6_event_structure_router":
        configs = (
            ("social_moe_optimized_tom", {"rmoe": False, "planner": False, "critic": False}),
            ("social_moe_optimized_no_tom", {"rmoe": False, "planner": False, "critic": False, "tom": False}),
            ("social_moe_optimized_fixed", {"rmoe": False, "planner": False, "critic": False, "tom": False, "gold_blind_fixed": True}),
        )
        for name, flags in configs:
            for t in EXTERNAL_TASKS_V6:
                for s in SEEDS:
                    eps.append((phase, name, METHODS["social_moe"], flags, t, s, -4.0))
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
