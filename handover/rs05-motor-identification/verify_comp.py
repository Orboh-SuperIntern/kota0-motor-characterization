#!/usr/bin/env python3
"""
補正式の確認実験（無負荷）: 補正式だけで、モーターが目標の速度の動きどおりに動くかを見る。

考え方:
  出力軸が無負荷なら、外に出したいトルク τin は 0。
  補正式が正しければ、モーターは自分の摩擦と慣性の分だけを打ち消すので、
  「目標の角加速度 ω̇ と目標速度 ω」を入れるだけで、その通りに加速・等速・減速するはず。
      τcmd = (0 + b·ω + τc·sign(ω) + J·ω̇) / a      （ω は目標速度、ω̇ は目標の角加速度）
  速度のフィードバックは一切しない（補正式だけで動かす）。

1 回の流れ（MIT モード、Kp = Kd = 0、トルク指令だけ）:
  加速   0 → 目標速度   ω̇ = +α
  等速   目標速度で --hold 秒   ω̇ = 0    ← 摩擦補償が合っていれば速度が一定のまま
  減速   目標速度 → 0   ω̇ = −α
  脱力   そのまま自由減速（比較用）

--mode
  full     : 補正式すべて（摩擦 + 慣性、÷a）
  nofric   : 摩擦項なし（慣性だけ）。比較用。摩擦に負けてほとんど動かないはず
--direction neg で逆回転（逆回転の摩擦は測っていないので、正回転の値がそのまま使えるかの確認になる）

安全:
  * 指令は ±--cmd-limit（既定 0.3 N·m、定格 1.6 の 2 割以下）で頭打ち
  * 実速度が 20 rad/s か「目標 + 5 rad/s」を超えたら即脱力して中止
  * 温度 60 ℃ 超で中止。終了・中止・Ctrl+C では必ず脱力

    python verify_comp.py --dry-run
    python verify_comp.py --motor 1 --id 127 --trials 1          # まず 1 回
    python verify_comp.py --analyze verify_*.csv
"""
from __future__ import annotations

import argparse
import csv
import glob
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from ident import MOTOR1, MOTOR2, corrected_command

SPEED_LIMIT = 20.0      # rad/s（24 V での安全上限）
PARAMS = {1: MOTOR1, 2: MOTOR2}


def profile(t, a):
    """時刻 t [s] の目標速度・目標角加速度・区間名（正の向き）。"""
    W, A = a.speed, a.alpha
    t1 = W / A
    t2 = t1 + a.hold
    t3 = t2 + t1
    if t < t1:
        return A * t, A, "accel"
    if t < t2:
        return W, 0.0, "hold"
    if t < t3:
        return W - A * (t - t2), -A, "decel"
    return 0.0, 0.0, "done"


def command(w_ref, w_dot, p, mode):
    if mode == "full":
        return corrected_command(0.0, w_ref, w_dot, **p, limit=1e9)
    if mode == "nofric":
        return p["J"] * w_dot / p["a"]
    raise ValueError(mode)


# ------------------------------------------------------------------ 実験
def run(a):
    from robstride_dynamics import Motor, ParameterType
    from robstride_dynamics import table as rs_table
    from robstride_usbcan import RobstrideBusWin

    rs_table.MODEL_MIT_TORQUE_TABLE[a.model] = 5.5     # RS05 の正しい換算範囲（第2部で確認）
    p = PARAMS[a.motor]
    sgn = 1.0 if a.direction == "pos" else -1.0
    if a.speed > SPEED_LIMIT * 0.9:
        raise SystemExit(f"--speed は {SPEED_LIMIT * 0.9:.0f} rad/s 以下にしてください")
    out = Path(a.out or datetime.now().strftime(f"verify_m{a.motor}_{a.mode}_{a.direction}_%Y%m%d_%H%M%S.csv"))
    print(f"モーター{a.motor} (ID {a.id})  値 {p}\nモード {a.mode}  向き {a.direction}  "
          f"目標 {a.speed} rad/s  α {a.alpha} rad/s²  等速 {a.hold} s  → {out}")

    M = "m"
    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model=a.model)})
    bus.connect()
    aborted = None
    t_all = time.perf_counter()
    try:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Time_ms", "Trial", "Phase", "t_s", "Wref_rad_s", "Wdot_ref", "Cmd_Nm",
                        "Vel_rad_s", "VelMIT_rad_s", "TorqueMIT_Nm", "Temp_C"])
            for trial in range(1, a.trials + 1):
                bus.disable(M)
                bus.set_run_mode(M, 0)          # MIT モード
                bus.enable(M)
                t0 = time.perf_counter()
                phase = "accel"
                temp = 0.0
                while True:
                    t = time.perf_counter() - t0
                    w_ref, w_dot, phase = profile(t, a)
                    if phase == "done":
                        break
                    w_ref *= sgn
                    w_dot *= sgn
                    cmd = command(w_ref, w_dot, p, a.mode)
                    cmd = max(-a.cmd_limit, min(a.cmd_limit, cmd))
                    bus.write_operation_frame(M, position=0.0, kp=0.0, kd=0.0, velocity=0.0, torque=cmd)
                    _, v_mit, tq_mit, temp = bus.read_operation_frame(M)
                    v = bus.read(M, ParameterType.MECHANICAL_VELOCITY)
                    w.writerow([f"{(time.perf_counter() - t_all) * 1000:.1f}", trial, phase, f"{t:.4f}",
                                f"{w_ref:.4f}", f"{w_dot:.2f}", f"{cmd:.5f}", f"{v:.5f}",
                                f"{v_mit:.4f}", f"{tq_mit:.4f}", f"{temp:.1f}"])
                    if abs(v) > min(SPEED_LIMIT, a.speed + 5.0):
                        raise RuntimeError(f"速度超過 {v:+.2f} rad/s")
                    if temp > a.temp_abort:
                        raise RuntimeError(f"温度 {temp:.1f}℃ が上限を超えました")
                # 脱力して自由減速（比較用）
                bus.disable(M)
                t_cut = time.perf_counter()
                while time.perf_counter() - t_cut < a.coast:
                    v = bus.read(M, ParameterType.MECHANICAL_VELOCITY)
                    t = time.perf_counter() - t0
                    w.writerow([f"{(time.perf_counter() - t_all) * 1000:.1f}", trial, "coast", f"{t:.4f}",
                                "", "", "0", f"{v:.5f}", "", "", ""])
                f.flush()
                print(f"  {trial} 回目 終了  温度 {temp:.0f}℃", flush=True)
                time.sleep(a.pause)
    except KeyboardInterrupt:
        aborted = "Ctrl+C"
    except RuntimeError as e:
        aborted = str(e)
    finally:
        bus.disconnect(disable_torque=True)
    if aborted:
        print(f"\n!! 中止: {aborted}  (脱力済み)  ログ: {out}")
    else:
        print(f"\nログ保存: {out}")
    analyze([str(out)], a)


# ------------------------------------------------------------------ 解析
def analyze(paths, a):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
    J = 0.0007
    for path in paths:
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        if not rows:
            continue
        print(f"\n=== {path}")
        print(f"{'回':>3} {'加速 目標/実測 [rad/s²]':>24} {'等速 ずれ [rad/s²]':>18} {'残りトルク [N·m]':>16} "
              f"{'等速中の速度 平均':>16} {'追従誤差 RMS':>12}")
        fig, ax = plt.subplots(figsize=(9, 5))
        for trial in sorted({r["Trial"] for r in rows}):
            R = [r for r in rows if r["Trial"] == trial]
            def col(name, ph):
                return np.array([float(r[name]) for r in R if r["Phase"] in ph and r[name] != ""])
            ta, va, wra = col("t_s", ("accel",)), col("Vel_rad_s", ("accel",)), col("Wdot_ref", ("accel",))
            th, vh, wh = col("t_s", ("hold",)), col("Vel_rad_s", ("hold",)), col("Wref_rad_s", ("hold",))
            acc = np.polyfit(ta, va, 1)[0] if len(ta) > 5 else float("nan")
            drift = np.polyfit(th, vh, 1)[0] if len(th) > 5 else float("nan")
            tt = col("t_s", ("accel", "hold", "decel"))
            vv = col("Vel_rad_s", ("accel", "hold", "decel"))
            rr = col("Wref_rad_s", ("accel", "hold", "decel"))
            rms = float(np.sqrt(np.mean((vv - rr) ** 2))) if len(vv) else float("nan")
            print(f"{trial:>3} {wra[0] if len(wra) else float('nan'):>11.1f} / {acc:>9.1f} {drift:>18.2f} "
                  f"{J * drift:>+16.4f} {vh.mean() if len(vh) else float('nan'):>14.2f} / {wh[0] if len(wh) else 0:.1f} "
                  f"{rms:>11.2f}")
            ax.plot(tt, rr, color="#888888", ls="--", lw=1, label="目標速度" if trial == "1" else None)
            tc, vc = col("t_s", ("coast",)), col("Vel_rad_s", ("coast",))
            ax.plot(np.concatenate([tt, tc]), np.concatenate([vv, vc]), lw=1.3, label=f"実測 {trial} 回目")
        print("  残りトルク = J × 等速中の速度変化。＋なら補正が多すぎ、−なら足りない（摩擦の打ち消し残り）")
        ax.set_xlabel("時間 [s]"); ax.set_ylabel("角速度 [rad/s]")
        ax.set_title(Path(path).stem); ax.grid(alpha=0.3); ax.legend(fontsize=9)
        fig.tight_layout(); fig.savefig(Path(path).with_suffix(".png"), dpi=110); plt.close(fig)
        print(f"  グラフ: {Path(path).with_suffix('.png')}")


def main():
    ap = argparse.ArgumentParser(description="補正式の確認実験（無負荷）")
    ap.add_argument("--port", default="COM8")
    ap.add_argument("--id", type=lambda s: int(s, 0), default=127)
    ap.add_argument("--motor", type=int, choices=[1, 2], default=1, help="使う同定値（1台目 / 2台目）")
    ap.add_argument("--model", default="rs-05")
    ap.add_argument("--mode", default="full", choices=["full", "nofric"])
    ap.add_argument("--direction", default="pos", choices=["pos", "neg"])
    ap.add_argument("--speed", type=float, default=10.0, help="目標速度 rad/s")
    ap.add_argument("--alpha", type=float, default=20.0, help="加速・減速の角加速度 rad/s²")
    ap.add_argument("--hold", type=float, default=1.5, help="等速の時間 s")
    ap.add_argument("--coast", type=float, default=0.8, help="最後に脱力して記録する時間 s")
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--pause", type=float, default=1.0)
    ap.add_argument("--cmd-limit", type=float, default=0.3, help="指令の上限 N·m")
    ap.add_argument("--temp-abort", type=float, default=60.0)
    ap.add_argument("--out")
    ap.add_argument("--dry-run", action="store_true", help="指令の予定だけ表示（モーターは動かさない）")
    ap.add_argument("--analyze", nargs="+")
    a = ap.parse_args()
    if a.analyze:
        analyze([q for pat in a.analyze for q in sorted(glob.glob(pat))], a)
    elif a.dry_run:
        p = PARAMS[a.motor]
        print(f"モーター{a.motor} 値 {p}  モード {a.mode}")
        for t in np.arange(0, 2 * a.speed / a.alpha + a.hold + 0.05, 0.1):
            w_ref, w_dot, ph = profile(t, a)
            print(f"  t={t:4.1f}s {ph:5s} ω={w_ref:5.2f} ω̇={w_dot:+5.1f}  指令 {command(w_ref, w_dot, p, a.mode):+.4f} N·m")
    else:
        run(a)


if __name__ == "__main__":
    main()
