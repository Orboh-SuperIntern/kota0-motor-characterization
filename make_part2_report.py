"""第2部 (トルク補正係数 a) の3試行をまとめ、表・グラフを作る。

    python make_part2_report.py part2_trial1_*.csv part2_trial2_*.csv part2_trial3_*.csv --outdir part2_report
"""
import argparse
import csv
import glob
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ident_part2 import step_means

p = argparse.ArgumentParser()
p.add_argument("logs", nargs="+")
p.add_argument("--outdir", default="part2_report")
p.add_argument("--avg", type=float, default=1.0)
a = p.parse_args()
paths = [q for pat in a.logs for q in sorted(glob.glob(pat))]
out = Path(a.outdir)
out.mkdir(exist_ok=True)

trials = []
for i, path in enumerate(paths, 1):
    cmd, meas, sd, mtq, zero = step_means(path, a.avg)
    sign = np.sign(np.polyfit(cmd, meas, 1)[0]) or 1.0
    meas = meas * sign
    slope, icpt = np.polyfit(cmd, meas, 1)
    r2 = np.corrcoef(cmd, meas)[0, 1] ** 2
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    temps = [float(r["Temp_C"]) for r in rows]
    import re
    mnum = re.search(r"trial(\d+)", Path(path).name)
    trials.append(dict(n=int(mnum.group(1)) if mnum else i, path=Path(path).name, cmd=cmd, meas=meas, sd=sd, mtq=mtq, zero=zero,
                       a=slope, icpt=icpt, r2=r2, t0=temps[0], t1=max(temps)))

# --- 各試行の結果 ---
with open(out / "summary_trials.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["試行", "ログ", "a(傾き)", "1/a", "切片[N·m]", "R²", "センサ零点[N·m]", "温度 開始[℃]", "温度 最高[℃]"])
    for t in trials:
        w.writerow([t["n"], t["path"], f"{t['a']:.4f}", f"{1/t['a']:.4f}", f"{t['icpt']:+.4f}", f"{t['r2']:.5f}",
                    f"{t['zero']:+.4f}", t["t0"], t["t1"]])
    A = np.array([t["a"] for t in trials])
    all_c = np.concatenate([t["cmd"] for t in trials]); all_m = np.concatenate([t["meas"] for t in trials])
    sl, ic = np.polyfit(all_c, all_m, 1); r2 = np.corrcoef(all_c, all_m)[0, 1] ** 2
    w.writerow([])
    w.writerow(["3試行の平均", "", f"{A.mean():.4f}", f"{1/A.mean():.4f}", "", "", "", "", ""])
    w.writerow(["標準偏差", "", f"{A.std(ddof=1):.4f}", "", "", "", "", "", ""])
    w.writerow(["全点まとめて回帰", "", f"{sl:.4f}", f"{1/sl:.4f}", f"{ic:+.4f}", f"{r2:.5f}", "", "", ""])

# --- 各段の平均値 ---
with open(out / "summary_steps.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    head = ["指令[N·m]"]
    for t in trials:
        head += [f"試行{t['n']} 実測[N·m]", f"試行{t['n']} 標準偏差", f"試行{t['n']} モータ報告[N·m]"]
    head += ["3試行平均 実測[N·m]"]
    w.writerow(head)
    for k, c in enumerate(trials[0]["cmd"]):
        row = [f"{c:.2f}"]
        for t in trials:
            row += [f"{t['meas'][k]:.4f}", f"{t['sd'][k]:.4f}", f"{t['mtq'][k]:.4f}"]
        row += [f"{np.mean([t['meas'][k] for t in trials]):.4f}"]
        w.writerow(row)

# --- グラフ ---
plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.6))
marks = ["o", "s", "^", "D", "v", "P", "X", "<", ">", "h"]
colors = plt.get_cmap("tab10").colors
many = len(trials) > 4
for k, t in enumerate(trials):
    m, col = marks[k % len(marks)], colors[k % len(colors)]
    ax1.plot(t["cmd"], t["meas"], m, ms=4 if many else 5, color=col, alpha=0.85,
             label=f"試行{t['n']}  a={t['a']:.3f}  R²={t['r2']:.4f}")
    ax2.plot(t["cmd"], t["meas"] - (sl * t["cmd"] + ic), m + "-", ms=3.5, lw=0.7, color=col, alpha=0.85,
             label=f"試行{t['n']}")
x = np.linspace(0, all_c.max() * 1.05, 2)
ax1.plot(x, x, "--", color="gray", lw=0.8, label="実測 = 指令 (a=1)")
ax1.plot(x, sl * x + ic, "k-", lw=1.2, label=f"全点の回帰  a={sl:.3f}")
ax1.set_xlabel("指令トルク [N·m]"); ax1.set_ylabel("センサ実測トルク [N·m]")
ax1.set_title(f"トルク補正係数 a  (平均 {A.mean():.3f} ± {A.std(ddof=1):.3f})")
ax1.grid(alpha=0.3); ax1.legend(fontsize=6.5 if many else 8, loc="upper left")
ax2.axhline(0, color="gray", lw=0.8)
ax2.set_xlabel("指令トルク [N·m]"); ax2.set_ylabel("回帰直線からのずれ [N·m]")
ax2.set_title("残差"); ax2.grid(alpha=0.3); ax2.legend(fontsize=6.5 if many else 8, ncol=2 if many else 1)
fig.suptitle("RobStride 05 モータ同定 第2部 (2026-11-27)")
fig.tight_layout()
fig.savefig(out / "part2_torque_coefficient.png", dpi=150)

print(f"a = {A.mean():.4f} ± {A.std(ddof=1):.4f}, 1/a = {1/A.mean():.4f}, 全点回帰 a = {sl:.4f}, R² = {r2:.5f}")
print("出力:", *[str(q) for q in sorted(out.iterdir())], sep="\n  ")
