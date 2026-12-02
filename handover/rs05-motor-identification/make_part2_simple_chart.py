"""第2部の結果を、報告書用のシンプルな1枚グラフにする。

点 = 全試行の平均、縦線 = 最小〜最大、青線 = 全点の回帰直線、点線 = 実測 = 指令。

    python make_part2_simple_chart.py <ログ...> --out chart.png
"""
import argparse
import glob

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ident_part2 import step_means

p = argparse.ArgumentParser()
p.add_argument("logs", nargs="+")
p.add_argument("--out", default="part2_simple_chart.png")
p.add_argument("--avg", type=float, default=1.0)
a = p.parse_args()
paths = [q for pat in a.logs for q in sorted(glob.glob(pat))]

cmds, meas = None, []
for path in paths:
    c, m, *_ = step_means(path, a.avg)
    sign = np.sign(np.polyfit(c, m, 1)[0]) or 1.0
    cmds = c
    meas.append(m * sign)
M = np.array(meas)                     # 試行 × 段
allc, allm = np.tile(cmds, len(paths)), M.ravel()
slope, icpt = np.polyfit(allc, allm, 1)
mean, lo, hi = M.mean(0), M.min(0), M.max(0)
diff_pct = (slope - 1) * 100

INK, QUIET, GRID, GREY, BLUE = "#1a1a1a", "#666666", "#e6e6e6", "#b9b7ae", "#2b78d4"
plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
fig, ax = plt.subplots(figsize=(9.5, 5.6))
fig.subplots_adjust(left=0.08, right=0.97, top=0.80, bottom=0.12)

if abs(diff_pct) < 3:
    # 傾きがほぼ 1 のときは、% で大小を言うと切片の分と食い違うので「ほぼ一致 + 一定のずれ」と書く
    title = f"実トルクは指令とほぼ同じ傾き（a = {slope:.3f}）、全体に {icpt:+.2f} N·m ずれる"
else:
    word = "大きい" if diff_pct >= 0 else "小さい"
    title = f"実トルクは指令より約{abs(diff_pct):.0f}%{word}"
fig.text(0.02, 0.95, title, fontsize=16, fontweight="bold", color=INK)
fig.text(0.02, 0.895, f"RS05、出力軸固定、{len(paths)}試行の全{len(allm)}点による回帰：傾き a = {slope:.3f}、切片 {icpt:+.3f} N·m",
         fontsize=11, color=QUIET)
fig.text(0.02, 0.845, "センサ実測トルク [N·m]", fontsize=10.5, color=QUIET)

ax.set_xlim(0, 1.4); ax.set_ylim(0, 1.4)
ticks = np.arange(0, 1.41, 0.2)
ax.set_xticks(ticks); ax.set_yticks(ticks)
ax.tick_params(colors=QUIET, length=0, labelsize=10.5)
ax.grid(axis="y", color=GRID, lw=1); ax.set_axisbelow(True)
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color("#999999")

x = np.array([0, 1.35])
ax.plot(x, x, "--", color="#888888", lw=1.2)
ax.text(1.38, 1.10, "実測 = 指令", ha="right", fontsize=10.5, color=QUIET)
ax.vlines(cmds, lo, hi, color=GREY, lw=2, zorder=2)
ax.plot(cmds, mean, "o", ms=8, color=GREY, zorder=3)
xf = np.array([0.05, 1.35])
ax.plot(xf, slope * xf + icpt, color=BLUE, lw=2.2, zorder=4)
ax.text(1.12, slope * 1.12 + icpt + 0.075, f"回帰直線 a = {slope:.3f}", ha="right", fontsize=12, fontweight="bold", color=INK)
ax.text(0.03, 1.33, f"点 = {len(paths)}試行の平均、縦線 = {len(paths)}試行の最小〜最大", fontsize=10.5, color=QUIET)
ax.set_xlabel("指令トルク [N·m]", loc="right", fontsize=10.5, color=QUIET)

fig.savefig(a.out, dpi=150)
print(f"a = {slope:.4f}, 切片 = {icpt:+.4f}, 保存: {a.out}")
