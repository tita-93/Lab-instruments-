"""pylabbench: simple Python drivers for bench test instruments."""
from .instruments import B2900, BinderMB2, BinderRegisters, DAQ970A, E36300, Keithley2281S
from .visa_instrument import GenericScpi, InstrumentError, VisaInstrument

# Friendly aliases for the exact model names people search for
E36312A = E36300
B2910BL = B2900

__version__ = "0.1.0"

__all__ = [
    "B2900", "B2910BL", "BinderMB2", "BinderRegisters", "DAQ970A", "E36300",
    "E36312A", "GenericScpi", "InstrumentError", "Keithley2281S", "VisaInstrument",
]
