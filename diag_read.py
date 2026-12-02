import struct, sys, time
import serial

port, dev = sys.argv[1], int(sys.argv[2])

def frame(ctype, extra, dev, data=b"\x00" * 8):
    ext = (ctype << 24) | (extra << 8) | dev
    return b"AT" + struct.pack(">I", (ext << 3) | 4) + bytes([len(data)]) + data + b"\r\n"

def show(label, b):
    print(f"{label:28s} -> {b.hex(' ') if b else '(none)'}")

with serial.Serial(port, 921600, timeout=0.3) as s:
    s.write(b"AT+AT\r\n"); time.sleep(0.3); show("AT+AT", s.read(4096))
    for i in range(2):
        s.write(frame(0, 0xFF, dev)); time.sleep(0.15); show(f"ping #{i}", s.read(4096))
    for idx in (0x7019, 0x701C, 0x7005):
        for host in (0xFF, 0xFD, 0x00):
            data = struct.pack("<HHL", idx, 0, 0)
            s.write(frame(17, host, dev, data)); time.sleep(0.15)
            show(f"read 0x{idx:04X} host=0x{host:02X}", s.read(4096))
