"""Hardware free tests. A FakeResource records what each driver sends."""
import struct

import pytest

from pylabbench import B2900, DAQ970A, E36300, BinderMB2, Keithley2281S
from pylabbench.modbus import _ModbusBase, crc16


class FakeResource:
    def __init__(self, replies=None):
        self.sent = []
        self.replies = replies or {}
        self.timeout = None
        self.read_termination = self.write_termination = None

    def write(self, cmd):
        self.sent.append(cmd)

    def query(self, cmd):
        self.sent.append(cmd)
        for key, val in self.replies.items():
            if cmd.startswith(key):
                return val
        return "0"

    def close(self):
        pass


def make(cls, replies=None, **kw):
    fake = FakeResource(replies)
    return cls("FAKE::INSTR", resource_obj=fake, **kw).connect(), fake


def test_identify():
    inst, _ = make(E36300, {"*IDN?": "Keysight Technologies,E36312A,MY123,1.0.4"})
    assert inst.identify()["model"] == "E36312A"


def test_e36300_commands():
    psu, fake = make(E36300, {"MEAS:VOLT?": "5.001", "MEAS:CURR?": "0.25"})
    psu.apply(1, 5.0, 0.5)
    psu.output(1, True)
    assert psu.measure(1) == (5.001, 0.25)
    assert fake.sent[:3] == ["VOLT 5.0,(@1)", "CURR 0.5,(@1)", "OUTP ON,(@1)"]
    with pytest.raises(ValueError):
        psu.set_voltage(4, 1.0)


def test_daq_lists_and_ntc():
    daq, fake = make(DAQ970A, {"MEAS:VOLT:DC?": "+1.0E+00,+2.0E+00"})
    assert daq.measure_dc_voltage([101, 102]) == [1.0, 2.0]
    assert fake.sent[-1] == "MEAS:VOLT:DC? AUTO,DEF,(@101,102)"
    assert DAQ970A.ntc_beta_celsius(10_000, r25=10_000, beta=3435) == pytest.approx(25.0)
    assert DAQ970A.ntc_beta_celsius(5_000, r25=10_000, beta=3435) > 25.0


def test_b2900_channel_two():
    smu, fake = make(B2900, channel=2)
    smu.source_voltage(3.7, current_limit=0.1)
    assert fake.sent == [":SOUR2:FUNC:MODE VOLT", ":SOUR2:VOLT 3.7", ":SENS2:CURR:PROT 0.1"]


def test_2281s_rejects_bad_soc():
    bs, _ = make(Keithley2281S)
    with pytest.raises(ValueError):
        bs.simulator_setup(soc_pct=150)


def test_crc16_known_vector():
    # Classic example frame: read 10 holding registers from unit 1 at 0
    assert crc16(bytes.fromhex("01030000000A")) == bytes.fromhex("C5CD")


class FakeBus(_ModbusBase):
    def __init__(self):
        super().__init__(1)
        self.regs = {0x1A22: 0x0400}

    def read_holding(self, address, count=1, function=0x03):
        return [self.regs.get(address + i, 0) for i in range(count)]

    def write_single(self, address, value):
        self.regs[address] = value

    def write_multiple(self, address, values):
        for i, v in enumerate(values):
            self.regs[address + i] = v


def test_binder_float_roundtrip_and_mode():
    ch = BinderMB2(FakeBus())
    ch.set_temperature(42.5)
    assert ch.read_setpoint() == 42.5
    ch.set_mode("manual")
    assert ch.read_mode() == "manual"
    hi, lo = struct.unpack(">HH", struct.pack(">f", 42.5))
    assert ch.bus.regs[ch.reg.temp_setpoint] == lo  # low word first
