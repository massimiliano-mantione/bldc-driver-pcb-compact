#!/usr/bin/env python3
"""Generate the symbol library, footprints, library tables and the demo sheet
from tools/boards.py.  Standard library only; the demo PCB is tools/gen_demo_pcb.py."""
import json
import uuid
from pathlib import Path

from boards import BOARDS, SOCKET_H

ROOT = Path(__file__).resolve().parent.parent
LIB = "parts_library"
PRETTY = ROOT / "lib" / (LIB + ".pretty")
# Also resolves from sibling projects (single-driver, bldc-dual-driver)
MODELS = "${KIPRJMOD}/../parts-library/lib/%s.3dshapes/" % LIB
NS = uuid.UUID("5d0e6a53-3c0e-4c5b-9a51-0c3f0a7b1d10")
uid = lambda s: str(uuid.uuid5(NS, s))
n = lambda v: ("%.4f" % v).rstrip("0").rstrip(".") if round(v, 4) else "0"


# --- footprints -------------------------------------------------------------
def text(kind, s, x, y, rot, layer, size=1.0, just=""):
    j = " (justify %s)" % just if just else ""
    return '  (%s "%s" (at %s %s %s) (layer "%s") (effects (font (size %s %s) (thickness %s))%s))' % (
        kind, s, n(x), n(y), n(rot), layer, n(size), n(size), n(size * .15), j)


def rect(b, layer, w):
    return '  (fp_rect (start %s %s) (end %s %s) (stroke (width %s) (type solid)) (fill no) (layer "%s"))' % (
        *map(n, b), n(w), layer)


def pin_groups(pads):
    """Rectangles around runs of adjacent pads (for the courtyard)."""
    left, out = [(x, y) for _, x, y in pads], []
    while left:
        run = [left.pop(0)]
        horizontal = None
        for q in list(left):
            dx, dy = abs(q[0] - run[-1][0]), abs(q[1] - run[-1][1])
            if abs(dx + dy - 2.54) < .01 and (horizontal is None or horizontal == (dx > dy)):
                horizontal = dx > dy
                run.append(q)
                left.remove(q)
            else:
                break
        out.append(run)
    m = 1.1     # 0.25 mm around the 1.7 mm pads
    return [(min(p[0] for p in r) - m, min(p[1] for p in r) - m, max(p[0] for p in r) + m, max(p[1] for p in r) + m)
            for r in out]


def footprint(name, d):
    x0, y0, x1, y1 = d["outline"]
    top = min(y0, d.get("usb", (0, y0))[1])
    o = ['(footprint "%s"' % name,
         '  (version 20260206) (generator "parts_library_gen") (generator_version "10.0") (layer "F.Cu")',
         '  (descr "%s. Origin at the centre of the pin array. Courtyard covers only the pins: with sockets the board stands %s mm high and low parts fit under it") (tags "%s")'
         % (d["descr"], n(d.get("standoff", SOCKET_H)), d["keys"]),
         '  (property "Reference" "REF**" (at 0 %s 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))' % n(top - 1.2),
         '  (property "Value" "%s" (at 0 %s 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))' % (name, n(y1 + 1.4)),
         "  (attr through_hole)",
         rect((x0, y0, x1, y1), "F.Fab", .1), rect((x0 - .12, y0 - .12, x1 + .12, y1 + .12), "F.SilkS", .12)]
    if "usb" in d:
        o += [rect(d["usb"], "F.Fab", .1), text("fp_text user", "USB", 0, (d["usb"][1] + d["usb"][3]) / 2, 0, "F.Fab", .8)]
    for x, y, dia in d.get("holes", []):
        o.append('  (fp_circle (center %s %s) (end %s %s) (stroke (width 0.1) (type solid)) (fill no) (layer "F.Fab"))'
                 % (n(x), n(y), n(x + dia / 2), n(y)))
    o += [rect(b, "F.CrtYd", .05) for b in pin_groups(d["pads"])]
    o.append(text("fp_text user", "${REFERENCE}", 0, (y0 + y1) / 2, 0, "F.Fab"))
    # pin 1 triangle outside the outline
    _, px, py = d["pads"][0]
    tri = [(x0 - .4, py), (x0 - 1.1, py - .45), (x0 - 1.1, py + .45)] if px - x0 < 2.5 and len({p[2] for p in d["pads"]}) > 1 \
        else [(px, y1 + .4), (px - .45, y1 + 1.1), (px + .45, y1 + 1.1)]
    if "mark" in d:           # beside pin 1, pointing at it
        mx, my, way = d["mark"]
        tri = [(mx, my), (mx + .7 * way, my - .45), (mx + .7 * way, my + .45)]
    o.append("  (fp_poly (pts %s) (stroke (width 0.1) (type solid)) (fill yes) (layer \"F.SilkS\"))"
             % " ".join("(xy %s %s)" % (n(a), n(b)) for a, b in tri))
    # signal names next to the pads, inside the board outline
    byn = {}
    for num, x, y in d["pads"]:
        byn.setdefault(num, []).append((x, y))
    ys = [y for _, _, y in d["pads"]]
    bottom_row = len([y for y in ys if y == max(ys)]) > 2
    for num, (x, y, rot, just) in d.get("labels", {}).items():
        o.append(text("fp_text user", d["pins"][num][0], x, y, rot, "F.SilkS", .8, just))
    for num, pts in ({} if "labels" in d else byn).items():
        x, y = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        label = d["pins"][num][0]
        if len(set(ys)) == 1:
            o.append(text("fp_text user", label, x, y - 1.2, 90, "F.SilkS", .8, "left"))
        elif bottom_row and abs(y - max(ys)) < .01:       # third edge: outside, or the corner labels collide
            if abs(x) < max(p[1] for p in d["pads"]) - .1:
                o.append(text("fp_text user", label, x, y1 + .5, 90, "F.SilkS", .8, "right"))
            else:
                o.append(text("fp_text user", label, x0 - .5 if x < 0 else x1 + .5, y, 0, "F.SilkS", .8, "right" if x < 0 else "left"))
        else:
            o.append(text("fp_text user", label, x + (1.2 if x < 0 else -1.2), y, 0, "F.SilkS", .8, "left" if x < 0 else "right"))
    first = True
    for num, x, y in d["pads"]:
        o.append('  (pad "%s" thru_hole %s (at %s %s) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask") (remove_unused_layers no))'
                 % (num, "rect" if first else "circle", n(x), n(y)))
        first = False
    for suffix, hide in (("_Socket", ""), ("", " (hide yes)")):
        o.append('  (model "%s%s%s.step"%s (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))' % (MODELS, name, suffix, hide))
    return "\n".join(o + [")", ""])


# --- symbols ----------------------------------------------------------------
def layout(d):
    """[(number, x, y, rot)], half width, half height.  Pins on a 2.54 mm grid."""
    sides = [[p for i, g in enumerate(s) for p in ([None] if i else []) + g] for s in d["groups"]]
    rows = max(map(len, sides))
    half = d["half_w"]
    top = (rows - 1) // 2 * 2.54
    pins = [(p, sx * (half + 2.54), top - i * 2.54, rot) for s, sx, rot in ((sides[0], -1, 0), (sides[1], 1, 180))
            for i, p in enumerate(s) if p]
    return pins, half, top + 2.54, top - rows * 2.54


def symbol(name, d, prefix=""):
    pins, half, ytop, ybot = layout(d)
    eff = "(effects (font (size 1.27 1.27))%s)"
    s = d["symbol"]
    o = ['(symbol "%s%s" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes) (duplicate_pin_numbers_are_jumpers no)' % (prefix, s)]
    for k, v, y in (("Reference", d["ref"], ytop + 1.27), ("Value", d["value"], ybot - 1.27)):
        o.append('  (property "%s" "%s" (at %s %s 0) %s)' % (k, v, n(-half), n(y), eff % " (justify left)"))
    for k, v in (("Footprint", LIB + ":" + name), ("Datasheet", d["datasheet"]), ("Description", d["descr"]), ("ki_keywords", d["keys"])):
        o.append('  (property "%s" "%s" (at 0 0 0) (hide yes) %s)' % (k, v, eff % ""))
    o.append('  (symbol "%s_0_1" (rectangle (start %s %s) (end %s %s) (stroke (width 0.254) (type default)) (fill (type background))))'
             % (s, n(-half), n(ytop), n(half), n(ybot)))
    o.append('  (symbol "%s_1_1"' % s)
    for num, x, y, rot in pins:
        nm, ty = d["pins"][num]
        o.append('    (pin %s line (at %s %s %d) (length 2.54) (name "%s" %s) (number "%s" %s))' % (ty, n(x), n(y), rot, nm, eff % "", num, eff % ""))
    return "\n".join(o + ["  )", "  (embedded_fonts no)", ")"])


# --- demo schematic: one of each, every pin marked not connected ------------
def schematic():
    root = uid("root")
    o = ['(kicad_sch (version 20260306) (generator "eeschema") (generator_version "10.0") (uuid "%s") (paper "A3")' % root,
         '(title_block (title "Parts library - one of each board") (comment 1 "Generated by tools/gen_library.py"))',
         "(lib_symbols"] + [symbol(k, d, LIB + ":") for k, d in BOARDS.items()] + [")"]
    at = [(63.5, 76.2), (147.32, 76.2), (231.14, 76.2), (63.5, 200.66), (147.32, 200.66), (231.14, 200.66), (314.96, 76.2), (314.96, 200.66)]
    count = {}
    for (name, d), (X, Y) in zip(BOARDS.items(), at):
        count[d["ref"]] = count.get(d["ref"], 0) + 1
        ref, pins, half, ytop, ybot = d["ref"] + str(count[d["ref"]]), *layout(d)
        o.append('(symbol (lib_id "%s:%s") (at %s %s 0) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid "%s")'
                 % (LIB, d["symbol"], n(X), n(Y), uid(name)))
        for k, v, y, hide in (("Reference", ref, Y - ytop - 1.27, ""), ("Value", d["value"], Y - ybot + 1.27, ""),
                              ("Footprint", LIB + ":" + name, Y, " (hide yes)"), ("Datasheet", d["datasheet"], Y, " (hide yes)"),
                              ("Description", d["descr"], Y, " (hide yes)")):
            o.append('  (property "%s" "%s" (at %s %s 0)%s (effects (font (size 1.27 1.27)) (justify left)))' % (k, v, n(X - half), n(y), hide))
        o += ['  (pin "%s" (uuid "%s"))' % (p[0], uid(name + p[0])) for p in pins]
        o.append('  (instances (project "parts-library" (path "/%s" (reference "%s") (unit 1)))))' % (root, ref))
        o += ['(no_connect (at %s %s) (uuid "%s"))' % (n(X + x), n(Y - y), uid(name + "nc" + num)) for num, x, y, _ in pins]
    return "\n".join(o + ['(sheet_instances (path "/" (page "1")))', "(embedded_fonts no)", ")", ""])


def main():
    PRETTY.mkdir(parents=True, exist_ok=True)
    for name, d in BOARDS.items():
        assert {p[0] for p in d["pads"]} == set(d["pins"]) == {p for s in d["groups"] for g in s for p in g}, name
        (PRETTY / (name + ".kicad_mod")).write_text(footprint(name, d))
    (ROOT / "lib" / (LIB + ".kicad_sym")).write_text(
        '(kicad_symbol_lib (version 20251024) (generator "parts_library_gen") (generator_version "10.0")\n'
        + "\n".join(symbol(k, d) for k, d in BOARDS.items()) + "\n)\n")
    for f, tag, uri in (("fp-lib-table", "fp_lib_table", ".pretty"), ("sym-lib-table", "sym_lib_table", ".kicad_sym")):
        (ROOT / f).write_text('(%s\n\t(version 7)\n\t(lib (name "%s") (type "KiCad") (uri "${KIPRJMOD}/lib/%s%s") (options "") (descr "Plug-in module boards"))\n)\n'
                              % (tag, LIB, LIB, uri))
    (ROOT / "parts-library.kicad_sch").write_text(schematic())
    pro = ROOT / "parts-library.kicad_pro"
    if not pro.exists():
        pro.write_text(json.dumps({"meta": {"filename": pro.name, "version": 3}, "sheets": [[uid("root"), "Root"]]}, indent=2) + "\n")


if __name__ == "__main__":
    main()
