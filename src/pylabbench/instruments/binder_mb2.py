"""
binder_mb2.py
BINDER climate and temperature chambers with the MB2 controller (Modbus).

Written for : BINDER KMF / MK / MKF series with MB2 controller
Likely also : other BINDER chambers with a Modbus interface (MB1 based
              units use a different register map, see VERIFY below)

Binder chambers are NOT SCPI instruments. They talk Modbus, so this driver
uses pylabbench.modbus instead of PyVISA.

    CONNECTION OPTIONS (pick ONE, comment out the others)
    # Ethernet, Modbus RTU over TCP (serial-to-Ethernet bridge, port 10001):
    chamber = BinderMB2.ethernet("192.168.1.60")
    # Ethernet, standard Modbus TCP (port 502):
    # chamber = BinderMB2.modbus_tcp("192.168.1.60")
    # USB / RS232 / RS422 adapter (COM port):
    # chamber = BinderMB2.usb("COM5")              # Linux: "/dev/ttyUSB0"

VERIFY BEFORE FIRST USE: register addresses and float word order are in
BinderRegisters below. They match common MB2 firmware, but check them
against the "Modbus interface" document from BINDER for your chamber.

Mode switching follows BINDER's read-modify-write method: read the mode
register, clear the mode bits with a mask, set the new mode bit, write back.

Example:
    from pylabbench import BinderMB2
    with BinderMB2.ethernet("192.168.1.60") as ch:
        ch.set_mode("manual")
        ch.set_temperature(40.0)
        ch.wait_until_stable(40.0, tolerance_c=0.5, hold_s=300)
"""
from __future__ import annotations

import struct
import time
from dataclasses import dataclass
from typing import Callable, Optional

from ..modbus import ModbusRtuOverTcp, ModbusRtuSerial, ModbusTcp, _ModbusBase


@dataclass
class BinderRegisters:
    temp_actual: int = 0x11A9        # float, read
    temp_setpoint: int = 0x1581      # float, read/write (manual mode setpoint)
    mode: int = 0x1A22               # 16 bit, mode bits
    mode_clear_mask: int = 0b1110001111111111
    float_low_word_first: bool = True  # BINDER sends the low word first


MODES = {"idle": 0x0000, "auto": 0x0400, "manual": 0x0800, "basic": 0x1000}


class BinderMB2:
    SUPPORTED_MODELS = ("BINDER KMF (MB2)", "BINDER MK (MB2)", "BINDER MKF (MB2)")

    def __init__(self, bus: _ModbusBase, registers: Optional[BinderRegisters] = None) -> None:
        self.bus = bus
        self.reg = registers or BinderRegisters()

    # Constructors for each connection type -------------------------------
    @classmethod
    def ethernet(cls, host: str, port: int = 10001, unit_id: int = 1, **kw) -> "BinderMB2":
        return cls(ModbusRtuOverTcp(host, port, unit_id), **kw)

    @classmethod
    def modbus_tcp(cls, host: str, port: int = 502, unit_id: int = 1, **kw) -> "BinderMB2":
        return cls(ModbusTcp(host, port, unit_id), **kw)

    @classmethod
    def usb(cls, port: str, baudrate: int = 9600, unit_id: int = 1, **kw) -> "BinderMB2":
        return cls(ModbusRtuSerial(port, baudrate, unit_id), **kw)

    # Session -------------------------------------------------------------
    def connect(self) -> "BinderMB2":
        self.bus.connect()
        return self

    def close(self) -> None:
        self.bus.close()

    def __enter__(self) -> "BinderMB2":
        return self.connect()

    def __exit__(self, *exc) -> None:
        self.close()

    # Float helpers -------------------------------------------------------
    def _read_float(self, address: int) -> float:
        w = self.bus.read_holding(address, 2)
        lo, hi = (w[0], w[1]) if self.reg.float_low_word_first else (w[1], w[0])
        return struct.unpack(">f", struct.pack(">HH", hi, lo))[0]

    def _write_float(self, address: int, value: float) -> None:
        hi, lo = struct.unpack(">HH", struct.pack(">f", float(value)))
        words = [lo, hi] if self.reg.float_low_word_first else [hi, lo]
        self.bus.write_multiple(address, words)

    # Temperature ---------------------------------------------------------
    def read_temperature(self) -> float:
        return round(self._read_float(self.reg.temp_actual), 3)

    def read_setpoint(self) -> float:
        return round(self._read_float(self.reg.temp_setpoint), 3)

    def set_temperature(self, celsius: float) -> None:
        self._write_float(self.reg.temp_setpoint, celsius)

    # Mode ----------------------------------------------------------------
    def set_mode(self, mode: str) -> None:
        """'manual', 'auto', 'basic' or 'idle'. Read, mask, set, write back."""
        key = mode.lower()
        if key not in MODES:
            raise ValueError(f"mode must be one of {list(MODES)}")
        current = self.bus.read_holding(self.reg.mode, 1)[0]
        new = (current & self.reg.mode_clear_mask) | MODES[key]
        self.bus.write_single(self.reg.mode, new)

    def read_mode(self) -> str:
        raw = self.bus.read_holding(self.reg.mode, 1)[0] & ~self.reg.mode_clear_mask & 0xFFFF
        for name, bits in MODES.items():
            if raw == bits:
                return name
        return f"unknown(0x{raw:04X})"

    # Stability -----------------------------------------------------------
    def wait_until_stable(
        self,
        target_c: float,
        tolerance_c: float = 0.5,
        hold_s: float = 300.0,
        timeout_s: float = 7200.0,
        poll_s: float = 10.0,
        reference: Optional[Callable[[], float]] = None,
        on_poll: Optional[Callable[[float, float], None]] = None,
    ) -> bool:
        """Block until the temperature stays within tolerance for hold_s.

        reference: optional function returning a better temperature reading,
            e.g. lambda: daq.measure_thermistor(101)[0]. If None, the
            chamber's own sensor is used.
        on_poll: optional callback(temp_c, seconds_in_band) for logging.
        Returns True when stable, False on timeout.
        """
        read = reference or self.read_temperature
        start = time.monotonic()
        in_band_since: Optional[float] = None
        while time.monotonic() - start < timeout_s:
            t = read()
            now = time.monotonic()
            if abs(t - target_c) <= tolerance_c:
                in_band_since = in_band_since or now
                if now - in_band_since >= hold_s:
                    return True
            else:
                in_band_since = None
            if on_poll:
                on_poll(t, 0.0 if in_band_since is None else now - in_band_since)
            time.sleep(poll_s)
        return False
