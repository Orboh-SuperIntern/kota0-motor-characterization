"""モーター温度が目標以上になるまで温める (出力軸を正方向に固定した状態専用)。

MIT モードで正方向に一定トルクをかけ続け、巻線の発熱で温める。
出力軸が 0.3 rad 以上動く・速度 1.5 rad/s 超・温度 60 ℃ 超で即 0 N·m → 脱力。

    python warm_up.py --target 32 --torque 0.8 --max-s 180
"""
import argparse
import time
from datetime import datetime

from robstride_dynamics import Motor
from robstride_dynamics import table as rs_table
from robstride_usbcan import RobstrideBusWin

p = argparse.ArgumentParser()
p.add_argument("--port", default="COM8")
p.add_argument("--id", type=lambda s: int(s, 0), default=127)
p.add_argument("--model", default="rs-05")
p.add_argument("--target", type=float, default=32.0)
p.add_argument("--torque", type=float, default=0.8, help="N·m (正方向、定格 1.6 以下)")
p.add_argument("--max-s", type=float, default=180.0)
a = p.parse_args()
assert 0 < a.torque <= 1.0, "温め用トルクは 0〜1.0 N·m"

rs_table.MODEL_MIT_TORQUE_TABLE[a.model] = 5.5  # RS05 マニュアル値
M = "m"
bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model=a.model)})
bus.connect()
result = "時間切れ"
try:
    bus.disable(M)
    bus.set_run_mode(M, 0)
    bus.enable(M)
    t0 = time.time()
    pos0 = None
    last_print = 0
    while True:
        bus.write_operation_frame(M, 0.0, 0.0, 0.0, 0.0, a.torque)
        pos, vel, tq, temp = bus.read_operation_frame(M)
        pos0 = pos if pos0 is None else pos0
        if abs(pos - pos0) > 0.3 or abs(vel) > 1.5:
            result = f"中止: 出力軸が動いた (Δpos={pos - pos0:+.3f} rad, vel={vel:+.2f})"
            break
        if temp > 60:
            result = f"中止: 温度 {temp:.0f}℃"
            break
        if time.time() - last_print > 10:
            print(f"{datetime.now():%H:%M:%S}  温度 {temp:.0f} ℃ (目標 {a.target} ℃)", flush=True)
            last_print = time.time()
        if temp >= a.target:
            result = f"温め完了 {temp:.0f} ℃"
            break
        if time.time() - t0 > a.max_s:
            break
        time.sleep(0.01)
finally:
    try:
        for _ in range(5):
            bus.write_operation_frame(M, 0.0, 0.0, 0.0, 0.0, 0.0)
            time.sleep(0.01)
    finally:
        bus.disconnect(disable_torque=True)
print(result)
