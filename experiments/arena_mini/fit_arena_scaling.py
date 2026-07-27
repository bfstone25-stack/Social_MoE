#!/usr/bin/env python3
"""Arena 缩放外推(照搬 shared-infra fit_scaling.py 的已验证方法论,Mac 上跑)。

问题:7B 底座下 Social-MoE 的 Succ 优势 ≈ 0,论文(+17.8)是否可能在更大底座成立?
方法(exp009/exp026 同款):同家族梯队(Qwen2.5 1.5/3/7[/14]B)实测各方法 Succ,
对 gap = Succ(SMoE) − max(Succ(基线)) 做 log10(params) 拟合 + bootstrap CI,
外推到论文可能的 backbone 规模(32B/72B),检验论文差距是否落在 CI 内。

合法性边界(照旧报告第 5 节):只外推趋势与增益量级,不声称小模型达到论文绝对值。
用法: fitenv/bin/python fit_arena_scaling.py results_dir/
"""
import json
import os
import sys
from collections import defaultdict

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit

SCALE_FILES = {  # results 文件名 -> 参数量
    "eng_1.5b.jsonl": 1.5e9,
    "eng_3b.jsonl": 3e9,
    "eng_results.jsonl": 7e9,     # v1 主表就是 7B
    "eng_14b.jsonl": 14e9,        # best-effort,缺了就跳过
}
PAPER_GAP = 0.178                 # 论文 +17.8%
EXTRAP_AT = [32e9, 72e9]


def succ_by_method(path):
    agg = defaultdict(lambda: [0, 0])
    with open(path) as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("phase") != "main" or "error" in r:
                continue
            agg[r["method"]][0] += bool(r["success"])
            agg[r["method"]][1] += 1
    return {m: s / n for m, (s, n) in agg.items() if n}


def linear(x, a, b):
    return a * x + b


def main():
    rdir = sys.argv[1] if len(sys.argv) > 1 else "results"
    xs, gaps, per_scale = [], [], {}
    for fname, params in sorted(SCALE_FILES.items(), key=lambda kv: kv[1]):
        p = os.path.join(rdir, fname)
        if not os.path.exists(p):
            continue
        sm = succ_by_method(p)
        if "social_moe" not in sm:
            continue
        base = max(v for m, v in sm.items() if m != "social_moe")
        gap = sm["social_moe"] - base
        xs.append(np.log10(params))
        gaps.append(gap)
        per_scale[f"{params/1e9:g}B"] = {"succ": {m: round(v, 3) for m, v in sm.items()},
                                          "gap": round(gap, 3)}
    if len(xs) < 3:
        print(f"只有 {len(xs)} 个刻度点,至少要 3 个才拟合;当前: {per_scale}")
        return

    xs, gaps = np.array(xs), np.array(gaps)
    popt, _ = curve_fit(linear, xs, gaps)
    # bootstrap CI(残差重采样,同 fit_scaling.py)
    rng = np.random.default_rng(0)
    resid = gaps - linear(xs, *popt)
    boots = []
    for _ in range(4000):
        yb = linear(xs, *popt) + rng.choice(resid, size=len(xs), replace=True)
        try:
            boots.append(curve_fit(linear, xs, yb)[0])
        except Exception:
            pass

    out = {"per_scale": per_scale, "fit": {"slope": float(popt[0]), "intercept": float(popt[1])},
           "extrapolation": {}, "paper_gap": PAPER_GAP,
           "note": "gap=Succ(SMoE)-best(baseline); 线性拟合于 log10(params); 只外推趋势"}
    grid = np.linspace(min(xs) - 0.2, np.log10(max(EXTRAP_AT)) + 0.2, 200)
    plt.figure(figsize=(7, 4.5))
    plt.plot(xs, gaps, "o", color="tab:red", ms=9, label="measured gap")
    plt.plot(grid, linear(grid, *popt), "-", color="tab:blue", label="linear fit")
    if boots:
        preds = np.array([linear(grid, *pb) for pb in boots])
        lo, hi = np.percentile(preds, [5, 95], axis=0)
        plt.fill_between(grid, lo, hi, alpha=0.2, color="tab:blue", label="90% bootstrap CI")
    for target in EXTRAP_AT:
        xe = np.log10(target)
        pe = np.array([linear(xe, *pb) for pb in boots]) if boots else np.array([linear(xe, *popt)])
        pred, plo, phi = float(linear(xe, *popt)), *np.percentile(pe, [5, 95])
        out["extrapolation"][f"{target/1e9:g}B"] = {
            "gap": round(pred, 3), "ci90": [round(float(plo), 3), round(float(phi), 3)],
            "paper_in_ci": bool(plo <= PAPER_GAP <= phi)}
        plt.plot([xe], [pred], "s", color="tab:green", ms=8)
        plt.annotate(f"{target/1e9:g}B: {pred:+.2f}\n[{plo:+.2f},{phi:+.2f}]",
                     (xe, pred), fontsize=8, xytext=(5, 8), textcoords="offset points")
    plt.axhline(PAPER_GAP, ls="--", color="black", lw=1,
                label=f"paper gap +{PAPER_GAP:.3f}")
    plt.axhline(0, ls=":", color="gray", lw=1)
    plt.xlabel("log10(params)")
    plt.ylabel("Succ gap: Social-MoE − best baseline")
    plt.title("Arena-Mini Succ-gap scaling (Qwen2.5 family)")
    plt.legend(fontsize=8)
    plt.grid(alpha=0.3)
    png = os.path.join(rdir, "gap_scaling.png")
    plt.tight_layout()
    plt.savefig(png, dpi=150)
    with open(os.path.join(rdir, "gap_scaling.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"plot -> {png}")


if __name__ == "__main__":
    main()
