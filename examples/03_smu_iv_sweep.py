"""IV sweep with a B2910BL SMU (any B2900 model)."""
# ---------------------------------------------------------------------------
# CONNECTION: keep ONE line active, comment out the others with #
RESOURCE = "USB0::0x2A8D::0x9601::MY12345678::INSTR"        # USB
# RESOURCE = "TCPIP0::192.168.1.53::inst0::INSTR"           # Ethernet (VXI-11)
# RESOURCE = "TCPIP0::192.168.1.53::hislip0::INSTR"         # Ethernet (HiSLIP)
# RESOURCE = "TCPIP0::192.168.1.53::5025::SOCKET"           # Ethernet (raw socket)
# ---------------------------------------------------------------------------
from pylabbench import B2900

volts = [round(0.1 * k, 2) for k in range(0, 51)]   # 0 V to 5 V
with B2900(RESOURCE, channel=1) as smu:
    smu.set_nplc(1)
    for set_v, meas_v, meas_i in smu.iv_sweep(volts, current_limit=0.05):
        print(f"{set_v:5.2f} V  ->  {meas_v:8.5f} V  {meas_i*1e3:9.4f} mA")
