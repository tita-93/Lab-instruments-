"""
modbus.py
Small, dependency free Modbus master used by the Binder driver.

Three transports, same API:
    ModbusRtuSerial : Modbus RTU over a USB/RS232/RS422/RS485 COM port (needs pyserial)
    ModbusRtuOverTcp: Modbus RTU frames over a TCP socket. This is what
                      serial-to-Ethernet bridges (e.g. Lantronix XPort, port
                      10001) expect.
    ModbusTcp       : standard Modbus TCP (MBAP header), usually port 502
"""
from __future__ import annotations

import socket
import struct
from typing import List, Optional


class ModbusError(RuntimeError):
    pass


def crc16(data: bytes) -> bytes:
    """Modbus RTU CRC16, returned little endian (ready to append)."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return struct.pack("<H", crc)


class _ModbusBase:
    """Shared request building. Subclasses implement _transact(pdu) -> pdu."""

    def __init__(self, unit_id: int = 1) -> None:
        self.unit_id = unit_id

    def connect(self) -> None: ...
    def close(self) -> None: ...

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def _transact(self, pdu: bytes) -> bytes:  # pragma: no cover
        raise NotImplementedError

    @staticmethod
    def _check(pdu: bytes, function: int) -> bytes:
        if not pdu:
            raise ModbusError("empty response")
        if pdu[0] == function | 0x80:
            raise ModbusError(f"device exception code {pdu[1] if len(pdu) > 1 else '?'}")
        if pdu[0] != function:
            raise ModbusError(f"unexpected function code 0x{pdu[0]:02X}")
        return pdu

    # Public API ----------------------------------------------------------
    def read_holding(self, address: int, count: int = 1, function: int = 0x03) -> List[int]:
        pdu = self._check(self._transact(struct.pack(">BHH", function, address, count)), function)
        n = pdu[1]
        return list(struct.unpack(f">{n // 2}H", pdu[2:2 + n]))

    def write_single(self, address: int, value: int) -> None:
        self._check(self._transact(struct.pack(">BHH", 0x06, address, value & 0xFFFF)), 0x06)

    def write_multiple(self, address: int, values: List[int]) -> None:
        body = struct.pack(f">BHHB{len(values)}H", 0x10, address, len(values),
                           2 * len(values), *[v & 0xFFFF for v in values])
        self._check(self._transact(body), 0x10)


class _RtuFraming(_ModbusBase):
    """RTU framing: [unit][pdu][crc]. Subclasses supply _send/_recv."""

    def _send(self, data: bytes) -> None: ...
    def _recv(self, n: int) -> bytes: ...

    def _transact(self, pdu: bytes) -> bytes:
        frame = bytes([self.unit_id]) + pdu
        self._send(frame + crc16(frame))
        head = self._recv(3)  # unit, function, byte count or first data byte
        if len(head) < 3:
            raise ModbusError("timeout waiting for response")
        func = head[1]
        if func & 0x80:
            rest_len = 2            # crc (exception code already in head[2])
        elif func in (0x03, 0x04):
            rest_len = head[2] + 2  # data + crc
        else:
            rest_len = 5            # addr(2)+value/qty(2) minus 1 already read, + crc
        rest = self._recv(rest_len)
        frame_in = head + rest
        if crc16(frame_in[:-2]) != frame_in[-2:]:
            raise ModbusError("CRC mismatch")
        return frame_in[1:-2]


class ModbusRtuSerial(_RtuFraming):
    """Modbus RTU over a COM port, e.g. port='COM5' or '/dev/ttyUSB0'."""

    def __init__(self, port: str, baudrate: int = 9600, unit_id: int = 1,
                 parity: str = "E", stopbits: int = 1, timeout_s: float = 1.0) -> None:
        super().__init__(unit_id)
        self.port, self.baudrate, self.parity = port, baudrate, parity
        self.stopbits, self.timeout_s = stopbits, timeout_s
        self._ser = None

    def connect(self) -> None:
        try:
            import serial
        except ImportError as exc:  # pragma: no cover
            raise ModbusError("pyserial is not installed. Run: pip install pyserial") from exc
        self._ser = serial.Serial(self.port, self.baudrate, bytesize=8, parity=self.parity,
                                  stopbits=self.stopbits, timeout=self.timeout_s)

    def close(self) -> None:
        if self._ser is not None:
            self._ser.close()
            self._ser = None

    def _send(self, data: bytes) -> None:
        self._ser.reset_input_buffer()
        self._ser.write(data)

    def _recv(self, n: int) -> bytes:
        return self._ser.read(n)


class ModbusRtuOverTcp(_RtuFraming):
    """RTU frames over TCP (serial-to-Ethernet bridges). Default port 10001."""

    def __init__(self, host: str, port: int = 10001, unit_id: int = 1,
                 timeout_s: float = 2.0) -> None:
        super().__init__(unit_id)
        self.host, self.port, self.timeout_s = host, port, timeout_s
        self._sock: Optional[socket.socket] = None

    def connect(self) -> None:
        self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout_s)

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None

    def _send(self, data: bytes) -> None:
        self._sock.sendall(data)

    def _recv(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            try:
                chunk = self._sock.recv(n - len(buf))
            except socket.timeout:
                break
            if not chunk:
                break
            buf += chunk
        return buf


class ModbusTcp(_ModbusBase):
    """Standard Modbus TCP (MBAP header). Default port 502."""

    def __init__(self, host: str, port: int = 502, unit_id: int = 1,
                 timeout_s: float = 2.0) -> None:
        super().__init__(unit_id)
        self.host, self.port, self.timeout_s = host, port, timeout_s
        self._sock: Optional[socket.socket] = None
        self._tid = 0

    def connect(self) -> None:
        self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout_s)

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None

    def _recv_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ModbusError("connection closed")
            buf += chunk
        return buf

    def _transact(self, pdu: bytes) -> bytes:
        self._tid = (self._tid + 1) & 0xFFFF
        self._sock.sendall(struct.pack(">HHHB", self._tid, 0, len(pdu) + 1, self.unit_id) + pdu)
        tid, _proto, length, _unit = struct.unpack(">HHHB", self._recv_exact(7))
        body = self._recv_exact(length - 1)
        if tid != self._tid:
            raise ModbusError("transaction id mismatch")
        return body
