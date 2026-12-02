#!/usr/bin/env python3
"""
モータ同定 第2部: トルク補正係数 a  (RobStride 05 + DYN-200)

手順書「モータ同定手順書」第2部と同じ内容:
  出力軸を固定し、指令トルクを +0.1, +0.2, …, +MAX, −0.1, …, −MAX と段階的に与え、
  各段のセンサ実測トルクを平均 → 指令 vs 実測 を直線近似、傾き = a (補正で掛けるのは 1/a)。

接続:
  モータ RS05 (COM8, 公式 USB-CAN)  — カップリング — DYN-200 (COM9) — 固定
  トルク指令は MIT(運控)モード: kp = kd = 0, 速度 0, フィードフォワードトルクのみ。

安全:
  * 指令は RS05 定格 1.6 N·m を超えない (コードで上限固定)
  * 出力軸が回ったら (|速度| > --vel-abort) 即 0 N·m → 脱力して中止
  * 温度 > --temp-abort ℃、通信が続けて途切れたら中止
  * 終了時・Ctrl+C 時は必ず 0 N·m を送ってから脱力

使い方:
  python ident_part2.py --dry-run                 # 指令の段取りだけ表示 (モータは動かさない)
  python ident_part2.py --trial 1                 # 1回目 (手順書は 3 回行い平均)
  python ident_part2.py --analyze part2_*.csv     # 既存ログから a を再計算
"""

from __future__ import annotations

import argparse
import csv
import glob
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

RATED_TORQUE_NM = 1.6  # RS05 定格。これを超える指令は出さない


def build_steps(step: float, max_nm: float, direction: str = "both") -> list[float]:
    n = int(round(max_nm / step))
    pos = [round(step * k, 4) for k in range(1, n + 1)]
    if direction == "pos":
        return pos
    if direction == "neg":
        return [-v for v in pos]
    return pos + [-v for v in pos]


# ------------------------------------------------------------------ 実験
def run(a):
    from robstride_dynamics import Motor, ParameterType
    from robstride_dynamics import table as rs_table
    from robstride_usbcan import RobstrideBusWin
    from dyn200_logger import Dyn200, ModbusError, regs_to_value

    # 公式 SDK の MIT トルク換算範囲 (rs-05 = 17 N·m) は実機と合わない。
    # 実験 (2026-11-27): 17 のままだと実トルク ≈ 0.32 × 指令 → RS05 の範囲は ±5.5 N·m と判断。
    old = rs_table.MODEL_MIT_TORQUE_TABLE.get(a.model)
    rs_table.MODEL_MIT_TORQUE_TABLE[a.model] = a.mit_torque_range
    print(f"MIT トルク換算範囲: {a.model} {old} → {a.mit_torque_range} N·m")

    steps = build_steps(a.step, a.max, a.direction)
    out = Path(a.out or datetime.now().strftime(f"part2_trial{a.trial}_%Y%m%d_%H%M%S.csv"))
    M = "m"

    sensor = Dyn200(a.sensor_port, a.sensor_baud, 1)

    def read_sensor():
        regs = sensor.read_regs(0x0000, 4)
        return regs_to_value(regs[0:2], "i32", "big") * 0.001, regs_to_value(regs[2:4], "i32", "big")

    # センサーのゼロ点確認 (無指令時の値を記録しておく)
    zeros = []
    for _ in range(20):
        try:
            zeros.append(read_sensor()[0])
        except ModbusError:
            pass
    sensor_zero = float(np.mean(zeros)) if zeros else 0.0
    print(f"センサー無負荷値 (平均 {len(zeros)} 点): {sensor_zero:+.4f} N·m")

    bus = RobstrideBusWin(a.motor_port, {M: Motor(id=a.id, model=a.model)})
    bus.connect()
    aborted = None
    pos0 = [None]  # 開始位置 (最初の状態フレームで記録)
    t0 = time.perf_counter()
    fails = 0

    def send(cmd):
        """MIT フレームでトルク指令を送り、モータ状態を返す。"""
        bus.write_operation_frame(M, position=0.0, kp=0.0, kd=0.0, velocity=0.0, torque=cmd)
        return bus.read_operation_frame(M)  # pos, vel, torque, temp

    try:
        bus.disable(M)
        bus.set_run_mode(M, 0)  # MIT (運控) モード
        bus.enable(M)

        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Time_ms", "Step", "CmdTorque_Nm", "Pos_rad", "Vel_rad_s", "Torque_Nm",
                        "Temp_C", "Sensor_Nm", "Sensor_rpm", "Phase"])

            def segment(cmd, dur, step_idx, phase):
                nonlocal fails
                end = time.perf_counter() + dur
                while time.perf_counter() < end:
                    try:
                        pos, vel, tq, temp = send(cmd)
                        s_nm, s_rpm = read_sensor()
                        fails = 0
                    except (RuntimeError, AssertionError, ModbusError) as e:
                        fails += 1
                        if fails >= 10:
                            raise RuntimeError(f"通信が続けて失敗: {e}")
                        continue
                    w.writerow([f"{(time.perf_counter() - t0) * 1000:.1f}", step_idx, f"{cmd:.4f}",
                                f"{pos:.5f}", f"{vel:.5f}", f"{tq:.5f}", f"{temp:.1f}",
                                f"{s_nm:.4f}", s_rpm, phase])
                    if pos0[0] is None:
                        pos0[0] = pos
                    if abs(pos - pos0[0]) > a.pos_abort:
                        raise RuntimeError(f"出力軸が開始位置から {pos - pos0[0]:+.3f} rad 動きました。固定を確認してください")
                    if abs(vel) > a.vel_abort or abs(s_rpm) > a.vel_abort * 60 / (2 * np.pi):
                        raise RuntimeError(f"出力軸が回っています (vel={vel:+.3f} rad/s)。固定を確認してください")
                    if abs(s_nm - sensor_zero) > RATED_TORQUE_NM:
                        raise RuntimeError(f"実測トルク {s_nm:+.3f} N·m が定格 {RATED_TORQUE_NM} N·m を超えました")
                    if temp > a.temp_abort:
                        raise RuntimeError(f"温度 {temp:.1f}℃ が上限 {a.temp_abort}℃ を超えました")

            segment(0.0, 1.0, 0, "zero")
            for k, cmd in enumerate(steps, 1):
                assert abs(cmd) <= RATED_TORQUE_NM
                print(f"  [{k:2d}/{len(steps)}] 指令 {cmd:+.2f} N·m", flush=True)
                segment(cmd, a.hold, k, "hold")
                segment(0.0, a.rest, k, "rest")
                f.flush()
    except KeyboardInterrupt:
        aborted = "Ctrl+C"
    except RuntimeError as e:
        aborted = str(e)
    finally:
        try:
            for _ in range(5):
                bus.write_operation_frame(M, 0.0, 0.0, 0.0, 0.0, 0.0)
                time.sleep(0.01)
        finally:
            bus.disconnect(disable_torque=True)
            sensor.close()

    if aborted:
        print(f"\n!! 中止: {aborted}  (0 N·m を送って脱力済み)  ログ: {out}")
        return
    print(f"\nログ保存: {out}")
    analyze([str(out)], a.avg, sensor_zero_override=None)


# ------------------------------------------------------------------ 解析
def step_means(path: str, avg: float):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    by = {}
    for r in rows:
        if r["Phase"] != "hold":
            continue
        by.setdefault(int(r["Step"]), []).append(r)
    zero_rows = [float(r["Sensor_Nm"]) for r in rows if r["Phase"] == "zero"]
    zero = float(np.mean(zero_rows)) if zero_rows else 0.0
    cmd, meas, meas_sd, motor_tq = [], [], [], []
    for k in sorted(by):
        rs = by[k]
        t_end = float(rs[-1]["Time_ms"])
        tail = [r for r in rs if float(r["Time_ms"]) >= t_end - avg * 1000]  # 落ち着いた後半だけ平均
        s = np.array([float(r["Sensor_Nm"]) for r in tail]) - zero
        cmd.append(float(rs[0]["CmdTorque_Nm"]))
        meas.append(s.mean()); meas_sd.append(s.std())
        motor_tq.append(np.mean([float(r["Torque_Nm"]) for r in tail]))
    return np.array(cmd), np.array(meas), np.array(meas_sd), np.array(motor_tq), zero


def analyze(paths, avg, sensor_zero_override=None):
    all_cmd, all_meas = [], []
    for p in paths:
        cmd, meas, sd, mtq, zero = step_means(p, avg)
        if len(cmd) == 0:
            print(f"{p}: hold データなし"); continue
        sign = np.sign(np.polyfit(cmd, meas, 1)[0]) or 1.0
        meas = meas * sign  # センサーの向きが逆なら符号をそろえる
        slope, icpt = np.polyfit(cmd, meas, 1)
        r2 = np.corrcoef(cmd, meas)[0, 1] ** 2
        print(f"\n== {Path(p).name} ==  (センサー零点 {zero:+.4f} N·m 差し引き"
              f"{', センサー符号反転' if sign < 0 else ''})")
        print("  指令[N·m]  実測[N·m]  (sd)     モータ報告[N·m]")
        for c, m, s, t in zip(cmd, meas, sd, mtq):
            print(f"  {c:+7.2f}   {m:+8.4f}  ({s:.4f})   {t:+8.4f}")
        resid = meas - (slope * cmd + icpt)
        print(f"  傾き a = {slope:.4f}   1/a = {1 / slope:.4f}   切片 = {icpt:+.4f}   R² = {r2:.5f}"
              f"   残差 最大 {np.abs(resid).max():.4f} N·m")
        all_cmd += list(cmd); all_meas += list(meas)
        save_plot(p, cmd, meas, slope, icpt, r2)
    if len(paths) > 1 and all_cmd:
        slope, icpt = np.polyfit(all_cmd, all_meas, 1)
        r2 = np.corrcoef(all_cmd, all_meas)[0, 1] ** 2
        print(f"\n== 全試行まとめ ({len(paths)} 本) ==  a = {slope:.4f}   1/a = {1 / slope:.4f}"
              f"   切片 = {icpt:+.4f}   R² = {r2:.5f}")


def save_plot(path, cmd, meas, slope, icpt, r2):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
    fig, ax = plt.subplots(figsize=(6, 5))
    lim = max(abs(cmd).max(), abs(meas).max()) * 1.1
    ax.plot([-lim, lim], [-lim, lim], "--", color="gray", lw=0.8, label="実測 = 指令")
    ax.plot(cmd, meas, "o", label="実測")
    x = np.linspace(-lim, lim, 2)
    ax.plot(x, slope * x + icpt, label=f"近似 a={slope:.4f}, R²={r2:.4f}")
    ax.set_xlabel("指令トルク [N·m]"); ax.set_ylabel("センサ実測トルク [N·m]")
    ax.set_title("トルク補正係数 a (RS05)"); ax.grid(alpha=0.3); ax.legend()
    png = Path(path).with_suffix(".png")
    fig.tight_layout(); fig.savefig(png, dpi=120)
    print(f"  グラフ: {png}")


def main():
    p = argparse.ArgumentParser(description="同定 第2部: トルク補正係数 a")
    p.add_argument("--motor-port", default="COM8")
    p.add_argument("--id", type=lambda s: int(s, 0), default=127)
    p.add_argument("--model", default="rs-05")
    p.add_argument("--sensor-port", default="COM9")
    p.add_argument("--sensor-baud", type=int, default=19200)
    p.add_argument("--step", type=float, default=0.1, help="指令の刻み N·m")
    p.add_argument("--max", type=float, default=1.3, help=f"最大指令 N·m (上限 {RATED_TORQUE_NM})")
    p.add_argument("--hold", type=float, default=2.0, help="各段の保持時間 s")
    p.add_argument("--avg", type=float, default=1.0, help="保持の後半この秒数を平均")
    p.add_argument("--rest", type=float, default=1.0, help="段の間に 0 N·m に戻す時間 s")
    p.add_argument("--vel-abort", type=float, default=1.5, help="この速度 rad/s を超えたら中止")
    p.add_argument("--pos-abort", type=float, default=0.3, help="開始位置からこの角度 rad 動いたら中止")
    p.add_argument("--temp-abort", type=float, default=60.0, help="この温度 ℃ を超えたら中止")
    p.add_argument("--direction", default="pos", choices=["pos", "neg", "both"],
                   help="指令の向き (固定が片側だけなら pos)")
    p.add_argument("--mit-torque-range", type=float, default=5.5,
                   help="MIT フレームのトルク換算範囲 N·m (RS05 実測で 5.5)")
    p.add_argument("--trial", type=int, default=1)
    p.add_argument("--out")
    p.add_argument("--dry-run", action="store_true", help="段取りを表示するだけ")
    p.add_argument("--analyze", nargs="+", help="既存ログを解析")
    a = p.parse_args()

    if a.max > RATED_TORQUE_NM:
        sys.exit(f"--max {a.max} は RS05 定格 {RATED_TORQUE_NM} N·m を超えています")
    if a.analyze:
        paths = [q for pat in a.analyze for q in sorted(glob.glob(pat))]
        analyze(paths, a.avg)
        return
    steps = build_steps(a.step, a.max, a.direction)
    total =1.0 + len(steps) * (a.hold + a.rest)
    print(f"指令 {len(steps)} 段: {steps}")
    print(f"各段 保持 {a.hold}s (後半 {a.avg}s を平均) + 0N·m {a.rest}s、合計 約 {total:.0f} 秒")
    if a.dry_run:
        return
    run(a)


if __name__ == "__main__":
    main()
