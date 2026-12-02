"""
RobStride 公式 USB-CAN アダプタ (シリアル / COMポート) を Windows から使うための部品。

公式 SDK (https://github.com/RobStride/Python_Sample, robstride_dynamics) は
Linux の SocketCAN 専用なので、接続部分だけをこのファイルのクラスに差し替える。

    from robstride_dynamics import Motor, ParameterType
    from robstride_usbcan import RobstrideBusWin

    bus = RobstrideBusWin("COM5", {"m1": Motor(id=1, model="rs-01")})
    bus.connect()
    print(bus.read("m1", ParameterType.MECHANICAL_POSITION))

アダプタのシリアル形式 ("AT" フレーム):
    'A' 'T' | ID 4バイト(ビッグエンディアン) | DLC 1バイト | データ 0..8 | '\r' '\n'
      拡張ID : (can_id << 3) | 0x04      (0x04 = IDE ビット)
      標準ID : (can_id << 21)
      リモート: | 0x02
    シリアル速度は 921600bps。CAN 側の速度 (1Mbps) はアダプタ側で固定。
    ※ CyberGear 時代からの公式アダプタの形式。違う場合は --serial-baud や init を調整。
"""

from __future__ import annotations

import struct
import time

import can
import serial

from robstride_dynamics import RobstrideBus

EXT_FLAG = 0x04
RTR_FLAG = 0x02


def encode_frame(msg: can.Message) -> bytes:
    if msg.is_extended_id:
        raw = ((msg.arbitration_id & 0x1FFFFFFF) << 3) | EXT_FLAG
    else:
        raw = (msg.arbitration_id & 0x7FF) << 21
    if msg.is_remote_frame:
        raw |= RTR_FLAG
    data = bytes(msg.data)[: msg.dlc]
    return b"AT" + struct.pack(">I", raw) + bytes([len(data)]) + data + b"\r\n"


def decode_frames(buf: bytearray) -> list[can.Message]:
    """buf から完成したフレームを取り出す (取り出した分・ゴミは buf から削除)。"""
    out = []
    while True:
        i = buf.find(b"AT")
        if i < 0:
            # 末尾の 'A' だけは次の受信とつながる可能性があるので残す
            del buf[: max(0, len(buf) - 1)]
            return out
        if i:
            del buf[:i]
        if len(buf) < 7:
            return out
        dlc = buf[6]
        if dlc > 8:
            del buf[:2]  # "AT+OK" などの応答文字列・ノイズ
            continue
        end = 7 + dlc + 2
        if len(buf) < end:
            return out
        if buf[end - 2:end] != b"\r\n":
            del buf[:2]
            continue
        raw = struct.unpack(">I", buf[2:6])[0]
        data = bytes(buf[7:7 + dlc])
        del buf[:end]
        if raw & EXT_FLAG:
            out.append(can.Message(arbitration_id=raw >> 3, is_extended_id=True,
                                   is_remote_frame=bool(raw & RTR_FLAG), dlc=dlc, data=data,
                                   timestamp=time.time()))
        else:
            out.append(can.Message(arbitration_id=raw >> 21, is_extended_id=False,
                                   is_remote_frame=bool(raw & RTR_FLAG), dlc=dlc, data=data,
                                   timestamp=time.time()))


class RobStrideUsbCanBus(can.BusABC):
    """python-can の Bus として振る舞う、公式 USB-CAN アダプタ用ドライバ。"""

    def __init__(self, channel: str, serial_baud: int = 921600, init_at: bool = True, **kwargs):
        # serial_for_url: "COM5" も "loop://"(テスト用ループバック) も開ける
        self.ser = serial.serial_for_url(channel, serial_baud, timeout=0)
        self._buf = bytearray()
        self._pending: list[can.Message] = []
        super().__init__(channel=channel, **kwargs)
        self.channel_info = f"RobStride USB-CAN on {channel}"
        if init_at:
            # AT モードへ切り替え (既に AT モードなら無害)
            self.ser.write(b"AT+AT\r\n")
            time.sleep(0.05)
            self.flush_rx()

    def flush_rx(self) -> None:
        self.ser.reset_input_buffer()
        self._buf.clear()
        self._pending.clear()

    def send(self, msg: can.Message, timeout: float | None = None) -> None:
        self.ser.write(encode_frame(msg))

    def _recv_internal(self, timeout: float | None):
        deadline = None if timeout is None else time.perf_counter() + timeout
        while True:
            if self._pending:
                return self._pending.pop(0), False
            self._pending.extend(decode_frames(self._buf))
            if self._pending:
                continue
            remaining = None if deadline is None else deadline - time.perf_counter()
            if remaining is not None and remaining <= 0:
                return None, False
            self.ser.timeout = 0.01 if remaining is None else min(0.01, remaining)
            chunk = self.ser.read(max(1, self.ser.in_waiting))
            if chunk:
                self._buf.extend(chunk)

    def shutdown(self) -> None:
        super().shutdown()
        if self.ser.is_open:
            self.ser.close()


class RobstrideBusWin(RobstrideBus):
    """公式 SDK の RobstrideBus を、COM ポートの公式アダプタで動くようにしたもの。"""

    def __init__(self, channel: str, motors: dict, calibration: dict | None = None,
                 serial_baud: int = 921600, default_timeout: float = 0.2):
        super().__init__(channel, motors, calibration)
        self.serial_baud = serial_baud
        self.default_timeout = default_timeout

    def connect(self, handshake: bool = True) -> None:
        if self.is_connected:
            raise Exception(f"{self.__class__.__name__}('{self.channel}') is already connected.")
        self.channel_handler = RobStrideUsbCanBus(self.channel, serial_baud=self.serial_baud)
        # 実機確認: AT モード切替直後の数フレームはアダプタに捨てられる。
        # モーターが ping に応答するまで (最大 10 回) 繰り返して通信路を起こす。
        if self.ids:
            dev_id = self.ids[0]
            for _ in range(10):
                super().transmit(0, self.host_id, dev_id)
                if self.channel_handler.recv(timeout=0.15) is not None:
                    break
            else:
                print(f"WARNING: motor id {dev_id} did not answer ping during connect")
            time.sleep(0.02)
            self.channel_handler.flush_rx()
        print(f"{self.__class__.__name__} connected on {self.channel}.")

    # --- 再送してよい (冪等な) 操作にリトライを付ける ---
    def _retry(self, fn, *args, retries: int = 2):
        for attempt in range(retries + 1):
            try:
                return fn(*args)
            except (RuntimeError, TypeError, AssertionError):
                if attempt == retries:
                    raise

    def read(self, motor, parameter_type):
        return self._retry(super().read, motor, parameter_type)

    def write(self, motor, parameter_type, value):
        return self._retry(super().write, motor, parameter_type, value)

    def enable(self, motor):
        return self._retry(super().enable, motor)

    def disable(self, motor):
        return self._retry(super().disable, motor)

    def transmit(self, *args, **kwargs):
        # 取りこぼした古い応答が次の要求の応答と取り違えられないよう、送信前に受信を捨てる
        self.channel_handler.flush_rx()
        super().transmit(*args, **kwargs)

    def receive(self, timeout: float | None = None):
        # SDK は timeout=None で永久待ちになる箇所があるので既定タイムアウトを入れる
        return super().receive(self.default_timeout if timeout is None else timeout)

    def receive_read_frame(self) -> bytes:
        if not self.is_connected:
            raise RuntimeError("not connected")
        r = self.receive()
        if r is None:
            raise RuntimeError("パラメータ読み出しの応答がありません (ID/配線/電源を確認)")
        communication_type, _, _, data = r
        if communication_type != 17:
            raise RuntimeError(f"想定外の応答 type={communication_type}")
        return data[4:]
