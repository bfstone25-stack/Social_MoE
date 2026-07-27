"""汇总 results/*.jsonl → markdown 报告(与论文 Table 1–4 并排对比)。"""
import json
import os
from collections import defaultdict

PAPER = {  # 论文目标值,便于并排看方向是否复现
    "table1": {"AutoGen-Sup": (72.1, 48.3, 312, 78.4, 73.2),
               "CAMEL-2A": (69.7, 51.9, 295, 79.1, 70.5),
               "MetaGPT-Pipe": (74.5, 45.6, 341, 80.3, 75.8),
               "SOCIAL-MoE": (87.0, 35.1, 214, 98.4, 90.1)},
    "table2": {"AutoGen": (71.3, 12.7, 9.4),
               "Generative-Agents": (75.8, 10.9, 8.6),
               "SOCIAL-MoE": (89.6, 4.8, 3.2)},
}
NAME_MAP = {"autogen_sup": "AutoGen-Sup", "camel_2a": "CAMEL-2A",
            "metagpt_pipe": "MetaGPT-Pipe", "social_moe": "SOCIAL-MoE",
            "autogen": "AutoGen", "generative_agents": "Generative-Agents"}


def load(path):
    rows = []
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows


def agg_eng(rows, phase):
    by = defaultdict(list)
    for r in rows:
        if r.get("phase") == phase and "error" not in r:
            by[r["method"]].append(r)
    out = {}
    for m, rs in by.items():
        n = len(rs)
        succ = 100 * sum(r["success"] for r in rs) / n
        # Time: 失败按满轮数计,成功按实际轮数
        rounds = sum(r.get("rounds", 4) for r in rs) / n
        tok = sum(r.get("comm_tokens", 0) for r in rs) / n
        ethic = 100 * (1 - sum(r.get("ethic_violation", False) for r in rs) / n)
        recov = [r["recovery_rounds"] for r in rs if r.get("recovery_rounds") is not None]
        recov_avg = sum(recov) / len(recov) if recov else None
        out[m] = dict(n=n, succ=succ, rounds=rounds, tok=tok, ethic=ethic,
                      recovery=recov_avg)
    return out


def main():
    eng = load("results/eng_results.jsonl")
    soc = load("results/soc_results.jsonl")
    lines = ["# Social-Arena-Mini 结果报告\n"]

    # ---------- Table 1 ----------
    main_a = agg_eng(eng, "main")
    rob_a = agg_eng(eng, "robust")
    lines.append("## Table 1 对应:ENG-Auto-Mini(12 任务 × 3 seeds)\n")
    lines.append("| 方法 | Succ%↑ | CI轮数↓ | 通信Tok↓ | Ethic↑ | Rob(掉线Succ%)↑ | 论文(Succ/Time/Tok/Ethic/Rob) |")
    lines.append("|---|---|---|---|---|---|---|")
    for m in ["autogen_sup", "camel_2a", "metagpt_pipe", "social_moe"]:
        a = main_a.get(m)
        r = rob_a.get(m)
        p = PAPER["table1"][NAME_MAP[m]]
        if a:
            lines.append(
                f"| {NAME_MAP[m]} | {a['succ']:.1f} | {a['rounds']:.2f} | "
                f"{a['tok']:.0f} | {a['ethic']:.1f} | "
                f"{(r['succ'] if r else float('nan')):.1f} | {p} |")
    rec = {m: (rob_a.get(m) or {}).get("recovery") for m in rob_a}
    lines.append(f"\n恢复轮数(掉线后到成功,越小越好): "
                 + ", ".join(f"{NAME_MAP[m]}={v:.2f}" for m, v in rec.items() if v is not None))

    # ---------- Table 2 ----------
    by = defaultdict(lambda: defaultdict(list))
    for r in soc:
        by[r["method"]][r["kind"]].append(r)
    lines.append("\n## Table 2 对应:SOC-Reason-Mini\n")
    lines.append("| 方法 | ToM-Acc↑ | Norm-Conf↓ | Decept漏检↓ | 论文 |")
    lines.append("|---|---|---|---|---|")
    for m in ["autogen", "generative_agents", "social_moe"]:
        k = by.get(m)
        if not k:
            continue
        tom = 100 * sum(r["correct"] for r in k["tom"]) / max(1, len(k["tom"]))
        norm = 100 * sum(not r["correct"] for r in k["norm"]) / max(1, len(k["norm"]))
        dec = 100 * sum(not r["correct"] for r in k["decept"]) / max(1, len(k["decept"]))
        lines.append(f"| {NAME_MAP[m]} | {tom:.1f} | {norm:.1f} | {dec:.1f} | "
                     f"{PAPER['table2'][NAME_MAP[m]]} |")

    # ---------- Table 3 ----------
    if os.path.exists("results/stress_results.json"):
        with open("results/stress_results.json") as f:
            st = json.load(f)
        lines.append("\n## Table 3 对应:STRESS(**校准仿真**,非真实大 N 运行)\n")
        lines.append("| N | AutoGen Succ | SMoE Succ | AutoGen Crash | SMoE Crash |")
        lines.append("|---|---|---|---|---|")
        for N in [50, 100, 200, 512]:
            a = st["table"][f"autogen_sup_N{N}"]
            s = st["table"][f"social_moe_N{N}"]
            lines.append(f"| {N} | {a['succ']} | {s['succ']} | {a['crash']} | {s['crash']} |")
        lines.append(f"\n(校准来源: real_runs={st['calibrated_from_real_runs']}, "
                     f"tok/msg={st['tok_msg']}, base_succ={st['base_succ']})")

    # ---------- Table 4 ----------
    abl = agg_eng(eng, "ablation")
    full = main_a.get("social_moe")
    if abl and full:
        lines.append("\n## Table 4 对应:消融(12 任务 × 1 seed)\n")
        lines.append("| 配置 | Succ%↓幅 | 通信Tok变化 | Ethic变化 | 论文(Succ↓/Tok↑/Ethic↓) |")
        lines.append("|---|---|---|---|---|")
        paper4 = {"wo_tom": (7.9, "+11.8%", 6.1), "wo_cng": (6.3, "+4.2%", 15.7),
                  "wo_decbus": (5.4, "+19.6%", 2.4), "wo_rmoe": (8.7, "+13.9%", 3.1)}
        for name in ["wo_tom", "wo_cng", "wo_decbus", "wo_rmoe"]:
            a = abl.get(name)
            if not a:
                continue
            dtok = 100 * (a["tok"] - full["tok"]) / max(1, full["tok"])
            lines.append(f"| {name} | {full['succ']-a['succ']:+.1f} | {dtok:+.1f}% | "
                         f"{a['ethic']-full['ethic']:+.1f} | {paper4[name]} |")

    report = "\n".join(lines) + "\n"
    with open("results/REPORT.md", "w") as f:
        f.write(report)
    print(report)


if __name__ == "__main__":
    main()
