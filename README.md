# Subnet plan checker

A small free tool for small-business IT: paste the subnets from a router, firewall or DHCP scope list and see the real network and usable ranges, duplicates, and overlaps with the exact addresses where they collide. It also checks a proposed new subnet before you type it into the device.

**Live: https://dados924.github.io/subnetplan/**

No account, no build step, no network calls. One HTML file that runs entirely in the browser.

## Why this exists

VLAN and site plans go wrong quietly. Two subnets that look different on paper can cover the same addresses, a "10.0.20.0/24" can sit inside a "10.0.0.0/16" someone added last year, and a scope typed with host bits set silently belongs somewhere else. The device usually accepts all of it and the problem shows up weeks later as a printer that only answers on one floor.

This is the check before the typing: real ranges, and the exact address where two plans collide.

## What it does

- Reads one subnet per line: `10.0.20.0/24`, or with a name and VLAN: `10.0.20.0/24, Guest wifi, vlan 30`.
- Shows the network address, usable range, host count, broadcast address and scope (private, CGNAT, loopback, link-local, multicast, public) for each.
- Flags every overlap pair and says whether one subnet contains the other, sits inside it, or duplicates it, with the exact overlapping range.
- Warns when host bits are set and shows the network it is treated as.
- "Check a new subnet" says whether a proposed range is free, inside an existing range, or colliding, and with what.
- Downloads the table as CSV for a change record.
- Prints cleanly for a site survey pack.

Host counts: everything except a `/31` or `/32` excludes the network and broadcast address. A `/31` counts as 2 usable addresses and a `/32` as 1, per RFC 3021.

## Run it

Open `index.html` in a browser. That is the whole install. It works from disk, from a USB stick, or from any static host.

## Tests

`tests/qa.py` drives the page in a headless Chromium through Playwright and checks the parsing, the range maths, the overlap wording, the fit check, the CSV output, and that the page makes no network requests.

```
python -m pip install playwright && python -m playwright install chromium
python tests/qa.py
```

## Limits

- IPv4 only. No IPv6 yet.
- It checks the plan, not the device. It cannot see what is configured on a router or what is live on the network.
- Host counts are the addresses a subnet allows, not the addresses in use.

## License

Apache License 2.0. See [LICENSE](LICENSE).

Free tools by [M2SP](https://m2sp.ca/tools/) · remote-only IT support.
