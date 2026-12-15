"""
keithley_2281s.py
Keithley 2281S-20-6 precision DC supply and battery simulator.

Compatible models : 2281S-20-6 (all functions)
                    2280S-32-6, 2280S-60-3 (power supply functions only)

Three entry functions on the 2281S:
    POWER     : normal programmable DC supply
    TEST      : battery charge/discharge test and model building
    SIMULATOR : battery simulator (Voc and ESR follow a battery model)

    CONNECTION OPTIONS (pick ONE, comment out the others)
    RESOURCE = "USB0::0x05E6::0x2281::4412345::INSTR"        # USB (REAR Type B port)
    # RESOURCE = "TCPIP0::192.168.1.54::inst0::INSTR"        # Ethernet VXI-11
    # RESOURCE = "TCPIP0::192.168.1.54::5025::SOCKET"        # Ethernet socket
    # RESOURCE = "GPIB0::5::INSTR"                           # GPIB

USB tip: the front panel Type A port is only for flash drives. Use the
rear Type B port, and select USB as the remote interface in the menu.

VERIFY: the battery simulator SCPI tree differs between firmware versions.
The command strings live in the SCPI dict below so you can adjust them to
your manual (Reference Manual 077114601, section "SCPI command reference")
without touching the methods.

Example:
    from pylabbench import Keithley2281S
    with Keithley2281S(RESOURCE) as bs:
        bs.simulator_setup(model_index=1, soc_pct=50, current_limit=1.0)
        bs.simulator_output(True)
        print(bs.simulator_terminal_voltage())
"""
from __future__ import annotations

from typing import Dict, Tuple

from ..visa_instrument import VisaInstrument


class Keithley2281S(VisaInstrument):
    SUPPORTED_MODELS = ("2281S-20-6", "2280S-32-6 (PSU only)", "2280S-60-3 (PSU only)")

    # Edit these if your firmware uses different spellings.
    SCPI: Dict[str, str] = {
        "entry":            ":ENTR:FUNC {mode}",      # POW | TEST | SIM
        "entry?":           ":ENTR:FUNC?",
        # power supply function
        "ps_volt":          ":VOLT {v}",
        "ps_curr":          ":CURR {i}",
        "ps_out":           ":OUTP {state}",
        "ps_meas_v":        ":MEAS:VOLT?",
        "ps_meas_i":        ":MEAS:CURR?",
        # battery simulator function
        "sim_model":        ":BATT:MOD:RCL {n}",      # recall stored model 1..9
        "sim_method":       ":BATT:SIM:METH {m}",     # STAT | DYN
        "sim_soc":          ":BATT:SIM:SOC {pct}",
        "sim_voc":          ":BATT:SIM:VOC {v}",
        "sim_curr_lim":     ":BATT:SIM:CURR:LIM {i}",
        "sim_out":          ":BATT:OUTP {state}",
        "sim_tvolt?":       ":BATT:SIM:TVOL?",
        "sim_soc?":         ":BATT:SIM:SOC?",
        "sim_voc?":         ":BATT:SIM:VOC?",
        "sim_res?":         ":BATT:SIM:RES?",
    }

    # Entry function ------------------------------------------------------
    def set_function(self, mode: str) -> None:
        """mode: 'POW', 'TEST' or 'SIM'."""
        mode = mode.upper()[:4].rstrip()
        if mode not in ("POW", "TEST", "SIM"):
            raise ValueError("mode must be POW, TEST or SIM")
        self.write(self.SCPI["entry"].format(mode=mode))

    def function(self) -> str:
        return self.query(self.SCPI["entry?"])

    # Power supply --------------------------------------------------------
    def psu_apply(self, volts: float, amps: float) -> None:
        self.set_function("POW")
        self.write(self.SCPI["ps_volt"].format(v=volts))
        self.write(self.SCPI["ps_curr"].format(i=amps))

    def psu_output(self, on: bool) -> None:
        self.write(self.SCPI["ps_out"].format(state="ON" if on else "OFF"))

    def psu_measure(self) -> Tuple[float, float]:
        return (self.query_float(self.SCPI["ps_meas_v"]),
                self.query_float(self.SCPI["ps_meas_i"]))

    # Battery simulator ---------------------------------------------------
    def simulator_setup(self, model_index: int = 1, soc_pct: float = 50.0,
                        current_limit: float = 1.0, dynamic: bool = True) -> None:
        """Select a stored battery model and start state.
        dynamic=True : SoC and Voc change as charge flows (realistic)
        dynamic=False: SoC and Voc stay fixed (static)"""
        if not 0 <= soc_pct <= 100:
            raise ValueError("soc_pct must be 0..100")
        self.set_function("SIM")
        self.write(self.SCPI["sim_model"].format(n=model_index))
        self.write(self.SCPI["sim_method"].format(m="DYN" if dynamic else "STAT"))
        self.write(self.SCPI["sim_soc"].format(pct=soc_pct))
        self.write(self.SCPI["sim_curr_lim"].format(i=current_limit))

    def simulator_set_voc(self, volts: float) -> None:
        """Set open circuit voltage directly (SoC follows the model)."""
        self.write(self.SCPI["sim_voc"].format(v=volts))

    def simulator_output(self, on: bool) -> None:
        self.write(self.SCPI["sim_out"].format(state="ON" if on else "OFF"))

    def simulator_terminal_voltage(self) -> float:
        return self.query_float(self.SCPI["sim_tvolt?"])

    def simulator_state(self) -> Dict[str, float]:
        return {
            "terminal_v": self.query_float(self.SCPI["sim_tvolt?"]),
            "voc_v": self.query_float(self.SCPI["sim_voc?"]),
            "soc_pct": self.query_float(self.SCPI["sim_soc?"]),
            "esr_ohm": self.query_float(self.SCPI["sim_res?"]),
        }

    # Safety --------------------------------------------------------------
    def safe_shutdown(self) -> None:
        for key in ("sim_out", "ps_out"):
            try:
                self.write(self.SCPI[key].format(state="OFF"))
            except Exception:
                pass
