"""Step a BINDER chamber through setpoints and wait for stability at each one."""
from pylabbench import BinderMB2

# ---------------------------------------------------------------------------
# CONNECTION: keep ONE line active, comment out the others with #
chamber = BinderMB2.ethernet("192.168.1.60")                # Ethernet, RTU over TCP (port 10001)
# chamber = BinderMB2.modbus_tcp("192.168.1.60")            # Ethernet, Modbus TCP (port 502)
# chamber = BinderMB2.usb("COM5")                           # USB/RS422 adapter (Linux: /dev/ttyUSB0)
# ---------------------------------------------------------------------------

SETPOINTS_C = [5, 25, 40, 45]

with chamber:
    chamber.set_mode("manual")
    for sp in SETPOINTS_C:
        chamber.set_temperature(sp)
        print(f"Going to {sp} degC ...")
        ok = chamber.wait_until_stable(
            sp, tolerance_c=0.5, hold_s=300, poll_s=10,
            on_poll=lambda t, held: print(f"  {t:6.2f} degC, stable for {held:4.0f} s"),
        )
        print("  stable" if ok else "  TIMEOUT")
        # ... run your measurement here ...
    chamber.set_temperature(25)
