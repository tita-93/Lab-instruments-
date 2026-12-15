"""All instruments together: chamber steps, PSU powers the DUT, DAQ reads a
reference thermistor that decides when the chamber is stable."""
# ---------------------------------------------------------------------------
# CONNECTIONS: for each instrument keep ONE line active
PSU = "USB0::0x2A8D::0x1102::MY12345678::INSTR"             # USB
# PSU = "TCPIP0::192.168.1.51::5025::SOCKET"                # Ethernet
DAQ = "USB0::0x2A8D::0x5101::MY12345678::INSTR"             # USB
# DAQ = "TCPIP0::192.168.1.52::5025::SOCKET"                # Ethernet
CHAMBER_IP = "192.168.1.60"                                 # Ethernet
# CHAMBER_COM = "COM5"                                      # USB adapter
# ---------------------------------------------------------------------------
from pylabbench import DAQ970A, E36300, BinderMB2

REF_CH = 101
with E36300(PSU) as psu, DAQ970A(DAQ) as daq, BinderMB2.ethernet(CHAMBER_IP) as ch:
    # with BinderMB2.usb(CHAMBER_COM) as ch:   <- use this instead for USB
    ch.set_mode("manual")
    for sp in (0, 25, 50):
        ch.set_temperature(sp)
        ch.wait_until_stable(sp, tolerance_c=0.5, hold_s=120,
                             reference=lambda: daq.measure_thermistor(REF_CH)[0])
        psu.apply(1, 5.0, 1.0)
        psu.output(1, True)
        psu.sleep(5)
        print(sp, "degC:", psu.measure(1), daq.measure_dc_voltage([105, 106]))
        psu.output(1, False)
