"""Set a voltage on the E36312A, switch on, read back, switch off."""
# ---------------------------------------------------------------------------
# CONNECTION: keep ONE line active, comment out the others with #
RESOURCE = "USB0::0x2A8D::0x1102::MY12345678::INSTR"        # USB
# RESOURCE = "TCPIP0::192.168.1.51::inst0::INSTR"           # Ethernet (VXI-11)
# RESOURCE = "TCPIP0::192.168.1.51::hislip0::INSTR"         # Ethernet (HiSLIP)
# RESOURCE = "TCPIP0::192.168.1.51::5025::SOCKET"           # Ethernet (raw socket)
# ---------------------------------------------------------------------------
from pylabbench import E36300

with E36300(RESOURCE) as psu:          # outputs switch off automatically on exit
    print(psu.identify())
    psu.apply(channel=1, volts=5.0, amps=0.5)
    psu.output(1, True)
    psu.sleep(1)
    v, i = psu.measure(1)
    print(f"CH1: {v:.4f} V  {i*1000:.2f} mA")
    psu.check_errors()
