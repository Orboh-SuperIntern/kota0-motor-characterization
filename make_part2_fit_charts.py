"""第2部：1台ずつ、横軸 指令トルク・縦軸 センサ実測トルクの散布図と直線近似のグラフを作る。
点 = 各回・各段の実測（後半 1 s 平均）、近似直線 = 全点の最小二乗。
    python make_part2_fit_charts.py
"""
import csv

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

MOTORS = [("1台目", "2026-11-27", "part2_report_10trials/summary_steps.csv", "part2_グラフ_1台目_直線近似.png"),
          ("2台目", "2026-11-29", "motor2/part2_m2_10trials/report/summary_steps.csv", "part2_グラフ_2台目_直線近似.png")]
BLUE, ORANGE, GREY = "#1f5aa6", "#e07b24", "#888888"
plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]

for name, date, path, out in MOTORS:
    rows = list(csv.reader(open(path, encoding="utf-8-sig")))
    hdr, body = rows[0], rows[1:]
    cols = [i for i, h in enumerate(hdr) if h.startswith("試行") and h.endswith("実測[N·m]")]
    cmd = np.array([float(r[0]) for r in body])
    Y = np.array([[float(r[i]) for i in cols] for r in body])      # 段 × 回
    x_all = np.repeat(cmd, Y.shape[1]); y_all = Y.ravel()
    a, b = np.polyfit(x_all, y_all, 1)
    r2 = 1 - np.sum((y_all - (a * x_all + b)) ** 2) / np.sum((y_all - y_all.mean()) ** 2)

    fig, ax = plt.subplots(figsize=(8.3, 6.8))
    ax.plot([0, 1.4], [0, 1.4], ls=":", color=GREY, lw=1.3, label="実測 = 指令（参考）")
    ax.scatter(x_all, y_all, s=28, color=BLUE, alpha=0.45, zorder=3, label=f"測定値（{Y.shape[1]}回 × {len(cmd)}段）")
    xx = np.array([0, 1.4])
    sign = "+" if b >= 0 else "−"
    ax.plot(xx, a * xx + b, color=ORANGE, lw=2.2, zorder=4,
            label=f"近似直線  y = {a:.3f}x {sign} {abs(b):.3f}")
    ax.text(0.04, 0.93, f"傾き a = {a:.3f}（1/a = {1 / a:.3f}）\n切片 = {b:+.3f} N・m\nR² = {r2:.4f}",
            transform=ax.transAxes, va="top", fontsize=12,
            bbox=dict(boxstyle="round", fc="white", ec="#cccccc"))
    ax.set_xlim(0, 1.4); ax.set_ylim(0, 1.4)
    ax.set_xticks(np.arange(0, 1.41, 0.2)); ax.set_yticks(np.arange(0, 1.41, 0.2))
    ax.set_xlabel("指令トルク [N・m]", fontsize=11)
    ax.set_ylabel("センサ実測トルク [N・m]", fontsize=11)
    ax.set_title(f"{name} 指令トルクとセンサ実測トルク（{date}）", fontsize=14)
    ax.grid(alpha=0.3)
    ax.set_aspect("equal")
    ax.legend(loc="lower right", fontsize=10.5, framealpha=0.9)
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    plt.close(fig)
    print(f"{name}: a={a:.4f} b={b:+.4f} R2={r2:.5f} n={len(x_all)} -> {out}")
