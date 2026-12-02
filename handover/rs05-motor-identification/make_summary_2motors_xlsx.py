"""RS05 2 台分（1台目・2台目）の第1〜3部の結果を、表とグラフ入りの Excel にまとめる。

入力: 各集計メモの採用値、part2 の summary_trials/steps.csv、part3 の part3_summary.csv
    python make_summary_2motors_xlsx.py
"""
import csv

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference, ScatterChart, Series
from openpyxl.chart.marker import Marker
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

OUT = "RS05_モータ同定_第1-3部_1台目2台目まとめ_20261130.xlsx"
FONT = "Yu Gothic"
F = Font(name=FONT, size=10)
FB = Font(name=FONT, size=10, bold=True)
FT = Font(name=FONT, size=14, bold=True)
FN = Font(name=FONT, size=9, color="666666")
FIN = Font(name=FONT, size=10, color="0000FF")      # 測定値（青）
FLINK = Font(name=FONT, size=10, color="008000")    # 他シート参照（緑）
HEAD = PatternFill("solid", start_color="DCE6F1")
KEY = PatternFill("solid", start_color="FFF2CC")
thin = Side(style="thin", color="BFBFBF")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
S1, S2, S3 = "'第1部_静止摩擦'", "'第2部_トルク係数'", "'第3部_摩擦'"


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
    if font is None:
        font = FIN if isinstance(value, (int, float)) else (FLINK if isinstance(value, str) and "!" in value else F)
    c.font, c.border = font, BOX
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    return c


def note(ws, cell, text, font=FN):
    ws[cell] = text
    ws[cell].font = font


def tidy(chart, title, xt=None, yt=None, w=16, h=8.5):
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
    chart.width, chart.height = w, h


def read_csv(path):
    return list(csv.reader(open(path, encoding="utf-8-sig")))


wb = Workbook()

# =================================================================== 第1部
ws1 = wb.active
ws1.title = "第1部_静止摩擦"
note(ws1, "A1", "第1部：静止摩擦トルク τs（1台目・2台目）", FT)
note(ws1, "A2", "モータ脱力、出力軸 → DYN-200 → アーム。おもりを止めずに足し続け、軸が動き出す直前のトルクを読む。止めずに足し続けて回った回のみ採用")
put(ws1, 3, 1, "零点 11/29 [N·m]", font=FB); put(ws1, 3, 2, 0.032, "0.000", fill=KEY)
note(ws1, "C3", "DYN-200 を外し何も付けずに読んだ値（11/29 第1部の後、20 s × 2 回とも 0.032）")
header(ws1, 5, 1, ["測定", "測定日", "1回目", "2回目", "3回目", "4回目", "5回目", "零点 [N·m]",
                   "平均（生）", "平均（零点補正後）", "標準偏差", "ばらつき", "扱い"],
       [26, 11, 8, 8, 8, 8, 8, 10, 10, 13, 9, 9, 30])
p1 = [("1台目 前回", "2026-11-27", [0.076, 0.071, 0.068, 0.071, 0.067], "未測定", "参考（零点不明）"),
      ("1台目 取り直し（慣らし後）", "2026-11-29", [0.098, 0.097, 0.098, 0.099, 0.097], "=$B$3", "採用"),
      ("2台目", "2026-11-29", [0.096, 0.099, 0.096, 0.094, 0.093], "=$B$3", "採用（零点は測定後に確認・暫定）")]
for i, (nm, d, vals, z, use) in enumerate(p1):
    r = 6 + i
    put(ws1, r, 1, nm, font=FB if use.startswith("採用") else F); put(ws1, r, 2, d)
    for k, v in enumerate(vals):
        put(ws1, r, 3 + k, v, "0.000")
    put(ws1, r, 8, z, "0.000", font=F if z == "未測定" else Font(name=FONT, size=10))
    put(ws1, r, 9, f"=AVERAGE(C{r}:G{r})", "0.0000", F)
    put(ws1, r, 10, f'=IF(ISNUMBER(H{r}),I{r}-H{r},"—")', "0.0000", FB,
        KEY if use.startswith("採用") else None)
    put(ws1, r, 11, f"=STDEV(C{r}:G{r})", "0.0000", F)
    put(ws1, r, 12, f"=K{r}/IF(ISNUMBER(J{r}),J{r},I{r})", "0.0%", F)
    put(ws1, r, 13, use)
note(ws1, "A10", "・1台目 取り直しは第3部（約240回転）の後。回す前に1回測った値 0.095（補正後 0.063）は参考扱い")
note(ws1, "A11", "・11/27 は零点を測っていない。初日の無負荷表示 約 0.004 が零点だったとすると補正後 約 0.067 で、今日とほぼ同じ")
note(ws1, "A12", "・零点を引かない生の値は 0.032 N·m 高く出る。今後は第1部の前と後に零点を読むこと")
img = Image("part1_比較_1台目vs2台目_20261129.png")
img.width, img.height = 680, 416
ws1.add_image(img, "A14")

# =================================================================== 第2部
ws2 = wb.create_sheet("第2部_トルク係数")
note(ws2, "A1", "第2部：トルク補正係数 a（実トルク = a × 指令）", FT)
note(ws2, "A2", "出力軸固定、MIT モード Kp=Kd=0 で +0.1〜+1.3 N·m を 13 段。開始温度 32〜34 ℃、温めなしの 10 回を採用")
M = [("1台目", "2026-11-27", "part2_report_10trials", "part2_batch10_20261127_retake（取り直し後の通し番号 4〜10, 12〜14）"),
     ("2台目", "2026-11-29", "motor2/part2_m2_10trials/report", "part2_m2_20261129 の 2〜8 回目 + part2_m2_set2_20261129 の 1〜3 回目")]
header(ws2, 4, 1, ["回", "1台目 a", "1台目 切片", "1台目 R²", "2台目 a", "2台目 切片", "2台目 R²"],
       [10, 10, 10, 10, 10, 10, 10])
for m, (_, _, d, _) in enumerate(M):
    rows = read_csv(f"{d}/summary_trials.csv")[1:11]
    for i, row in enumerate(rows):
        r = 5 + i
        put(ws2, r, 1, i + 1, font=F)
        put(ws2, r, 2 + 3 * m, float(row[2]), "0.000")
        put(ws2, r, 3 + 3 * m, float(row[4]), "+0.000;-0.000")
        put(ws2, r, 4 + 3 * m, float(row[5]), "0.0000")
for lab, fn, fmt, rr in (("平均", "AVERAGE", "0.000", 15), ("標準偏差", "STDEV", "0.000", 16)):
    put(ws2, rr, 1, lab, font=FB)
    for c in (2, 3, 4, 5, 6, 7):
        L = get_column_letter(c)
        put(ws2, rr, c, f"={fn}({L}5:{L}14)", fmt if c in (2, 5) else ("+0.000;-0.000" if c in (3, 6) else "0.0000"),
            FB if rr == 15 and c in (2, 5) else F, KEY if rr == 15 and c in (2, 5) else None)
put(ws2, 17, 1, "ばらつき", font=FB); put(ws2, 17, 2, "=B16/B15", "0.0%", F); put(ws2, 17, 5, "=E16/E15", "0.0%", F)
put(ws2, 18, 1, "1/a", font=FB); put(ws2, 18, 2, "=1/B15", "0.000", F); put(ws2, 18, 5, "=1/E15", "0.000", F)
note(ws2, "A19", "回の番号はこのまとめ用の通し番号。元のログ:")
for i, (nm, d, _, src) in enumerate(M):
    note(ws2, f"A{20 + i}", f"・{nm}（{d}）: {src}")
note(ws2, "A22", "・取り付けを変えると a が ±4% 程度変わる（1台目で確認: 0.985 / 1.018 / かみ合わせ不良 1.062）")

# 指令値ごと（両モーターの 10 回平均）
c0 = 9
ws2.cell(row=3, column=c0, value="指令値ごとのセンサ実測トルク（10 回平均）").font = FB
header(ws2, 4, c0, ["指令 [N·m]", "1台目 実測", "2台目 実測", "1台目 差", "2台目 差", "実測 = 指令"],
       [10, 10, 10, 9, 9, 10])
steps = [read_csv(f"{d}/summary_steps.csv") for _, _, d, _ in M]
n = len(steps[0]) - 1
for j in range(n):
    r = 5 + j
    put(ws2, r, c0, float(steps[0][1 + j][0]), "0.0")
    for m in range(2):
        put(ws2, r, c0 + 1 + m, float(steps[m][1 + j][-1]), "0.000")
        put(ws2, r, c0 + 3 + m, f"={get_column_letter(c0 + 1 + m)}{r}/{get_column_letter(c0)}{r}-1", "+0.0%;-0.0%", F)
    put(ws2, r, c0 + 5, f"={get_column_letter(c0)}{r}", "0.0", F)
lr = 4 + n
xL = get_column_letter(c0)
for m in range(2):
    yL = get_column_letter(c0 + 1 + m)
    put(ws2, lr + 2 + m, c0, f"{M[m][0]} 回帰", font=FB)
    put(ws2, lr + 2 + m, c0 + 1, f"=SLOPE({yL}5:{yL}{lr},{xL}5:{xL}{lr})", "0.000", FB)
    put(ws2, lr + 2 + m, c0 + 2, f"=INTERCEPT({yL}5:{yL}{lr},{xL}5:{xL}{lr})", "+0.000;-0.000", F)
note(ws2, f"{get_column_letter(c0 + 3)}{lr + 2}", "← 傾き・切片")

sc = ScatterChart()
xs = Reference(ws2, min_col=c0, min_row=5, max_row=lr)
for m, sym in ((0, "circle"), (1, "triangle")):
    s = Series(Reference(ws2, min_col=c0 + 1 + m, min_row=4, max_row=lr), xs, title_from_data=True)
    s.marker = Marker(symbol=sym, size=7)
    s.graphicalProperties.line.noFill = True
    sc.series.append(s)
s = Series(Reference(ws2, min_col=c0 + 5, min_row=4, max_row=lr), xs, title_from_data=True)
s.marker = Marker(symbol="none"); s.graphicalProperties.line.dashStyle = "dash"
sc.series.append(s)
tidy(sc, "指令トルクと実測トルク（10回平均）", "指令トルク [N·m]", "センサ実測トルク [N·m]", w=15)
sc.x_axis.scaling.min = 0; sc.x_axis.scaling.max = 1.4; sc.y_axis.scaling.min = 0; sc.y_axis.scaling.max = 1.4
ws2.add_chart(sc, "A25")

bc = BarChart()
bc.add_data(Reference(ws2, min_col=2, min_row=4, max_row=14), titles_from_data=True)
bc.add_data(Reference(ws2, min_col=5, min_row=4, max_row=14), titles_from_data=True)
bc.set_categories(Reference(ws2, min_col=1, min_row=5, max_row=14))
tidy(bc, "回ごとの a", "回", "a", w=15)
bc.y_axis.scaling.min = 0.95; bc.y_axis.scaling.max = 1.03
bc.varyColors = False
ws2.add_chart(bc, "I25")

# =================================================================== 第3部
ws3 = wb.create_sheet("第3部_摩擦")
note(ws3, "A1", "第3部：自由減速法による粘性摩擦 b・クーロン摩擦 τc", FT)
note(ws3, "A2", "出力軸無負荷、50〜175 rpm（6 段）× 5 回 = 30 本を 1 セットとし 4 セット。脱力して減速を記録し ω(t) を当てはめ。J はメーカー公表値")
put(ws3, 3, 1, "慣性 J [kg·m²]", font=FB); put(ws3, 3, 2, 0.0007, "0.0000", fill=KEY)
header(ws3, 5, 1, ["モーター / 測定", "セット", "曲線数", "τc [N·m]", "b [N·m/(rad/s)]",
                   "摩擦合計 @10 rad/s", "同速度のばらつき", "ログ"], [28, 12, 8, 10, 14, 14, 12, 34])
P3 = [("1台目 前回（参考）", "2026-11-27", "part3_report/part3_summary.csv", False),
      ("1台目 取り直し（慣らし後・採用）", "2026-11-29", "motor1_retake/part3_report/part3_summary.csv", True),
      ("2台目（採用）", "2026-11-29", "motor2/part3_report/part3_summary.csv", True)]
r = 6
total_rows = {}
for nm, d, path, adopt in P3:
    rows = read_csv(path)[1:]
    for row in rows:
        last = row[0].endswith("まとめ")
        put(ws3, r, 1, f"{nm}  {d}" if row is rows[0] else "", font=FB if adopt else F)
        put(ws3, r, 2, row[0], font=FB if last else F)
        put(ws3, r, 3, int(row[1]), font=F)
        put(ws3, r, 4, float(row[2]), "0.0000", fill=KEY if (last and adopt) else None)
        put(ws3, r, 5, float(row[3]), "0.00000", fill=KEY if (last and adopt) else None)
        put(ws3, r, 6, f"=D{r}+E{r}*10", "0.0000", FB if last else F)
        put(ws3, r, 7, float(row[5]) / 100 if row[5] else "", "0.0%")
        put(ws3, r, 8, row[6] if len(row) > 6 else ("part3_final*_20261127.csv" if row is rows[0] else ""))
        if last:
            total_rows[nm] = r
        r += 1
    r += 1
R1P, R1, R2 = (total_rows[k[0]] for k in P3)
note(ws3, f"A{r}", "・τc と b の分け方は不確か（セット間で b が ±15% 程度動く）。摩擦合計 τc + b·ω は再現性が高い")
note(ws3, f"A{r + 1}", "・1台目は 2 日止めた後の回し始めで摩擦が約 8% 大きく、約 240 回転後に前回の値へ戻った（慣らし前 4 セットは不採用）")
note(ws3, f"A{r + 2}", "・24 V のため 175 rpm（約 18 rad/s）まで。それより速い範囲は外挿")

# 速度ごとの摩擦トルク
r0 = r + 5
ws3.cell(row=r0 - 1, column=1, value="速度ごとの摩擦トルク τc + b·ω [N·m]（4セットまとめの値。18 rad/s より上は外挿）").font = FB
header(ws3, r0, 1, ["角速度 [rad/s]", "1台目（採用）", "2台目", "1台目 前回（参考）"])
for i, w in enumerate(range(0, 51, 2)):
    rr = r0 + 1 + i
    put(ws3, rr, 1, w, "0")
    for k, src in enumerate((R1, R2, R1P)):
        put(ws3, rr, 2 + k, f"=$D${src}+$E${src}*A{rr}", "0.0000", F)
le = r0 + 26
sc3 = ScatterChart()
xw = Reference(ws3, min_col=1, min_row=r0 + 1, max_row=le)
for col, dash in ((2, None), (3, None), (4, "dash")):
    s = Series(Reference(ws3, min_col=col, min_row=r0, max_row=le), xw, title_from_data=True)
    s.marker = Marker(symbol="none")
    if dash:
        s.graphicalProperties.line.dashStyle = dash
    sc3.series.append(s)
tidy(sc3, "摩擦トルク τc + b·ω（測定は 18 rad/s まで）", "出力軸の角速度 [rad/s]", "摩擦トルク [N·m]")
sc3.x_axis.scaling.min = 0; sc3.x_axis.scaling.max = 50; sc3.y_axis.scaling.min = 0
ws3.add_chart(sc3, f"F{r0}")

# =================================================================== 概要
ws0 = wb.create_sheet("概要", 0)
note(ws0, "A1", "RobStride 05 モータ同定 第1〜3部 結果まとめ（1台目・2台目）", FT)
note(ws0, "A2", "青字 = 測定値・公表値、黒字 = 計算式、緑字 = 他シート参照、黄色 = 補正式に使う採用値")
header(ws0, 4, 1, ["パラメータ", "記号", "単位", "1台目", "2台目", "差（2台目−1台目）", "差 [%]", "出どころ・備考"],
       [22, 7, 13, 11, 11, 15, 9, 52])
rows0 = [
    ("トルク補正係数", "a", "−", f"={S2}!B15", f"={S2}!E15", "0.000", "第2部（各10回）。取り付けにより ±4% 変わる"),
    ("補正で掛ける値", "1/a", "−", "=1/D5", "=1/E5", "0.000", "第2部"),
    ("静止摩擦トルク", "τs", "N·m", f"={S1}!J7", f"={S1}!J8", "0.000", "第1部（各5回、零点 0.032 補正後）。2台目は暫定"),
    ("クーロン摩擦トルク", "τc", "N·m", f"={S3}!D{R1}", f"={S3}!D{R2}", "0.0000", "第3部（各120本）"),
    ("粘性摩擦係数", "b", "N·m/(rad/s)", f"={S3}!E{R1}", f"={S3}!E{R2}", "0.00000", "第3部（分け方の精度は低い）"),
    ("摩擦合計 @10 rad/s", "τc+10b", "N·m", f"={S3}!F{R1}", f"={S3}!F{R2}", "0.0000", "第3部（再現性が高い指標）"),
    ("慣性モーメント（出力軸）", "J", "kg·m²", f"={S3}!B3", f"={S3}!B3", "0.0000", "メーカー公表値（RS系列产品规格介绍 2026.10.09 p.27）"),
]
for i, (nm, sym, unit, v1, v2, fmt, src) in enumerate(rows0):
    rr = 5 + i
    put(ws0, rr, 1, nm); put(ws0, rr, 2, sym); put(ws0, rr, 3, unit)
    put(ws0, rr, 4, v1, fmt, fill=KEY); put(ws0, rr, 5, v2, fmt, fill=KEY)
    put(ws0, rr, 6, f"=E{rr}-D{rr}", "+" + fmt + ";-" + fmt, F)
    put(ws0, rr, 7, f"=E{rr}/D{rr}-1", "+0.0%;-0.0%", F)
    put(ws0, rr, 8, src)
note(ws0, "A13", "測定日", FB)
note(ws0, "A14", "・1台目: 第2部 2026-11-27、第1部・第3部 2026-11-29（取り直し）　2台目: 第1〜3部 2026-11-29", F)
note(ws0, "A16", "補正式（数値は各モーターの採用値）", FB)
note(ws0, "A17", "ω ≠ 0： τcmd = (1/a) × ( τin + b·ω + τc·sign(ω) + J·dω/dt )　　ω = 0： τcmd = (1/a) × ( τin + τs )", F)
for k, col in enumerate("DE"):
    ws0[f"A{18 + k}"] = (f'="{"1台目" if k == 0 else "2台目"}： τcmd = "&TEXT({col}6,"0.000")&" × ( τin + "&TEXT({col}9,"0.00000")'
                         f'&"·ω + "&TEXT({col}8,"0.0000")&"·sign(ω) + "&TEXT({col}11,"0.0000")&"·dω/dt )　／ 静止時 "&TEXT({col}6,"0.000")&" × ( τin + "&TEXT({col}7,"0.000")&" )"')
    ws0[f"A{18 + k}"].font = F
note(ws0, "A21", "注意", FB)
for i, t in enumerate([
        "第1部：DYN-200 の零点が 11/29 に +0.032 N·m ずれていた。補正後の値を採用。11/27 の1台目は零点不明のため参考",
        "第2部：公式 SDK の RS05 トルク換算範囲 17 N·m を 5.5 N·m（マニュアル値）に修正して測定",
        "第2部：a は取り付け状態で ±4% 変わるため、2台の差（約 2%）は取り付けの差の範囲内",
        "第3部：1台目は 2 日止めた後に摩擦が約 8% 大きく、約 240 回転の慣らし後の値を採用"]):
    note(ws0, f"A{22 + i}", "・" + t, F)

# 摩擦系の 3 項目（τs, τc, 摩擦合計）を 1 台目/2 台目で並べる小さな表を作って棒グラフにする
header(ws0, 28, 1, ["項目", "1台目", "2台目"])
for i, (lab, rr) in enumerate((("τs", 7), ("τc", 8), ("摩擦合計 @10 rad/s", 10))):
    put(ws0, 29 + i, 1, lab)
    put(ws0, 29 + i, 2, f"=D{rr}", "0.0000", F)
    put(ws0, 29 + i, 3, f"=E{rr}", "0.0000", F)
bc0 = BarChart()
bc0.add_data(Reference(ws0, min_col=2, max_col=3, min_row=28, max_row=31), titles_from_data=True)
bc0.set_categories(Reference(ws0, min_col=1, min_row=29, max_row=31))
tidy(bc0, "摩擦の比較 [N·m]", None, "N·m", w=14, h=7.5)
bc0.y_axis.scaling.min = 0
bc0.varyColors = False
ws0.add_chart(bc0, "E27")

for ws in wb.worksheets:
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
wb.save(OUT)
print("saved", OUT)
