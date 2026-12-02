"""モーター温度が目標以下に下がるまで待つ (モーターは脱力のまま、状態を読むだけ)。

    python wait_cool.py --target 33 --interval 30 --max-min 20
"""
import argparse
import time
from datetime import datetime

from robstride_dynamics import Motor
from robstride_dynamics.protocol import CommunicationType
from robstride_usbcan import RobstrideBusWin

p = argparse.ArgumentParser()
p.add_argument("--port", default="COM8")
p.add_argument("--id", type=lambda s: int(s, 0), default=127)
p.add_argument("--model", default="rs-05")
p.add_argument("--target", type=float, default=33.0)
p.add_argument("--interval", type=float, default=30.0)
p.add_argument("--max-min", type=float, default=20.0)
a = p.parse_args()

t_end = time.time() + a.max_min * 60
while True:
    bus = RobstrideBusWin(a.port, {"m": Motor(id=a.id, model=a.model)})
    bus.connect()
    temp = None
    try:
        # 脱力指令の応答 (状態フレーム) に温度が入っている。応答が欠けることがあるので 3 回まで再送
        for _ in range(3):
            try:
                bus.transmit(CommunicationType.DISABLE, bus.host_id, a.id)
                temp = bus.receive_status_frame("m")[3]
                break
            except RuntimeError:
                time.sleep(0.1)
    finally:
        bus.disconnect(disable_torque=False)
    if temp is None:
        print(f"{datetime.now():%H:%M:%S}  モーターから応答がありません (電源・配線を確認)", flush=True)
        raise SystemExit(2)
    print(f"{datetime.now():%H:%M:%S}  温度 {temp:.1f} ℃ (目標 {a.target} ℃)", flush=True)
    if temp <= a.target:
        print("冷却完了")
        break
    if time.time() > t_end:
        print("時間切れ (まだ目標温度より高い)")
        break
    time.sleep(a.interval)
