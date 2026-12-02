"""取り付け状態ごとに「実測 − 指令」を比べるグラフ (報告書 第2版用)。"""
import glob
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from ident_part2 import step_means

sets = [
    ("取り付けA（採用した10回）", [f"part2_batch10_20261127_retake/part2_trial{n:02d}.csv" for n in (4, 5, 6, 7, 8, 9, 10, 12, 13, 14)], "#2b78d4", "o"),
    ("取り付けB（角度を変えた3回）", sorted(glob.glob("part2_angle135_20261127/part2_trial0*.csv")), "#e07b39", "s"),
    ("かみ合わせ不良（破棄した6回）", sorted(glob.glob("part2_batch10_20261127_固定不良_破棄/part2_trial*.csv")), "#9a9a9a", "^"),
]
plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
fig, ax = plt.subplots(figsize=(9.5, 5.2))
fig.subplots_adjust(left=0.09, right=0.97, top=0.82, bottom=0.12)
for name, files, col, mk in sets:
    D = []
    for f in files:
        c, m, *_ = step_means(f, 1.0)
        m = -m if np.polyfit(c, m, 1)[0] < 0 else m
        D.append(m - c)
    D = np.array(D)
    slopes = [np.polyfit(c, d + c, 1)[0] for d in D]
    ax.errorbar(c, D.mean(0), yerr=[D.mean(0) - D.min(0), D.max(0) - D.mean(0)], fmt=mk + "-", color=col,
                ms=6, lw=1.4, capsize=2.5, label=f"{name}　a = {np.mean(slopes):.3f}")
ax.axhline(0, color="#555555", lw=1)
ax.set_xlabel("指令トルク [N·m]"); ax.set_ylabel("実測 − 指令 [N·m]")
ax.set_ylim(-0.05, 0.15)
ax.grid(alpha=0.3); ax.legend(fontsize=9.5, loc="upper left")
fig.text(0.02, 0.94, "指令とのずれの形は、取り付けを変えると大きく変わる", fontsize=15, fontweight="bold")
fig.text(0.02, 0.885, "点 = 各条件の平均、縦線 = 最小〜最大。1.0 N·m と 1.3 N·m では取り付けA・Bがほぼ一致", fontsize=10.5, color="#666666")
fig.savefig("part2_report_10trials/part2_mount_compare.png", dpi=150)
print("saved")
