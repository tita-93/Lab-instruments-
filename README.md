# pylabbench

Simple, readable Python drivers for common bench test instruments.
Control power supplies, SMUs, data loggers, battery simulators and climate chambers from one script, over **USB, Ethernet or GPIB**.

Built by a hardware V&V test engineer for real lab work: temperature sweeps, charger and battery testing, NTC accuracy checks and automated data logging.

[![tests](https://github.com/tita-93/Lab-instruments-/actions/workflows/tests.yml/badge.svg)](https://github.com/tita-93/Lab-instruments-/actions)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

## Supported instruments

| Driver class | Instrument type | Written for | Also compatible with | Protocol | USB | Ethernet | GPIB | Serial |
|---|---|---|---|---|:-:|:-:|:-:|:-:|
| `E36300` (alias `E36312A`) | Triple output DC power supply | Keysight E36312A | E36311A, E36313A | SCPI | ✅ | ✅ | option | |
| `DAQ970A` | Data acquisition / multiplexer | Keysight DAQ970A | DAQ973A, 34970A, 34972A | SCPI | ✅ | ✅ | ✅ (34970A) | |
| `B2900` (alias `B2910BL`) | Source/Measure Unit (SMU) | Keysight B2910BL | B2901A/B, B2902A/B, B2911A/B, B2912A/B, B2961A, B2962A | SCPI | ✅ | ✅ | ✅ | |
| `Keithley2281S` | Battery simulator + DC supply | Keithley 2281S-20-6 | 2280S-32-6, 2280S-60-3 (supply functions only) | SCPI | ✅ | ✅ | ✅ | |
| `BinderMB2` | Climate / temperature chamber | BINDER KMF with MB2 controller | BINDER MK, MKF with MB2 controller | Modbus | ✅ (adapter) | ✅ | | ✅ |
| `GenericScpi` | Any SCPI instrument | | Oscilloscopes, DMMs, loads, etc. | SCPI | ✅ | ✅ | ✅ | |

**Not sure your model works?** If it speaks SCPI, `GenericScpi` plus `write()` / `query()` will always work. Run `pylabbench-scan --shell <resource>` to try commands live.

> ⚠️ **Verify before first use**
> * **Keithley 2281S:** the battery simulator SCPI tree can differ between firmware versions. All command strings sit in one `Keithley2281S.SCPI` dictionary, so you can match them to your reference manual without touching any methods. Run `bs.check_errors()` after setup.
> * **BINDER:** register addresses and float word order are in `BinderRegisters`. Check them against the BINDER Modbus interface document for your chamber.

## Install

```bash
# Straight from GitHub
pip install git+https://github.com/tita-93/Lab-instruments-.git

# With serial support (BINDER over USB/RS422 adapter)
pip install "pylabbench[serial] @ git+https://github.com/tita-93/Lab-instruments-.git"

# No Keysight/NI VISA installed? Use the pure Python backend
pip install "pylabbench[py] @ git+https://github.com/tita-93/Lab-instruments-.git"
```

Or clone it to edit the drivers yourself:

```bash
git clone https://github.com/tita-93/Lab-instruments-.git
cd pylabbench
pip install -e ".[dev,serial]"
pytest          # runs without any hardware
```

**VISA library:** SCPI instruments need a VISA backend. Install one of:
* [Keysight IO Libraries Suite](https://www.keysight.com/find/iosuite) (recommended for Keysight gear)
* NI-VISA
* `pyvisa-py` (pure Python, use `visa_library="@py"` or `--py`)

Only install one of Keysight IO Libraries or NI-VISA if you can. Both together can fight over USB instruments.

## Step 1: find your instruments (the VISA interaction tool)

Every user should start here. It lists all connected instruments and their identity.

```bash
pylabbench-scan
```

```
RESOURCE                                                IDENTITY
USB0::0x2A8D::0x1102::MY12345678::INSTR                 Keysight Technologies,E36312A,MY12345678,1.0.4
USB0::0x2A8D::0x5101::MY87654321::INSTR                 Keysight Technologies,DAQ970A,MY87654321,A.03.02
```

Copy the resource string into your script. Other modes:

```bash
pylabbench-scan --shell USB0::0x2A8D::0x1102::MY12345678::INSTR     # interactive SCPI terminal
pylabbench-scan --query TCPIP0::192.168.1.51::inst0::INSTR "*IDN?"  # one command (good for LAN)
pylabbench-scan --py                                               # use pyvisa-py backend
```

In the shell: a command ending in `?` is a query, anything else is a write, `err` reads the error queue, `exit` quits.

> Ethernet instruments are often **not** auto listed. Use `--query` with the IP address shown on the instrument's front panel (Utility / I/O menu).

## Step 2: choose your connection

Every driver and example has a connection block at the top. **Keep one line active and comment out the rest with `#`:**

```python
# CONNECTION: keep ONE line active, comment out the others with #
RESOURCE = "USB0::0x2A8D::0x1102::MY12345678::INSTR"        # USB
# RESOURCE = "TCPIP0::192.168.1.51::inst0::INSTR"           # Ethernet (VXI-11)
# RESOURCE = "TCPIP0::192.168.1.51::hislip0::INSTR"         # Ethernet (HiSLIP, Keysight)
# RESOURCE = "TCPIP0::192.168.1.51::5025::SOCKET"           # Ethernet (raw socket, fastest)
# RESOURCE = "GPIB0::5::INSTR"                              # GPIB
```

| Connection | When to use | Notes |
|---|---|---|
| USB | One PC, instrument on the desk | Plug and play. Keithley 2281S: use the **rear** Type B port |
| Ethernet VXI-11 (`inst0`) | Default for LAN | Works on almost every LAN instrument |
| Ethernet HiSLIP | Keysight on LAN | Faster than VXI-11 |
| Ethernet socket (`5025`) | Fastest, long logging runs | Needs correct line endings (handled for you) |
| GPIB | Older instruments | Needs a GPIB adapter |

BINDER chambers use Modbus, so they pick the connection with a constructor:

```python
chamber = BinderMB2.ethernet("192.168.1.60")        # RTU over TCP, port 10001
# chamber = BinderMB2.modbus_tcp("192.168.1.60")    # Modbus TCP, port 502
# chamber = BinderMB2.usb("COM5")                   # USB / RS232 / RS422 adapter
```

## Quick start

```python
from pylabbench import E36300, DAQ970A, B2900, BinderMB2

with E36300("USB0::0x2A8D::0x1102::MY12345678::INSTR") as psu:
    psu.apply(1, volts=5.0, amps=0.5)
    psu.output(1, True)
    print(psu.measure(1))                       # (5.0012, 0.1234)
# leaving the "with" block switches outputs off and closes the connection

with DAQ970A("TCPIP0::192.168.1.52::5025::SOCKET") as daq:
    print(daq.measure_thermistor([101, 102], kind=5000))   # [24.98, 25.03] degC
    r = daq.measure_resistance(103)[0]
    print(DAQ970A.ntc_beta_celsius(r, r25=100_000, beta=4250))

with BinderMB2.ethernet("192.168.1.60") as chamber:
    chamber.set_mode("manual")
    chamber.set_temperature(40)
    chamber.wait_until_stable(40, tolerance_c=0.5, hold_s=300)
```

More in [`examples/`](examples):

| File | What it shows |
|---|---|
| `01_psu_basic.py` | Set, switch on, measure, check errors |
| `02_daq_temperature_log.py` | Thermistor and voltage logging to CSV |
| `03_smu_iv_sweep.py` | IV sweep with an SMU |
| `04_battery_simulator.py` | Keithley 2281S as a simulated Li-ion battery |
| `05_binder_temperature_sweep.py` | Chamber setpoint steps with stability wait |
| `06_full_bench.py` | Chamber + PSU + DAQ, stability judged by a DAQ reference sensor |

## API overview

**All SCPI drivers** (from `VisaInstrument`):
`connect()`, `close()`, `write(cmd)`, `query(cmd)`, `query_float(cmd)`, `query_floats(cmd)`, `identify()`, `reset()`, `wait()`, `errors()`, `check_errors()`, `safe_shutdown()`

| Driver | Main methods |
|---|---|
| `E36300` | `apply(ch, V, A)`, `set_voltage`, `set_current_limit`, `set_ovp`, `output(ch, on)`, `output_all`, `measure(ch)`, `measure_all()` |
| `DAQ970A` | `measure_dc_voltage`, `measure_ac_voltage`, `measure_dc_current`, `measure_resistance(four_wire=)`, `measure_thermistor`, `measure_thermocouple`, `configure`, `set_scan`, `read_scan`, `set_nplc`, `ntc_beta_celsius`, `steinhart_hart_celsius` |
| `B2900` | `source_voltage(V, current_limit)`, `source_current(A, voltage_limit)`, `set_level`, `output`, `measure()`, `in_compliance()`, `remote_sense`, `iv_sweep` |
| `Keithley2281S` | `set_function("POW"/"TEST"/"SIM")`, `psu_apply`, `psu_output`, `psu_measure`, `simulator_setup`, `simulator_set_voc`, `simulator_output`, `simulator_state()` |
| `BinderMB2` | `set_mode("manual"/"auto"/"basic"/"idle")`, `read_mode`, `set_temperature`, `read_temperature`, `read_setpoint`, `wait_until_stable(reference=...)` |

## Repository layout

```
pylabbench/
├── src/pylabbench/
│   ├── visa_instrument.py      base class for all SCPI instruments
│   ├── scan.py                 VISA interaction tool (pylabbench-scan)
│   ├── modbus.py               small Modbus master (RTU serial, RTU over TCP, Modbus TCP)
│   └── instruments/
│       ├── keysight_e36300.py
│       ├── keysight_daq970a.py
│       ├── keysight_b2900.py
│       ├── keithley_2281s.py
│       └── binder_mb2.py
├── examples/                   ready to run scripts
├── tests/                      run without hardware (fake instruments)
└── pyproject.toml
```

## Adding a new instrument

```python
from pylabbench import VisaInstrument

class MyLoad(VisaInstrument):
    SUPPORTED_MODELS = ("EL34143A",)

    def set_current(self, amps: float) -> None:
        self.write(f"CURR {amps}")

    def safe_shutdown(self) -> None:
        self.write("INP OFF")
```

That is all. Connection handling, error checking and `with` support come from the base class. Pull requests are welcome.

## Troubleshooting

| Problem | Fix |
|---|---|
| `No VISA library found` | Install Keysight IO Libraries Suite or NI-VISA, or use `--py` with `pyvisa-py` |
| USB instrument not listed | Check Device Manager. Try another cable (charge only cables do not work). Only one VISA vendor installed |
| Keithley 2281S has no USB ID | Use the rear Type B port, not the front Type A (flash drive only) |
| LAN instrument not listed | Normal. Use `--query TCPIP0::<ip>::inst0::INSTR "*IDN?"` |
| Timeout on long scans | `DAQ970A(resource, timeout_ms=60000)` |
| `-113 Undefined header` | The SCPI spelling differs on your model or firmware. Try it in `--shell`, then adjust |
| BINDER reads nonsense values | Swap `float_low_word_first` in `BinderRegisters`, then check the register addresses |
| Negative voltage reading | Probe polarity reversed. Swap wires or use `abs()` |

## Safety

These drivers switch real power and heat real chambers. Set current limits, OVP and chamber limits before running unattended. Every driver switches its outputs off when a `with` block exits, even after an error, but that is not a replacement for hardware protection.

## Security

* Runs fully on your computer: no accounts, no telemetry, nothing uploaded.
* Dependabot and CodeQL check the code and its libraries automatically.

Found a security problem? See [SECURITY.md](SECURITY.md).

## License

MIT. Free to use, change and share. Not affiliated with or endorsed by Keysight, Keithley/Tektronix or BINDER. Product names belong to their owners.

## Author

**[tita-93](https://github.com/tita-93)**, Hardware and System V&V Engineer.
Issues and ideas: [GitHub Issues](https://github.com/tita-93/Lab-instruments-/issues)
