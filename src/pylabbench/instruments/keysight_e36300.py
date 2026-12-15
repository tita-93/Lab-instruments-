"""
keysight_e36300.py
Keysight E36300 series triple output DC power supply.

Tested design target : E36312A
Compatible models    : E36311A, E36312A, E36313A (same SCPI command set)

    CONNECTION OPTIONS (pick ONE, comment out the others)
    RESOURCE = "USB0::0x2A8D::0x1102::MY12345678::INSTR"     # USB
    # RESOURCE = "TCPIP0::192.168.1.51::inst0::INSTR"        # Ethernet VXI-11
    # RESOURCE = "TCPIP0::192.168.1.51::hislip0::INSTR"      # Ethernet HiSLIP
    # RESOURCE = "TCPIP0::192.168.1.51::5025::SOCKET"        # Ethernet socket
    # RESOURCE = "GPIB0::5::INSTR"                           # GPIB (option)

Example:
    from pylabbench import E36300
    with E36300(RESOURCE) as psu:
        psu.apply(1, volts=5.0, amps=0.5)
        psu.output(1, True)
        print(psu.measure(1))          # (volts, amps)
"""
from __future__ import annotations

from typing import Iterable, Tuple

from ..visa_instrument import VisaInstrument


class E36300(VisaInstrument):
    SUPPORTED_MODELS = ("E36311A", "E36312A", "E36313A")
    CHANNELS = (1, 2, 3)

    def _ch(self, channel: int) -> str:
        if channel not in self.CHANNELS:
            raise ValueError(f"channel must be one of {self.CHANNELS}, got {channel}")
        return self.channel_list(channel)

    # Settings -----------------------------------------------------------
    def set_voltage(self, channel: int, volts: float) -> None:
        self.write(f"VOLT {volts},{self._ch(channel)}")

    def set_current_limit(self, channel: int, amps: float) -> None:
        self.write(f"CURR {amps},{self._ch(channel)}")

    def apply(self, channel: int, volts: float, amps: float) -> None:
        """Set voltage and current limit in one go."""
        self.set_voltage(channel, volts)
        self.set_current_limit(channel, amps)

    def set_ovp(self, channel: int, volts: float) -> None:
        """Over voltage protection level."""
        self.write(f"VOLT:PROT {volts},{self._ch(channel)}")

    # Output -------------------------------------------------------------
    def output(self, channel: int, on: bool) -> None:
        self.write(f"OUTP {'ON' if on else 'OFF'},{self._ch(channel)}")

    def output_all(self, on: bool) -> None:
        self.write(f"OUTP {'ON' if on else 'OFF'},{self.channel_list(self.CHANNELS)}")

    def is_on(self, channel: int) -> bool:
        return self.query(f"OUTP? {self._ch(channel)}") in ("1", "ON")

    # Measurement --------------------------------------------------------
    def measure_voltage(self, channel: int) -> float:
        return self.query_float(f"MEAS:VOLT? {self._ch(channel)}")

    def measure_current(self, channel: int) -> float:
        return self.query_float(f"MEAS:CURR? {self._ch(channel)}")

    def measure(self, channel: int) -> Tuple[float, float]:
        return self.measure_voltage(channel), self.measure_current(channel)

    def measure_all(self, channels: Iterable[int] = CHANNELS):
        return {ch: self.measure(ch) for ch in channels}

    # Safety -------------------------------------------------------------
    def safe_shutdown(self) -> None:
        try:
            self.output_all(False)
        except Exception:
            pass
