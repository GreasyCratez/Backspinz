"""bent_spec.py - Backspinz's BENT page: the delay board after a circuit bender got to it (drawn by tools/bent_board.py,
the family's shared board; this file only says what is on Backspinz's board).

The board is a digital delay with a stereo converter: two SRAM chips (one per side: the buffer the three voices read),
the converter's clock driver, the DSP (the brain: three read heads and their windows), the crystal that times everything
and the rail regulator. The bends:
  CLOCK   a trimpot on the converter's clock driver    -> clock starved: the buffer is written at a lower rate (aliasing)
  ROT     two brass body contacts across the SRAM      -> memory rot: the buffer sticks on a sample or drops out
  SLIP    a trimpot on the read-head pointer           -> the forward head slips: the echo sags and springs back
  WARP    a trimpot on the crystal's load cap          -> the delay clock wanders
  SAG     a trimpot on the rail regulator              -> the rail sags: a hotter, harder-limited loop
  CRUSH   the converter's low bits cut with a knife    -> the converter drops to a few bits
  PATCH   three jumper blocks taped under the switch   -> the loop's wires: Stock, Cross (sides swapped), Invert
  BEND    the toggle that switches all of it in (down = the stock pedal)
Prussian-blue solder mask (the pedal's blue-black ink), a boomerang in the copper, REV GC-62.

Q-Links in COLUMNS (the house direction): left column (bank 1) Clock, Rot, Slip, Warp; right column (bank 2) Sag,
Crush, Patch, BEND. The two-column layout and the mask and mascot are registered here at import, so bent_board.py
stays identical to the master.
"""

import math

import bent_board as bb

# ---- Backspinz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("prussian", dict(sub=(6, 18, 34), pour=(16, 52, 84), hi=(24, 66, 104), hi2=(52, 104, 148),
                                     hatch=(44, 94, 138), panel=(5, 11, 22), line=(214, 226, 238),
                                     dim=(186, 204, 222), edge=(4, 10, 24), bevel=(40, 84, 124)))

_mascot_mask = bb.mascot_mask


def _boomerang_mask(kind, x, y, s=1.0):
    """A boomerang: two thick arms meeting at a rounded elbow, a hole in each arm."""
    if kind != "boomerang":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    # the boomerang as a thick curved band: centre line a quarter-ish arc from the upper left to the lower right
    outer, inner = [], []
    for k in range(0, 101):
        t = k / 100.0
        a = math.radians(200 + 140 * t)                      # the arc's angle: elbow at the bottom
        cx, cy = 100 + 82 * math.cos(a), 62 + 58 * math.sin(a)
        wdt = 15 + 9 * math.sin(math.pi * t)                 # fatter in the middle
        nx, ny = math.cos(a), math.sin(a)
        outer.append(T(cx + nx * wdt, cy + ny * wdt * 0.9))
        inner.append(T(cx - nx * wdt, cy - ny * wdt * 0.9))
    poly = outer + inner[::-1]
    d.polygon(bb.pts(poly), fill=255)
    for t in (0.17, 0.83):                                   # a hole through each arm
        a = math.radians(200 + 140 * t)
        px, py = T(100 + 82 * math.cos(a), 62 + 58 * math.sin(a))
        bb._ell(d, px, py, 5 * s, 5 * s, 0)
    extras.append((poly + [poly[0]], 3.0))                   # the gold outline
    dots.append(T(100, 62 + 58 + 6) + (3.2 * s,))
    return m, extras, dots


bb.mascot_mask = _boomerang_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
RAML = (500, 96)         # SRAM, left side
RAMR = (500, 196)        # SRAM, right side
CLK = (700, 96)          # the converter's clock driver
RT = (620, 150)          # the clock trimpot (CLOCK)
BC = (418, 330)          # ROT: the body contacts across the SRAM's bus
XT = (620, 330)          # the crystal
MCU = (700, 250)         # the brain (DSP)
REG = (700, 380)         # the rail regulator
SLIPP = (560, 262)       # SLIP: the pointer trimpot
WARPP = (800, 330)       # WARP: the crystal's trimpot
OUTP = (440, 500)        # the output pad


def parts(d, lyr):
    _ = lyr
    bb.dip(d, RAML[0], RAML[1], 8, 132, 44, ["SRAM 128K", "LEFT"], print_size=14)
    bb.silk_text(d, (RAML[0] - 90, RAML[1] - 14), "U1", 14)
    bb.dip(d, RAMR[0], RAMR[1], 8, 132, 44, ["SRAM 128K", "RIGHT"], print_size=14)
    bb.silk_text(d, (RAMR[0] - 90, RAMR[1] - 14), "U2", 14)
    bb.dip(d, CLK[0], CLK[1], 8, 120, 44, ["CODEC", "CLOCK"], print_size=14)
    bb.silk_text(d, (CLK[0] + 70, CLK[1] - 14), "U3", 14)
    bb.trimpot(d, RT[0], RT[1], 26, 150)
    bb.silk_text(d, (RT[0] - 20, RT[1] + 22), "RT", 12)
    bb.trimpot(d, SLIPP[0], SLIPP[1], 24, 30)
    bb.silk_text(d, (SLIPP[0] - 18, SLIPP[1] + 20), "PTR", 12)
    bb.crystal(d, XT[0] - 44, XT[1], "12.288", 58, 22)
    bb.silk_text(d, (XT[0] - 66, XT[1] - 34), "Y1", 13)
    bb.trimpot(d, WARPP[0], WARPP[1], 24, 200)
    bb.silk_text(d, (WARPP[0] - 14, WARPP[1] + 20), "CL", 12)
    bb.film_box(d, BC[0] + 40, BC[1] - 6, 36, 20, "BUS")
    bb.body_contact(d, BC[0], BC[1] + 28)
    bb.body_contact(d, BC[0] + 50, BC[1] + 28)
    bb.dip(d, MCU[0], MCU[1], 20, 110, 40, ["DSP", "32-BIT"], print_size=13)
    bb.silk_text(d, (MCU[0] + 62, MCU[1] - 6), "U4", 14)
    bb.dip(d, REG[0], REG[1], 8, 96, 40, ["REG", "3V3"], print_size=13)
    bb.silk_text(d, (REG[0] + 54, REG[1] - 6), "U5", 14)
    bb.solder_joint(d, OUTP[0], OUTP[1], 8)
    bb.silk_text(d, (OUTP[0] - 16, OUTP[1] + 14), "OUT", 12)
    bb.resistor(d, 380, 470, 420)
    bb.silk_text(d, (410, 436), "R4", 13)


def on_tape(d, lyr):
    _ = lyr
    # PATCH: three jumper blocks taped above the switch (Stock, Cross, Invert)
    for x, label, col in ((640, "STK", (196, 120, 40)), (724, "X", (40, 60, 150)), (808, "INV", (200, 60, 50))):
        bb.film_box(d, x, 540, 46, 24, label, col)
        bb.leads(d, (x - 12, 552), (x - 16, 564), 2)
        bb.leads(d, (x + 12, 552), (x + 16, 564), 2)


PRODUCT = "Backspinz"
TABS = ["PEDAL", "HIDDEN", "DIPS", "MIDI", "BENT"]
ACTIVE = 4
DEMO = {"Clock": (0.4, "40 %"), "Rot": (0.0, "Off"), "Slip": (0.25, "25 %"), "Warp": (0.35, "35 %"),
        "Sag": (0.5, "50 %"), "Crush": (0.15, "15 %"), "Patch": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="prussian",
    title="BACKSPINZ",
    rev="REV GC-62",
    mascot=("boomerang", 800, 150, 0.72),
    seed=62,
    top=[
        dict(kind="knob", param="Clock", name="Clock", pad_dx=LPAD, to=(RT[0] - 16, RT[1] + 8),
             path=bb.route_hv(lpad(0), (RT[0] - 16, RT[1] + 8))),
        dict(kind="knob", param="Rot", name="Rot", pad_dx=LPAD, to=(BC[0] + 14, BC[1] + 40),
             path=bb.route_hv(lpad(1), (BC[0] + 14, BC[1] + 40))),
        dict(kind="knob", param="Slip", name="Slip", pad_dx=LPAD, to=(SLIPP[0] - 16, SLIPP[1] + 6),
             path=bb.route_hv(lpad(2), (SLIPP[0] - 16, SLIPP[1] + 6))),
        dict(kind="knob", param="Warp", name="Warp", pad_dx=LPAD, to=(WARPP[0] - 16, WARPP[1] + 6),
             path=bb.route_hv(lpad(3), (WARPP[0] - 16, WARPP[1] + 6))),
    ],
    bottom=[
        dict(kind="knob", param="Sag", name="Sag", pad_dx=RPAD, to=(REG[0] + 50, REG[1] + 10),
             path=bb.route_hv(rpad(0), (REG[0] + 50, REG[1] + 10))),
        dict(kind="knob", param="Crush", name="Crush", pad_dx=RPAD, to=(CLK[0] + 66, CLK[1] + 10),
             path=bb.route_hv(rpad(1), (CLK[0] + 66, CLK[1] + 10))),
        dict(kind="seg", param="Patch", name="Patch", options=["Stock", "Cross", "Invert"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(RAML[0] + 68, RAML[1]), (CLK[0] - 62, CLK[1])],                              # codec -> left memory
        [(RAMR[0] + 68, RAMR[1]), (560, RAMR[1]), (560, CLK[1] + 14), (CLK[0] - 62, CLK[1] + 14)],       # codec -> right memory
        [(XT[0] - 10, XT[1]), (MCU[0] - 58, MCU[1] + 14)],                             # crystal -> brain
        [(MCU[0], MCU[1] + 22), (REG[0], REG[1] - 22)],                                # brain -> regulator
        [(REG[0] - 50, REG[1] - 8), (630, REG[1] - 8), (630, 140), (CLK[0] - 40, CLK[1] + 24)],   # rail -> codec
        [(RAML[0] - 68, RAML[1] + 8), (420, RAML[1] + 8), (420, RAMR[1] - 8), (RAMR[0] - 68, RAMR[1] - 8)],   # bus
    ],
    parts=parts,
    tape=[(724, 544, 262, 46, 0.8, 62), (BC[0] + 24, BC[1] + 28, 90, 26, -4.0, 17)],
    on_tape=on_tape,
    wires=[
        ((RAMR[0] + 40, RAMR[1] + 24), (560, 300), (400, 290), (RAML[0] - 50, RAML[1] + 22), (240, 200, 40)),   # a bus bodge
        ((CLK[0] + 40, CLK[1] + 24), (776, 150), (776, 470), (OUTP[0] + 8, OUTP[1] + 4), (226, 60, 60)),         # codec -> out
        ((REG[0] - 40, REG[1] + 24), (640, 440), (560, 430), (XT[0] + 20, XT[1] + 12), (236, 236, 236)),         # the low bits
    ],
    leads=[],
    glue=[(SLIPP[0], SLIPP[1] + 2, 30, 24)],
    kapton=[(MCU[0] - 30, MCU[1] + 40, 56, 14, 6, 21)],
    notes=[
        (440, 22, "clock starved", 19, -2),
        (390, 372, "memory rot", 19, -3),
        (430, 246, "head slips", 19, 3),
        (816, 296, "clock wanders", 19, -2),
        (790, 478, "rail sags", 19, 3),
        (760, 408, "few bits", 19, -3),
        (640, 500, "stock / cross / invert", 19, -3, bb.PAINT_RED),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(350, 170), (944, 440)],
    tag=(560, 420),
    legend=(360, 570),
)
