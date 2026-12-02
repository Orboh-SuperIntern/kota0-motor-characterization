"""第3部の集計表 (part3_summary.csv) を、指定した 4 回分のログから作る。
make_part3_report_charts.py と同じ当てはめ方。
    python make_part3_summary.py <出力フォルダ> <ログ1> <ログ2> ...
"""
import csv
import sys
from pathlib import Path

import numpy as np

from scipy.optimize import least_squares

from ident_part3 import load_curves, w_model

J = 0.0007


def fit(cs):
    r = lambda p: np.concatenate([w_model(t - t[0], w[0], p[0], p[1]) - w for _, t, w in cs])
    dec = np.median([(w[0] - w[-1]) / (t[-1] - t[0]) for _, t, w in cs])
    return least_squares(r, [0.5, dec], bounds=([1e-4, 0], [1e3, 1e4])).x

out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
rows, allc = [], []
for i, f in enumerate(sys.argv[2:]):
    cs = load_curves([f], 0.5)
    allc += cs
    k1, k2 = fit(cs)
    by = {}
    for k, t, w in cs:
        by.setdefault(float(k[2]), []).append((w[0] - w[-1]) / (t[-1] - t[0]))
    cv = np.mean([np.std(v, ddof=1) / np.mean(v) * 100 for v in by.values()])
    rows.append([f"{i + 1}回目", len(cs), f"{k2 * J:.4f}", f"{k1 * J:.5f}", f"{k2 * J + k1 * J * 10:.4f}", f"{cv:.1f}", Path(f).name])
K1, K2 = fit(allc)
rows.append([f"{len(sys.argv) - 2}回まとめ", len(allc), f"{K2 * J:.4f}", f"{K1 * J:.5f}", f"{K2 * J + K1 * J * 10:.4f}", "", ""])
with open(out / "part3_summary.csv", "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh)
    w.writerow(["測定", "曲線数", "τc [N·m]", "b [N·m/(rad/s)]", "摩擦合計@10rad/s [N·m]", "同速度ばらつき [%]", "ログ"])
    w.writerows(rows)
print(*rows, sep="\n")
