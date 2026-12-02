#!/usr/bin/env python3
"""
DYN-200 トルクセンサ (例: 10 N·m) データロガー  —  RS485 / Modbus RTU

必要なもの:
    pip install pyserial          (必須)
    pip install matplotlib        (plot を使う場合のみ)

配線: センサ RS485 A → USB-RS485 変換器 A(+) / B → B(-)、センサ電源 24V(仕様どおり)

使い方:
    # 1) まず通信確認: レジスタ 0x0000 から 8 ワードを生で読む (ボーレートが合うまで変えて試す)
    python dyn200_logger.py scan --port COM3 --baud 19200

    # 2) ロギング (Ctrl+C で停止) → CSV に書き出し
    python dyn200_logger.py log --port COM3 --baud 19200 --rate 50 --out torque.csv

    # 3) CSV を読んで統計表示 / グラフ
    python dyn200_logger.py read torque.csv --plot

    # 4) レジスタ書き込み (FC06)。ゼロ点・設定変更用。マニュアルで番地を確認してから!
    python dyn200_logger.py write --port COM3 --reg 0x0010 --value 1 --yes

!! 注意 !!
  レジスタ番地・スケール・ボーレートは機種/ファーム/販売元(DAYSENSOR, ATO等)で違うことがある。
  既定値 (トルク=0x0000, 32bit符号付き, ×0.01) は推定値なので、scan の結果と
  センサ表示値(または既知トルク)を比べて --scale / --word-order を合わせること。
"""

from __future__ import annotations

import argparse
import csv
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    import serial  # pyserial
except ImportError:  # read コマンドだけなら pyserial 無しでも動くように
    serial = None


# ---------------------------------------------------------------- Modbus RTU
def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def with_crc(frame: bytes) -> bytes:
    return frame + struct.pack("<H", crc16(frame))


class ModbusError(Exception):
    pass


class Dyn200:
    def __init__(self, port: str, baud: int, slave: int = 1, parity: str = "N",
                 stopbits: int = 1, timeout: float = 0.2):
        if serial is None:
            sys.exit("pyserial が入っていません:  pip install pyserial")
        self.slave = slave
        self.ser = serial.Serial(port, baud, bytesize=8, parity=parity,
                                 stopbits=stopbits, timeout=timeout)
        # 3.5 文字分のフレーム間ギャップ (最低 2ms)
        self.gap = max(0.002, 3.5 * 11 / baud)

    def close(self):
        self.ser.close()

    def _xfer(self, req: bytes, resp_len: int) -> bytes:
        self.ser.reset_input_buffer()
        self.ser.write(with_crc(req))
        self.ser.flush()
        resp = self.ser.read(resp_len)
        time.sleep(self.gap)
        if len(resp) >= 5 and resp[1] & 0x80:  # 例外応答
            raise ModbusError(f"例外応答 code=0x{resp[2]:02X}")
        if len(resp) != resp_len:
            raise ModbusError(f"応答長 {len(resp)}/{resp_len} (タイムアウト?) raw={resp.hex(' ')}")
        if crc16(resp[:-2]) != struct.unpack("<H", resp[-2:])[0]:
            raise ModbusError(f"CRC 不一致 raw={resp.hex(' ')}")
        if resp[0] != self.slave:
            raise ModbusError(f"スレーブ番号不一致 raw={resp.hex(' ')}")
        return resp

    def read_regs(self, addr: int, count: int, fc: int = 3) -> list[int]:
        req = struct.pack(">BBHH", self.slave, fc, addr, count)
        resp = self._xfer(req, 5 + 2 * count)
        return list(struct.unpack(f">{count}H", resp[3:3 + 2 * count]))

    def write_reg(self, addr: int, value: int) -> None:
        req = struct.pack(">BBHH", self.slave, 6, addr, value & 0xFFFF)
        self._xfer(req, 8)  # FC06 はエコー応答


def regs_to_value(regs: list[int], kind: str, word_order: str) -> float:
    """2ワード(または1ワード)を数値へ。kind: i32/u32/f32/i16/u16"""
    if kind in ("i16", "u16"):
        return struct.unpack(">h" if kind == "i16" else ">H", struct.pack(">H", regs[0]))[0]
    hi, lo = (regs[0], regs[1]) if word_order == "big" else (regs[1], regs[0])
    raw = struct.pack(">HH", hi, lo)
    fmt = {"i32": ">i", "u32": ">I", "f32": ">f"}[kind]
    return struct.unpack(fmt, raw)[0]


def nwords(kind: str) -> int:
    return 1 if kind.endswith("16") else 2


# ---------------------------------------------------------------- commands
def open_dev(a) -> Dyn200:
    return Dyn200(a.port, a.baud, a.slave, a.parity, a.stopbits, a.timeout)


def cmd_scan(a):
    dev = open_dev(a)
    try:
        regs = dev.read_regs(a.start, a.count, a.fc)
        print(f"FC{a.fc:02d}  start=0x{a.start:04X}")
        for i, r in enumerate(regs):
            print(f"  0x{a.start + i:04X}: {r:6d}  (0x{r:04X}  signed {struct.unpack('>h', struct.pack('>H', r))[0]})")
        print("\n32bit 解釈 (ワード対ごと):")
        for i in range(0, len(regs) - 1, 2):
            pair = regs[i:i + 2]
            print(f"  0x{a.start + i:04X}: i32(big)={regs_to_value(pair, 'i32', 'big'):>12}"
                  f"  i32(little)={regs_to_value(pair, 'i32', 'little'):>12}"
                  f"  f32(big)={regs_to_value(pair, 'f32', 'big'):.6g}")
    except ModbusError as e:
        print("通信失敗:", e, "\n→ ボーレート/スレーブ番号/A-B 配線/--fc 4 を試してください")
    finally:
        dev.close()


def cmd_log(a):
    channels = [("torque_Nm", a.torque_reg, a.scale)]
    if a.speed_reg is not None:
        channels.append(("speed_rpm", a.speed_reg, a.speed_scale))
    if a.power_reg is not None:
        channels.append(("power_W", a.power_reg, a.power_scale))

    # 連続したレジスタはまとめて1回で読む
    n = nwords(a.dtype)
    lo = min(c[1] for c in channels)
    hi = max(c[1] for c in channels) + n
    block = hi - lo <= 16

    out = Path(a.out or datetime.now().strftime("dyn200_%Y%m%d_%H%M%S.csv"))
    period = 1.0 / a.rate if a.rate > 0 else 0
    dev = open_dev(a)
    print(f"ログ開始 → {out}  ({a.rate} Hz 目標, Ctrl+C で停止)")
    n_ok = n_err = 0
    t0 = time.perf_counter()
    next_t = t0
    try:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["timestamp", "elapsed_s"] + [c[0] for c in channels])
            while True:
                if a.duration and time.perf_counter() - t0 >= a.duration:
                    break
                try:
                    if block:
                        regs = dev.read_regs(lo, hi - lo, a.fc)
                        vals = [regs_to_value(regs[c[1] - lo:c[1] - lo + n], a.dtype, a.word_order) * c[2]
                                for c in channels]
                    else:
                        vals = [regs_to_value(dev.read_regs(c[1], n, a.fc), a.dtype, a.word_order) * c[2]
                                for c in channels]
                except ModbusError as e:
                    n_err += 1
                    if n_err <= 5 or n_err % 100 == 0:
                        print(f"[err {n_err}] {e}", file=sys.stderr)
                    continue
                now = time.perf_counter()
                w.writerow([datetime.now().isoformat(timespec="milliseconds"),
                            f"{now - t0:.4f}"] + [f"{v:.6g}" for v in vals])
                n_ok += 1
                if n_ok % max(1, int(a.rate or 10)) == 0:
                    f.flush()
                    print("  " + "  ".join(f"{c[0]}={v:.4g}" for c, v in zip(channels, vals)),
                          f"  ({n_ok} samples)", end="\r")
                if period:
                    next_t += period
                    delay = next_t - time.perf_counter()
                    if delay > 0:
                        time.sleep(delay)
                    else:
                        next_t = time.perf_counter()  # 追いつけない時はリセット
    except KeyboardInterrupt:
        pass
    finally:
        dev.close()
    el = time.perf_counter() - t0
    print(f"\n終了: {n_ok} サンプル / {el:.1f} s (実効 {n_ok / el if el else 0:.1f} Hz), エラー {n_err} → {out}")


def cmd_read(a):
    path = Path(a.csv)
    with path.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit("データがありません")
    cols = [c for c in rows[0] if c not in ("timestamp", "elapsed_s")]
    t = [float(r["elapsed_s"]) for r in rows]
    print(f"{path}: {len(rows)} 行, {t[-1] - t[0]:.2f} s")
    data = {}
    for c in cols:
        v = [float(r[c]) for r in rows]
        data[c] = v
        mean = sum(v) / len(v)
        sd = (sum((x - mean) ** 2 for x in v) / len(v)) ** 0.5
        print(f"  {c:12s} min={min(v):.4g}  max={max(v):.4g}  mean={mean:.4g}  sd={sd:.4g}")
    if a.plot:
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(len(cols), 1, sharex=True, squeeze=False)
        for ax, c in zip(axes[:, 0], cols):
            ax.plot(t, data[c], lw=0.8)
            ax.set_ylabel(c)
            ax.grid(alpha=0.3)
        axes[-1, 0].set_xlabel("elapsed [s]")
        fig.suptitle(path.name)
        fig.tight_layout()
        plt.show()


def cmd_auto(a):
    """常時監視し、トルク/回転が出たら自動で記録開始、止まったら CSV を閉じる。"""
    from collections import deque

    outdir = Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    period = 1.0 / a.rate
    pre = deque(maxlen=max(1, int(a.pre * a.rate)))  # トリガ前のバッファ
    header = ["timestamp", "elapsed_s", "torque_Nm", "speed_rpm", "power_W"]
    dev = None
    f = w = None
    t_start = last_active = 0.0
    n_rows = 0
    print(f"自動記録 待機中: |torque|>{a.torque_th} N·m または speed>{a.speed_th} rpm で開始、"
          f"{a.idle}s 静止で終了 → {outdir}  (Ctrl+C で終了)", flush=True)
    try:
        next_t = time.perf_counter()
        while True:
            if dev is None:
                try:
                    dev = open_dev(a)
                except Exception as e:  # センサー未接続など: 待って再試行
                    print(f"[接続待ち] {e}", flush=True)
                    time.sleep(2)
                    continue
            try:
                regs = dev.read_regs(0x0000, 6, a.fc)
            except ModbusError:
                continue
            except Exception as e:  # USB 抜けなど
                print(f"[切断] {e} → 再接続します", flush=True)
                try:
                    dev.close()
                except Exception:
                    pass
                dev = None
                continue

            now = time.perf_counter()
            torque = regs_to_value(regs[0:2], "i32", "big") * a.scale
            speed = regs_to_value(regs[2:4], "i32", "big")
            power = regs_to_value(regs[4:6], "i32", "big")
            row = [datetime.now().isoformat(timespec="milliseconds"), now, torque, speed, power]
            active = abs(torque) > a.torque_th or abs(speed) > a.speed_th

            if f is None:
                pre.append(row)
                if active:
                    path = outdir / datetime.now().strftime("dyn200_%Y%m%d_%H%M%S.csv")
                    f = path.open("w", newline="", encoding="utf-8")
                    w = csv.writer(f)
                    w.writerow(header)
                    t_start = pre[0][1]
                    for r in pre:
                        w.writerow([r[0], f"{r[1] - t_start:.4f}", f"{r[2]:.4f}", r[3], r[4]])
                    n_rows = len(pre)
                    pre.clear()
                    last_active = now
                    print(f"● 記録開始 {path.name}", flush=True)
            else:
                w.writerow([row[0], f"{now - t_start:.4f}", f"{torque:.4f}", speed, power])
                n_rows += 1
                if active:
                    last_active = now
                if n_rows % int(a.rate) == 0:
                    f.flush()
                if now - last_active > a.idle:
                    f.close()
                    print(f"■ 記録終了 {n_rows} 行 / {now - t_start:.1f} s", flush=True)
                    f = w = None

            next_t += period
            delay = next_t - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            else:
                next_t = time.perf_counter()
    except KeyboardInterrupt:
        pass
    finally:
        if f:
            f.close()
            print(f"■ 記録終了 (中断) {n_rows} 行", flush=True)
        if dev:
            dev.close()


def cmd_watch(a):
    """auto が書いている最新 CSV を追いかけてリアルタイム表示 (COM ポートは使わない)。"""
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation

    outdir = Path(a.outdir)
    state = {"path": None, "pos": 0, "t": [], "tq": [], "sp": [], "last": 0.0}

    def newest():
        files = sorted(outdir.glob("dyn200_*.csv"), key=lambda p: p.stat().st_mtime)
        return files[-1] if files else None

    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
    l1, = ax1.plot([], [], lw=1.0)
    l2, = ax2.plot([], [], lw=1.0, color="tab:orange")
    ax1.set_ylabel("torque [N·m]"); ax2.set_ylabel("speed [rpm]"); ax2.set_xlabel("elapsed [s]")
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)

    def update(_):
        p = newest()
        if p is not None and p != state["path"]:  # 新しい実験が始まったら切り替え
            state.update(path=p, pos=0, t=[], tq=[], sp=[])
        if state["path"] is not None:
            with state["path"].open(encoding="utf-8") as f:
                f.seek(state["pos"])
                chunk = f.read()
            # 書きかけの最終行は次回に回す
            cut = chunk.rfind("\n") + 1
            state["pos"] += len(chunk[:cut].encode("utf-8"))
            for line in chunk[:cut].splitlines():
                parts = line.split(",")
                if len(parts) < 4 or parts[0] == "timestamp":
                    continue
                try:
                    state["t"].append(float(parts[1])); state["tq"].append(float(parts[2]))
                    state["sp"].append(float(parts[3]))
                except ValueError:
                    pass
            if cut:
                state["last"] = time.time()
        t, tq, sp = state["t"], state["tq"], state["sp"]
        if t:
            lo = t[-1] - a.window
            i = next((k for k, v in enumerate(t) if v >= lo), 0)
            l1.set_data(t[i:], tq[i:]); l2.set_data(t[i:], sp[i:])
            for ax in (ax1, ax2):
                ax.relim(); ax.autoscale_view()
            rec = "● 記録中" if time.time() - state["last"] < 1.5 else "待機中"
            fig.suptitle(f"{rec}  {state['path'].name}   torque={tq[-1]:+.3f} N·m   speed={sp[-1]:.0f} rpm")
        else:
            fig.suptitle("待機中 (まだ記録がありません)")
        return l1, l2

    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
    _anim = FuncAnimation(fig, update, interval=200, cache_frame_data=False)
    plt.show()


def cmd_write(a):
    if not a.yes:
        sys.exit(f"レジスタ 0x{a.reg:04X} に {a.value} を書き込みます。設定が変わるので、"
                 "マニュアルで番地を確認のうえ --yes を付けて再実行してください。")
    dev = open_dev(a)
    try:
        dev.write_reg(a.reg, a.value)
        print(f"OK: 0x{a.reg:04X} ← {a.value}")
    except ModbusError as e:
        print("書き込み失敗:", e)
    finally:
        dev.close()


# ---------------------------------------------------------------- CLI
def main():
    num = lambda s: int(s, 0)  # 0x 表記も可
    p = argparse.ArgumentParser(description="DYN-200 torque sensor Modbus RTU logger")
    sub = p.add_subparsers(dest="cmd", required=True)

    def serial_args(sp):
        sp.add_argument("--port", required=True, help="例: COM3, /dev/ttyUSB0")
        sp.add_argument("--baud", type=int, default=19200, help="既定 19200 (要確認: 9600/38400/57600 等)")
        sp.add_argument("--slave", type=num, default=1)
        sp.add_argument("--parity", default="N", choices=["N", "E", "O"])
        sp.add_argument("--stopbits", type=int, default=1, choices=[1, 2])
        sp.add_argument("--timeout", type=float, default=0.2)
        sp.add_argument("--fc", type=int, default=3, choices=[3, 4], help="読み出し機能コード")

    s = sub.add_parser("scan", help="レジスタを生で読んで確認")
    serial_args(s)
    s.add_argument("--start", type=num, default=0)
    s.add_argument("--count", type=int, default=8)
    s.set_defaults(func=cmd_scan)

    l = sub.add_parser("log", help="連続ロギング → CSV")
    serial_args(l)
    l.add_argument("--out", help="出力 CSV (既定: dyn200_日時.csv)")
    l.add_argument("--rate", type=float, default=20, help="サンプリング Hz (0=最速)")
    l.add_argument("--duration", type=float, default=0, help="秒 (0=Ctrl+C まで)")
    l.add_argument("--dtype", default="i32", choices=["i32", "u32", "f32", "i16", "u16"])
    l.add_argument("--word-order", default="big", choices=["big", "little"])
    l.add_argument("--torque-reg", type=num, default=0x0000)
    l.add_argument("--scale", type=float, default=0.001,
                   help="トルク生値→N·m 係数 (実機 10N·m 機で 0.001 を確認済み)")
    l.add_argument("--speed-reg", type=num, default=None, help="回転数も取る場合 (例 0x0002)")
    l.add_argument("--speed-scale", type=float, default=1.0)
    l.add_argument("--power-reg", type=num, default=None, help="出力も取る場合 (例 0x0004)")
    l.add_argument("--power-scale", type=float, default=1.0)
    l.set_defaults(func=cmd_log)

    au = sub.add_parser("auto", help="動いた時だけ自動で記録 (実験ごとに CSV)")
    serial_args(au)
    au.add_argument("--outdir", default="logs", help="CSV の保存先フォルダ")
    au.add_argument("--rate", type=float, default=50, help="サンプリング Hz")
    au.add_argument("--scale", type=float, default=0.001, help="トルク生値→N·m 係数")
    au.add_argument("--torque-th", type=float, default=0.02, help="開始しきい値 N·m")
    au.add_argument("--speed-th", type=float, default=5, help="開始しきい値 rpm")
    au.add_argument("--idle", type=float, default=3.0, help="この秒数静止で記録終了")
    au.add_argument("--pre", type=float, default=1.0, help="開始前に遡って残す秒数")
    au.set_defaults(func=cmd_auto)

    wa = sub.add_parser("watch", help="記録中の値をリアルタイムでグラフ表示")
    wa.add_argument("--outdir", default="logs")
    wa.add_argument("--window", type=float, default=20, help="表示する直近の秒数")
    wa.set_defaults(func=cmd_watch)

    r = sub.add_parser("read", help="CSV を読んで統計/グラフ")
    r.add_argument("csv")
    r.add_argument("--plot", action="store_true")
    r.set_defaults(func=cmd_read)

    wr = sub.add_parser("write", help="単一レジスタ書き込み (FC06)")
    serial_args(wr)
    wr.add_argument("--reg", type=num, required=True)
    wr.add_argument("--value", type=num, required=True)
    wr.add_argument("--yes", action="store_true", help="確認済みとして実行")
    wr.set_defaults(func=cmd_write)

    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
