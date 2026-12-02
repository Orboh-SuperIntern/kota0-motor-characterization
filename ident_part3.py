#!/usr/bin/env python3
"""
モータ同定 第3部: 自由減速法 (RobStride 05)

出力軸は無負荷 (トルクセンサ・カップリングを外す)。
  1. 速度モードで目標回転数まで回す
  2. 脱力 (無励起: トルク 0) に切り替え、止まるまでの速度を記録する
  3. 回転数ごと・試行ごとに繰り返す

減速の式 (手順書 5.1):  J·dω/dt = −(b·ω + τc)   (ω > 0)
  → ω(t) = (ω0 + τc/b)·exp(−(b/J)·t) − τc/b
曲線の形から決まるのは k1 = b/J と k2 = τc/J の2つだけ。
J が分かれば b = k1·J、τc = k2·J (J の決め方は手順書 5.4 の方法 A/B/C)。

安全:
  * 速度は RS05 の安全上限 20 rad/s (≈191 rpm) 以下に制限
  * 目標の 1.3 倍 + 2 rad/s を超えたら即脱力して中止
  * 温度 60 ℃ 超で中止、終了・Ctrl+C 時は必ず脱力

使い方:
  python ident_part3.py --dry-run
  python ident_part3.py --speeds 50 --trials 1          # まず 1 本だけ確認
  python ident_part3.py                                 # 本番 (6 速度 × 3 回)
  python ident_part3.py --analyze part3_*.csv [--J 0.0001]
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

RPM2RADS = 2 * np.pi / 60
SPEED_LIMIT = 20.0  # rad/s (RS05 @24V の安全上限)


# ------------------------------------------------------------------ 実験
def run(a):
    from robstride_dynamics import Motor, ParameterType
    from robstride_dynamics.protocol import CommunicationType
    from robstride_usbcan import RobstrideBusWin

    M = "m"
    speeds = [float(s) for s in a.speeds.split(",")]
    out = Path(a.out or datetime.now().strftime("part3_%Y%m%d_%H%M%S.csv"))
    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model=a.model)})
    bus.connect()
    t0 = time.perf_counter()
    aborted = None

    def vel():
        return bus.read(M, ParameterType.MECHANICAL_VELOCITY)

    def temp_now():
        bus.transmit(CommunicationType.DISABLE, bus.host_id, a.id)
        return bus.receive_status_frame(M)[3]

    try:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Time_ms", "Trial", "Target_rpm", "Phase", "Vel_rad_s", "Temp_C", "Pos_rad"])
            for trial in range(1, a.trials + 1):
                for rpm in speeds:
                    target = rpm * RPM2RADS
                    temp = temp_now()
                    if temp > a.temp_abort:
                        raise RuntimeError(f"温度 {temp:.1f}℃ が上限 {a.temp_abort}℃ を超えました")
                    print(f"  試行{trial} {rpm:.0f} rpm ({target:.2f} rad/s)  温度 {temp:.0f}℃", flush=True)

                    # --- 回す (速度モード) ---
                    bus.disable(M)
                    bus.set_run_mode(M, 2)
                    bus.enable(M)
                    bus.set_target_velocity(M, 0.0, acceleration=a.accel, current_limit=a.current_limit)
                    bus.set_target_velocity(M, target)
                    t_spin = time.perf_counter()
                    stable_since = None
                    while True:
                        v = vel()
                        now = time.perf_counter()
                        w.writerow([f"{(now - t0) * 1000:.1f}", trial, rpm, "spin", f"{v:.5f}", ""])
                        if abs(v) > target * 1.3 + 2.0:
                            raise RuntimeError(f"速度超過 {v:.2f} rad/s")
                        if abs(v - target) < max(0.05 * target, 0.3):
                            stable_since = stable_since or now
                            if now - stable_since >= a.settle:
                                break
                        else:
                            stable_since = None
                        if now - t_spin > a.spin_timeout:
                            raise RuntimeError(f"目標速度に届きません (現在 {v:.2f} / 目標 {target:.2f} rad/s)")

                    # --- トルク 0 にして自由減速を記録 ---
                    #   disable: ドライバ出力を止める
                    #   mit0   : MIT モードで 0 N·m を送り続ける (手順書の「無励起」)
                    bus.disable(M)
                    t_cut = time.perf_counter()
                    w.writerow([f"{(t_cut - t0) * 1000:.1f}", trial, rpm, "cut", f"{v:.5f}", ""])
                    if a.coast_mode == "mit0":
                        bus.set_run_mode(M, 0)
                        bus.enable(M)
                    recent = []
                    while True:
                        if a.coast_mode == "mit0":
                            bus.write_operation_frame(M, 0.0, 0.0, 0.0, 0.0, 0.0)  # トルク 0 (中央値なので換算範囲に依存しない)
                            bus.read_operation_frame(M)
                        v = vel()
                        now = time.perf_counter()
                        pos = bus.read(M, ParameterType.MECHANICAL_POSITION) if a.log_pos else ""
                        w.writerow([f"{(now - t0) * 1000:.1f}", trial, rpm, "coast", f"{v:.5f}", "", pos])
                        recent =(recent + [v])[-20:]
                        # 止まった後も ±0.15 rad/s 程度ゆらぐので、直近 20 点の平均で判定
                        if len(recent) == 20 and abs(sum(recent) / 20) < a.stop_vel and now - t_cut > 0.1:
                            break
                        if now - t_cut > a.coast_max:
                            break
                    if a.coast_mode == "mit0":
                        bus.disable(M)
                    f.flush()
                    print(f"     減速 {now - t_cut:.2f} s", flush=True)
                    time.sleep(a.pause)
    except KeyboardInterrupt:
        aborted = "Ctrl+C"
    except RuntimeError as e:
        aborted = str(e)
    finally:
        bus.disconnect(disable_torque=True)

    if aborted:
        print(f"\n!! 中止: {aborted}  (脱力済み)  ログ: {out}")
        return
    print(f"\nログ保存: {out}")
    analyze([str(out)], a)


# ------------------------------------------------------------------ 解析
def w_model(t, w0, k1, k2):
    """J·dω/dt = −(b ω + τc) の解を k1=b/J, k2=τc/J で表したもの。0 で止まる。"""
    w = (w0 + k2 / k1) * np.exp(-k1 * t) - k2 / k1
    return np.maximum(w, 0.0)


def load_curves(paths, v_min, skip_ms=12.0):
    curves = []
    for p in paths:
        rows = list(csv.DictReader(open(p, encoding="utf-8")))
        cur, key, w_cut, t_cut = [], None, 0.0, 0.0
        for r in rows:
            k = (p, r["Trial"], r["Target_rpm"])
            if r["Phase"] == "cut":
                if cur:
                    curves.append((key, np.array(cur), w_cut))
                cur, key, w_cut, t_cut = [], k, abs(float(r["Vel_rad_s"])), float(r["Time_ms"])
                continue
            if r["Phase"] == "coast" and k == key and float(r["Time_ms"]) - t_cut < skip_ms:
                continue  # 脱力直後: 1 点目の乱れと急な減速の区間 (実測で約 10 ms) は使わない
            if r["Phase"] == "coast" and k == key:
                cur.append((float(r["Time_ms"]) / 1000, float(r["Vel_rad_s"])))
            elif r["Phase"] == "spin" and cur:
                curves.append((key, np.array(cur), w_cut)); cur, key = [], None
        if cur:
            curves.append((key, np.array(cur), w_cut))
    out = []
    for key, arr, w_cut in curves:
        t, w = arr[:, 0], arr[:, 1]
        sign = 1.0 if np.median(w[:5]) >= 0 else -1.0
        w = w * sign
        # 脱力前の速度を超える値、および前後 5 点の中央値から 1 rad/s 以上外れた 1 点だけの乱れを除外
        ok = w <= w_cut * 1.05
        t, w = t[ok], w[ok]
        for _ in range(2):  # 2 点続く乱れもあるので 2 回
            if len(w) < 5:
                break
            pad = np.pad(w, 2, mode="reflect")
            med = np.array([np.median(pad[i:i + 5]) for i in range(len(w))])
            ok = np.abs(w - med) < 1.0
            t, w = t[ok], w[ok]
        # 止まった後は使わない: 最初に v_min を下回った点まで
        below = np.nonzero(w <= v_min)[0]
        end = below[0] if len(below) else len(w)
        t, w = t[:end], w[:end]
        if len(w) >= 5:
            out.append((key, t - t[0], w))  # 時刻 0 = 残った最初の点
    return out


def analyze(paths, a):
    from scipy.optimize import least_squares

    curves = load_curves(paths, a.v_min, a.skip_ms)
    if not curves:
        print("減速曲線がありません"); return

    def resid(p, cs):
        k1, k2 = p
        return np.concatenate([w_model(t - t[0], w[0], k1, k2) - w for _, t, w in cs])

    # 初期値: 平均減速度から (クーロン摩擦が主と仮定)
    dec = np.median([(w[0] - w[-1]) / (t[-1] - t[0]) for _, t, w in curves if t[-1] > t[0]])
    sol = least_squares(resid, [0.5, dec], args=(curves,), bounds=([1e-4, 0.0], [1e3, 1e4]))
    k1, k2 = sol.x
    rms = np.sqrt(np.mean(sol.fun ** 2))
    print(f"\n== 全 {len(curves)} 本まとめて当てはめ (|ω| > {a.v_min} rad/s の部分) ==")
    print(f"  k1 = b/J  = {k1:.4f} 1/s")
    print(f"  k2 = τc/J = {k2:.4f} rad/s²")
    print(f"  τc/b = {k2 / k1:.4f} rad/s     残差 RMS = {rms:.4f} rad/s")
    if a.J:
        print(f"  J = {a.J:g} kg·m² とすると  b = {k1 * a.J:.6f} N·m/(rad/s)   τc = {k2 * a.J:.5f} N·m")
    print("\n  曲線ごと (同じ k1, k2 で説明できるかの確認):")
    print("  試行 目標rpm  ω0[rad/s]  k1      k2      時間[s]")
    per = []
    for key, t, w in curves:
        s = least_squares(resid, [k1, k2], args=([(key, t, w)],), bounds=([1e-4, 0.0], [1e3, 1e4]))
        per.append(s.x)
        print(f"  {key[1]:>3}  {float(key[2]):6.0f}   {w[0]:8.3f}  {s.x[0]:7.3f}  {s.x[1]:7.3f}  {t[-1] - t[0]:6.3f}")
    per = np.array(per)
    print(f"  ばらつき: k1 {per[:, 0].std() / per[:, 0].mean() * 100:.0f}%   k2 {per[:, 1].std() / per[:, 1].mean() * 100:.0f}%")
    save_plot(paths[0], curves, k1, k2)


def save_plot(path, curves, k1, k2):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
    fig, ax = plt.subplots(figsize=(8, 5))
    for key, t, w in curves:
        tt = t - t[0]
        ax.plot(tt, w, ".", ms=3, alpha=0.5)
        x = np.linspace(0, tt[-1], 100)
        ax.plot(x, w_model(x, w[0], k1, k2), "k-", lw=0.8)
    ax.set_xlabel("脱力後の時間 [s]"); ax.set_ylabel("角速度 [rad/s]")
    ax.set_title(f"自由減速 (RS05)  k1=b/J={k1:.3f} 1/s, k2=τc/J={k2:.3f} rad/s²")
    ax.grid(alpha=0.3)
    png = Path(path).with_suffix(".png")
    fig.tight_layout(); fig.savefig(png, dpi=120)
    print(f"  グラフ: {png}")


def main():
    p = argparse.ArgumentParser(description="同定 第3部: 自由減速法")
    p.add_argument("--port", default="COM8")
    p.add_argument("--id", type=lambda s: int(s, 0), default=127)
    p.add_argument("--model", default="rs-05")
    p.add_argument("--speeds", default="50,75,100,125,150,175", help="回転数 rpm (カンマ区切り)")
    p.add_argument("--trials", type=int, default=3)
    p.add_argument("--accel", type=float, default=20.0, help="回し始めの加速度 rad/s²")
    p.add_argument("--current-limit", type=float, default=2.0, help="A")
    p.add_argument("--settle", type=float, default=1.0, help="目標速度で安定させる時間 s")
    p.add_argument("--spin-timeout", type=float, default=5.0)
    p.add_argument("--coast-max", type=float, default=5.0, help="減速の記録上限 s")
    p.add_argument("--stop-vel", type=float, default=0.05, help="停止とみなす速度 rad/s (直近20点の平均)")
    p.add_argument("--log-pos", action="store_true", help="減速中に位置も記録 (サンプリングは半分程度に落ちる)")
    p.add_argument("--coast-mode", default="disable", choices=["mit0", "disable"],
                   help="mit0 = MIT で 0 N·m を送り続ける (手順書の無励起) / disable = ドライバ出力停止")
    p.add_argument("--pause", type=float, default=1.0, help="曲線の間の待ち s")
    p.add_argument("--temp-abort", type=float, default=60.0)
    p.add_argument("--out")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--analyze", nargs="+")
    p.add_argument("--v-min", type=float, default=0.5, help="解析に使う最低速度 rad/s")
    p.add_argument("--skip-ms", type=float, default=12.0, help="脱力直後に使わない時間 ms")
    p.add_argument("--J", type=float, help="慣性 kg·m² (分かれば b, τc を表示)")
    a = p.parse_args()

    if a.analyze:
        analyze([q for pat in a.analyze for q in sorted(glob.glob(pat))], a)
        return
    speeds = [float(s) for s in a.speeds.split(",")]
    over = [s for s in speeds if s * RPM2RADS > SPEED_LIMIT]
    if over:
        sys.exit(f"{over} rpm は安全上限 {SPEED_LIMIT} rad/s ({SPEED_LIMIT / RPM2RADS:.0f} rpm) を超えています")
    print(f"回転数 {speeds} rpm × {a.trials} 回 = {len(speeds) * a.trials} 本")
    print(f"電流上限 {a.current_limit} A、加速度 {a.accel} rad/s²、安定 {a.settle} s 後に脱力して減速を記録")
    if a.dry_run:
        return
    run(a)


if __name__ == "__main__":
    main()
