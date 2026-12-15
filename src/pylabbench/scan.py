"""
scan.py
The VISA interaction tool. Use it FIRST on a new bench.

    pylabbench-scan                     list every instrument and its *IDN?
    pylabbench-scan --shell RESOURCE    interactive SCPI terminal
    pylabbench-scan --query RESOURCE "MEAS:VOLT? (@1)"   one command
    pylabbench-scan --py                use the pure Python VISA backend

Also runs as: python -m pylabbench.scan

In the shell, a line ending in "?" is sent as a query and the answer is
printed. Anything else is written. Type "err" to read the error queue,
"exit" to leave.
"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional, Tuple


def _rm(py_backend: bool):
    try:
        import pyvisa
    except ImportError:
        sys.exit("pyvisa is not installed. Run: pip install pyvisa")
    try:
        return pyvisa.ResourceManager("@py" if py_backend else "")
    except Exception as exc:
        sys.exit(
            f"No VISA library found ({exc}).\n"
            "Install Keysight IO Libraries Suite or NI-VISA, or run with --py "
            "after: pip install pyvisa-py"
        )


def _open(rm, resource: str, timeout_ms: int):
    inst = rm.open_resource(resource)
    inst.timeout = timeout_ms
    inst.read_termination = "\n"
    inst.write_termination = "\n"
    return inst


def scan(py_backend: bool = False, timeout_ms: int = 2000) -> List[Tuple[str, str]]:
    rm = _rm(py_backend)
    found = []
    resources = rm.list_resources()
    if not resources:
        print("No VISA resources found.")
        print("  USB : check the cable and that the instrument shows up in Device Manager")
        print("  LAN : Ethernet instruments are often not auto listed. Try:")
        print("        pylabbench-scan --query TCPIP0::<ip>::inst0::INSTR *IDN?")
        return found
    print(f"{'RESOURCE':<55} IDENTITY")
    print("-" * 100)
    for res in resources:
        if res.startswith("ASRL"):
            idn = "(serial port, skipped. Not SCPI by default)"
        else:
            try:
                inst = _open(rm, res, timeout_ms)
                idn = inst.query("*IDN?").strip()
                inst.close()
            except Exception as exc:
                idn = f"(no answer: {type(exc).__name__})"
        print(f"{res:<55} {idn}")
        found.append((res, idn))
    return found


def query_once(resource: str, command: str, py_backend: bool = False,
               timeout_ms: int = 5000) -> Optional[str]:
    inst = _open(_rm(py_backend), resource, timeout_ms)
    try:
        if command.strip().endswith("?"):
            reply = inst.query(command).strip()
            print(reply)
            return reply
        inst.write(command)
        return None
    finally:
        inst.close()


def shell(resource: str, py_backend: bool = False, timeout_ms: int = 5000) -> None:
    inst = _open(_rm(py_backend), resource, timeout_ms)
    try:
        print("Connected:", inst.query("*IDN?").strip())
    except Exception as exc:
        print(f"Opened, but *IDN? failed: {exc}")
    print('Type SCPI commands. "?" at the end = query. "err" = error queue. "exit" = quit.')
    try:
        while True:
            try:
                line = input("scpi> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            if line.lower() in ("exit", "quit", "q"):
                break
            try:
                if line.lower() == "err":
                    while True:
                        e = inst.query("SYST:ERR?").strip()
                        print(e)
                        if e.split(",")[0] in ("0", "+0"):
                            break
                elif line.endswith("?"):
                    print(inst.query(line).strip())
                else:
                    inst.write(line)
            except Exception as exc:
                print(f"  error: {exc}")
    finally:
        inst.close()


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="pylabbench-scan", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--shell", metavar="RESOURCE", help="open an interactive SCPI terminal")
    p.add_argument("--query", nargs=2, metavar=("RESOURCE", "COMMAND"),
                   help="send one command (query if it ends with ?)")
    p.add_argument("--py", action="store_true", help="use pyvisa-py instead of system VISA")
    p.add_argument("--timeout", type=int, default=2000, help="timeout in ms (default 2000)")
    a = p.parse_args(argv)
    if a.shell:
        shell(a.shell, a.py, max(a.timeout, 5000))
    elif a.query:
        query_once(a.query[0], a.query[1], a.py, max(a.timeout, 5000))
    else:
        scan(a.py, a.timeout)


if __name__ == "__main__":
    main()
