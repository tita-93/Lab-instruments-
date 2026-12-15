"""Log thermistor temperatures and voltages from a DAQ970A to CSV."""
# ---------------------------------------------------------------------------
# CONNECTION: keep ONE line active, comment out the others with #
RESOURCE = "USB0::0x2A8D::0x5101::MY12345678::INSTR"        # USB
# RESOURCE = "TCPIP0::192.168.1.52::inst0::INSTR"           # Ethernet (VXI-11)
# RESOURCE = "TCPIP0::192.168.1.52::5025::SOCKET"           # Ethernet (raw socket)
# ---------------------------------------------------------------------------
import csv
import time

from pylabbench import DAQ970A

THERMISTOR_CHANNELS = [101, 102]   # 5 kohm thermistors
VOLTAGE_CHANNELS = [105, 106]
SAMPLES, INTERVAL_S = 10, 2.0

with DAQ970A(RESOURCE) as daq, open("daq_log.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["t_s"] + [f"T{c}_C" for c in THERMISTOR_CHANNELS] + [f"V{c}" for c in VOLTAGE_CHANNELS])
    t0 = time.monotonic()
    for _ in range(SAMPLES):
        temps = daq.measure_thermistor(THERMISTOR_CHANNELS, kind=5000)
        volts = [abs(v) for v in daq.measure_dc_voltage(VOLTAGE_CHANNELS)]
        row = [round(time.monotonic() - t0, 2)] + temps + volts
        w.writerow(row)
        print(row)
        time.sleep(INTERVAL_S)
