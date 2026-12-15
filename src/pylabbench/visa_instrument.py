"""
visa_instrument.py
Base class for every SCPI instrument in pylabbench.

It wraps PyVISA so each driver only has to know its own SCPI commands.
The same class works over USB, Ethernet (LAN) and GPIB. You only change
the VISA resource string.

    CONNECTION OPTIONS (pick ONE, comment out the others)
    ----------------------------------------------------
    USB (USBTMC):
        RESOURCE = "USB0::0x2A8D::0x1202::MY12345678::INSTR"
    Ethernet, VXI-11 (works everywhere, no port needed):
        RESOURCE = "TCPIP0::192.168.1.50::inst0::INSTR"
    Ethernet, HiSLIP (Keysight, faster than VXI-11):
        RESOURCE = "TCPIP0::192.168.1.50::hislip0::INSTR"
    Ethernet, raw socket (fastest, port 5025 on Keysight and Keithley):
        RESOURCE = "TCPIP0::192.168.1.50::5025::SOCKET"
    GPIB:
        RESOURCE = "GPIB0::5::INSTR"

Run `pylabbench-scan` to list the resource strings your PC can see.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional


class InstrumentError(RuntimeError):
    """Raised when an instrument reports an error or cannot be reached."""


class VisaInstrument:
    """Thin, dependable wrapper around a PyVISA resource.

    Args:
        resource: VISA resource string (see module docstring for examples).
        timeout_ms: I/O timeout in milliseconds.
        visa_library: "" uses the system VISA (Keysight IO Libraries or
            NI-VISA). "@py" uses the pure Python backend (pip install pyvisa-py).
        read_termination / write_termination: line endings. "\\n" suits
            almost every modern SCPI instrument.
        reset_on_connect: send *RST and *CLS right after connecting.
        resource_obj: optional already-open resource. Used by the unit tests
            to inject a fake instrument, so no hardware is needed.
    """

    #: Model strings this driver was written for. Shown by `describe()`.
    SUPPORTED_MODELS: tuple = ()

    def __init__(
        self,
        resource: str,
        *,
        timeout_ms: int = 5000,
        visa_library: str = "",
        read_termination: str = "\n",
        write_termination: str = "\n",
        reset_on_connect: bool = False,
        resource_obj: Any = None,
    ) -> None:
        self.resource = resource
        self.timeout_ms = timeout_ms
        self.visa_library = visa_library
        self.read_termination = read_termination
        self.write_termination = write_termination
        self.reset_on_connect = reset_on_connect
        self._rm = None
        self._inst = resource_obj

    # ------------------------------------------------------------------ #
    # Connection
    # ------------------------------------------------------------------ #
    def connect(self) -> "VisaInstrument":
        """Open the VISA session. Safe to call twice."""
        if self._inst is None:
            try:
                import pyvisa
            except ImportError as exc:  # pragma: no cover
                raise InstrumentError(
                    "pyvisa is not installed. Run: pip install pyvisa"
                ) from exc
            self._rm = pyvisa.ResourceManager(self.visa_library)
            try:
                self._inst = self._rm.open_resource(self.resource)
            except Exception as exc:
                raise InstrumentError(
                    f"Could not open '{self.resource}'. Check the cable, the IP "
                    f"address and that no other program holds the instrument. "
                    f"Run 'pylabbench-scan' to see visible resources. ({exc})"
                ) from exc

        self._inst.timeout = self.timeout_ms
        self._inst.read_termination = self.read_termination
        self._inst.write_termination = self.write_termination
        if self.reset_on_connect:
            self.reset()
        return self

    def close(self) -> None:
        """Close the session. Never raises."""
        try:
            if self._inst is not None:
                self._inst.close()
        except Exception:
            pass
        finally:
            self._inst = None
        try:
            if self._rm is not None:
                self._rm.close()
        except Exception:
            pass
        finally:
            self._rm = None

    def __enter__(self) -> "VisaInstrument":
        return self.connect()

    def __exit__(self, *exc) -> None:
        self.safe_shutdown()
        self.close()

    @property
    def connected(self) -> bool:
        return self._inst is not None

    def _require(self):
        if self._inst is None:
            raise InstrumentError(
                f"{type(self).__name__} is not connected. Call connect() first "
                f"or use a 'with' block."
            )
        return self._inst

    # ------------------------------------------------------------------ #
    # Raw I/O (use these for any command the driver does not wrap)
    # ------------------------------------------------------------------ #
    def write(self, command: str) -> None:
        self._require().write(command)

    def query(self, command: str) -> str:
        return self._require().query(command).strip()

    def query_float(self, command: str) -> float:
        return float(self.query(command))

    def query_floats(self, command: str) -> List[float]:
        text = self.query(command)
        return [float(x) for x in text.split(",") if x.strip()]

    # ------------------------------------------------------------------ #
    # IEEE 488.2 common commands
    # ------------------------------------------------------------------ #
    def identify(self) -> Dict[str, str]:
        """Return *IDN? split into manufacturer, model, serial, firmware."""
        parts = [p.strip() for p in self.query("*IDN?").split(",")]
        parts += [""] * (4 - len(parts))
        return dict(zip(("manufacturer", "model", "serial", "firmware"), parts[:4]))

    def reset(self) -> None:
        self.write("*RST")
        self.write("*CLS")
        self.wait()

    def clear_status(self) -> None:
        self.write("*CLS")

    def wait(self) -> None:
        """Block until all pending operations finish (*OPC?)."""
        self.query("*OPC?")

    def errors(self, max_reads: int = 20) -> List[str]:
        """Drain the instrument error queue. Empty list means no errors."""
        found: List[str] = []
        for _ in range(max_reads):
            reply = self.query("SYST:ERR?")
            code = reply.split(",", 1)[0].strip()
            if code in ("0", "+0"):
                break
            found.append(reply)
        return found

    def check_errors(self) -> None:
        """Raise InstrumentError if the error queue is not empty."""
        errs = self.errors()
        if errs:
            raise InstrumentError(f"{type(self).__name__}: " + " | ".join(errs))

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def safe_shutdown(self) -> None:
        """Put the instrument in a safe state. Drivers with outputs override."""

    @classmethod
    def describe(cls) -> str:
        models = ", ".join(cls.SUPPORTED_MODELS) or "generic SCPI"
        return f"{cls.__name__}: {models}"

    @staticmethod
    def channel_list(channels) -> str:
        """[101, 102] -> '(@101,102)'. Also accepts an int or '101:105'."""
        if isinstance(channels, (int, str)):
            channels = [channels]
        return "(@" + ",".join(str(c) for c in channels) + ")"

    @staticmethod
    def sleep(seconds: float) -> None:
        time.sleep(seconds)


class GenericScpi(VisaInstrument):
    """Use this for any SCPI instrument that has no dedicated driver yet."""
