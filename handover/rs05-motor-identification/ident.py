"""RS05 補正式（手順書 6章）。第1〜3部で求めた値で、出したいトルク τin から送る指令 τcmd を作る。

    from ident import corrected_command, MOTOR1
    tau_cmd = corrected_command(tau_in, w, w_dot, **MOTOR1)

  ω ≠ 0：τcmd = (τin + b·ω + τc·sign(ω) + J·ω̇) / a
  ω = 0：τcmd = (τin + τs·sign(τin)) / a

すべて出力軸側の量（トルク N·m、角速度 rad/s、角加速度 rad/s²）。
τcmd は MIT モードのトルク指令として送る（RS05 の換算範囲は ±5.5 N·m に直して使うこと）。
"""
import math

# ---- 同定値（2026-11-27〜29、RS05 2台） ------------------------------------
# a : 第2部（10回）、τs : 第1部（5回、DYN-200 零点 0.032 補正後）、
# b・τc : 第3部（4セット120本、正転のみ、24 V・175 rpm まで）、J : メーカー公表値（方法A）
MOTOR1 = dict(a=0.985, b=0.00139, tauc=0.0308, J=0.0007, tau_s=0.066)   # 1台目（ID 127）
MOTOR2 = dict(a=1.006, b=0.00133, tauc=0.0287, J=0.0007, tau_s=0.064)   # 2台目（ID 2）

W_ZERO = 0.05      # |ω| がこれ以下なら「止まっている」とみなす [rad/s]
TAU_LIMIT = 1.6    # 指令の上限（RS05 定格トルク）[N·m]


def _sign(x):
    return int(x > 0) - int(x < 0)


def corrected_command(tau_in, w, w_dot, a, b, tauc, J, tau_s, w_zero=W_ZERO, limit=TAU_LIMIT):
    """出したいトルク tau_in を出すために送る指令トルクを返す。

    w     : 摩擦項に使う角速度。目標速度か実測速度かを決めて、全条件でそろえること
    w_dot : 角加速度。目標速度の差分 ÷ 制御周期（target_accel を使う）
    """
    if abs(w) > w_zero:
        tau = tau_in + b * w + tauc * _sign(w) + J * w_dot
    else:
        # 止まっているときは、動かしたい向き（τin の向き）に静止摩擦分を足す
        tau = tau_in + tau_s * _sign(tau_in)
    cmd = tau / a
    return max(-limit, min(limit, cmd))


class TargetAccel:
    """目標速度の差分から角加速度 ω̇ を求める（実速度の差分はノイズが大きいので使わない）。"""

    def __init__(self, dt):
        self.dt = dt
        self.prev = None

    def __call__(self, w_target):
        acc = 0.0 if self.prev is None else (w_target - self.prev) / self.dt
        self.prev = w_target
        return acc


if __name__ == "__main__":
    # 動作確認：いくつかの条件で τcmd を表示
    cases = [(0.0, 0.0, 0.0), (0.3, 0.0, 0.0), (-0.3, 0.0, 0.0), (0.3, 10.0, 0.0),
             (0.3, -10.0, 0.0), (0.5, 15.0, 50.0), (0.0, 5.0, 0.0), (1.6, 18.0, 0.0)]
    print(f"{'τin':>6} {'ω':>6} {'ω̇':>6} | {'1台目 τcmd':>10} {'2台目 τcmd':>10}")
    for t, w, wd in cases:
        c1 = corrected_command(t, w, wd, **MOTOR1)
        c2 = corrected_command(t, w, wd, **MOTOR2)
        print(f"{t:6.2f} {w:6.1f} {wd:6.1f} | {c1:10.4f} {c2:10.4f}")
    acc = TargetAccel(dt=0.01)
    print("目標速度 0→1→3 rad/s（周期 10 ms）の ω̇:", [acc(v) for v in (0.0, 1.0, 3.0)])
