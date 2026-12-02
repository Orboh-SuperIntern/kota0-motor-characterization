#!/usr/bin/env python3
"""
モータ同定 第1部: 静止摩擦トルク τs (RobStride 05 + DYN-200)

接続: モータ出力軸 → カップリング → DYN-200 → アーム (おもりを少しずつ足す)
モータは脱力 (ドライバ出力停止) のまま。トルク指令は一切出さない。

動き:
  センサのトルクとモータの角度を同時に記録し続ける。
  角度が開始位置から --slip-rad 以上動いたら「回り始めた」とみなし、
  その直前 --look-s 秒間のトルクの最大値 (絶対値) を τs の候補として表示・記録する。
  回り始めた後、角度が --rearm-s 秒止まったら、そこを新しい開始位置として次の回を待つ。
  --events 回とったら終了 (Ctrl+C でも終了)。

    python ident_part1.py --events 3 --out part1.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from collections import deque
from datetime import datetime

from robstride_dynamics import Motor, ParameterType
from robstride_dynamics.protocol import CommunicationType
from robstride_usbcan import RobstrideBusWin
from dyn200_logger import Dyn200, ModbusError, regs_to_value

p = argparse.ArgumentParser()
p.add_argument("--motor-port", default="COM8")
p.add_argument("--id", type=lambda s: int(s, 0), default=127)
p.add_argument("--model", default="rs-05")
p.add_argument("--sensor-port", default="COM9")
p.add_argument("--events", type=int, default=3, help="回り始めを何回とるか")
p.add_argument("--slip-rad", type=float, default=0.02, help="回り始めとみなす角度変化 rad (約1.1°)")
p.add_argument("--look-s", type=float, default=1.0, help="回り始めの直前、何秒間の最大トルクを読むか")
p.add_argument("--rearm-s", type=float, default=2.0, help="回った後、何秒止まったら次の回の開始とするか")
p.add_argument("--max-min", type=float, default=30.0, help="記録の上限 分")
p.add_argument("--min-torque", type=float, default=0.02, help="これ未満のトルクでの動きは数えない N·m")
p.add_argument("--steady", type=float, default=0.003, help="直前のトルクの揺れがこれ (±N·m) 以下の回だけ有効")
p.add_argument("--out", default=datetime.now().strftime("part1_%Y%m%d_%H%M%S.csv"))
a = p.parse_args()

M = "m"
bus = RobstrideBusWin(a.motor_port, {M: Motor(id=a.id, model=a.model)})
bus.connect()
bus.disable(M)  # 念のため脱力
sensor = Dyn200(a.sensor_port, 19200, 1)


def read_torque():
    regs = sensor.read_regs(0x0000, 2)
    return regs_to_value(regs, "i32", "big") * 0.001


t0 = time.perf_counter()
hist = deque()          # (t, torque) 直近 look_s 秒
hist_pos = deque()      # (t, torque, pos) 直近 look_s 秒
events = []
state = "armed"         # armed: 回り始め待ち / moving: 回転中 (止まるのを待つ)
pos0 = None
still_since = None
last_pos = None
last_print = 0
print(f"記録開始 → {a.out}  (モータは脱力のまま。おもりをゆっくり足してください)", flush=True)
try:
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Time_s", "Torque_Nm", "Pos_rad", "State", "Event"])
        while len(events) < a.events and time.perf_counter() - t0 < a.max_min * 60:
            try:
                tq = read_torque()
                pos = bus.read(M, ParameterType.MECHANICAL_POSITION)
            except (ModbusError, RuntimeError):
                continue
            t = time.perf_counter() - t0
            hist.append((t, tq))
            while hist and hist[0][0] < t - a.look_s:
                hist.popleft()
            hist_pos.append((t, tq, pos))
            while hist_pos and hist_pos[0][0] < t - a.look_s:
                hist_pos.popleft()
            ev = ""
            if pos0 is None:
                pos0 = pos
            if state == "armed":
                if abs(pos - pos0) > a.slip_rad:
                    # τs = 軸が止まっていた位置から 0.002 rad 以上動き出す直前のトルク
                    # (動き出した後のサンプルは衝撃・揺れが入るので使わない)
                    ref_pos = hist_pos[0][2] if hist_pos else pos0   # 直前 look_s 秒の始めの位置 (それ以前のわずかなにじみを除く)
                    before = [(tt, q, pp) for tt, q, pp in hist_pos if abs(pp - ref_pos) <= 0.002]
                    if not before:
                        before = [(t, tq, pos)]
                    peak = max(before, key=lambda x: x[1])
                    moved = pos - pos0
                    # おもりの向き (正方向) に回り、トルクが十分大きいときだけ候補にする
                    direction_ok = moved > 0 and peak[1] > 0 and peak[1] >= a.min_torque
                    # 揺れ = 直線的な増加 (ゆっくり注いだ分) を差し引いた残りの幅 (±)
                    if len(before) >= 3:
                        import numpy as _np
                        tt_ = _np.array([b[0] for b in before]); qq_ = _np.array([b[1] for b in before])
                        s_, c_ = _np.polyfit(tt_, qq_, 1)
                        res_ = qq_ - (s_ * tt_ + c_)
                        spread = float(res_.max() - res_.min()) / 2
                    else:
                        spread = 0.0
                    if direction_ok and spread <= a.steady:
                        events.append(peak[1])
                        ev = f"{peak[1]:.4f}"
                        print(f"● {len(events)} 回目 (有効): τs = {peak[1]:.4f} N·m  直前の揺れ ±{spread:.4f}", flush=True)
                    elif direction_ok:
                        ev = f"ref:{peak[1]:.4f}"
                        print(f"  (参考: τs 候補 {peak[1]:.4f} N·m だが直前の揺れ ±{spread:.4f} が大きい — 回数に数えない)", flush=True)
                    else:
                        ev = "ignored"
                        print(f"  (無視: トルク {peak[1]:+.4f} N·m、動き {moved:+.4f} rad — 逆向き・アームを戻した動きなど)", flush=True)
                    state, still_since = "moving", None
            else:  # moving
                if last_pos is not None and abs(pos - last_pos) < 0.002:
                    still_since = still_since or t
                    if t - still_since >= a.rearm_s:
                        state, pos0 = "armed", pos
                        if len(events) < a.events:
                            print("  止まりました。おもりを外してアームを戻し、次の回を始めてください", flush=True)
                else:
                    still_since = None
            last_pos = pos
            w.writerow([f"{t:.3f}", f"{tq:.4f}", f"{pos:.5f}", state, ev])
            if t - last_print > 5:
                f.flush()
                print(f"  {t:6.1f} s  トルク {tq:+.4f} N·m  角度変化 {pos - pos0:+.4f} rad  [{state}]", flush=True)
                last_print = t
except KeyboardInterrupt:
    pass
finally:
    sensor.close()
    bus.disconnect(disable_torque=True)

if events:
    import statistics as st
    mean = st.mean(events)
    sd = st.stdev(events) if len(events) > 1 else 0.0
    print(f"\n結果: τs = {mean:.4f} N·m (標準偏差 {sd:.4f}, {len(events)} 回: "
          + ", ".join(f"{e:.4f}" for e in events) + ")")
print(f"ログ: {a.out}")
