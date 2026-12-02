"""第1部 静止摩擦 τs を、手順書の例と同じ形のグラフ（各回の点・平均線・標準偏差の帯）にする。
値は零点 0.032 N·m を引いた後の採用値（各集計メモ）。
    python make_part1_trial_charts.py
"""
import statistics as st

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ZERO = 0.032
DATA = [("1台目", "part1_グラフ_1台目_20261129.png", [0.098, 0.097, 0.098, 0.099, 0.097]),
        ("2台目", "part1_グラフ_2台目_20261129.png", [0.096, 0.099, 0.096, 0.094, 0.093])]
BLUE, ORANGE = "#1f5aa6", "#e07b24"
plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]


def draw(ax, name, vals):
    n = len(vals)
    m, sd = st.mean(vals), st.stdev(vals)
    x = list(range(1, n + 1))
    ax.axhspan(m - sd, m + sd, color=ORANGE, alpha=0.15, label=f"標準偏差 ±{sd:.4f}")
    ax.axhline(m, color=ORANGE, lw=2.2, label=f"平均 = {m:.4f} N・m")
    ax.scatter(x, vals, s=130, color=BLUE, zorder=3, label="各試行の測定値")
    for xi, v in zip(x, vals):
        ax.annotate(f"{v:.3f}", (xi, v), xytext=(10, 6), textcoords="offset points", fontsize=11)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{i}回目" for i in x], fontsize=11)
    ax.set_xlim(0.5, n + 0.5)
    lo = round(m - 0.007, 3); hi = round(m + 0.007, 3)
    ax.set_ylim(lo, hi)
    ax.set_ylabel("静止摩擦トルク τs [N・m]", fontsize=11)
    ax.set_title(f"{name} 静止摩擦トルク τs の測定結果（{n}回試行）", fontsize=14)
    ax.grid(alpha=0.3)
    h, l = ax.get_legend_handles_labels()   # 例のグラフと同じ順（点 → 平均 → 標準偏差）
    ax.legend([h[2], h[1], h[0]], [l[2], l[1], l[0]], loc="lower right", fontsize=10.5, framealpha=0.9)
    ax.text(0.01, 0.985, f"零点 {ZERO:.3f} N・m を引いた値／ばらつき {sd / m * 100:.1f}%",
            transform=ax.transAxes, va="top", fontsize=9.5, color="#555555")


for name, path, raw in DATA:
    vals = [round(v - ZERO, 3) for v in raw]
    fig, ax = plt.subplots(figsize=(8.3, 6.8))
    draw(ax, name, vals)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    print("saved", path, vals)
