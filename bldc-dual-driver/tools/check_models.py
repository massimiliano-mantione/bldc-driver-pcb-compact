#!/usr/bin/env python3
"""Check that every footprint a netlist uses has a 3D model file.

    python3 tools/check_models.py discrete/build/bldc_dual_driver_discrete.net

Model paths are resolved the way KiCad does: ${KICAD10_3DMODEL_DIR} from the
environment (default: the flatpak Packages3D extension), relative paths against
the footprint library folder.  Footprints with nothing to show (mounting holes,
net ties, solder jumpers) need no model.  Without the KiCad 3D library only our
own models (lib/bldc_dual_driver.3dshapes) are checked.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRETTY = os.path.join(ROOT, "lib", "bldc_dual_driver.pretty")
DEFAULT_3D = os.path.expanduser(
    "~/.local/share/flatpak/runtime/org.kicad.KiCad.Library.Packages3D/x86_64/stable/active/files/3dmodels")
NO_MODEL = ("MountingHole_", "NetTie-", "SolderJumper-")


def main(net):
    lib3d = os.environ.get("KICAD10_3DMODEL_DIR", DEFAULT_3D)
    have3d = os.path.isdir(lib3d)
    fps = sorted(set(re.findall(r'\(footprint "bldc_dual_driver:([^"]+)"\)', open(net).read())))
    bad = 0
    for fp in fps:
        if fp.startswith(NO_MODEL):
            continue
        m = re.search(r'\(model "([^"]+)"', open(os.path.join(PRETTY, fp + ".kicad_mod")).read())
        if not m:
            print("NO MODEL  %s" % fp)
            bad += 1
            continue
        path = m.group(1)
        if path.startswith("${KICAD10_3DMODEL_DIR}"):
            if not have3d:
                continue
            path = lib3d + path[len("${KICAD10_3DMODEL_DIR}"):]
        elif not os.path.isabs(path):
            path = os.path.normpath(os.path.join(PRETTY, path))
        if not os.path.isfile(path):
            print("MISSING   %s -> %s" % (fp, m.group(1)))
            bad += 1
    print("%d footprints, %d without a 3D model%s"
          % (len(fps), bad, "" if have3d else " (KiCad 3D library not found: checked own models only)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
