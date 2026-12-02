"""第1部 静止摩擦 τs：1台目と2台目の比較（表 = xlsx、グラフ = png）。

値は各集計メモの採用値。11/29 の零点 0.032 N·m は第1部の後にセンサー単体で測った値。
11/27 は零点を測っていないので生の値のまま載せる。
    python make_part1_compare.py
"""
import statistics as st

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ZERO = 0.032
GROUPS = [  # 名前, 日付, 生の値, 零点（None = 未測定）, 元ファイル
    ("1台目 前回", "2026-11-27", [0.076, 0.071, 0.068, 0.071, 0.067], None,
     "part1_new01 / new02-05b / new04-05 / new05b"),
    ("1台目 取り直し（慣らし後）", "2026-11-29", [0.098, 0.097, 0.098, 0.099, 0.097], ZERO,
     "motor1_retake/part1_m1r_run2, run3"),
    ("2台目", "2026-11-29", [0.096, 0.099, 0.096, 0.094, 0.093], ZERO,
     "motor2/part1_m2_run1, run2"),
]
OUT_PNG = "part1_比較_1台目vs2台目_20261129.png"
OUT_XLSX = "RS05_第1部_静止摩擦_1台目vs2台目_20261129.xlsx"

# ---------------- グラフ ----------------
plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
INK, QUIET, BLUE, ORANGE, GREY = "#1f2937", "#6b7280", "#2563eb", "#ea580c", "#9ca3af"
fig, ax = plt.subplots(figsize=(8.5, 5.2))
fig.subplots_adjust(top=0.78, left=0.1, right=0.97, bottom=0.14)
colors = [GREY, BLUE, ORANGE]
for i, (name, date, raw, zero, _) in enumerate(GROUPS):
    x = [i + (k - 2) * 0.06 for k in range(len(raw))]
    if zero is None:
        vals = raw
        ax.scatter(x, vals, s=46, facecolors="white", edgecolors=colors[i], linewidths=1.8, zorder=3)
    else:
        ax.scatter(x, raw, s=30, color="#d1d5db", zorder=2)
        vals = [v - zero for v in raw]
        ax.scatter(x, vals, s=46, color=colors[i], zorder=3)
        ax.annotate("", xy=(i + 0.2, st.mean(vals)), xytext=(i + 0.2, st.mean(raw)),
                    arrowprops=dict(arrowstyle="->", color=QUIET, lw=1))
        ax.text(i + 0.23, (st.mean(vals) + st.mean(raw)) / 2, f"零点 −{zero:.3f}",
                fontsize=9, color=QUIET, va="center")
    m = st.mean(vals)
    ax.hlines(m, i - 0.2, i + 0.2, color=colors[i], lw=2.4, zorder=4)
    lab = f"{m:.3f}" + ("（生の値）" if zero is None else "")
    ax.text(i - 0.22, m, lab, ha="right", va="center", fontsize=11, fontweight="bold", color=INK)
ax.set_xticks(range(len(GROUPS)))
ax.set_xticklabels([f"{g[0]}\n{g[1]}" for g in GROUPS], fontsize=10)
ax.set_xlim(-0.75, len(GROUPS) - 0.35)
ax.set_ylim(0.05, 0.105)
ax.grid(axis="y", alpha=0.3)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
m1, m2 = (st.mean([v - ZERO for v in g[2]]) for g in GROUPS[1:])
fig.text(0.02, 0.95, f"静止摩擦 τs は 2 台でほぼ同じ（{m1:.3f} / {m2:.3f} N·m）",
         fontsize=15, fontweight="bold", color=INK)
fig.text(0.02, 0.895, "点 = 各回の値、横線 = 5 回の平均。灰色の点 = 零点を引く前の生の値（11/29）",
         fontsize=10, color=QUIET)
fig.text(0.02, 0.85, "11/27 は零点を測っていないため生の値（白抜き）。初日の零点が約 0.004 なら約 0.067",
         fontsize=10, color=QUIET)
fig.text(0.02, 0.80, "静止摩擦 τs [N·m]", fontsize=10, color=QUIET)
fig.savefig(OUT_PNG, dpi=150)

# ---------------- 表 ----------------
wb = Workbook(); ws = wb.active; ws.title = "第1部_比較"
thin = Side(style="thin", color="BFBFBF"); bd = Border(top=thin, bottom=thin, left=thin, right=thin)
head = PatternFill("solid", fgColor="DCE6F1"); bold = Font(bold=True)
ws["A1"] = "RS05 第1部 静止摩擦 τs：1台目と2台目の比較"; ws["A1"].font = Font(bold=True, size=14)
ws["A2"] = "零点 = DYN-200 をモーターから外し、何も付けない状態で読んだ値（11/29 第1部の後、+0.032 N·m）。11/27 は未測定。"
hdr = ["モーター", "測定日", "1回目", "2回目", "3回目", "4回目", "5回目",
       "零点 [N·m]", "平均（生）", "平均（零点補正後）", "標準偏差", "ばらつき [%]", "元データ"]
for c, h in enumerate(hdr, 1):
    cell = ws.cell(4, c, h); cell.font = bold; cell.fill = head; cell.border = bd
    cell.alignment = Alignment(horizontal="center", wrap_text=True)
for r, (name, date, raw, zero, src) in enumerate(GROUPS, 5):
    ws.cell(r, 1, name); ws.cell(r, 2, date)
    for k, v in enumerate(raw):
        ws.cell(r, 3 + k, v).number_format = "0.000"
    ws.cell(r, 8, zero if zero is not None else "未測定")
    ws.cell(r, 9, f"=AVERAGE(C{r}:G{r})").number_format = "0.0000"
    ws.cell(r, 10, f'=IF(ISNUMBER(H{r}),I{r}-H{r},"—")').number_format = "0.0000"
    ws.cell(r, 11, f"=STDEV(C{r}:G{r})").number_format = "0.0000"
    ws.cell(r, 12, f'=K{r}/IF(ISNUMBER(J{r}),J{r},I{r})*100').number_format = "0.0"
    ws.cell(r, 13, src)
    for c in range(1, 14):
        ws.cell(r, c).border = bd
ws["A9"] = "1台目と2台目の差（零点補正後）"; ws["A9"].font = bold
ws["J9"] = "=J6-J7"; ws["J9"].number_format = "0.0000"
ws["K9"] = "=J9/J7*100"; ws["K9"].number_format = '0.0"%"'
notes = [
    "メモ",
    "・各回の値は「止めずにおもりを足し続けて回った回」のみ採用（一定荷重でじわじわ回った回などは除外）。",
    "・1台目 取り直しは第3部（約240回転）の後。回す前に1回測った値は 0.095（補正後 0.063）で参考扱い。",
    "・11/29 の零点は測定の最後に測ったもの。2台目の測定時も同じだったかは未確認のため、2台目の補正値は暫定。",
    "・今後は第1部の前と後に零点を読み、平均を引くことを提案。",
]
for k, t in enumerate(notes):
    ws.cell(11 + k, 1, t).font = bold if k == 0 else Font()
widths = [26, 12, 8, 8, 8, 8, 8, 11, 11, 14, 10, 11, 42]
for c, w in enumerate(widths, 1):
    ws.column_dimensions[chr(64 + c)].width = w
ws.row_dimensions[4].height = 32
img = Image(OUT_PNG); img.width, img.height = 765, 468
ws.add_image(img, "A17")
wb.save(OUT_XLSX)
print("saved", OUT_PNG, OUT_XLSX)
