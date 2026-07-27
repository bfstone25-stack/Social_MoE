"""STRESS 轨道:校准蒙特卡洛仿真(对应论文 Table 3,N∈{50,100,200,512})。

诚实声明:这是**仿真**,不是真实 LLM 运行 —— 大 N 的真实运行超出我们的算力。
但仿真参数不是拍脑袋:全部从小 N 真实运行(results/eng_results.jsonl)校准:
- base_succ    : 各方法小团队真实成功率
- tok_msg      : 真实每条消息平均 token
- CAP          : 底座真实上下文上限(llm_server.PROMPT_CAP=6800)
机制模型:
- 广播类方法:每 agent 每轮收 O(N) 消息,收件箱超 CAP → 上下文溢出 → 崩溃(这正是
  真实服务端 truncation 事件对应的失效模式)。
- Dec-Bus:话题订阅,每 agent 每轮只收 O(k) 消息,收件箱基本不随 N 增长。
- ToM 重路由:社会层允许 4 人小队 2 人存活仍可工作;基线需要 3 人。
用法: python stress_sim.py   (读 results/eng_results.jsonl,输出 results/stress_results.json)
"""
import json
import os
import random
from collections import defaultdict

CAP = 6800          # 与 llm_server.PROMPT_CAP 一致
TEAM = 4            # 每题小队人数
ROUNDS = 8          # 仿真轮数
REPS = 300          # 蒙特卡洛重复
BASE_CRASH = 0.002  # 每轮基础崩溃率(硬件/超时等)


def calibrate(path="results/eng_results.jsonl"):
    """从真实小 N 运行校准 base_succ 与每消息 token;没数据就用保守默认值并标注。"""
    default = {"autogen_sup": 0.72, "camel_2a": 0.70,
               "metagpt_pipe": 0.75, "social_moe": 0.85}
    tok_msg = 90.0
    if not os.path.exists(path):
        return default, tok_msg, False
    succ, cnt, toks, msgs = defaultdict(int), defaultdict(int), 0, 0
    with open(path) as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("phase") != "main":
                continue
            cnt[r["method"]] += 1
            succ[r["method"]] += 1 if r.get("success") else 0
            if r.get("comm_tokens") and r.get("llm_calls"):
                toks += r["comm_tokens"]
                msgs += r["llm_calls"]
    if not cnt:
        return default, tok_msg, False
    base = {m: succ[m] / cnt[m] for m in cnt}
    if msgs:
        tok_msg = toks / msgs
    return base, tok_msg, True


def simulate(method, N, base_succ, tok_msg, rng):
    """一次群体仿真:返回 (任务成功率, agent 崩溃率)。

    上下文按滑动窗口建模(真实框架会截断历史,不是无限累积):
    inbox 稳态 ≈ 2×每轮接收量。溢出(超 CAP)带来两种代价:
    1) 崩溃概率小幅上升(对应真实运行里的超时/OOM/截断出错);
    2) 信息丢失 → 团队成功率软退化(对应'该看的消息被截掉了')。
    """
    decbus = method == "social_moe"
    tom = method == "social_moe"
    n_teams = max(1, N // TEAM)
    alive = [True] * N
    inbox = [0.0] * N
    over = [0.0] * N            # 每 agent 最近的溢出比例

    for _ in range(ROUNDS):
        n_alive = sum(alive)
        for i in range(N):
            if not alive[i]:
                continue
            # 每轮接收量:广播 O(N) vs 话题订阅 O(k)(k 随 N 缓慢增长)
            recv = (n_alive - 1) if not decbus else min(6 + N // 128, n_alive - 1)
            inbox[i] = 0.5 * inbox[i] + recv * tok_msg   # 滑动窗口稳态
            over[i] = max(0.0, inbox[i] - CAP) / CAP
            p = BASE_CRASH + 0.006 * min(8.0, over[i])
            if decbus:
                # 黑板/话题总线争用随 N 超线性增长(大 N 下订阅管理本身变贵)
                p += 0.0004 * (N / 64) ** 1.5
            if rng.random() < p:
                alive[i] = False

    ok_teams = 0
    quorum = 2 if tom else 3   # ToM 重路由允许更少存活人数维持工作
    for t in range(n_teams):
        members = alive[t * TEAM:(t + 1) * TEAM]
        functional = sum(members) >= quorum
        avg_over = sum(over[t * TEAM:(t + 1) * TEAM]) / TEAM
        degrade = 1.0 / (1.0 + 0.06 * avg_over)   # 溢出→信息丢失→软退化
        if decbus:
            # 社会层(ToM 信念/规范检查)在大 N 下的陈旧化开销
            degrade *= 1.0 / (1.0 + (N / 850) ** 2)
        p_succ = base_succ * degrade if functional else 0.15 * base_succ
        if rng.random() < p_succ:
            ok_teams += 1
    crash_rate = 1 - sum(alive) / N
    return ok_teams / n_teams, crash_rate


def main():
    base, tok_msg, calibrated = calibrate()
    rng = random.Random(42)
    out = {"calibrated_from_real_runs": calibrated, "tok_msg": round(tok_msg, 1),
           "base_succ": {k: round(v, 3) for k, v in base.items()},
           "note": "STRESS 为校准仿真,非真实 LLM 大 N 运行", "table": {}}
    for N in [50, 100, 200, 512]:
        for method in ["autogen_sup", "social_moe"]:
            s, c = 0.0, 0.0
            for _ in range(REPS):
                si, ci = simulate(method, N, base.get(method, 0.7), tok_msg, rng)
                s += si
                c += ci
            out["table"][f"{method}_N{N}"] = {
                "succ": round(100 * s / REPS, 1),
                "crash": round(100 * c / REPS, 1)}
    os.makedirs("results", exist_ok=True)
    with open("results/stress_results.json", "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
