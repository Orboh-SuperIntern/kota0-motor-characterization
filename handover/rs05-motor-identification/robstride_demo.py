#!/usr/bin/env python3
"""
RobStride モーターを Windows PC + 公式 USB-CAN アダプタで動かすデモ。

準備:
    pip install pyserial python-can numpy tqdm
    pip install git+https://github.com/RobStride/Python_Sample.git
    (このファイルと robstride_usbcan.py を同じフォルダに置く)

使い方 (COM 番号はデバイスマネージャーで確認):
    python robstride_demo.py scan   --port COM5                 # ID を探す
    python robstride_demo.py status --port COM5 --id 1          # 位置・速度・電流・電圧を表示
    python robstride_demo.py zero   --port COM5 --id 1          # 現在位置を機械零点にする
    python robstride_demo.py spin   --port COM5 --id 1 --speed 2 --seconds 5 --out spin.csv
    python robstride_demo.py move   --port COM5 --id 1 --target 1.57

!! モーターが回ります。出力軸の周りに物や手を置かないこと。Ctrl+C で停止・脱力します。
"""

from __future__ import annotations

import argparse
import csv
import time
from datetime import datetime

from robstride_dynamics import Motor, ParameterType
from robstride_dynamics.protocol import CommunicationType

from robstride_usbcan import RobstrideBusWin

M = "m"  # バス内でのモーター名

# 仕様書ベースの安全上限 (これを超える指令はエラーにする)
#   rs-05: 定格 1.6 N·m / 定格相電流 2.4 Apk / ピーク 5.5 N·m・11 Apk
#          無負荷 480 rpm (=50 rad/s) @48V、24V 運転なら約半分
SAFE_LIMITS = {
    "rs-05": {"current_A": 2.4, "speed_rad_s": 20.0, "accel_rad_s2": 50.0},
}


def check_limits(a):
    lim = SAFE_LIMITS.get(a.model)
    if lim is None:
        raise SystemExit(f"{a.model} の安全上限が未設定です。SAFE_LIMITS に仕様書の値を追加してください。")
    checks = [("--current-limit", getattr(a, "current_limit", 0), lim["current_A"]),
              ("--speed", abs(getattr(a, "speed", 0)), lim["speed_rad_s"]),
              ("--accel", getattr(a, "accel", 0), lim["accel_rad_s2"])]
    for name, v, mx in checks:
        if v > mx:
            raise SystemExit(f"{name}={v} は {a.model} の安全上限 {mx} を超えています。")


def open_bus(a) -> RobstrideBusWin:
    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model=a.model)}, serial_baud=a.serial_baud)
    bus.connect()
    return bus


def read_state(bus) -> dict:
    return {
        "pos_rad": bus.read(M, ParameterType.MECHANICAL_POSITION),
        "vel_rad_s": bus.read(M, ParameterType.MECHANICAL_VELOCITY),
        "iq_A": bus.read(M, ParameterType.IQ_FILTERED),
        "vbus_V": bus.read(M, ParameterType.VBUS),
    }


def cmd_scan(a):
    found = RobstrideBusWin.scan_channel(a.port, 1, a.max_id + 1)
    print("見つかった ID:", list(found) or "なし (電源・配線・終端抵抗・COM番号を確認)")


def cmd_status(a):
    bus = open_bus(a)
    try:
        for k, v in read_state(bus).items():
            print(f"  {k:10s} {v:+.4f}")
    finally:
        bus.disconnect(disable_torque=False)


def cmd_zero(a):
    bus = open_bus(a)
    try:
        bus.disable(M)
        bus.transmit(CommunicationType.SET_ZERO_POSITION, bus.host_id, a.id, bytes([1, 0, 0, 0, 0, 0, 0, 0]))
        bus.receive_status_frame(M)
        print("零点を設定しました。現在位置:", bus.read(M, ParameterType.MECHANICAL_POSITION))
    finally:
        bus.disconnect(disable_torque=False)


def cmd_spin(a):
    """速度モードで回し、状態を CSV に記録。"""
    check_limits(a)
    bus = open_bus(a)
    out = a.out or datetime.now().strftime("robstride_%Y%m%d_%H%M%S.csv")
    try:
        bus.disable(M)
        bus.set_run_mode(M, 2)
        bus.enable(M)
        bus.set_target_velocity(M, 0.0, acceleration=a.accel, current_limit=a.current_limit)
        bus.set_target_velocity(M, a.speed)
        print(f"速度 {a.speed} rad/s で {a.seconds} s 回転 → {out}  (Ctrl+C で停止)")
        t0 = time.perf_counter()
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["timestamp", "elapsed_s", "pos_rad", "vel_rad_s", "iq_A", "vbus_V"])
            while (el := time.perf_counter() - t0) < a.seconds:
                s = read_state(bus)
                w.writerow([datetime.now().isoformat(timespec="milliseconds"), f"{el:.4f}",
                            *(f"{v:.5g}" for v in s.values())])
                print(f"  t={el:5.2f}s  pos={s['pos_rad']:+.3f}  vel={s['vel_rad_s']:+.3f}  iq={s['iq_A']:+.3f}",
                      end="\r")
                time.sleep(a.interval)
    except KeyboardInterrupt:
        print("\n中断")
    finally:
        try:
            bus.set_target_velocity(M, 0.0)
            time.sleep(0.3)
        finally:
            bus.disconnect(disable_torque=True)
    print(f"\n保存: {out}")


def cmd_move(a):
    """PP 位置モードで目標角度へ移動。"""
    check_limits(a)
    bus = open_bus(a)
    try:
        bus.disable(M)
        bus.set_run_mode(M, 1)
        bus.write(M, ParameterType.CURRENT_LIMIT, float(a.current_limit))
        bus.enable(M)
        bus.move_to_position_pp(M, a.target, velocity_max=a.speed, acceleration=a.accel)
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < a.seconds:
            pos = bus.read(M, ParameterType.MECHANICAL_POSITION)
            print(f"  pos={pos:+.4f} rad  (target {a.target:+.4f})", end="\r")
            if abs(pos - a.target) < 0.01:
                break
            time.sleep(0.05)
        print()
    except KeyboardInterrupt:
        print("\n中断")
    finally:
        bus.disconnect(disable_torque=True)


def main():
    p = argparse.ArgumentParser(description="RobStride motor demo (Windows + official USB-CAN)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, need_id=True):
        sp.add_argument("--port", required=True, help="例: COM5")
        sp.add_argument("--serial-baud", type=int, default=921600)
        if need_id:
            sp.add_argument("--id", type=lambda s: int(s, 0), default=1)
            sp.add_argument("--model", default="rs-05",
                            choices=["rs-00", "rs-01", "rs-02", "rs-03", "rs-04", "rs-05", "rs-06"])

    s = sub.add_parser("scan"); common(s, need_id=False)
    s.add_argument("--max-id", type=int, default=127); s.set_defaults(func=cmd_scan)

    s = sub.add_parser("status"); common(s); s.set_defaults(func=cmd_status)
    s = sub.add_parser("zero"); common(s); s.set_defaults(func=cmd_zero)

    s = sub.add_parser("spin"); common(s)
    s.add_argument("--speed", type=float, default=2.0, help="rad/s")
    s.add_argument("--seconds", type=float, default=5.0)
    s.add_argument("--accel", type=float, default=10.0, help="rad/s^2")
    s.add_argument("--current-limit", type=float, default=2.0, help="A (まずは小さく)")
    s.add_argument("--interval", type=float, default=0.02, help="記録間隔 s")
    s.add_argument("--out")
    s.set_defaults(func=cmd_spin)

    s = sub.add_parser("move"); common(s)
    s.add_argument("--target", type=float, required=True, help="rad (絶対位置)")
    s.add_argument("--speed", type=float, default=3.0, help="最大速度 rad/s")
    s.add_argument("--accel", type=float, default=10.0)
    s.add_argument("--current-limit", type=float, default=2.0)
    s.add_argument("--seconds", type=float, default=5.0, help="待ち時間の上限")
    s.set_defaults(func=cmd_move)

    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
