"""Use the Keithley 2281S as a simulated Li-ion battery."""
# ---------------------------------------------------------------------------
# CONNECTION: keep ONE line active, comment out the others with #
RESOURCE = "USB0::0x05E6::0x2281::4412345::INSTR"           # USB (rear Type B port)
# RESOURCE = "TCPIP0::192.168.1.54::inst0::INSTR"           # Ethernet (VXI-11)
# RESOURCE = "TCPIP0::192.168.1.54::5025::SOCKET"           # Ethernet (raw socket)
# ---------------------------------------------------------------------------
from pylabbench import Keithley2281S

with Keithley2281S(RESOURCE) as bs:
    bs.simulator_setup(model_index=1, soc_pct=50, current_limit=1.0, dynamic=True)
    bs.simulator_output(True)
    for _ in range(5):
        print(bs.simulator_state())
        bs.sleep(1)
    bs.check_errors()   # tells you if a SCPI string needs adjusting for your firmware
