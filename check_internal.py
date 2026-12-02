#!/usr/bin/env python3
"""
電流モードで回しながら、モーター内部の値（マニュアルの 0x3000 番台）を読む診断。
  cmdIq (0x300E) : ドライバ内部の電流指令      iq (0x3020) / iqf (0x301E) : 実際の電流
  Uq (0x3026)    : q 軸電圧                     mechVel (0x3017)            : 速度

    python check_internal.py --probe                      # 回さずに、読めるかだけ確認
    python check_internal.py --id 127 --levels 0,0.09,0.15
"""
import argparse
import csv
import time

import numpy as np

P = {"cmdIq": (0x300E, np.float32, "cmdIq"), "iq": (0x3020, np.float32, "iq"),
     "iqf3": (0x301E, np.float32, "iqf"), "Uq": (0x3026, np.float32, "Uq"),
     "Ud": (0x3027, np.float32, "Ud"), "vel3": (0x3017, np.float32, "mechVel"),
     "cmdTorque": (0x3011, np.float32, "cmdTorque"), "torque_fdb": (0x302C, np.float32, "torque_fdb"),
     "Kt": (0x3042, np.float32, "Kt_Nm/Amp"), "damper?": (0x2023, np.float32, "?")}
KICK_I = 0.15


def main():
    from robstride_dynamics import Motor, ParameterType
    from robstride_usbcan import RobstrideBusWin
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM8")
    ap.add_argument("--id", type=lambda s: int(s, 0), default=127)
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--levels", default="0,0.09,0.15")
    ap.add_argument("--hold", type=float, default=1.0)
    ap.add_argument("--out", default="internal.csv")
    a = ap.parse_args()
    M = "m"
    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model="rs-05")})
    bus.connect()
    try:
        if a.probe:
            for k, p in P.items():
                try:
                    print(f"  {k:11s} 0x{p[0]:04X} -> {bus.read(M, p)}")
                except Exception as e:
                    print(f"  {k:11s} 0x{p[0]:04X} -> 読めない ({e})")
            return
        names = ["cmdIq", "iq", "Uq", "Ud"]
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Run", "Level_A", "Phase", "t_s", "iq_ref", "Vel_rad_s"] + names)
            for run, c in enumerate([float(x) for x in a.levels.split(",")], 1):
                bus.disable(M)
                bus.set_run_mode(M, 3)
                bus.enable(M)
                t0 = time.perf_counter()
                phase, t_ph, last = "kick", t0, None
                while True:
                    ref = KICK_I if phase == "kick" else c
                    if ref != last:
                        bus.set_target_current(M, ref)
                        last = ref
                    v = bus.read(M, ParameterType.MECHANICAL_VELOCITY)
                    vals = [bus.read(M, P[n]) for n in names]
                    now = time.perf_counter()
                    w.writerow([run, c, phase, f"{now - t0:.4f}", ref, f"{v:.4f}"] + [f"{x:.5f}" for x in vals])
                    if abs(v) > 14:
                        raise RuntimeError(f"速度超過 {v:.2f}")
                    if phase == "kick" and (v > 4.0 or now - t0 > 1.0):
                        phase, t_ph = "const", now
                    elif phase == "const" and (now - t_ph > a.hold or v < 0.3 or v > 12):
                        break
                bus.set_target_current(M, 0.0)
                bus.disable(M)
                print(f"  {run}: iq_ref {c:.3f} A 終了", flush=True)
                time.sleep(1.0)
        R = list(csv.DictReader(open(a.out, encoding="utf-8")))
        print(f"\n{'回':>2} {'区間':5s} {'iq_ref':>7} {'速度':>6} {'cmdIq':>8} {'iq':>8} {'Uq':>7} {'Ud':>7}")
        for run in sorted({r['Run'] for r in R}):
            for ph in ("kick", "const"):
                S = [r for r in R if r["Run"] == run and r["Phase"] == ph]
                if not S:
                    continue
                m = lambda k: np.mean([float(r[k]) for r in S])
                print(f"{run:>2} {ph:5s} {float(S[0]['iq_ref']):7.3f} {m('Vel_rad_s'):6.2f} {m('cmdIq'):8.4f} "
                      f"{m('iq'):8.4f} {m('Uq'):7.3f} {m('Ud'):7.3f}")
    finally:
        bus.disconnect(disable_torque=True)


if __name__ == "__main__":
    main()
