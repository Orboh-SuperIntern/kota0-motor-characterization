"""第1部〜第3部の結果を、表とグラフ入りの Excel にまとめる。"""
import csv
from pathlib import Path

import numpy as np
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference, ScatterChart, Series
from openpyxl.chart.marker import Marker
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ident_part3 import load_curves

OUT = "RS05_モータ同定_第1-3部_データまとめ_20261127.xlsx"
FONT = "Yu Gothic"
F = Font(name=FONT, size=10)
FB = Font(name=FONT, size=10, bold=True)
FT = Font(name=FONT, size=14, bold=True)
FN = Font(name=FONT, size=9, color="666666")
FIN = Font(name=FONT, size=10, color="0000FF")          # 測定値・入力 (青)
FLINK = Font(name=FONT, size=10, color="008000")        # 他シート参照 (緑)
HEAD = PatternFill("solid", start_color="DCE6F1")
KEY = PatternFill("solid", start_color="FFF2CC")
thin = Side(style="thin", color="BFBFBF")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
P1, P2, P3 = "'第1部_静止摩擦'", "'第2部_トルク係数'", "'第3部_摩擦'"


def header(ws, row, col, labels, widths=None):
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=col + i, value=lab)
        c.font, c.fill, c.border = FB, HEAD, BOX
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    if widths:
        for i, w in enumerate(widths):
            ws.column_dimensions[get_column_letter(col + i)].width = w


def put(ws, row, col, value, fmt=None, font=None, fill=None):
    c = ws.cell(row=row, column=col, value=value)
    c.font = font or (FIN if isinstance(value, (int, float)) else F)
    c.border = BOX
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    return c


def tidy(chart, title, xt=None, yt=None):
    chart.title = title
    chart.title.overlay = False
    chart.roundedCorners = False
    if chart.legend is not None:
        chart.legend.overlay = False
        chart.legend.position = "b"
    if xt:
        chart.x_axis.title = xt
        chart.x_axis.title.overlay = False
    if yt:
        chart.y_axis.title = yt
        chart.y_axis.title.overlay = False
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.height, chart.width = 8.5, 16


wb = Workbook()

# =================================================================== 第1部
ws1 = wb.active
ws1.title = "第1部_静止摩擦"
ws1["A1"] = "第1部：静止摩擦トルク τs"; ws1["A1"].font = FT
ws1["A2"] = "モータ脱力、出力軸 → カップリング → DYN-200 → アーム。おもりを止めずにゆっくり足し、軸が動き出す直前のトルクを読む（2026-11-27）"
ws1["A2"].font = FN
header(ws1, 4, 1, ["回", "τs [N·m]", "回り始め方", "ログ"], [12, 12, 50, 44])
p1 = [(1, 0.076, "足し続けながら", "part1_new01_20261127.csv"),
      (2, 0.071, "足し続けながら", "part1_new02-05b_20261127.csv"),
      (3, 0.068, "足し続けながら", "part1_new02-05b_20261127.csv"),
      (4, 0.071, "足し続けながら", "part1_new04-05_20261127.csv"),
      (5, 0.067, "足し続けながら", "part1_new05b_20261127.csv")]
for i, (n, v, how, f) in enumerate(p1):
    r = 5 + i
    put(ws1, r, 1, n, font=F); put(ws1, r, 2, v, "0.000"); put(ws1, r, 3, how); put(ws1, r, 4, f)
put(ws1, 10, 1, "平均", font=FB); put(ws1, 10, 2, "=AVERAGE(B5:B9)", "0.000", FB, KEY)
put(ws1, 11, 1, "標準偏差", font=FB); put(ws1, 11, 2, "=STDEV(B5:B9)", "0.000", F)
put(ws1, 12, 1, "ばらつき", font=FB); put(ws1, 12, 2, "=B11/B10", "0.0%", F)
put(ws1, 13, 1, "最小", font=FB); put(ws1, 13, 2, "=MIN(B5:B9)", "0.000", F)
put(ws1, 14, 1, "最大", font=FB); put(ws1, 14, 2, "=MAX(B5:B9)", "0.000", F)
put(ws1, 15, 1, "τs / τc", font=FB); put(ws1, 15, 2, f"=B10/{P3}!C9", "0.00", FLINK)
ws1["C15"] = "第3部のクーロン摩擦 τc に対する比"; ws1["C15"].font = FN

ws1["A18"] = "集計から外した回（参考）"; ws1["A18"].font = FB
header(ws1, 19, 1, ["区分", "τs [N·m]", "理由", "ログ"])
ex1 = [("一定トルク", 0.055, "足すのを止めた後、一定トルクのままじわじわ動いて回った", "part1_new02-05b_20261127.csv（3つ目）"),
       ("一定トルク", 0.039, "足すのを止めた後、一定トルクのままじわじわ動いて回った", "part1_new04-05_20261127.csv（2つ目）"),
       ("取り直し", 0.039, "本人判断で取り直し", "part1_new02-05_20261127_取り直し破棄.csv"),
       ("取り直し", 0.060, "本人判断で取り直し", "part1_new05_20261127_取り直し破棄.csv"),
       ("方法確立前", 0.052, "足し方を固める前の測定。後の測定に置き換え", "part1_run3_20261127_破棄.csv"),
       ("方法確立前", 0.055, "同上", "part1_run7_20261127_破棄.csv"),
       ("方法確立前", 0.059, "同上", "part1_run7_20261127_破棄.csv")]
for i, (k, v, why, f) in enumerate(ex1):
    r = 20 + i
    put(ws1, r, 1, k); put(ws1, r, 2, v, "0.000"); put(ws1, r, 3, why); put(ws1, r, 4, f)
ws1["A28"] = "一定のトルクのまま時間がたつと 0.04〜0.055 N·m でも動き出すことがある（クリープ後のすべり）。詳細は part1_集計メモ.txt"
ws1["A28"].font = FN

ch = BarChart()
ch.add_data(Reference(ws1, min_col=2, min_row=4, max_row=9), titles_from_data=True)
ch.set_categories(Reference(ws1, min_col=1, min_row=5, max_row=9))
tidy(ch, "静止摩擦トルク τs（5回、横軸 = 回）", None, "τs [N·m]")
ch.y_axis.scaling.min = 0
ch.legend = None
ch.varyColors = False
ws1.add_chart(ch, "F4")

# =================================================================== 第2部
ws2 = wb.create_sheet("第2部_トルク係数")
ws2["A1"] = "第2部：トルク補正係数 a（実トルク = a × 指令）"; ws2["A1"].font = FT
ws2["A2"] = "出力軸固定、MIT モード Kp=Kd=0 で +0.1〜+1.3 N·m を 13 段。各段 2 s 保持・後半 1 s 平均。開始温度 32〜34 ℃ の 10 回を採用（2026-11-27）"
ws2["A2"].font = FN

# 試行ごと
header(ws2, 4, 1, ["回", "a（傾き）", "1/a", "切片 [N·m]", "R²", "開始温度 [℃]"], [10, 11, 9, 11, 9, 11])
trials = list(csv.reader(open("part2_report_10trials/summary_trials.csv", encoding="utf-8-sig")))[1:11]
for i, row in enumerate(trials):
    r = 5 + i
    put(ws2, r, 1, int(row[0]), font=F)
    put(ws2, r, 2, float(row[2]), "0.000")
    put(ws2, r, 3, f"=1/B{r}", "0.000", F)
    put(ws2, r, 4, float(row[4]), "+0.000;-0.000")
    put(ws2, r, 5, float(row[5]), "0.0000")
    put(ws2, r, 6, float(row[7]), "0")
put(ws2, 15, 1, "平均", font=FB); put(ws2, 15, 2, "=AVERAGE(B5:B14)", "0.000", FB, KEY)
put(ws2, 15, 3, "=1/B15", "0.000", FB, KEY); put(ws2, 15, 4, "=AVERAGE(D5:D14)", "+0.000;-0.000", F)
put(ws2, 15, 5, "=AVERAGE(E5:E14)", "0.0000", F)
put(ws2, 16, 1, "標準偏差", font=FB); put(ws2, 16, 2, "=STDEV(B5:B14)", "0.000", F)
put(ws2, 17, 1, "ばらつき", font=FB); put(ws2, 17, 2, "=B16/B15", "0.0%", F)
ws2["A18"] = "回の番号は取り直し時の通し番号（1〜3回目は開始温度が低い、11回目は温め操作の影響で除外）"; ws2["A18"].font = FN

# 指令値ごと
steps = list(csv.reader(open("part2_report_10trials/summary_steps.csv", encoding="utf-8-sig")))
hdr, body = steps[0], steps[1:]
meas_cols = [i for i, h in enumerate(hdr) if h.endswith("実測[N·m]") and "平均" not in h]
c0 = 8  # H 列から
labels = ["指令 [N·m]"] + [h.replace(" 実測[N·m]", "") for h in (hdr[i] for i in meas_cols)] + ["平均 [N·m]", "最小", "最大", "指令との差", "実測 = 指令"]
header(ws2, 4, c0, labels, [10] + [8] * len(meas_cols) + [10, 8, 8, 10, 10])
ws2.cell(row=3, column=c0, value="各指令値でのセンサ実測トルク（各回 後半 1 s 平均）").font = FB
for j, row in enumerate(body):
    r = 5 + j
    put(ws2, r, c0, float(row[0]), "0.0")
    for k, ci in enumerate(meas_cols):
        put(ws2, r, c0 + 1 + k, float(row[ci]), "0.000")
    first = get_column_letter(c0 + 1); last = get_column_letter(c0 + len(meas_cols))
    cm = c0 + len(meas_cols) + 1
    put(ws2, r, cm, f"=AVERAGE({first}{r}:{last}{r})", "0.000", FB)
    put(ws2, r, cm + 1, f"=MIN({first}{r}:{last}{r})", "0.000", F)
    put(ws2, r, cm + 2, f"=MAX({first}{r}:{last}{r})", "0.000", F)
    put(ws2, r, cm + 3, f"={get_column_letter(cm)}{r}/{get_column_letter(c0)}{r}-1", "+0.0%;-0.0%", F)
    put(ws2, r, cm + 4, f"={get_column_letter(c0)}{r}", "0.000", F)
nr = 5 + len(body) - 1
cmL, cL = get_column_letter(c0 + len(meas_cols) + 1), get_column_letter(c0)
put(ws2, nr + 2, c0, "回帰の傾き", font=FB); put(ws2, nr + 2, c0 + 1, f"=SLOPE({cmL}5:{cmL}{nr},{cL}5:{cL}{nr})", "0.000", FB)
put(ws2, nr + 3, c0, "回帰の切片", font=FB); put(ws2, nr + 3, c0 + 1, f"=INTERCEPT({cmL}5:{cmL}{nr},{cL}5:{cL}{nr})", "+0.000;-0.000", F)
put(ws2, nr + 4, c0, "R²", font=FB); put(ws2, nr + 4, c0 + 1, f"=RSQ({cmL}5:{cmL}{nr},{cL}5:{cL}{nr})", "0.0000", F)

sc = ScatterChart()
xs = Reference(ws2, min_col=c0, min_row=5, max_row=nr)
s1 = Series(Reference(ws2, min_col=c0 + len(meas_cols) + 1, min_row=5, max_row=nr), xs, title="実測（10回平均）")
s1.marker = Marker(symbol="circle", size=7); s1.graphicalProperties.line.noFill = True
s2 = Series(Reference(ws2, min_col=c0 + len(meas_cols) + 5, min_row=5, max_row=nr), xs, title="実測 = 指令")
s2.marker = Marker(symbol="none"); s2.graphicalProperties.line.dashStyle = "dash"
sc.series += [s1, s2]
tidy(sc, "指令トルクと実測トルク（a = 0.985）", "指令トルク [N·m]", "センサ実測トルク [N·m]")
sc.x_axis.scaling.min = 0; sc.x_axis.scaling.max = 1.4; sc.y_axis.scaling.min = 0; sc.y_axis.scaling.max = 1.4
sc.width = 12.5  # H 列の表に重ならない幅
ws2.add_chart(sc, "A21")

# 取り付け比較 (グラフの下、A〜D 列)
r0 = 44
ws2.cell(row=r0, column=1, value="取り付け状態による a の違い").font = FB
header(ws2, r0 + 1, 1, ["取り付け", "回数", "a", "備考"])
ws2.merge_cells(start_row=r0 + 1, start_column=4, end_row=r0 + 1, end_column=7)
mounts = [("A（採用）", 10, f"=B15", "上の 10 回"),
          ("B（角度変更）", 3, 1.018, "part2_angle135_20261127"),
          ("かみ合わせ不良", 6, 1.062, "破棄（part2_batch10_20261127_固定不良_破棄）")]
for i, (nm, n, a, note) in enumerate(mounts):
    r = r0 + 2 + i
    put(ws2, r, 1, nm); put(ws2, r, 2, n, font=F)
    put(ws2, r, 3, a, "0.000", FLINK if isinstance(a, str) else None); put(ws2, r, 4, note)
    ws2.merge_cells(start_row=r, start_column=4, end_row=r, end_column=7)
ws2.cell(row=r0 + 5, column=1, value="取り付けを変えると a が ±4% 程度、指令値ごとのずれの形も変わる → モータ固有値としては a ≈ 1.0（±4%）").font = FN
ws2.column_dimensions["A"].width = 14

# =================================================================== 第3部
ws3 = wb.create_sheet("第3部_摩擦")
ws3["A1"] = "第3部：自由減速法による粘性摩擦 b・クーロン摩擦 τc"; ws3["A1"].font = FT
ws3["A2"] = "出力軸無負荷、50〜175 rpm（6 段）× 5 回を 4 回測定。脱力して減速を記録し、ω(t) を当てはめ（2026-11-27）"
ws3["A2"].font = FN
put(ws3, 3, 1, "慣性 J [kg·m²]", font=FB); put(ws3, 3, 2, 0.0007, "0.0000", fill=KEY)
ws3["B3"].comment = Comment("RobStride「RS系列产品规格介绍（2026.10.09）」p.27 Robstride 05 低速端等效惯量（メーカー公表値）", "summary")
header(ws3, 4, 1, ["測定", "曲線数", "τc [N·m]", "b [N·m/(rad/s)]", "摩擦合計 @10 rad/s [N·m]", "同速度のばらつき"], [12, 8, 10, 14, 16, 14])
runs = list(csv.reader(open("part3_report/part3_summary.csv", encoding="utf-8-sig")))[1:]
for i, row in enumerate(runs):
    r = 5 + i
    last = i == len(runs) - 1
    put(ws3, r, 1, row[0], font=FB if last else F)
    put(ws3, r, 2, int(row[1]), font=F)
    put(ws3, r, 3, float(row[2]), "0.0000", fill=KEY if last else None)
    put(ws3, r, 4, float(row[3]), "0.00000", fill=KEY if last else None)
    put(ws3, r, 5, f"=C{r}+D{r}*10", "0.0000", F)
    put(ws3, r, 6, float(row[5]) / 100 if row[5] else "", "0.0%")
ws3["C9"].comment = Comment("4 回分 120 本をまとめて当てはめた値（ident_part3.py）。J = 0.0007 で換算", "summary")
ws3["A11"] = "4回の幅：τc 0.027〜0.033、b 0.0011〜0.0019（分け方は不確か）。摩擦合計は 10 rad/s で ±2% 一致"; ws3["A11"].font = FN

# 速度ごとの摩擦トルク
header(ws3, 13, 1, ["角速度 [rad/s]", "4回まとめ", "1回目", "2回目", "3回目", "4回目", "最小", "最大"], [12, 10, 9, 9, 9, 9, 9, 9])
ws3.cell(row=12, column=1, value="速度ごとの摩擦トルク τc + b·ω [N·m]（測定範囲 約3〜18 rad/s、それより上は外挿）").font = FB
omegas = list(range(0, 51, 2))
for i, w in enumerate(omegas):
    r = 14 + i
    put(ws3, r, 1, w, "0")
    put(ws3, r, 2, f"=$C$9+$D$9*A{r}", "0.0000", FB)
    for k in range(4):
        put(ws3, r, 3 + k, f"=$C${5 + k}+$D${5 + k}*A{r}", "0.0000", F)
    put(ws3, r, 7, f"=MIN(C{r}:F{r})", "0.0000", F)
    put(ws3, r, 8, f"=MAX(C{r}:F{r})", "0.0000", F)
lr = 14 + len(omegas) - 1
sc3 = ScatterChart()
xw = Reference(ws3, min_col=1, min_row=14, max_row=lr)
for col, title, dash in ((2, "4回まとめ", None), (7, "4回の最小", "dash"), (8, "4回の最大", "dash")):
    s = Series(Reference(ws3, min_col=col, min_row=14, max_row=lr), xw, title=title)
    s.marker = Marker(symbol="none")
    if dash:
        s.graphicalProperties.line.dashStyle = dash
    sc3.series.append(s)
tidy(sc3, "摩擦トルク τc + b·ω（測定は 18 rad/s まで）", "出力軸の角速度 [rad/s]", "摩擦トルク [N·m]")
sc3.x_axis.scaling.min = 0; sc3.x_axis.scaling.max = 50; sc3.y_axis.scaling.min = 0
ws3.add_chart(sc3, "J4")

# 回転数ごとの平均減速度
files = ["part3_final_20261127.csv", "part3_final2_20261127.csv", "part3_final3_20261127.csv", "part3_final4_20261127.csv"]
dec = {}
for fi, f in enumerate(files):
    for k, t, w in load_curves([f], 0.5):
        dec.setdefault(float(k[2]), [[] for _ in files])[fi].append((w[0] - w[-1]) / (t[-1] - t[0]))
r0 = lr + 3
ws3.cell(row=r0 - 1, column=1, value="回転数ごとの平均減速度 [rad/s²]（各 5 本の平均）").font = FB
header(ws3, r0, 1, ["回転数 [rpm]", "1回目", "2回目", "3回目", "4回目", "平均", "1本ごとのばらつき"])
for i, s in enumerate(sorted(dec)):
    r = r0 + 1 + i
    put(ws3, r, 1, int(s), "0")
    for k in range(4):
        put(ws3, r, 2 + k, round(float(np.mean(dec[s][k])), 1), "0.0")
    allv = [x for lst in dec[s] for x in lst]
    put(ws3, r, 6, f"=AVERAGE(B{r}:E{r})", "0.0", FB)
    put(ws3, r, 7, round(float(np.std(allv, ddof=1) / np.mean(allv)), 3), "0.0%")

# =================================================================== 概要
ws0 = wb.create_sheet("概要", 0)
ws0["A1"] = "RobStride 05 モータ同定 第1〜3部 結果まとめ"; ws0["A1"].font = FT
ws0["A2"] = "実施日 2026-11-27。青字 = 測定値・公表値、黒字 = 計算式、緑字 = 他シート参照、黄色 = 補正式に使う値"; ws0["A2"].font = FN
header(ws0, 4, 1, ["パラメータ", "記号", "値", "単位", "ばらつき・範囲", "出どころ"], [22, 8, 11, 14, 30, 34])
rows0 = [
    ("トルク補正係数", "a", f"={P2}!B15", "−", "取り付けにより ±4%（0.985〜1.062）", "第2部（10回）"),
    ("補正で掛ける値", "1/a", "=1/C5", "−", "", "第2部"),
    ("静止摩擦トルク", "τs", f"={P1}!B10", "N·m", f"=TEXT({P1}!B11/{P1}!B10,\"0%\")&\"（\"&TEXT({P1}!B13,\"0.000\")&\"〜\"&TEXT({P1}!B14,\"0.000\")&\"）\"", "第1部（5回）"),
    ("クーロン摩擦トルク", "τc", f"={P3}!C9", "N·m", "4回の幅 0.027〜0.033", "第3部（120本）"),
    ("粘性摩擦係数", "b", f"={P3}!D9", "N·m/(rad/s)", "4回の幅 0.0011〜0.0019（精度低い）", "第3部（120本）"),
    ("慣性モーメント（出力軸）", "J", f"={P3}!B3", "kg·m²", "", "メーカー公表値"),
]
fmts = ["0.000", "0.000", "0.000", "0.0000", "0.00000", "0.0000"]
for i, (nm, sym, val, unit, rng, src) in enumerate(rows0):
    r = 5 + i
    put(ws0, r, 1, nm); put(ws0, r, 2, sym)
    put(ws0, r, 3, val, fmts[i], FLINK if "!" in val else F, KEY)
    put(ws0, r, 4, unit); put(ws0, r, 5, rng, font=FLINK if rng.startswith("=") else F); put(ws0, r, 6, src)
ws0["A12"] = "補正式"; ws0["A12"].font = FB
ws0["A13"] = "ω ≠ 0： τcmd = (1/a) × ( τin + b·ω + τc·sign(ω) + J·dω/dt )"
ws0["A14"] = "ω = 0： τcmd = (1/a) × ( τin + τs )"
ws0["A15"] = '="ω ≠ 0（数値）： τcmd = "&TEXT(C6,"0.000")&" × ( τin + "&TEXT(C9,"0.0000")&"·ω + "&TEXT(C8,"0.000")&"·sign(ω) + "&TEXT(C10,"0.0000")&"·dω/dt )"'
ws0["A16"] = '="ω = 0（数値）： τcmd = "&TEXT(C6,"0.000")&" × ( τin + "&TEXT(C7,"0.000")&" )"'
for a in ("A13", "A14", "A15", "A16"):
    ws0[a].font = F
ws0["A18"] = "注意"; ws0["A18"].font = FB
notes = ["第2部：公式 SDK の RS05 トルク換算範囲 17 N·m を 5.5 N·m（マニュアル値）に修正して測定",
         "第3部：24 V のため 175 rpm（約 18 rad/s）まで。それより速い範囲の摩擦は外挿で ±12〜16% の不確かさ",
         "第1部：止めずに足し続けて回った回のみ採用。一定トルクのままでも 0.04〜0.055 N·m で動き出すことがある"]
for i, n in enumerate(notes):
    ws0.cell(row=19 + i, column=1, value="・" + n).font = F

for ws in wb.worksheets:
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
wb.save(OUT)
print("saved", OUT)
