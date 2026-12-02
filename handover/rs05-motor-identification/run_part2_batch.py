"""第2部を N 回続けて実行する (各回の前にモーター温度が目標以下になるまで待つ)。

    python run_part2_batch.py --trials 10 --cool 33 --tag batch10

各回は ident_part2.py をそのまま呼ぶので、安全停止の条件も同じ。
1 回でも中止 (出力軸が動いた・定格超え・温度超え・通信失敗) したら、そこで全体を止める。
"""
import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--trials", type=int, default=10)
p.add_argument("--cool", type=float, default=33.0, help="この温度 ℃ 以下になってから測る")
p.add_argument("--tag", default="batch10")
p.add_argument("--start", type=int, default=1, help="途中から再開する場合の試行番号")
p.add_argument("--max-min", type=float, default=60.0, help="冷却待ちの上限 分")
p.add_argument("--outdir", help="既存の保存先 (再開時)")
p.add_argument("--temp-min", type=float, help="この温度 ℃ 未満なら温めてから測る")
p.add_argument("--id", default="127", help="モーターの CAN ID (2台目は 2)")
p.add_argument("--temp-window", type=float, nargs=2, metavar=("LO", "HI"),
               help="測定ログの開始温度がこの範囲の回だけ数える (例 32 34)")
p.add_argument("--need", type=int, help="--temp-window を満たす回がこの数になったら終了")
a = p.parse_args()

here = Path(__file__).parent
outdir = Path(a.outdir) if a.outdir else here / f"part2_{a.tag}_{datetime.now():%Y%m%d}"
outdir.mkdir(exist_ok=True)
py = sys.executable
valid = []

for n in range(a.start, a.trials + 1):
    print(f"\n===== 試行 {n}/{a.trials}  {datetime.now():%H:%M:%S} =====", flush=True)
    r = subprocess.run([py, "-u", str(here / "wait_cool.py"), "--id", a.id, "--target", str(a.cool),
                        "--interval", "20", "--max-min", str(a.max_min)], capture_output=True, text=True, encoding="utf-8")
    last = [l for l in r.stdout.splitlines() if "温度" in l or "冷却" in l or "時間切れ" in l]
    print("  " + " / ".join(last[-2:]), flush=True)
    if r.returncode != 0 or "時間切れ" in r.stdout:
        print("冷却待ちで失敗/時間切れ。中止します。", r.stderr[-500:])
        sys.exit(1)
    if a.temp_min is not None:
        # 冷えすぎていたら温める (開始温度を temp_min〜cool にそろえる)
        r = subprocess.run([py, "-u", str(here / "warm_up.py"), "--id", a.id, "--target", str(a.temp_min)],
                           capture_output=True, text=True, encoding="utf-8")
        last = [l for l in r.stdout.splitlines() if l.strip()][-1:] or ["(出力なし)"]
        print("  温め: " + last[0], flush=True)
        if r.returncode != 0 or "中止" in r.stdout or "時間切れ" in r.stdout:
            print("温めで失敗/中止。全体を止めます。", r.stdout[-500:], r.stderr[-500:])
            sys.exit(1)
    out = outdir / f"part2_trial{n:02d}.csv"
    r = subprocess.run([py, "-u", str(here / "ident_part2.py"), "--id", a.id, "--trial", str(n), "--out", str(out)],
                       capture_output=True, text=True, encoding="utf-8")
    keep = [l for l in r.stdout.splitlines() if "傾き a" in l or "中止" in l or "センサー無負荷" in l]
    print("  " + "\n  ".join(keep), flush=True)
    if r.returncode != 0 or any("中止" in l for l in keep) or not any("傾き a" in l for l in keep):
        print("この試行が中止/失敗しました。全体を止めます。\n", r.stdout[-800:], r.stderr[-800:])
        sys.exit(1)
    if a.temp_window:
        import csv as _csv
        t_start = float(next(_csv.DictReader(open(out, encoding="utf-8")))["Temp_C"])
        lo, hi = a.temp_window
        if lo <= t_start <= hi:
            valid.append(n)
            print(f"  開始温度 {t_start:.0f}℃ → 採用 ({len(valid)}/{a.need or '-'})", flush=True)
        else:
            out.rename(out.with_name(out.stem + "_温度外.csv"))
            print(f"  開始温度 {t_start:.0f}℃ → 範囲外 ({lo:.0f}〜{hi:.0f}℃) のため数えない", flush=True)
        if a.need and len(valid) >= a.need:
            break

if a.temp_window:
    print(f"\n採用 {len(valid)} 回: {valid}  保存先: {outdir}")
else:
    print(f"\n全 {a.trials} 回 完了: {outdir}")
