#!/usr/bin/env python3
"""Talk to Betaflight SITL's UART1 (TCP 5761): CLI or MSP.

  bf tasks                 run one CLI command, print its output
  bf get gyro              (arguments are joined into one command)
  bf msp 101               send one MSP request (code, optional hex payload), print the reply as hex
  bf                       interactive CLI; needs a terminal (docker exec -it ...). Ctrl-] quits
"""
import os
import select
import socket
import struct
import sys
import time

HOST = os.environ.get("BF_HOST", "127.0.0.1")
PORT = int(os.environ.get("BF_PORT", "5761"))
PROMPT = b"\r\n# "


def connect():
    deadline = time.time() + 30
    while True:
        try:
            return socket.create_connection((HOST, PORT), timeout=2)
        except OSError:
            if time.time() > deadline:
                sys.exit(f"bf: nothing listening on {HOST}:{PORT}")
            time.sleep(0.5)


def read_until(s, marker, timeout, quiet=0.5):
    """Read until the data ends with `marker` and then stays quiet for `quiet` s. Betaflight's CLI starts some
    output lines with '# ' too (e.g. `version`), so a chunk can end in what looks like the prompt mid-output."""
    buf, end = b"", time.time() + timeout
    while time.time() < end:
        if quiet == 0 and marker in buf:
            return buf
        wait = quiet if buf.endswith(marker) else 0.2
        r, _, _ = select.select([s], [], [], wait)
        if r:
            chunk = s.recv(4096)
            if not chunk:
                sys.exit("bf: connection closed")
            buf += chunk
        elif buf.endswith(marker):
            return buf
    return None


def enter_cli(s):
    s.sendall(b"#")
    if read_until(s, PROMPT, 3) is None:
        # still in CLI mode from an earlier session: '#' was just typed, Enter gives a prompt
        s.sendall(b"\r\n")
        if read_until(s, PROMPT, 5) is None:
            sys.exit("bf: no CLI prompt (try: docker restart bf-sitl)")


def leave_cli(s):
    # Leave CLI mode without rebooting; stay connected until Betaflight confirms.
    s.sendall(b"\r\nexit noreboot\r\n")
    read_until(s, b"leaving CLI mode", 5, quiet=0)
    time.sleep(0.2)
    s.close()


def cli(command):
    s = connect()
    enter_cli(s)
    s.sendall(command.encode() + b"\r\n")
    out = read_until(s, PROMPT, 15)
    if out is None:
        sys.exit("bf: timed out waiting for command output")
    leave_cli(s)
    lines = out[: out.rindex(PROMPT)].decode(errors="replace").split("\r\n")
    print("\n".join(lines[1:]).strip("\n"))  # first line is the echoed command


def crc8_dvb_s2(data):
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0xD5) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def msp(code, payload=b""):
    if code < 255:  # MSP v1
        body = bytes([len(payload), code]) + payload
        chk = 0
        for b in body:
            chk ^= b
        frame = b"$M<" + body + bytes([chk])
    else:  # MSP v2
        body = struct.pack("<BHH", 0, code, len(payload)) + payload
        frame = b"$X<" + body + bytes([crc8_dvb_s2(body)])
    s = connect()
    s.sendall(frame)
    buf, end = b"", time.time() + 5
    while time.time() < end:
        r, _, _ = select.select([s], [], [], 0.2)
        if r:
            buf += s.recv(4096)
        i = max(buf.find(b"$M>"), buf.find(b"$M!"), buf.find(b"$X>"), buf.find(b"$X!"))
        if i < 0:
            continue
        hdr = buf[i:i + 3]
        if hdr[1:2] == b"M" and len(buf) >= i + 5 and len(buf) >= i + 6 + buf[i + 3]:
            data = buf[i + 5:i + 5 + buf[i + 3]]
            break
        if hdr[1:2] == b"X" and len(buf) >= i + 8:
            n = struct.unpack_from("<H", buf, i + 6)[0]
            if len(buf) >= i + 9 + n:
                data = buf[i + 8:i + 8 + n]
                break
    else:
        sys.exit(f"bf: no MSP reply to {code}")
    s.close()
    if hdr[2:3] == b"!":
        sys.exit(f"bf: MSP {code} not supported")
    print(data.hex(" ") if data else "(empty reply)")


def interactive():
    if not sys.stdin.isatty():
        sys.exit("bf: interactive mode needs a terminal: docker exec -it bf-sitl bf\n"
                 "    (or run one command: docker exec bf-sitl bf tasks)")
    import termios
    import tty
    s = connect()
    s.sendall(b"#")
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    tty.setraw(fd)
    sys.stderr.write("Betaflight CLI (Ctrl-] quits)\r\n")
    try:
        while True:
            r, _, _ = select.select([s, fd], [], [])
            if s in r:
                d = s.recv(4096)
                if not d:
                    break
                os.write(sys.stdout.fileno(), d)
            if fd in r:
                d = os.read(fd, 1024)
                if b"\x1d" in d:
                    break
                s.sendall(d)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        try:
            leave_cli(s)
        except OSError:
            pass
        print()


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
    elif args[:1] == ["msp"] and len(args) in (2, 3):
        msp(int(args[1], 0), bytes.fromhex(args[2]) if len(args) == 3 else b"")
    elif args:
        cli(" ".join(args))
    else:
        interactive()
