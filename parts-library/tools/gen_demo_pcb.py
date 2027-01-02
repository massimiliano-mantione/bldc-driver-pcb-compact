"""Demo board with one of each footprint.  Run with KiCad's Python:
   tools/kicad-cli-bwrap.sh --python tools/gen_demo_pcb.py"""
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boards import BOARDS  # noqa: E402
from gen_library import uid  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MM = pcbnew.FromMM
POS = {"Waveshare_ESP32-P4-Pico": (20, 40), "ESP32-C3_OLED-0.42_Module": (48, 24), "Waveshare_RP2350-Zero": (77, 24),
       "BNO080_GY-BNO08X_Module": (50, 64), "SN65HVD230_CAN_Module": (80, 64), "Mini560_Buck_Module": (107, 24),
       "SimpleFOC_Mini_v1.1": (142, 20), "SimpleFOC_Mini_v1.1_Flipped": (142, 55)}
board = pcbnew.BOARD()
count = {}
for name, d in BOARDS.items():
    fp = pcbnew.FootprintLoad(str(ROOT / "lib/parts_library.pretty"), name)
    fp.SetFPID(pcbnew.LIB_ID("parts_library", name))
    count[d["ref"]] = count.get(d["ref"], 0) + 1
    fp.SetReference(d["ref"] + str(count[d["ref"]]))
    fp.SetValue(d["value"])
    fp.SetPath(pcbnew.KIID_PATH("/" + uid(name)))
    for k, v in (("Datasheet", d["datasheet"]), ("Description", d["descr"])):
        fp.SetField(k, v)
        next(f for f in fp.GetFields() if f.GetName() == k).SetVisible(False)
    for pad in fp.Pads():       # the schematic marks every pin as not connected
        num = pad.GetNumber()
        net = "unconnected-(%s-%s-Pad%s)" % (fp.GetReference(), d["pins"][num][0].replace("/", "{slash}"), num)
        if not board.FindNet(net):
            board.Add(pcbnew.NETINFO_ITEM(board, net))
        pad.SetNet(board.FindNet(net))
    fp.SetPosition(pcbnew.VECTOR2I(MM(POS[name][0]), MM(POS[name][1])))
    board.Add(fp)
    seen = {}
    for pad in fp.Pads():       # join the two holes of each Mini560 terminal
        a = seen.setdefault(pad.GetNumber(), pad)
        if a.GetPosition() != pad.GetPosition():
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(a.GetPosition())
            t.SetEnd(pad.GetPosition())
            t.SetWidth(MM(1.7))
            t.SetLayer(pcbnew.F_Cu)
            t.SetNet(pad.GetNet())
            board.Add(t)
s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
s.SetStart(pcbnew.VECTOR2I(0, 0))
s.SetEnd(pcbnew.VECTOR2I(MM(162), MM(75)))
s.SetLayer(pcbnew.Edge_Cuts)
s.SetWidth(MM(.1))
board.Add(s)
pcbnew.SaveBoard(str(ROOT / "parts-library.kicad_pcb"), board)
