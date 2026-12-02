#!/usr/bin/env python3
"""
一定トルクの確認（無負荷）: MIT モードで一定のトルクを指令したとき、実際にどれだけのトルクが出ているかを、
加速度から逆算する。補正式の確認で「指令より実トルクが小さい」ように見えた原因を調べるためのもの。

1 回の流れ（指令レベルごと）:
  キック   0.10 N·m で回し始め、ω が --start-vel を超えるまで（静止摩擦を越えるため）
  一定     指令 c を --hold 秒（ω が 14 rad/s を超えるか 0.3 rad/s 未満になったら打ち切り）
  脱力     そのまま自由減速を記録（比較用：電流なしの摩擦）

解析:  J·dω/dt = τ実 − (τc + b·ω)   →   τ実 = J·dω/dt + τc + b·ω
  τc, b は脱力区間（電流なし）の減速から、その場で求めた値と、採用値の両方で計算する。

    python check_const_torque.py --id 127 --levels 0,0.03,0.045,0.06,0.08,0.10 --repeat 2
    python check_const_torque.py --analyze ctq_*.csv
"""
from __future__ import annotations

import argparse
import csv
import glob
import time
from datetime import datetime
from pathlib import Path

import numpy as np

J = 0.0007
TAUC, B = 0.0308, 0.00139      # 1台目 採用値（電流なしで測った摩擦）
KICK = 0.10
KICK_I = 0.15            # 電流モードのキック [A]（Kt ≈ 0.665 N·m/A なら約 0.10 N·m）
SPEED_ABORT = 16.0


def run(a):
    from robstride_dynamics import Motor, ParameterType
    from robstride_dynamics import table as rs_table
    from robstride_usbcan import RobstrideBusWin

    rs_table.MODEL_MIT_TORQUE_TABLE[a.model] = 5.5
    levels = [float(x) for x in a.levels.split(",")]
    out = Path(a.out or datetime.now().strftime("ctq_%Y%m%d_%H%M%S.csv"))
    M = "m"
    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model=a.model)})
    bus.connect()
    t_all = time.perf_counter()
    aborted = None
    try:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Time_ms", "Run", "Level_Nm", "Phase", "t_s", "Cmd_Nm", "Vel_rad_s", "TorqueMIT_Nm", "Iq_A"])
            run_no = 0
            for rep in range(a.repeat):
                for c in levels:
                    run_no += 1
                    bus.disable(M)
                    bus.set_run_mode(M, 3 if a.ctrl == "current" else 0)
                    bus.enable(M)
                    t0 = time.perf_counter()
                    phase, t_ph = "kick", t0
                    last_cmd = None
                    while True:
                        now = time.perf_counter()
                        if phase == "kick" and now - t0 > 1.0:
                            raise RuntimeError("キックで回り始めません")
                        if a.ctrl == "current":
                            cmd = KICK_I if phase == "kick" else c
                            if cmd != last_cmd:
                                bus.set_target_current(M, cmd)
                                last_cmd = cmd
                            v = bus.read(M, ParameterType.MECHANICAL_VELOCITY)
                            iq = bus.read(M, ParameterType.IQ_FILTERED)
                            tq, temp = "", 0.0
                            now = time.perf_counter()
                            w.writerow([f"{(now - t_all) * 1000:.1f}", run_no, c, phase, f"{now - t0:.4f}",
                                        f"{cmd:.4f}", f"{v:.5f}", tq, f"{iq:.4f}"])
                            if abs(v) > SPEED_ABORT:
                                raise RuntimeError(f"速度超過 {v:.2f}")
                            if phase == "kick" and v > a.start_vel:
                                phase, t_ph = "const", now
                            elif phase == "const" and (now - t_ph > a.hold or v > 14.0 or v < 0.3):
                                break
                            continue
                        cmd = KICK if phase == "kick" else c
                        bus.write_operation_frame(M, position=0.0, kp=0.0, kd=0.0, velocity=0.0, torque=cmd)
                        _, v_mit, tq, temp = bus.read_operation_frame(M)
                        if a.no_read:
                            # 返事の速度だけ使う（SDK の換算範囲 33 → 実際は 50 rad/s なので 50/33 倍）
                            v, iq = v_mit * 50.0 / 33.0, ""
                        else:
                            v = bus.read(M, ParameterType.MECHANICAL_VELOCITY)
                            iq = bus.read(M, ParameterType.IQ_FILTERED) if a.log_iq else ""
                        now = time.perf_counter()
                        w.writerow([f"{(now - t_all) * 1000:.1f}", run_no, c, phase, f"{now - t0:.4f}",
                                    f"{cmd:.4f}", f"{v:.5f}", f"{tq:.4f}", iq])
                        if abs(v) > SPEED_ABORT:
                            raise RuntimeError(f"速度超過 {v:.2f}")
                        if temp > 60:
                            raise RuntimeError("温度超過")
                        if phase == "kick" and v > a.start_vel:
                            phase, t_ph = "const", now
                        elif phase == "const" and (now - t_ph > a.hold or v > 14.0 or v < 0.3):
                            break
                    if a.ctrl == "current":
                        bus.set_target_current(M, 0.0)     # 0 A にしてから脱力（SDK の注意どおり）
                    bus.disable(M)
                    t_cut = time.perf_counter()
                    while time.perf_counter() - t_cut < 0.6:
                        v = bus.read(M, ParameterType.MECHANICAL_VELOCITY)
                        now = time.perf_counter()
                        w.writerow([f"{(now - t_all) * 1000:.1f}", run_no, c, "coast", f"{now - t0:.4f}",
                                    "0", f"{v:.5f}", ""])
                    f.flush()
                    print(f"  {run_no:2d}: 指令 {c:.3f} N·m  終了  温度 {temp:.0f}℃", flush=True)
                    time.sleep(a.pause)
    except KeyboardInterrupt:
        aborted = "Ctrl+C"
    except RuntimeError as e:
        aborted = str(e)
    finally:
        bus.disconnect(disable_torque=True)
    print(f"\n{'!! 中止: ' + aborted if aborted else 'ログ保存'}: {out}")
    analyze([str(out)])


def seg_accel(t, v, skip):
    """区間の最初 skip 秒を除き、ω(t) を 2 次式で当てはめて、平均の加速度と平均速度を返す。"""
    m = t >= t[0] + skip
    t, v = t[m], v[m]
    if len(t) < 15:
        return float("nan"), float("nan"), 0
    p = np.polyfit(t - t[0], v, 2)
    acc = np.polyval(np.polyder(p), t - t[0])
    return float(acc.mean()), float(v.mean()), len(t)


def analyze(paths):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
    for path in paths:
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        res = []
        print(f"\n=== {path}")
        print(f"{'回':>3} {'指令':>6} {'平均ω':>7} {'加速度':>8} | {'脱力時の摩擦':>10} {'実トルク(その場)':>14} {'実トルク(採用値)':>14}")
        for run in sorted({int(r["Run"]) for r in rows}):
            R = [r for r in rows if int(r["Run"]) == run]
            c = float(R[0]["Level_Nm"])
            tc = np.array([float(r["t_s"]) for r in R if r["Phase"] == "const"])
            vc = np.array([float(r["Vel_rad_s"]) for r in R if r["Phase"] == "const"])
            tk = np.array([float(r["t_s"]) for r in R if r["Phase"] == "coast"])
            vk = np.array([float(r["Vel_rad_s"]) for r in R if r["Phase"] == "coast"])
            acc, wm, n = seg_accel(tc, vc, 0.03)
            # 脱力区間: 12 ms 除き、0.5 rad/s 以上で減速度 → その速度での摩擦トルク
            m = (tk >= tk[0] + 0.012) & (vk > 0.5) if len(tk) else np.array([], bool)
            if m.sum() > 8:
                pk = np.polyfit(tk[m], vk[m], 1)
                fric_here = -J * pk[0]                 # 平均速度付近の摩擦（電流なし）
                w_here = vk[m].mean()
            else:
                fric_here, w_here = float("nan"), float("nan")
            real_now = J * acc + (fric_here if np.isfinite(fric_here) else TAUC + B * wm) + B * (wm - w_here if np.isfinite(w_here) else 0)
            real_adopt = J * acc + TAUC + B * wm
            res.append((c, wm, acc, real_adopt, real_now))
            print(f"{run:>3} {c:6.3f} {wm:7.2f} {acc:8.1f} | {fric_here:10.4f} {real_now:14.4f} {real_adopt:14.4f}")
        R = np.array([x for x in res if np.isfinite(x[2])])
        if len(R) >= 3:
            k, off = np.polyfit(R[:, 0], R[:, 3], 1)
            print(f"\n  実トルク（採用値の摩擦で計算） ≈ {k:.3f} × 指令 {off:+.4f} N·m")
            print("  （摩擦が脱力時と同じと仮定。傾きが a≈0.985 で切片が 0 付近なら指令どおり出ている）")
            fig, ax = plt.subplots(figsize=(6.5, 5.5))
            ax.scatter(R[:, 0], R[:, 3], color="#1f5aa6", zorder=3, label="実トルク（加速度から逆算）")
            xx = np.array([0, R[:, 0].max() * 1.05])
            ax.plot(xx, k * xx + off, color="#e07b24", label=f"近似 {k:.3f}x {off:+.4f}")
            ax.plot(xx, 0.985 * xx, ls=":", color="#888888", label="期待 0.985x（第2部）")
            ax.set_xlabel("指令トルク [N・m]"); ax.set_ylabel("実トルク [N・m]")
            ax.grid(alpha=0.3); ax.legend(); ax.set_title("一定トルク指令での実トルク（無負荷・回転中）")
            fig.tight_layout(); fig.savefig(Path(path).with_suffix(".png"), dpi=110); plt.close(fig)
            print(f"  グラフ: {Path(path).with_suffix('.png')}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM8")
    ap.add_argument("--id", type=lambda s: int(s, 0), default=127)
    ap.add_argument("--model", default="rs-05")
    ap.add_argument("--levels", default="0,0.03,0.045,0.06,0.08,0.10")
    ap.add_argument("--repeat", type=int, default=2)
    ap.add_argument("--start-vel", type=float, default=4.0, help="キックをやめる速度 rad/s")
    ap.add_argument("--hold", type=float, default=1.0)
    ap.add_argument("--pause", type=float, default=0.8)
    ap.add_argument("--ctrl", default="mit", choices=["mit", "current"],
                    help="mit: MIT モードでトルク指令 [N·m] / current: 電流モードで iq 指令 [A]（--levels も A）")
    ap.add_argument("--log-iq", action="store_true", help="q 軸電流 iqf も記録（周期が少し遅くなる）")
    ap.add_argument("--no-read", action="store_true",
                    help="指令の合間にパラメータを読まない（速度は MIT の返事から）")
    ap.add_argument("--out")
    ap.add_argument("--analyze", nargs="+")
    a = ap.parse_args()
    if a.analyze:
        analyze([q for pat in a.analyze for q in sorted(glob.glob(pat))])
    else:
        run(a)


if __name__ == "__main__":
    main()
