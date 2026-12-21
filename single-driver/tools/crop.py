#!/usr/bin/env python3
"""crop.py layer x0 y0 x1 y1 [out]: crop build/<layer>.png (board mm coords)."""
import sys
from PIL import Image
lay, x0, y0, x1, y1 = sys.argv[1], *map(float, sys.argv[2:6])
out = sys.argv[6] if len(sys.argv) > 6 else "build/crop_%s.png" % lay
im = Image.open("build/%s.png" % lay)
s = im.width / 60.0
im.crop((int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s))).save(out)
print(out)
