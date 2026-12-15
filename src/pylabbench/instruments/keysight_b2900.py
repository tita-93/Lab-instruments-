"""
keysight_b2900.py
Keysight B2900 series Source/Measure Units (SMU).

Tested design target : B2910BL
Compatible models    : B2901A/B, B2902A/B, B2910BL, B2911A/B, B2912A/B,
                       B2961A, B2962A (same core SCPI command set)
Two channel models: pass channel=2 for the second output.

    CONNECTION OPTIONS (pick ONE, comment out the others)
    RESOURCE = "USB0::0x2A8D::0x9601::MY12345678::INSTR"     # USB
    # RESOURCE = "TCPIP0::192.168.1.53::inst0::INSTR"        # Ethernet VXI-11
    # RESOURCE = "TCPIP0::192.168.1.53::hislip0::INSTR"      # Ethernet HiSLIP
    # RESOURCE = "TCPIP0::192.168.1.53::5025::SOCKET"        # Ethernet socket
    # RESOURCE = "GPIB0::23::INSTR"                          # GPIB

Sign convention: positive current flows OUT of the HI terminal (sourcing).
To sink current (act as a load), program a negative current.

Example:
    from pylabbench import B2900
    with B2900(RESOURCE) as smu:
        smu.source_voltage(3.7, current_limit=0.1)
        smu.output(True)
        print(smu.measure_current())
"""
from __future__ import annotations

from typing import Iterable, List, Tuple

from ..visa_instrument import VisaInstrument


class B2900(VisaInstrument):
    SUPPORTED_MODELS = ("B2901A", "B2902A", "B2910BL", "B2911A", "B2912A",
                        "B2901B", "B2902B", "B2911B", "B2912B", "B2961A", "B2962A")

    def __init__(self, resource: str, channel: int = 1, **kwargs) -> None:
        super().__init__(resource, **kwargs)
        if channel not in (1, 2):
            raise ValueError("channel must be 1 or 2")
        self.channel = channel

    @property
    def _n(self) -> str:
        return str(self.channel)

    # Source --------------------------------------------------------------
    def source_voltage(self, volts: float, current_limit: float) -> None:
        """Force voltage, with current compliance (limit) in A."""
        n = self._n
        self.write(f":SOUR{n}:FUNC:MODE VOLT")
        self.write(f":SOUR{n}:VOLT {volts}")
        self.write(f":SENS{n}:CURR:PROT {current_limit}")

    def source_current(self, amps: float, voltage_limit: float) -> None:
        """Force current (negative = sink), with voltage compliance in V."""
        n = self._n
        self.write(f":SOUR{n}:FUNC:MODE CURR")
        self.write(f":SOUR{n}:CURR {amps}")
        self.write(f":SENS{n}:VOLT:PROT {voltage_limit}")

    def set_level(self, value: float) -> None:
        """Change the level in the present source mode (fast, no reconfigure)."""
        mode = self.query(f":SOUR{self._n}:FUNC:MODE?").upper()
        key = "VOLT" if mode.startswith("VOLT") else "CURR"
        self.write(f":SOUR{self._n}:{key} {value}")

    def set_nplc(self, nplc: float) -> None:
        self.write(f":SENS{self._n}:CURR:NPLC {nplc}")
        self.write(f":SENS{self._n}:VOLT:NPLC {nplc}")

    def remote_sense(self, on: bool) -> None:
        """4 wire (Kelvin) sensing."""
        self.write(f":SENS{self._n}:REM {'ON' if on else 'OFF'}")

    # Output --------------------------------------------------------------
    def output(self, on: bool) -> None:
        self.write(f":OUTP{self._n} {'ON' if on else 'OFF'}")

    def is_on(self) -> bool:
        return self.query(f":OUTP{self._n}?") in ("1", "ON")

    def in_compliance(self) -> bool:
        """True if the output hit its current or voltage limit."""
        mode = self.query(f":SOUR{self._n}:FUNC:MODE?").upper()
        limit = "CURR" if mode.startswith("VOLT") else "VOLT"
        return self.query(f":SENS{self._n}:{limit}:PROT:TRIP?") == "1"

    # Measure -------------------------------------------------------------
    def measure_voltage(self) -> float:
        return self.query_float(f":MEAS:VOLT? (@{self._n})")

    def measure_current(self) -> float:
        return self.query_float(f":MEAS:CURR? (@{self._n})")

    def measure(self) -> Tuple[float, float]:
        return self.measure_voltage(), self.measure_current()

    def iv_sweep(self, voltages: Iterable[float], current_limit: float,
                 settle_s: float = 0.05) -> List[Tuple[float, float, float]]:
        """Simple software stepped sweep. Returns (set_v, meas_v, meas_i)."""
        points = []
        voltages = list(voltages)
        self.source_voltage(voltages[0], current_limit)
        self.output(True)
        try:
            for v in voltages:
                self.write(f":SOUR{self._n}:VOLT {v}")
                self.sleep(settle_s)
                mv, mi = self.measure()
                points.append((v, mv, mi))
        finally:
            self.output(False)
        return points

    # Safety --------------------------------------------------------------
    def safe_shutdown(self) -> None:
        try:
            self.output(False)
        except Exception:
            pass
