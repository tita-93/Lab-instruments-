# Security policy

## Reporting a vulnerability

Please do not open a public issue for security problems.
Use **Security > Report a vulnerability** on this repository to send a private report.
You will get an answer as soon as possible, and a fix will be released before details are made public.

## How this tool handles your data

* Everything runs locally on your computer. The library only talks to the instruments you connect (USB, Ethernet, GPIB, serial). No accounts, no telemetry.
* Only connect to instruments on networks you trust: SCPI and Modbus have no built in authentication.
* Dependencies are checked weekly by Dependabot and the code is scanned by CodeQL.

## Supported versions

Only the latest release receives security fixes.
