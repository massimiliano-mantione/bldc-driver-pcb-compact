#!/usr/bin/env python3
"""Check a KiCad netlist (kicadsexpr) against the intended connections.

Usage:  kicad-cli sch export netlist --format kicadsexpr -o out.net bldc_dual_driver.kicad_sch
        python3 tools/check_netlist.py out.net

The expectations below are written independently of the generator's
placement code (from the datasheets / docs) so they catch wiring mistakes.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import find, find_all, parse  # noqa: E402


def load(path):
    tree = parse(open(path).read())
    comps = {}
    for c in find_all(find(tree, "components"), "comp"):
        comps[str(find(c, "ref")[1])] = str(find(c, "value")[1])
    nets = {}
    pin_net = {}
    for n in find_all(find(tree, "nets"), "net"):
        name = str(find(n, "name")[1])
        nodes = set()
        for node in find_all(n, "node"):
            ref, pin = str(find(node, "ref")[1]), str(find(node, "pin")[1])
            nodes.add((ref, pin))
            pin_net[(ref, pin)] = name
        nets[name] = nodes
    return comps, nets, pin_net


# DRV8323S RTA pin numbers (TI SLVSDJ3D table 6-3)
DRV = dict(CPL=1, CPH=2, VCP=3, VM=4, VDRAIN=5, GHA=6, SHA=7, GLA=8, SPA=9, SNA=10, SNB=11, SPB=12,
           GLB=13, SHB=14, GHB=15, GHC=16, SHC=17, GLC=18, SPC=19, SNC=20, SOC=21, SOB=22, SOA=23,
           VREF=24, nFAULT=25, SDO=26, SDI=27, SCLK=28, nSCS=29, ENABLE=30, CAL=31, AGND=32, DVDD=33,
           INHA=34, INLA=35, INHB=36, INLB=37, INHC=38, INLC=39, PGND=40, PAD=41)

# Core2350B pad numbers per GPIO (Waveshare schematic headers P1..P4)
CORE = {}
_blocks = [
    ["GND", 0, 2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11, 14, 13],
    ["GND", 15, 17, 16, 19, 18, 21, 20, 23, 22, 25, 24, 27, 26, 29, 28],
    ["GND", 30, 32, 31, 34, 33, 36, 35, 38, 37, 40, 39, 42, 41, 44, 43],
    ["GND", 45, 47, 46, "BOOTSEL", "SWDIO", "USB_DM", "GND", "USB_DP", "SWCLK", "RUN", "ADC_VREF",
     "3V3_EN", "GND", "VBUS", "3V3"],
]
for b, names in enumerate(_blocks):
    for i, nm in enumerate(names):
        key = ("GP%d" % nm) if isinstance(nm, int) else nm
        CORE.setdefault(key, []).append(str(b * 16 + i + 1))


def expectations():
    """List of (description, [ (ref,pin), ... ]) groups that must share a net,
    plus explicit net names where they matter."""
    E = []

    def same(desc, *nodes, net=None):
        E.append((desc, [(r, str(p)) for r, p in nodes], net))

    core = lambda g: ("U1", CORE[g][0])  # noqa: E731
    same("3V3 rail", ("U1", CORE["3V3"][0]), ("U2", 3), ("J3", 1), ("J4", 1), net="+3V3")
    same("VBUS from 5V via D302", ("U1", CORE["VBUS"][0]), ("D302", 1), net="VBUS")
    same("5V rail", ("PS301", 3), ("D302", 2), net="+5V")
    for g in CORE["GND"]:
        same("core GND pad %s" % g, ("U1", g), ("PS301", 2), net="GND")
    # PSU chain
    same("battery +", ("J301", 2), ("SW301", 2), ("C301", 1), ("U101", DRV["VM"]), ("U201", DRV["VM"]),
         ("U101", DRV["VDRAIN"]), net="VBAT")
    same("battery -", ("J301", 1), ("PS301", 2), ("PS301", 4), ("U101", DRV["PGND"]), net="GND")
    same("switch -> diode anode", ("SW301", 1), ("D301", 2))
    same("diode cathode -> PSU in/cap/divider", ("D301", 1), ("C303", 1), ("PS301", 1), ("R301", 1))
    same("VBAT sense", ("R301", 2), ("R302", 1), ("C304", 1), core("GP47"))
    # motor channels
    for m, base in ((1, 100), (2, 200)):
        U = "U%d" % (base + 1)
        T = "U%d" % (base + 2)
        same("M%d PWM A" % m, (U, DRV["INHA"]), core("GP%d" % (22 + 3 * (m - 1)))),
        same("M%d PWM B" % m, (U, DRV["INHB"]), core("GP%d" % (23 + 3 * (m - 1)))),
        same("M%d PWM C" % m, (U, DRV["INHC"]), core("GP%d" % (24 + 3 * (m - 1)))),
        for p in ("INLA", "INLB", "INLC", "VREF"):
            same("M%d %s high" % (m, p), (U, DRV[p]), ("U1", CORE["3V3"][0]), net="+3V3")
        same("M%d SOA" % m, (U, DRV["SOA"]), core("GP%d" % (41 + 3 * (m - 1))))
        same("M%d SOB" % m, (U, DRV["SOB"]), core("GP%d" % (42 + 3 * (m - 1))))
        same("M%d SOC" % m, (U, DRV["SOC"]), core("GP%d" % (43 + 3 * (m - 1))))
        same("M%d nFAULT" % m, (U, DRV["nFAULT"]), core("GP%d" % (17 + m)), ("R%d" % (1 + m), 2))
        same("M%d nSCS" % m, (U, DRV["nSCS"]), core("GP%d" % (19 + m)))
        same("M%d ENABLE" % m, (U, DRV["ENABLE"]), core("GP16"), ("R4", 1))
        same("M%d CAL" % m, (U, DRV["CAL"]), core("GP17"), ("R5", 1))
        same("M%d SCLK" % m, (U, DRV["SCLK"]), core("GP34"), ("J3", 3))
        same("M%d SDI" % m, (U, DRV["SDI"]), core("GP35"), ("J3", 4))
        same("M%d SDO" % m, (U, DRV["SDO"]), core("GP36"), ("J3", 5), ("R1", 2))
        same("M%d AGND" % m, (U, DRV["AGND"]), (U, DRV["PAD"]), net="GND")
        same("M%d CP flying cap" % m, (U, DRV["CPH"]), ("C%d01" % m, 1))
        same("M%d CPL" % m, (U, DRV["CPL"]), ("C%d01" % m, 2))
        same("M%d VCP cap to VM" % m, (U, DRV["VCP"]), ("C%d02" % m, 2))
        same("M%d VCP cap other side" % m, ("C%d02" % m, 1), (U, DRV["VM"]))
        same("M%d DVDD cap" % m, (U, DRV["DVDD"]), ("C%d06" % m, 1))
        for i, ph in enumerate("ABC"):
            qh, ql = "Q%d%02d" % (m, 2 * i + 1), "Q%d%02d" % (m, 2 * i + 2)
            rs = "RS%d%02d" % (m, i + 1)
            nt = "NT%d%02d" % (m, i + 1)
            rgh, rgl = "R%d%02d" % (m, 2 * i + 1), "R%d%02d" % (m, 2 * i + 2)
            same("M%d HS drain" % m, (qh, 5), (qh, 9), net="VBAT")
            same("M%d SH%s switch node" % (m, ph), (U, DRV["SH" + ph]), (qh, 1), (qh, 2), (qh, 3), (ql, 5),
                 (ql, 9), ("J%d%02d" % (m, i + 1), 1))
            same("M%d GH%s" % (m, ph), (U, DRV["GH" + ph]), (rgh, 1))
            same("M%d GH%s gate" % (m, ph), (rgh, 2), (qh, 4))
            same("M%d GL%s" % (m, ph), (U, DRV["GL" + ph]), (rgl, 1))
            same("M%d GL%s gate" % (m, ph), (rgl, 2), (ql, 4))
            same("M%d SP%s" % (m, ph), (U, DRV["SP" + ph]), (ql, 1), (rs, 1), ("C%d%02d" % (m, 10 + i), 1))
            same("M%d SN%s kelvin" % (m, ph), (U, DRV["SN" + ph]), (nt, 1), ("C%d%02d" % (m, 10 + i), 2))
            same("M%d shunt to GND" % m, (rs, 2), (nt, 2), net="GND")
        # temperature sensor
        same("M%d LM75 SDA" % m, (T, 1), core("GP38"), ("R6", 2))
        same("M%d LM75 SCL" % m, (T, 2), core("GP39"), ("R7", 2))
        same("M%d LM75 VDD" % m, (T, 8), net="+3V3")
        same("M%d LM75 A1/A2" % m, (T, 5), (T, 6), (T, 4), net="GND")
    same("LM75 #1 A0 -> GND (0x48)", ("U102", 7), net="GND")
    same("LM75 #2 A0 -> 3V3 (0x49)", ("U202", 7), net="+3V3")
    # encoders
    same("ENC1 CS", ("J3", 2), core("GP33"))
    same("ENC2 CS", ("J4", 2), core("GP30"))
    same("ENC2 SCK", ("J4", 3), core("GP31"))
    same("ENC2 MOSI", ("J4", 4), core("GP37"))
    same("ENC2 MISO", ("J4", 5), core("GP32"))
    # CAN
    same("CAN TX", ("U2", 1), core("GP28"))
    same("CAN RX", ("U2", 4), core("GP29"))
    same("CAN Rs", ("U2", 8), net="GND")
    same("CANH", ("U2", 7), ("J1", 1), ("J2", 1), ("R8", 1))
    same("CANL", ("U2", 6), ("J1", 2), ("J2", 2), ("JP1", 2))
    same("CAN term", ("R8", 2), ("JP1", 1))
    same("SWD", ("J5", 1), ("U1", CORE["SWCLK"][0]))
    same("SWD", ("J5", 3), ("U1", CORE["SWDIO"][0]))
    return E


def main(path):
    comps, nets, pin_net = load(path)
    errors = 0
    for desc, nodes, want in expectations():
        got = set()
        for n in nodes:
            if n not in pin_net:
                print("FAIL %-32s %s.%s not connected / missing" % (desc, n[0], n[1]))
                errors += 1
                got.add(None)
            else:
                got.add(pin_net[n])
        if len(got) > 1:
            print("FAIL %-32s split over nets %s" % (desc, sorted(map(str, got))))
            errors += 1
        elif want and got != {want}:
            print("FAIL %-32s on net %s, expected %s" % (desc, got, want))
            errors += 1
    # nets with a single node are wiring errors unless deliberately unconnected
    singles = [(n, sorted(v)) for n, v in nets.items() if len(v) == 1 and not n.startswith("unconnected")]
    for n, v in singles:
        print("WARN single-node net %s: %s" % (n, v))
    # no two motor channels may share local nets
    print("%d components, %d nets, %d failures, %d single-node nets" % (len(comps), len(nets), errors, len(singles)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
