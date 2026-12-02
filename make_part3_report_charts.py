"""第3部 報告書用のグラフ2枚と集計表を作る。"""
import csv
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.optimize import least_squares

from ident_part3 import load_curves, w_model

J = 0.0007
RUNS = [("1回目", "part3_final_20261127.csv"), ("2回目", "part3_final2_20261127.csv"),
        ("3回目", "part3_final3_20261127.csv"), ("4回目", "part3_final4_20261127.csv")]
out = Path("part3_report")
out.mkdir(exist_ok=True)


def fit(cs):
    r = lambda p: np.concatenate([w_model(t - t[0], w[0], p[0], p[1]) - w for _, t, w in cs])
    dec = np.median([(w[0] - w[-1]) / (t[-1] - t[0]) for _, t, w in cs])
    return least_squares(r, [0.5, dec], bounds=([1e-4, 0], [1e3, 1e4])).x


rows, per_run = [], []
allc = []
for name, f in RUNS:
    cs = load_curves([f], 0.5)
    allc += cs
    k1, k2 = fit(cs)
    by = {}
    for k, t, w in cs:
        by.setdefault(float(k[2]), []).append((w[0] - w[-1]) / (t[-1] - t[0]))
    cv = np.mean([np.std(v, ddof=1) / np.mean(v) * 100 for v in by.values()])
    per_run.append((name, k1 * J, k2 * J))
    rows.append([name, len(cs), f"{k2 * J:.4f}", f"{k1 * J:.5f}", f"{k2 * J + k1 * J * 10:.4f}", f"{cv:.1f}"])
K1, K2 = fit(allc)
rows.append(["4回まとめ", len(allc), f"{K2 * J:.4f}", f"{K1 * J:.5f}", f"{K2 * J + K1 * J * 10:.4f}", ""])
with open(out / "part3_summary.csv", "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh)
    w.writerow(["測定", "曲線数", "τc [N·m]", "b [N·m/(rad/s)]", "摩擦合計@10rad/s [N·m]", "同速度ばらつき [%]"])
    w.writerows(rows)
print(*rows, sep="\n")

plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
INK, QUIET, BLUE = "#1a1a1a", "#666666", "#2b78d4"

# --- 図1: 減速曲線 (4回目の30本) と 4回まとめの当てはめ ---
cs = load_curves([RUNS[-1][1]], 0.5)
fig, ax = plt.subplots(figsize=(9.5, 5.4))
fig.subplots_adjust(left=0.08, right=0.97, top=0.82, bottom=0.12)
cmap = plt.get_cmap("Blues")
speeds = sorted({float(k[2]) for k, _, _ in cs})
for k, t, w in cs:
    s = float(k[2])
    col = cmap(0.35 + 0.6 * speeds.index(s) / (len(speeds) - 1))
    ax.plot(t - t[0], w, ".", ms=2.5, color=col, alpha=0.6)
    x = np.linspace(0, t[-1] - t[0], 60)
    ax.plot(x, w_model(x, w[0], K1, K2), "-", color="#333333", lw=0.6, alpha=0.6)
for s in speeds:
    ax.plot([], [], "o", color=cmap(0.35 + 0.6 * speeds.index(s) / (len(speeds) - 1)), label=f"{s:.0f} rpm")
ax.plot([], [], "-", color="#333333", label="共通の当てはめ")
ax.set_xlabel("脱力後の時間 [s]"); ax.set_ylabel("出力軸の角速度 [rad/s]")
ax.grid(alpha=0.3); ax.legend(fontsize=9, ncol=2)
fig.text(0.02, 0.94, "30本の減速曲線は、共通の b・τc 1組でおおむね説明できる", fontsize=15, fontweight="bold", color=INK)
fig.text(0.02, 0.885, f"点 = 4回目の測定（6速度 × 5回）、線 = 4回分120本をまとめた当てはめ（b/J = {K1:.2f} 1/s、τc/J = {K2:.1f} rad/s²）",
         fontsize=10, color=QUIET)
fig.savefig(out / "part3_coast_curves.png", dpi=150)

# --- 図2: 速度ごとの摩擦トルク (測定範囲と範囲外の予測のばらつき) ---
fig, ax = plt.subplots(figsize=(9.5, 5.2))
fig.subplots_adjust(left=0.09, right=0.97, top=0.82, bottom=0.12)
wv = np.linspace(0, 50, 200)
lines = np.array([tc + b * wv for _, b, tc in per_run])
ax.axvspan(3, 18.3, color="#e8eef7", zorder=0)
ax.text(10.6, 0.006, "測定した範囲\n（24 V、175 rpm まで）", ha="center", fontsize=10, color=QUIET)
ax.fill_between(wv, lines.min(0), lines.max(0), color="#f2c9a5", alpha=0.6, label="4回の測定による予測の幅", zorder=1)
for (name, b, tc) in per_run:
    ax.plot(wv, tc + b * wv, color="#c98b5a", lw=0.8, alpha=0.8, zorder=2)
ax.plot(wv, K2 * J + K1 * J * wv, color=BLUE, lw=2.2, label="4回まとめの値", zorder=3)
ax.axvline(36.7, color="#888888", ls="--", lw=1)
ax.text(36.2, 0.012, "350 rpm\n（手順書の上限）", ha="right", fontsize=9.5, color=QUIET)
ax.set_xlim(0, 50); ax.set_ylim(0, 0.13)
ax.set_xlabel("出力軸の角速度 [rad/s]"); ax.set_ylabel("摩擦トルク τc + b·ω [N·m]")
ax.grid(alpha=0.3); ax.legend(fontsize=9.5, loc="upper left")
fig.text(0.02, 0.94, "摩擦は 10 rad/s 付近で ±2% で再現、測った範囲の外では予測が最大 ±16% ずれる", fontsize=14, fontweight="bold", color=INK)
fig.text(0.02, 0.885, "J = 0.0007 kg·m²（メーカー公表値）として換算。各線 = 各回の測定から求めた τc + b·ω", fontsize=10, color=QUIET)
fig.savefig(out / "part3_friction_vs_speed.png", dpi=150)
print("saved")
