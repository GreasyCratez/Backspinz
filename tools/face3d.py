"""Backspinz's PEDAL / HIDDEN page as a stomp3d scene (0.2.0): the artwork, the hardware, in the flat page's own positions.
The white Bauhaus pedal and its graphite hidden-options panel lie side by side on the desk. make_skin.py --scene exports
it, tools/stomp3d/bake.py bakes it into tools/chassis/. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stomp3d"))
import stomp3d  # noqa: E402
import gc_mark  # noqa: E402
import skin  # noqa: E402

SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")

FACE = (10, 6, 612, 616)
HID = (658, 6, 612, 616)
COLS = (118, 318, 518)
HCOLS = (763, 965, 1167)
K1Y, K2Y = 55, 189
KNOB, RING_KNOB, HKNOB, SMALL_KNOB = 66, 62, 60, 60
KN_DY = 4                                # the two upper knob rows sit this far below their row line, clear of what is above
NAME_DY, WIN_DY = 51, 76                 # printed name / value window centres below a knob's centre
WIN_W, WIN_H = 106, 25
TOG_Y, CAP_DY = 330, 35.5                  # the toggles, their captions above
LEG_Y, LEG_H = 367, 26                   # the choices under them
LED_Y, FS_CAP_Y, FS_Y, FS = 505, 530, 577, 68
KEY_Y = 564                              # FREEZE / HALF
PRE_Y = 548                              # the preset toggle
O_KY = 446                               # hidden: EXPRESSION / CLOCK DIV
O_X = (884, 1046)
O_KEY_Y = 551
SAVE_Y, SAVE = 516, 82
JACK_Y = (320, 434)

WHITE, WHITE_LO = (236, 235, 229), (222, 220, 212)
INK = (30, 30, 34)
PAPER = (252, 250, 246)
MUSTARD, MUSTARD_D = (188, 147, 62), (138, 104, 38)    # a shade under the flat skin's: the studio light lifts them
RED, RED_D, RED_HI = (158, 50, 54), (108, 30, 36), (226, 128, 120)
BLACK = (34, 34, 38)
HID_C, HID_LO = (62, 63, 70), (40, 41, 47)
HTEXT = (240, 240, 235)
NOTE = (216, 208, 188)
ACCENT = (232, 192, 100)
LINE = (150, 150, 152)
LAMP_RED = (255, 70, 60)

REC = (448, 509, 113)                    # the record: centre and radius
HID_NAMES = (("SEQ RATE", "MOD DEPTH"), ("RAMP WAVE", "MOD RATE"), ("LEVEL", "RAMP"))
HID_ENDS = {"SEQ RATE": ("x16", "1/8"), "MOD DEPTH": ("SUBTLE", "INTENSE"), "RAMP WAVE": ("TRI", "SMOOTH"),
            "MOD RATE": ("SLOWER", "FASTER"), "LEVEL": ("OFF", "+4 dB"), "RAMP": ("SLOW", "FAST"),
            "EXPRESSION": ("HEEL", "TOE"), "CLOCK DIV": ("2 BAR", "16TH")}
K = stomp3d.K


def blank(pr):
    return Image.new("L", pr.im.size, 0)


def record(pr, clip):
    """Our spin: a record caught mid-backspin. Real vinyl: hundreds of fine grooves, bands between the tracks, the light
    fanning out from the spindle, a mustard label, and a paper-white arrow turning the wrong way."""
    x, y, r = REC
    with pr.layer(opacity=.34, blur=4, mask=clip) as d:                                  # it lies on the enamel
        d.ellipse([x - r + 3, y - r + 5, x + r + 3, y + r + 6], fill=INK + (255,))
        d.polygon([(384, 536), (390, 596), (252, 634), (252, 578)], fill=INK + (255,))
    with pr.layer(mask=clip) as d:                                                       # the trail it leaves
        d.polygon([(392, 526), (392, 590), (252, 632), (252, 572)], fill=RED + (255,))
        d.ellipse([222, 572, 282, 632], fill=RED + (255,))
    n = int(2 * r * K)                                                                   # the vinyl, shaded per pixel
    v = np.mgrid[0:n, 0:n].astype(np.float32)
    dy, dx = v[0] - n / 2, v[1] - n / 2
    rr, a = np.hypot(dx, dy) / (n / 2), np.arctan2(dy, dx)
    fan = np.maximum(0, np.cos(a - math.radians(232))) ** 26 + .8 * np.maximum(0, np.cos(a - math.radians(48))) ** 26
    fan += .35 * np.maximum(0, np.cos(a - math.radians(205))) ** 60 + .3 * np.maximum(0, np.cos(a - math.radians(75))) ** 60
    groove = np.sin(rr * r * 2 * math.pi / 2.6)
    band = np.zeros_like(rr)
    for b in (.40, .545, .70, .83):
        band = np.maximum(band, np.exp(-((rr - b) / .008) ** 2))
    inside = ((rr > .27) & (rr < .955)).astype(np.float32)
    lum = 1 + inside * (.06 * groove - .20 * band) - .10 * ((rr >= .955) & (rr < .972))
    col = np.array(RED, np.float32)[None, None] * lum[..., None]
    hi = np.array(RED_HI, np.float32)[None, None]
    k = (fan * inside * (.56 + .14 * groove))[..., None].clip(0, 1)
    col = col * (1 - k) + hi * k
    al = np.clip((1 - rr) * n / 2, 0, 1) * 255
    art = Image.fromarray(np.dstack([col.clip(0, 255), al]).astype(np.uint8), "RGBA")
    ImageDraw.Draw(art).ellipse([.6 * K, .6 * K, n - .6 * K, n - .6 * K], outline=RED_D + (255,), width=round(1.5 * K))
    x0, y0 = int(round((x - r) * K)), int(round((y - r) * K))
    art.putalpha(ImageChops.multiply(art.getchannel("A"), clip.crop((x0, y0, x0 + art.width, y0 + art.height))))      # it ends with the flat face
    pr.paste(art, x - r, y - r)
    d = pr.d
    L = 21                                                                               # the label
    d.ellipse([x - L - 2, y - L - 2, x + L + 2, y + L + 2], fill=RED_D)
    d.ellipse([x - L, y - L, x + L, y + L], fill=MUSTARD)
    d.ellipse([x - L + 3.4, y - L + 3.4, x + L - 3.4, y + L - 3.4], outline=MUSTARD_D, width=.9)
    d.ellipse([x - 8, y - 8, x + 8, y + 8], outline=MUSTARD_D, width=.9)
    d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=INK)
    ar, a0, a1 = r * .885, 239, 338                                                      # the backspin arrow
    d.arc([x - ar - 1.9, y - ar - 1.9, x + ar + 1.9, y + ar + 1.9], a0, a1, fill=PAPER, width=3.8)
    e = math.radians(a1)
    d.ellipse([x + ar * math.cos(e) - 1.9, y + ar * math.sin(e) - 1.9, x + ar * math.cos(e) + 1.9, y + ar * math.sin(e) + 1.9], fill=PAPER)
    t = math.radians(a0 + 1)
    p, tx, ty = (x + ar * math.cos(t), y + ar * math.sin(t)), math.sin(t), -math.cos(t)
    d.polygon([(p[0] + tx * 15, p[1] + ty * 13), (p[0] - ty * 8 - tx * 2, p[1] + tx * 8 - ty * 2), (p[0] + ty * 8 - tx * 2, p[1] - tx * 8 - ty * 2)], fill=PAPER)


def tilde(d, x, y, w=20, h=4.5):
    d.line([(x - w / 2 + w * k / 32, y + h * math.sin(math.tau * k / 32)) for k in range(33)], fill=INK, width=2.4)


def build(widgets):
    """widgets = make_skin.face_widgets(): every live control in flat positions."""
    chrome = dict(shape="ring", height=.31, skirt=(226, 226, 230), skirt_metal=.5, cap_color=(240, 238, 232), cap=.75, flutes=64)
    sc = stomp3d.Scene(
        slabs=[dict(id="face", rect=list(FACE), height=.95, radius=30, color=WHITE, color2=WHITE_LO, finish="satin",
                    jacks=[[-1, JACK_Y[0]], [-1, JACK_Y[1]], [1, JACK_Y[0]], [1, JACK_Y[1]]], dips=[[140, 300], [336, 496]]),
               dict(id="hidden", rect=list(HID), height=.42, radius=24, color=HID_C, color2=HID_LO, finish="powder", bevel=.07)],
        styles={"chrome": chrome})
    pr = sc.print
    d = pr.d
    clip = blank(pr)
    ImageDraw.Draw(clip).rounded_rectangle([v * K for v in (FACE[0] + 9, FACE[1] + 9, FACE[0] + FACE[2] - 9, FACE[1] + FACE[3] - 13)], radius=22 * K, fill=255)
    # ---- the collage: Bauhaus blocks where the flat face has them, screen-printed (each stands a hair proud)
    blocks = [((19, 283, 202, 387), MUSTARD), ((202, 283, 342, 350), RED), ((342, 283, 588, 350), BLACK)]
    for b, c in blocks:
        d.rectangle(b, fill=c)
    raised = blank(pr)
    rd = ImageDraw.Draw(raised)
    for b, _ in blocks:
        rd.rectangle([v * K for v in b], fill=255)
    for k in range(6):
        for b in ((396 + k * 8, 62, 400 + k * 8, 128), (30 + k * 8, 490, 34 + k * 8, 530)):
            d.rectangle(b, fill=MUSTARD)
            rd.rectangle([v * K for v in b], fill=255)
    record(pr, clip)
    rd.ellipse([(REC[0] - REC[2]) * K, (REC[1] - REC[2]) * K, (REC[0] + REC[2]) * K, (REC[1] + REC[2]) * K], fill=255)
    raised.paste(ImageChops.multiply(raised, clip))
    # the mark on its mustard strip, small squares beside it
    for b, c in (((262, 577, 378, 609), MUSTARD), ((384, 590, 397, 603), BLACK), ((166, 592, 178, 604), RED), ((184, 596, 196, 608), BLACK)):
        d.rectangle(b, fill=c)
        rd.rectangle([v * K for v in b], fill=255)
    pr.mark(gc_mark, 320, 593, 68, INK)
    # ---- the wordmark: Back in black, spin on the record, the Z in its mustard disc
    pr.text((42, 475.5 - 31), "Back", MONT, 88, INK, track=-1.4, anchor="lm", variation="ExtraBold")
    with pr.layer(opacity=.35, blur=1.6) as s:
        s.ellipse([548 - 31, 460 - 31, 548 + 33, 460 + 34], fill=INK + (255,))
    pr.text((499, 471 - 20), "spin", MONT, 56, PAPER, track=-.6, anchor="rm", variation="ExtraBold")
    d.ellipse([548 - 32, 458 - 32, 548 + 32, 458 + 32], fill=INK)
    d.ellipse([548 - 29, 458 - 29, 548 + 29, 458 + 29], fill=MUSTARD)
    pr.text((548, 458), "Z", MONT, 43, INK, variation="ExtraBold")
    rd.ellipse([(548 - 32) * K, (458 - 32) * K, (548 + 32) * K, (458 + 32) * K], fill=255)
    pr.raise_mask(raised, 34, 1.4)
    # ---- printed names
    for c, rows in enumerate((("TIME", "OFFSET"), ("MIX (RAMP)", "BALANCE"), ("FEEDBACK", "FILTER"))):
        for t, y in zip(rows, (K1Y, K2Y)):
            pr.text((COLS[c], y + NAME_DY), t, SEMI, 21, INK, track=1.5)
    bx = COLS[0] - 60                                                                    # TIME and OFFSET share the length
    d.line([(bx + 11, K1Y + KN_DY), (bx, K1Y + KN_DY), (bx, K2Y + KN_DY), (bx + 11, K2Y + KN_DY)], fill=INK, width=2.4)
    x, y, r = COLS[1], K2Y + KN_DY, 42                                                           # the ring round BALANCE
    d.arc([x - r, y - r, x + r, y + r], -90 - 140, -90 + 140, fill=INK, width=2)
    d.arc([x - r - 2.5, y - r - 2.5, x + r + 2.5, y + r + 2.5], -90 - 150 + 300 * .62, -90 + 140, fill=INK, width=5)
    for f in (.0, .25, .5, .82):
        a = math.radians(-90 - 150 + 300 * f)
        i, o = {0: (-9, -1), .5: (-5, 0)}.get(f, (-3, 7))                                # clear of BALANCE below and the window above
        d.line([(x + (r + i) * math.cos(a), y + (r + i) * math.sin(a)), (x + (r + o) * math.cos(a), y + (r + o) * math.sin(a))], fill=INK, width=2.4)
    for dx, dy, t, an in ((-52, -12, "REV", "rm"), (-48, 14, "REV", "rm"), (-48, 29.5, "OCT", "rm"), (42, -30, "FWD", "lm"), (53, 7, "ALL", "lm")):
        pr.text((x + dx, y + dy), t, SEMI, 17.5, INK, track=.6, anchor=an)
    tilde(d, COLS[2] - 54, K2Y + KN_DY)
    tilde(d, COLS[2] + 55, K2Y + KN_DY)
    # toggles: captions above, the MODULATION bracket below
    pr.text((COLS[0], TOG_Y - CAP_DY), "DEPTH", SEMI, 18, INK, track=1.8)
    pr.text((COLS[1], TOG_Y - CAP_DY), "RATE", SEMI, 18, PAPER, track=1.8)
    pr.text((COLS[2], LEG_Y + 22), "SEQUENCE", SEMI, 18, INK, track=1.6)
    by, xm = 398, (COLS[0] + COLS[1]) / 2
    w = pr.text((xm, by), "MODULATION", SEMI, 18, INK, track=3)
    for s in (-1, 1):
        d.line([(xm + s * 146, by - 7), (xm + s * 146, by), (xm + s * (w / 2 + 8), by)], fill=INK, width=2.2)
    for t, lx, ly, an in (("IN", 27, JACK_Y[0], 90), ("MIDI", 28, JACK_Y[1], 90), ("OUT", 604, JACK_Y[0], -90), ("EXP / TAP", 604, JACK_Y[1], -90)):
        pr.text((lx, ly), t, SEMI, 18.5, INK, track=1, angle=an)
    pr.text((COLS[0], FS_CAP_Y), "TAP", SEMI, 18, INK, track=2)
    pr.text((COLS[2], FS_CAP_Y), "BYPASS", SEMI, 18, PAPER, track=1.4)
    hidden(pr)
    # ---- hardware from the live table
    on_face = lambda w: w["cx"] < 640  # noqa: E731
    skin.scene(sc, widgets, SEMI, window=lambda w: (34, 34, 38) if on_face(w) else (18, 18, 21),
               rim=lambda w: (150, 148, 142) if on_face(w) else (118, 112, 96), key=(32, 32, 36))
    return sc


def hidden(pr):
    """The graphite panel: what the pedal keeps out of sight, each control where its face twin stands, and ours below."""
    d = pr.d
    d.rounded_rectangle([HID[0] + 9, HID[1] + 9, HID[0] + HID[2] - 9, HID[1] + HID[3] - 9], radius=17, outline=LINE, width=1.2)

    def knob_words(x, y, name, size, k, dy=0):
        pr.text((x, y + NAME_DY - (0 if dy else 5)), name, SEMI, size, HTEXT, track=1.4)
        for s, t, an in ((-1, HID_ENDS[name][0], "rm"), (1, HID_ENDS[name][1], "lm")):
            pr.text((x + s * (k / 2 - 3), y + dy + k * .43), t, SEMI, 17.5, NOTE, track=.3, anchor=an)
    for c, rows in enumerate(HID_NAMES):
        for t, y in zip(rows, (K1Y, K2Y)):
            knob_words(HCOLS[c], y, t, 20, HKNOB, KN_DY)
    dot = (150, 146, 136)
    for x in ((HCOLS[0] + HCOLS[1]) / 2, (HCOLS[1] + HCOLS[2]) / 2):
        for y in range(28, 384, 9):
            d.ellipse([x - 1.1, y, x + 1.1, y + 2.2], fill=dot)
    for x in range(HID[0] + 28, HID[0] + HID[2] - 26, 9):
        d.ellipse([x, 389, x + 2.2, 391.2], fill=dot)
    for c, t in enumerate(("OCT TYPE", "SEQ SPACE", "DRY KILL")):
        pr.text((HCOLS[c], TOG_Y - CAP_DY), t, SEMI, 18, ACCENT, track=1.6)
    for x, t in ((HCOLS[0], "LEFT SLOT"), (HCOLS[2], "RIGHT SLOT")):
        pr.text((x, SAVE_Y - 62), t, SEMI, 19, HTEXT, track=1.5)
    pr.text((HCOLS[1], 411), "OURS", MONT, 17.5, ACCENT, track=3, variation="ExtraBold")
    for x, t in zip(O_X, ("EXPRESSION", "CLOCK DIV")):
        knob_words(x, O_KY, t, 20, SMALL_KNOB)
    pr.text((HID[0] + 24, 500), "HIDDEN OPTIONS", SEMI, 17.5, ACCENT, track=3.2, angle=90)
    pr.text((HCOLS[1] + 12, 580), "LEVEL   RAMP   EXPRESSION   EXP ON   MPC SYNC   CLOCK DIV   SAVE L / R", SEMI, 17.5, NOTE, track=.2)
    pr.text((HCOLS[1] + 12, 598), "are ours, not on the pedal", SEMI, 17.5, NOTE, track=.3)
