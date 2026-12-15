"""
keysight_daq970a.py
Keysight DAQ970A / DAQ973A data acquisition system (and the older 34970A /
34972A, which share the same measurement commands).

Channel numbering: slot * 100 + channel. Card in slot 1, channel 2 -> 102.
Typical cards: DAQM901A (20 ch mux, current on 21/22), DAQM902A (16 ch),
34901A / 34902A on the older mainframes.

    CONNECTION OPTIONS (pick ONE, comment out the others)
    RESOURCE = "USB0::0x2A8D::0x5101::MY12345678::INSTR"     # USB
    # RESOURCE = "TCPIP0::192.168.1.52::inst0::INSTR"        # Ethernet VXI-11
    # RESOURCE = "TCPIP0::192.168.1.52::5025::SOCKET"        # Ethernet socket
    # RESOURCE = "GPIB0::9::INSTR"                           # GPIB (34970A)

Example:
    from pylabbench import DAQ970A
    with DAQ970A(RESOURCE) as daq:
        print(daq.measure_dc_voltage([101, 102]))
        print(daq.measure_thermistor(103, kind=5000))   # degC
        r = daq.measure_resistance(104)
        print(DAQ970A.ntc_beta_celsius(r, r25=10_000, beta=3435))
"""
from __future__ import annotations

import math
from typing import List, Sequence, Union

from ..visa_instrument import VisaInstrument

Channels = Union[int, str, Sequence[int]]


class DAQ970A(VisaInstrument):
    SUPPORTED_MODELS = ("DAQ970A", "DAQ973A", "34970A", "34972A")
    THERMISTOR_TYPES = (2252, 5000, 10000)
    THERMOCOUPLE_TYPES = ("B", "E", "J", "K", "N", "R", "S", "T")

    def __init__(self, resource: str, **kwargs) -> None:
        # Long scans need a longer timeout than the base default.
        kwargs.setdefault("timeout_ms", 20000)
        super().__init__(resource, **kwargs)

    # Single shot measurements (MEASure? = configure + read) --------------
    def measure_dc_voltage(self, channels: Channels, range_: str = "AUTO") -> List[float]:
        return self.query_floats(f"MEAS:VOLT:DC? {range_},DEF,{self.channel_list(channels)}")

    def measure_ac_voltage(self, channels: Channels, range_: str = "AUTO") -> List[float]:
        return self.query_floats(f"MEAS:VOLT:AC? {range_},DEF,{self.channel_list(channels)}")

    def measure_dc_current(self, channels: Channels, range_: str = "AUTO") -> List[float]:
        """Only on current channels (e.g. 121 and 122 on a DAQM901A)."""
        return self.query_floats(f"MEAS:CURR:DC? {range_},DEF,{self.channel_list(channels)}")

    def measure_resistance(self, channels: Channels, four_wire: bool = False,
                           range_: str = "AUTO") -> List[float]:
        """2 wire or 4 wire resistance in ohm. For 4 wire, channel N is paired
        with N+10 (20 ch card) or N+8 (16 ch card) automatically."""
        func = "FRES" if four_wire else "RES"
        return self.query_floats(f"MEAS:{func}? {range_},DEF,{self.channel_list(channels)}")

    def measure_thermistor(self, channels: Channels, kind: int = 5000,
                           unit: str = "C") -> List[float]:
        """Built in thermistor conversion. kind is 2252, 5000 or 10000 (ohm at
        25 degC, YSI 44000 curve). For other NTCs read resistance and use
        ntc_beta_celsius()."""
        if kind not in self.THERMISTOR_TYPES:
            raise ValueError(f"kind must be one of {self.THERMISTOR_TYPES}")
        cl = self.channel_list(channels)
        self.write(f"UNIT:TEMP {unit},{cl}")
        return self.query_floats(f"MEAS:TEMP? THER,{kind},{cl}")

    def measure_thermocouple(self, channels: Channels, tc_type: str = "K",
                             unit: str = "C") -> List[float]:
        tc_type = tc_type.upper()
        if tc_type not in self.THERMOCOUPLE_TYPES:
            raise ValueError(f"tc_type must be one of {self.THERMOCOUPLE_TYPES}")
        cl = self.channel_list(channels)
        self.write(f"UNIT:TEMP {unit},{cl}")
        return self.query_floats(f"MEAS:TEMP? TC,{tc_type},{cl}")

    # Scan lists (configure once, read many times, faster) ---------------
    def configure(self, function: str, channels: Channels, *args: str) -> None:
        """Generic CONFigure. Example: configure('VOLT:DC', [101,102], 'AUTO', 'DEF')."""
        extra = ",".join(args)
        sep = "," if extra else ""
        self.write(f"CONF:{function} {extra}{sep}{self.channel_list(channels)}")

    def set_scan(self, channels: Channels) -> None:
        self.write(f"ROUT:SCAN {self.channel_list(channels)}")

    def read_scan(self) -> List[float]:
        """Run the scan list once and return one value per channel."""
        return self.query_floats("READ?")

    def set_nplc(self, function: str, nplc: float, channels: Channels) -> None:
        """Integration time. Higher NPLC = less noise, slower. e.g. ('VOLT:DC', 10, 101)."""
        self.write(f"SENS:{function}:NPLC {nplc},{self.channel_list(channels)}")

    # Conversions ---------------------------------------------------------
    @staticmethod
    def ntc_beta_celsius(resistance_ohm: float, r25: float, beta: float,
                         t0_c: float = 25.0) -> float:
        """Beta equation: 1/T = 1/T0 + ln(R/R0)/B. Returns degC."""
        if resistance_ohm <= 0:
            raise ValueError("resistance must be positive")
        t0_k = t0_c + 273.15
        inv_t = 1.0 / t0_k + math.log(resistance_ohm / r25) / beta
        return 1.0 / inv_t - 273.15

    @staticmethod
    def steinhart_hart_celsius(resistance_ohm: float, a: float, b: float, c: float) -> float:
        """1/T = A + B ln(R) + C ln(R)^3. Coefficients from your NTC datasheet."""
        ln_r = math.log(resistance_ohm)
        return 1.0 / (a + b * ln_r + c * ln_r ** 3) - 273.15
