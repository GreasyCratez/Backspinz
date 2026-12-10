#!/usr/bin/env python3
"""Backspinz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The first screen is split 50 / 50, as on Ghostz and MoodRing: the pedal on the left half, its HIDDEN OPTIONS on the
right half.

The face follows the real three-voice delay (briefs/Backspinz-ref/photo_front.jpg): a white satin box, six knobs with a
white cap, a black line pointer and a knurled chrome skirt, a thin bracket linking TIME and OFFSET, the printed ring
round BALANCE, three chrome toggles in black bezels, three LEDs in chrome bezels, the preset toggle between two chrome
footswitches, jacks on the sides, the red dip banks peeking over the top edge, and a Bauhaus collage printed over the
face: a mustard block behind the DEPTH / OFFSET corner, a red bar and a black bar, thin yellow stripe blocks, a bar
under the maker's mark, small squares. The wordmark is geometric and rounded: "Back" in black over "spin" in white on
red, and the Z in a yellow disc where the real one has its C.

Our spin, one idea: the backspin. The red blob is a record caught mid-backspin (a red disc with groove arcs, a mustard
centre label and a curved arrow turning the wrong way); the wordmark is Back / spin + Z. The crate mark and
GREASYCRATEZ sit on the bar where the maker's mark is. The reds and yellows are muted a touch, so the face is calm.

Five tabs (function keys):
  PEDAL   the face. Q-Links in columns, one per strip: A TIME / OFFSET / MOD CTRL, B MIX / BALANCE / MOD TYPE,
          C FEEDBACK / FILTER / SEQUENCE, then the footswitch strip TAP / PRESET / BYPASS / FREEZE.
  HIDDEN  the same screen; the pedal's hidden layer where each control stands where its face twin stands: D SEQ RATE /
          MOD DEPTH / OCT TYPE, E RAMP WAVE / MOD RATE / DRY KILL, F LEVEL / RAMP / REST-SKIP.
  DIPS    the back edge as on the pedal: two red banks of eight.
  MIDI    expression, clock division, MIDI channel, MPC tempo, preset save and the pedal's CC chart.
  BENT    the circuit-bent delay board (tools/bent_board.py, shared by the family; tools/bent_spec.py).

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws value labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402  (registers Backspinz's prussian mask and boomerang mascot)

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/ (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Time", "Mix", "Feedback", "Offset", "Balance", "Filter", "Mod Ctrl", "Mod Type", "Sequence",
          "Tap", "Engage", "Freeze", "Half Speed", "Preset",
          "Ramp Wave", "Mod Depth", "Seq Rate", "Mod Rate", "Oct Type", "Seq Space", "Dry Kill",
          "Ramp", "Expression", "Exp Active", "MPC Sync", "Clock Div",
          "Ramp Time", "Ramp Offset", "Ramp Balance", "Ramp Filter", "Ramp Feed", "Bounce", "Sweep", "Polarity",
          "Swap", "Miso", "Spread", "Trails", "Latch", "Feed Type", "Fade Type", "Mod Type Alt",
          "MIDI Ch", "Save Left", "Save Right",
          "Clock", "Rot", "Slip", "Warp", "Sag", "Crush", "Patch", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Mod Ctrl": ["Sync", "Off", "Free"], "Mod Type": ["Vib", "Trem", "Freq"], "Sequence": ["Run", "Off", "Env"],
           "Preset": ["Left", "Live", "Right"], "Oct Type": ["Down", "Both", "Up"], "Seq Space": ["Rest", "Skip"],
           "MPC Sync": ["Free", "MPC"], "Sweep": ["Bottom", "Top"], "Polarity": ["Forward", "Reverse"],
           "Clock Div": ["2 Bars", "1 Bar", "Half", "Dot Qtr", "Quarter", "Dot 8th", "Eighth", "8th Trip", "16th"],
           "Patch": ["Stock", "Cross", "Invert"]}
BOOLS = ["Tap", "Engage", "Freeze", "Half Speed", "Dry Kill", "Exp Active", "Ramp Time", "Ramp Offset", "Ramp Balance",
         "Ramp Filter", "Ramp Feed", "Bounce", "Swap", "Miso", "Spread", "Trails", "Latch", "Feed Type", "Fade Type",
         "Mod Type Alt", "Save Left", "Save Right", "Bend"]

# ------------------------------------------------------------------------------------------------------------------
# Palette: a warm white satin box, black print, the collage's mustard / red / black (muted a touch: calm)
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (244, 243, 238)
BODY_LO = (230, 229, 222)
INK_D = (30, 30, 34)           # the black print on the face
INK = (238, 238, 234)          # the light print on graphite
INK_SOFT = (190, 188, 180)
MUSTARD = (214, 172, 70)       # the collage's yellow, muted
MUSTARD_D = (178, 140, 50)
RED_M = (188, 62, 64)          # the collage's red, muted
RED_D = (150, 44, 48)
BLACK_B = (36, 36, 40)
ACCENT = (226, 186, 92)        # our titles on graphite: the mustard, a little lighter
NOTE = (206, 198, 178)         # the small range words round the hidden knobs
DARK = (22, 22, 26)
HID_TOP, HID_BOT = (58, 59, 66), (36, 37, 43)      # graphite: the hidden layer's box
OUT_TOP, OUT_BOT = (50, 51, 58), (30, 31, 37)
BG_TOP, BG_BOT = (30, 30, 34), (12, 12, 15)
DIP_RED = (198, 40, 46)
DIP_RED_HI = (222, 70, 72)
DIP_RED_LO = (138, 22, 28)
RED_LED = (255, 64, 56)
W, HT = 1280, 628
SS = 4

# Face geometry: the left half of the screen. Columns at the real panel's thirds, rows in the real order.
FACE_X, FACE_Y, FACE_W, FACE_H = 12, 8, 612, 612
COLS = [118, 318, 518]
KNOB = 78
K1Y, K2Y = 54, 186
NAME_DY = 10                  # printed name centre below the knob's bottom edge
PILL_DY, VAL_H, PILL_W = 21, 18, 92
CELL_W = 110
LEV, LEV_H = 60, 116          # lever disc size, lever cell height (caption on top, the printed legend below the disc)
LEV_TOP = 270                 # top of the lever cells
LEV_CY = LEV_TOP + 47         # the disc's centre
QHALF = 88                    # half the width of a Q-Link column frame
LED_Y, LEDS = 512, 34
FS_LABEL_Y = 536
PRE_Y, PRE = 556, 52
FS_Y, FS = 580, 72
JACK_Y = (320, 434)
KEY_W, KEY_H = 84, 34
# Hidden options: the right half. Three columns, the same rows as the face.
HID_X, HID_W = 660, 610
HCOLS = [762, 965, 1168]
HHALF = 90
SPINE_X = 642
SAVE_Y, SAVE = 526, 84        # the two round SAVE buttons
SCOPE = (846, 446, 1084, 592) # the voices picture between them (x0, y0, x1, y1)


def H(name):
    return "Parameter %d" % P[name]


def font(path, size):
    return ImageFont.truetype(path, size)


def mont(size, weight="Medium"):
    f = ImageFont.truetype(FONT_MONT, size)
    f.set_variation_by_name(weight)
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_width(text, fnt, track):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    return sum(tmp.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def rotated_text(text, fnt, fill, track=1.5, pad=4, ccw=True):
    """Text rotated 90 degrees (ccw: reads bottom to top), as an RGBA image."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tracked(d, (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(90 if ccw else -90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; angle 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = xx * dx + yy * dy
    t = (p - p.min()) / max(1e-6, p.max() - p.min())
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    arr = c1[None, None, :] + (c2 - c1)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def glaze(im, shape, box_or_pts, fill, width=0):
    """Composite a translucent ellipse / line / polygon over an RGBA image; returns the new image."""
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if shape == "ellipse":
        od.ellipse(box_or_pts, fill=fill)
    elif shape == "line":
        od.line(box_or_pts, fill=fill, width=width)
    else:
        od.polygon(box_or_pts, fill=fill)
    return Image.alpha_composite(im, ov)


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def metal(big, cx, cy, r, base=168, amp=70, lobes=2, rot=-35.0, spin=True, seed=1, tint=(1.0, 1.0, 1.02)):
    """Polished or spun metal disc (RGBA, big x big): brightness swings round the angle (the room reflected in it),
    a lit top-left, fine concentric spin lines."""
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    b = base + amp * np.cos(lobes * (ang - math.radians(rot)))
    b += 22 * np.cos(ang - math.radians(-135))                         # top-left light
    if spin:
        rng = np.random.default_rng(seed)
        rings = rng.normal(0, 1, 4096).astype(np.float32)
        idx = np.clip((rr / max(r, 1) * 4000).astype(np.int32), 0, 4095)
        b += 7 * rings[idx]
    b = np.clip(b, 0, 255)
    rgb = np.stack([b * tint[0], b * tint[1], b * tint[2]], -1)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    arr = np.concatenate([np.clip(rgb, 0, 255), a[..., None]], -1).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def stomp(size, pressed=False):
    """Footswitch from above, as in the drawing: a round chrome washer, the hex nut on it (points left and right), a
    dark gap, a polished bezel and a brushed, slightly domed cap."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.47 + SS * 3, c - big * 0.47 + SS * 6, c + big * 0.47 + SS * 3, c + big * 0.47 + SS * 6],
                               fill=(0, 0, 0, 175))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.48, base=150, amp=52, lobes=2, rot=-40, spin=False))   # washer
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], outline=(52, 52, 58, 255), width=SS)
    hx = hex_points(c, c, big * 0.465, 0)                                                                       # the nut
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hx, fill=255)
    nut = metal(big, c, c, big * 0.48, base=186, amp=58, lobes=3, rot=-30, spin=False)
    nut.putalpha(ImageChops.multiply(nut.getchannel("A"), m))
    nsh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(nsh).polygon([(x + SS, y + SS * 2) for x, y in hx], fill=(0, 0, 0, 120))
    im = Image.alpha_composite(im, nsh.filter(ImageFilter.GaussianBlur(SS * 1.5)))
    im = Image.alpha_composite(im, nut)
    d = ImageDraw.Draw(im)
    d.polygon(hx, outline=(74, 74, 80, 255))
    for k in range(6):                                                                                          # facet edges
        im = glaze(im, "line", [hx[k], (c + (hx[k][0] - c) * 0.86, c + (hx[k][1] - c) * 0.86)], (255, 255, 255, 80), SS)
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.385, c - big * 0.385, c + big * 0.385, c + big * 0.385], fill=(32, 32, 36, 255))   # the gap
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.365, base=150, amp=70, lobes=2, rot=140, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.365, c - big * 0.365, c + big * 0.365, c + big * 0.365], outline=(70, 70, 76, 255), width=SS)
    dy = SS * 2 if pressed else 0
    capr = big * (0.285 if not pressed else 0.27)
    d.ellipse([c - capr - SS * 2, c - capr - SS * 2 + dy, c + capr + SS * 2, c + capr + SS * 2 + dy], fill=(56, 56, 62, 255))
    im = Image.alpha_composite(im, metal(big, c, c + dy, capr, base=214, amp=34, lobes=2, rot=-40, spin=True, seed=3))
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse([c - capr * 0.62, c - capr * 0.70 + dy, c + capr * 0.05, c - capr * 0.10 + dy], fill=(255, 255, 255, 70))
    im = Image.alpha_composite(im, sheen.filter(ImageFilter.GaussianBlur(capr * 0.12)))
    return downsample(im, size, size)


def led_strip(size, colours):
    """LED: chrome bezel and a lens per frame (None = dark)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], fill=rgba(col, 150))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([c - big * 0.34, c - big * 0.30, c + big * 0.38, c + big * 0.40], fill=(0, 0, 0, 140))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 2)))
        im = Image.alpha_composite(im, metal(big, c, c, big * 0.34, base=92, amp=48, lobes=2, rot=-40, spin=False))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.22, c - big * 0.22, c + big * 0.22, c + big * 0.22], fill=(30, 30, 34, 255))
        lens = col if col else (58, 50, 52)
        d.ellipse([c - big * 0.17, c - big * 0.17, c + big * 0.17, c + big * 0.17], fill=rgba(lens))
        if col:
            d.ellipse([c - big * 0.09, c - big * 0.09, c + big * 0.09, c + big * 0.09], fill=rgba(mix(col, (255, 255, 255), 0.6)))
        im = glaze(im, "ellipse", [c - big * 0.10, c - big * 0.13, c - big * 0.01, c - big * 0.06], (255, 255, 255, 150))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def pill_lamp(big, cx, cy, r, lit):
    """The lamp at a pill button's left end: a dark lens in a black bezel, red and glowing while the button is on."""
    if lit:
        glow = Image.new("RGBA", big.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([cx - r * 2.0, cy - r * 2.0, cx + r * 2.0, cy + r * 2.0], fill=rgba(RED_LED, 170))
        big.alpha_composite(glow.filter(ImageFilter.GaussianBlur(r * 0.7)))
    d = ImageDraw.Draw(big)
    d.ellipse([cx - r - SS * 1.4, cy - r - SS * 1.4, cx + r + SS * 1.4, cy + r + SS * 1.4], fill=(18, 18, 20, 255))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rgba(RED_LED) if lit else (70, 56, 58, 255))
    if lit:
        d.ellipse([cx - r * 0.5, cy - r * 0.5, cx + r * 0.5, cy + r * 0.5], fill=rgba(mix(RED_LED, (255, 255, 255), 0.65)))
    d.ellipse([cx - r * 0.62, cy - r * 0.70, cx - r * 0.05, cy - r * 0.20], fill=(255, 255, 255, 120 if lit else 60))


def pill_button(text, on, w, h, colour, text_on=DARK, sub=None, lamp=False):
    """A pill button. lamp=True puts a lamp at the left end that is lit only in the on image, so a toggle shows at a
    glance whether it is engaged (the text then centres in the space right of the lamp)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=min(h, 22) * SS / 2,
                        fill=rgba(colour) if on else (0, 0, 0, 80), outline=rgba(colour), width=int(SS * 1.6))
    if lamp:
        r = max(3.5, h * 0.17) * SS
        lx = h * SS * 0.52
        pill_lamp(big, lx, h * SS / 2, r, on)
        d = ImageDraw.Draw(big)
        tx = (lx + r + SS * 2 + w * SS - SS * 4) / 2           # centre of the space right of the lamp
    else:
        tx = w * SS / 2
    tc = rgba(text_on) if on else rgba(colour)
    if lamp and not sub:
        tracked(d, (tx, h * SS / 2), text, font(FONT_SEMI, int(min(h * 0.46, 19) * SS)), tc, track=SS * 1.2)
    elif sub:
        tracked(d, (w * SS / 2, h * SS * 0.40), text, mont(int(h * SS * 0.42), "Bold"), tc, track=SS)
        tracked(d, (w * SS / 2, h * SS * 0.76), sub, font(FONT_SEMI, 15 * SS), tc, track=SS * 1.2)
    else:
        tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, int(min(h * 0.46, 19) * SS)), tc, track=SS * 1.2)
    return downsample(big, w, h)


def round_button(size, label, on, colour=ACCENT, fpx=17):
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([big * 0.02, big * 0.02, big * 0.98, big * 0.98], fill=rgba(colour, 130))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.06)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.08, big * 0.08, big * 0.92, big * 0.92], fill=rgba(colour) if on else (26, 25, 24, 255),
              outline=rgba(colour), width=int(SS * 2.2))
    tracked(d, (c, c), label, font(FONT_SEMI, int(fpx * SS)), rgba(DARK) if on else rgba(colour), track=SS * 0.6)
    return downsample(im, size, size)


def dip_switch(down, w, h):
    """One slot of a red dip bank, as on the back edge: a dark recess with a white slider (up or down)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 4, fill=rgba(DIP_RED_LO))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, bh - SS * 2], radius=SS * 3, fill=(96, 14, 18, 255))
    sh = int(bh * 0.46)
    y0 = bh - SS * 3 - sh if down else SS * 3
    d.rounded_rectangle([SS * 4, y0 + SS * 2, bw - SS * 4, y0 + sh + SS * 2], radius=SS * 3, fill=(50, 6, 8, 160))
    d.rounded_rectangle([SS * 4, y0, bw - SS * 4, y0 + sh], radius=SS * 3, fill=(246, 244, 242, 255))
    for k in range(3):
        yy = y0 + sh * (0.35 + 0.15 * k)
        d.line([(SS * 8, yy), (bw - SS * 8, yy)], fill=(196, 192, 192, 255), width=SS)
    return downsample(big, w, h)


def side_jack(im, x, y, left):
    """A jack's nut on the box side, seen edge-on as in the photo: a tall chrome block standing out past the edge."""
    w, h = 11, 50
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    yy, xx = np.mgrid[0:h * SS, 0:w * SS].astype(np.float32)
    u = xx / (w * SS) if left else 1 - xx / (w * SS)          # 0 at the outer face
    b = 120 + 110 * np.sin(np.clip(u, 0, 1) * math.pi * 0.9 + 0.2) - 40 * u
    b += 26 * np.sin(yy / (h * SS) * math.pi * 6)              # the hex flats catch the light in bands
    arr = np.clip(np.stack([b, b, b * 1.03], -1), 0, 255)
    m = Image.new("L", big.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=3 * SS, fill=255)
    big = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
    big.putalpha(m)
    nut = downsample(big, w, h)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    x0 = x - w + 2 if left else x - 2
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 2, y - h // 2 + 4, x0 + w + 2, y + h // 2 + 4], radius=3, fill=(0, 0, 0, 150))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))
    im.alpha_composite(nut, (x0, y - h // 2))


FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_def(strip, size):
    """Knob + value readout. The cell is the knob plus a value strip below it (the printed name is in the background)."""
    w, h = CELL_W, size + PILL_DY + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(INK), 17.0), "%d %d %d %d" % ((w - PILL_W) // 2, size + PILL_DY, PILL_W, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def lever_def(strip, w, h, frames):
    children = [focus_child(w, h),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    return component_definition(acts("knob overlay", double_click=False), children, "00000000")


def strip_def(strip, w, h, frames):
    """The STEPS display: a film strip you can drag, with the pattern's name below it."""
    children = [focus_child(w, h + 24),
                entry("strip", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (w, h), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(ACCENT), 18.0), "0 %d %d %d" % (h + 2, w, 22), "No", "Show", "Always")]
    return component_definition(acts("knob overlay", double_click=False), children, "00000000")


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        return wd["cx"] - CELL_W // 2, wd["cy"] - wd["size"] // 2, CELL_W, wd["size"] + PILL_DY + VAL_H
    if k == "lever":
        return wd["cx"] - wd["w"] // 2, wd["top"], wd["w"], wd["h"]
    if k in ("stomp", "button", "led"):
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    if k == "strip":
        return wd["x"], wd["y"], wd["w"], wd["h"] + 24
    return wd["x"], wd["y"], wd["w"], wd["h"]


def build_tui(widgets_by_tab, cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff141312"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            x, y, w, h = widget_box(wd)
            if k == "knob":
                ch.append(entry(p, "knob_%s_%d" % (wd["strip"].split(".")[0], wd["size"]), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k == "lever":
                ch.append(entry(p + " lever", "lever_%s" % wd["strip"].split(".")[0], obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k == "strip":
                ch.append(entry(p + " strip", "strip_%s" % wd["strip"].split(".")[0], obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k == "pill":
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k in ("stomp", "button"):
                on, off = (("stomp_on.png", "stomp_off.png") if k == "stomp" else (wd["on"], wd["off"]))
                ch.append(entry(p, "Button", button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k == "led":
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k == "dip":
                on, off = ("dip_up.png", "dip_down.png") if wd["up_on"] else ("dip_down.png", "dip_up.png")
                ch.append(entry(p, "Button", button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"], pedal_qrects()),
             ("HIDDEN", 1, "bg_hidden.png", widgets_by_tab["face"], hidden_qrects()),
             ("DIPS", 2, "bg_dips.png", widgets_by_tab["dips"], [dip_qrect(g) for g in range(4)]),
             ("MIDI", 3, "bg_midi.png", widgets_by_tab["midi"], [midi_qrect()])]
    for name, fk, bg, widgets, rects in specs:
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), bgc, bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 4), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        x, y, w, h = widget_box(wd)
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], y + s + PILL_DY + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(INK), track=0.5)
        elif k in ("lever", "strip"):
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (x, y))
        elif k == "pill":
            on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"] if wd["n"] > 1 else norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (x, y))
        elif k in ("stomp", "button"):
            on = norm_of(p) >= 0.5
            img = assets["stomp_on.png" if on else "stomp_off.png"] if k == "stomp" else assets[wd["on"] if on else wd["off"]]
            im.alpha_composite(img, (x, y))
        elif k == "led":
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (x, y))
        elif k == "dip":
            on = DEMO.get(p, 0)
            up = (on and wd["up_on"]) or (not on and not wd["up_on"])
            im.alpha_composite(assets["dip_up.png" if up else "dip_down.png"], (x, y))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im




# ------------------------------------------------------------------------------------------------------------------
# Hardware (the kept helpers are above; these are the Backspinz-specific parts)
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, frames=127, sweep=300.0):
    """The pedal's knob from above: a knurled chrome skirt, a white satin cap (a soft sheen to the upper left, a fine
    edge line) and a black line pointer running from the centre across the cap and over the skirt."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.07, big * 0.11, big * 0.97, big * 1.0], fill=(0, 0, 0, 150))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.035)))
    skirt_r = big * 0.465
    base = Image.alpha_composite(base, metal(big, c, c, skirt_r, base=168, amp=62, lobes=2, rot=-40, spin=False))
    d = ImageDraw.Draw(base)
    for k in range(96):                                           # the knurl: bright and dark ticks round the skirt
        an = 2 * math.pi * k / 96
        lit = math.cos(an + math.radians(135))
        col = (255, 255, 255, int(110 + 120 * max(0.0, lit))) if k % 2 == 0 else (40, 42, 48, int(130 + 70 * max(0.0, -lit)))
        d.line([(c + math.cos(an) * skirt_r * 0.80, c + math.sin(an) * skirt_r * 0.80),
                (c + math.cos(an) * skirt_r * 0.995, c + math.sin(an) * skirt_r * 0.995)], fill=col, width=max(1, int(SS * 0.9)))
    d.ellipse([c - skirt_r, c - skirt_r, c + skirt_r, c + skirt_r], outline=(70, 72, 80, 235), width=int(SS * 1.0))
    # the white cap
    cap_r = skirt_r * 0.74
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - c, yy - c
    rr = np.sqrt(dx * dx + dy * dy)
    t = np.clip(0.5 - (dx - dy) / (2.4 * cap_r), 0, 1)             # 0 upper left (bright) .. 1 lower right
    lo = np.array((214, 213, 208), np.float32)
    hi = np.array((253, 252, 249), np.float32)
    cap = hi[None, None, :] + (lo - hi)[None, None, :] * t[..., None]
    cap += (np.clip(1 - np.sqrt((dx + cap_r * 0.30) ** 2 + (dy + cap_r * 0.34) ** 2) / (cap_r * 0.85), 0, 1) ** 2 * 10)[..., None]
    a = np.clip((cap_r - rr) * 1.5, 0, 1) * 255
    base = Image.alpha_composite(base, Image.fromarray(np.concatenate([np.clip(cap, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA"))
    d = ImageDraw.Draw(base)
    d.ellipse([c - cap_r, c - cap_r, c + cap_r, c + cap_r], outline=(120, 118, 112, 240), width=int(SS * 1.1))
    d.ellipse([c - cap_r * 0.96, c - cap_r * 0.96, c + cap_r * 0.96, c + cap_r * 0.96], outline=(255, 255, 255, 120), width=SS)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        an = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        ux, uy = math.cos(an), math.sin(an)
        px, py = -uy, ux
        w_ = big * 0.052

        def quad(rad0, rad1, half):
            return [(c + ux * rad0 + px * half, c + uy * rad0 + py * half), (c + ux * rad1 + px * half, c + uy * rad1 + py * half),
                    (c + ux * rad1 - px * half, c + uy * rad1 - py * half), (c + ux * rad0 - px * half, c + uy * rad0 - py * half)]
        dd.polygon(quad(skirt_r * 0.04, skirt_r * 0.97, w_ / 2), fill=(26, 26, 30, 255))      # the black line, cap to skirt
        dd.ellipse([c + ux * skirt_r * 0.97 - w_ / 2, c + uy * skirt_r * 0.97 - w_ / 2,
                    c + ux * skirt_r * 0.97 + w_ / 2, c + uy * skirt_r * 0.97 + w_ / 2], fill=(26, 26, 30, 255))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def toggle_disc(big, c, pos, cy=None):
    """Mini toggle from above in a black bezel: bezel ring, knurled chrome ring, hex nut, bushing, chrome bat."""
    cy = c if cy is None else cy
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.46 + SS * 2, cy - big * 0.46 + SS * 4, c + big * 0.46 + SS * 2, cy + big * 0.46 + SS * 4],
                               fill=(0, 0, 0, 140))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    d = ImageDraw.Draw(im)
    bez = big * 0.47                                              # the black bezel with a faint top-left edge light
    d.ellipse([c - bez, cy - bez, c + bez, cy + bez], fill=(24, 24, 28, 255))
    d.arc([c - bez + SS, cy - bez + SS, c + bez - SS, cy + bez - SS], 180, 280, fill=(120, 120, 130, 200), width=SS)
    d.ellipse([c - bez * 0.88, cy - bez * 0.88, c + bez * 0.88, cy + bez * 0.88], fill=(12, 12, 14, 255))
    ring_r = big * 0.40
    im = Image.alpha_composite(im, metal(big, c, cy, ring_r, base=150, amp=45, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    for k in range(64):                                           # the knurl
        a = 2 * math.pi * k / 64
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(50 + 70 * max(0.0, lit))) if k % 2 == 0 else (30, 30, 34, int(80 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * ring_r * 0.78, cy + math.sin(a) * ring_r * 0.78),
                (c + math.cos(a) * ring_r * 0.99, cy + math.sin(a) * ring_r * 0.99)], fill=col, width=max(1, int(SS * 0.9)))
    d.ellipse([c - ring_r, cy - ring_r, c + ring_r, cy + ring_r], outline=(40, 40, 44, 220), width=SS)
    hx = hex_points(c, cy, big * 0.30, 0)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hx, fill=255)
    nut = metal(big, c, cy, big * 0.30, base=180, amp=55, lobes=1, rot=-135, spin=False)
    nut.putalpha(ImageChops.multiply(nut.getchannel("A"), m))
    im = Image.alpha_composite(im, nut)
    d = ImageDraw.Draw(im)
    d.polygon(hx, outline=(70, 70, 76, 255))
    im = Image.alpha_composite(im, metal(big, c, cy, big * 0.18, base=170, amp=60, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.10, cy - big * 0.10, c + big * 0.10, cy + big * 0.10], fill=(34, 32, 36, 255))
    tip = (c + pos * big * 0.25, cy)
    if pos:
        for k in range(16, 0, -1):
            t = k / 16
            w_ = big * (0.055 + 0.032 * (1 - t))
            px_ = c + (tip[0] - c) * t
            col = mix((252, 252, 252), (120, 120, 128), 0.2 + 0.55 * (1 - t))
            d.ellipse([px_ - w_, cy - w_, px_ + w_, cy + w_], fill=rgba(col))
    ball = metal(big, tip[0], tip[1], big * (0.088 if pos else 0.115), base=200, amp=50, lobes=1, rot=-135, spin=False)
    im = Image.alpha_composite(im, ball)
    return glaze(im, "ellipse", [tip[0] - big * 0.045, tip[1] - big * 0.06, tip[0] + big * 0.0, tip[1] - big * 0.02], (255, 255, 255, 210))


def lever_strip(legend, positions, w=CELL_W, h=LEV_H, disc=LEV):
    """A toggle cell: a caption on top, the lever disc, then the pedal's printed legend below it (all of it travels inside
    the cell, so the Q-Link frame never cuts it). legend: (caption, caption ink, [words], second line or None, ink)."""
    caption, cap_ink, words, line2, ink = legend
    bw, bh = w * SS, h * SS
    base = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    if caption:
        tracked(d, (bw / 2, 8.5 * SS), caption, font(FONT_SEMI, 16 * SS), rgba(cap_ink), track=1.2 * SS)
    ly = 17 * SS + disc * SS + 4 * SS
    f1 = font(FONT_SEMI, 15 * SS)
    n = len(words)
    xs = [0.5] if n == 1 else ([0.24, 0.76] if n == 2 else [0.17, 0.5, 0.83])
    for word, fx in zip(words, xs):
        tracked(d, (bw * fx, ly + 9 * SS), word, f1, rgba(ink), track=0.4 * SS)
    if line2:
        tracked(d, (bw / 2, ly + 27 * SS), line2, font(FONT_SEMI, 15 * SS), rgba(ink), track=1.4 * SS)
    strip = Image.new("RGBA", (w, h * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        im = base.copy()
        tg = toggle_disc(disc * SS, disc * SS / 2, pos)
        im.alpha_composite(tg, (int(bw / 2 - disc * SS / 2), 17 * SS))
        strip.paste(downsample(im, w, h), (0, fi * h))
    return strip


def small_lever_strip(size, positions):
    big = size * SS
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        strip.paste(downsample(toggle_disc(big, big / 2, pos), size, size), (0, fi * size))
    return strip




# ------------------------------------------------------------------------------------------------------------------
# Face drawing
# ------------------------------------------------------------------------------------------------------------------
def enclosure(im, x0, y0, w, h, top, bot, radius=24, grain=True, seed=1):
    """Rounded satin box: soft drop shadow, a fine grain, a faint top-left edge light."""
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 4, y0 + 7, x0 + w + 4, y0 + h + 7], radius=radius, fill=(0, 0, 0, 170))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    body = np.array(linear(w, h, top, bot, 100), np.float32)
    if grain:
        rng = np.random.default_rng(seed)
        body += rng.normal(0, 1.8, (h, w)).astype(np.float32)[..., None]
    body_im = Image.fromarray(np.clip(body + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body_im, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=(60, 58, 56, 230), width=2)
    hl = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle([x0 + 2, y0 + 2, x0 + w - 3, y0 + h - 3], radius=radius - 2, outline=(255, 255, 255, 60), width=2)
    hm = Image.new("L", im.size, 0)
    ImageDraw.Draw(hm).polygon([(x0, y0), (x0 + w * 0.8, y0), (x0, y0 + h * 0.6)], fill=255)
    hl.putalpha(ImageChops.multiply(hl.getchannel("A"), hm.filter(ImageFilter.GaussianBlur(40))))
    im.alpha_composite(hl)
    return m


def side_jack(im, x, y, left):
    """A jack's nut on the box side, seen edge-on: a tall chrome block standing out past the edge."""
    w, h = 11, 50
    yy, xx = np.mgrid[0:h * SS, 0:w * SS].astype(np.float32)
    u = xx / (w * SS) if left else 1 - xx / (w * SS)
    b = 120 + 110 * np.sin(np.clip(u, 0, 1) * math.pi * 0.9 + 0.2) - 40 * u
    b += 26 * np.sin(yy / (h * SS) * math.pi * 6)
    arr = np.clip(np.stack([b, b, b * 1.03], -1), 0, 255)
    m = Image.new("L", (w * SS, h * SS), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=3 * SS, fill=255)
    big = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
    big.putalpha(m)
    nut = downsample(big, w, h)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    x0 = x - w + 2 if left else x - 2
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 2, y - h // 2 + 4, x0 + w + 2, y + h // 2 + 4], radius=3, fill=(0, 0, 0, 150))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))
    im.alpha_composite(nut, (x0, y - h // 2))


def crate_mark(d, cx, cy, s, col, fill=BODY_LO):
    """Our record crate: an open slatted box seen from the front, a record peeking out."""
    w, h = 26 * s, 17 * s
    d.ellipse([cx - 9 * s, cy - h / 2 - 9 * s, cx + 9 * s, cy - h / 2 + 9 * s], outline=rgba(col), width=max(1, int(1.6 * s)))
    d.ellipse([cx - 2.4 * s, cy - h / 2 - 2.4 * s, cx + 2.4 * s, cy - h / 2 + 2.4 * s], fill=rgba(col))
    d.rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], fill=rgba(fill), outline=rgba(col), width=max(1, int(1.8 * s)))
    for k in (-1, 1):
        d.line([(cx + k * w / 6, cy - h / 2), (cx + k * w / 6, cy + h / 2)], fill=rgba(col), width=max(1, int(1.4 * s)))
    d.line([(cx - w / 2, cy), (cx + w / 2, cy)], fill=rgba(col), width=max(1, int(1.2 * s)))


def record_mark(im, cx, cy, r, label=0.36, arrow_inside=False, grooves=(0.88, 0.80, 0.72, 0.64, 0.56, 0.48)):
    """Our spin: a record caught mid-backspin. A red disc with groove arcs and a sheen, a mustard centre label, and a
    curved arrow turning the wrong way (counter-clockwise) round its upper edge."""
    pad = 14
    size = int((r + pad) * 2)
    big = size * SS
    c = big / 2
    lay = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    R = r * SS
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - R + 3 * SS, c - R + 5 * SS, c + R + 3 * SS, c + R + 5 * SS], fill=(0, 0, 0, 110))
    lay = Image.alpha_composite(lay, sh.filter(ImageFilter.GaussianBlur(3 * SS)))
    d = ImageDraw.Draw(lay)
    d.ellipse([c - R, c - R, c + R, c + R], fill=rgba(RED_M), outline=rgba(RED_D), width=int(1.6 * SS))
    for k, rr in enumerate(grooves):             # grooves: broken arcs, lighter and darker
        a0 = (k * 37) % 360
        for seg in range(3):
            s0 = a0 + seg * 120 + 8
            d.arc([c - R * rr, c - R * rr, c + R * rr, c + R * rr], s0, s0 + 84, fill=rgba(RED_D, 200), width=max(1, int(0.9 * SS)))
        d.arc([c - R * rr, c - R * rr, c + R * rr, c + R * rr], a0 + 200, a0 + 250, fill=(255, 220, 214, 120), width=max(1, int(0.8 * SS)))
    sheen = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).pieslice([c - R * 0.97, c - R * 0.97, c + R * 0.97, c + R * 0.97], 215, 250, fill=(255, 255, 255, 46))
    lay = Image.alpha_composite(lay, sheen)
    d = ImageDraw.Draw(lay)
    L = R * label
    d.ellipse([c - L, c - L, c + L, c + L], fill=rgba(MUSTARD), outline=rgba(MUSTARD_D), width=int(1.2 * SS))
    d.ellipse([c - R * 0.07, c - R * 0.07, c + R * 0.07, c + R * 0.07], fill=rgba(INK_D))
    # the arrow: an arc outside the disc, from the upper right round the top, head turning counter-clockwise (left, down)
    ar = R * 0.92 if arrow_inside else R + 6 * SS
    ink = rgba((250, 240, 232)) if arrow_inside else rgba(INK_D)
    a_start, a_end = (336, 206) if arrow_inside else (322, 214)   # PIL angles run clockwise: going down is counter-clockwise
    d.arc([c - ar, c - ar, c + ar, c + ar], a_end, a_start, fill=ink, width=int((3.6 if arrow_inside else 2.4) * SS))
    th = math.radians(a_end)
    tip = (c + math.cos(th) * ar, c + math.sin(th) * ar)
    tx, ty = math.sin(th), -math.cos(th)         # direction of decreasing angle
    nx, ny = -ty, tx
    hl, hw = (16 if arrow_inside else 8) * SS, (10 if arrow_inside else 5) * SS
    d.polygon([(tip[0] + tx * hl * 0.9, tip[1] + ty * hl * 0.9), (tip[0] + nx * hw, tip[1] + ny * hw), (tip[0] - nx * hw, tip[1] - ny * hw)],
              fill=ink)
    im.alpha_composite(downsample(lay, size, size), (int(cx - size / 2), int(cy - size / 2)))


def arc_text(im, cx, cy, r, theta, text, fnt, fill, track=0.6):
    """Letters set along a circle round (cx, cy) at radius r, centred on angle theta (degrees clockwise from up), each
    letter turned to follow the arc (its top pointing out)."""
    widths = [fnt.getlength(ch) + track for ch in text]
    total = sum(widths)
    a = theta - math.degrees(total / r) / 2
    for ch, wch in zip(text, widths):
        mid = a + math.degrees(wch / r) / 2
        a += math.degrees(wch / r)
        if ch == " ":
            continue
        tile = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text((20, 20), ch, font=fnt, fill=rgba(fill), anchor="mm")
        tile = tile.rotate(-mid, resample=Image.BICUBIC)
        px = cx + math.sin(math.radians(mid)) * r
        py = cy - math.cos(math.radians(mid)) * r
        im.alpha_composite(tile, (int(round(px - 20)), int(round(py - 20))))


def tilde(d, cx, cy, w=22, h=4, col=INK_D):
    pts_ = [(cx - w / 2 + w * k / 24, cy + h * math.sin(2 * math.pi * k / 24)) for k in range(25)]
    d.line(pts_, fill=rgba(col), width=2, joint="curve")


def draw_face(im):
    x0, y0, w, h = FACE_X, FACE_Y, FACE_W, FACE_H
    d = ImageDraw.Draw(im, "RGBA")
    # the red dip banks peeking over the top edge
    for xx in (x0 + 128, x0 + 324):
        d.rounded_rectangle([xx, y0 - 6, xx + 160, y0 + 6], radius=3, fill=rgba(DIP_RED))
        d.line([(xx + 4, y0 - 5), (xx + 156, y0 - 5)], fill=rgba(DIP_RED_HI), width=1)
        for k in range(8):
            sx = xx + 14 + k * 19
            d.rectangle([sx, y0 - 3, sx + 9, y0 + 2], fill=rgba(DIP_RED_LO))
    enclosure(im, x0, y0, w, h, BODY_HI, BODY_LO, radius=28, seed=11)
    for jy in JACK_Y:
        side_jack(im, x0, jy, True)
        side_jack(im, x0 + w, jy, False)
    d = ImageDraw.Draw(im, "RGBA")
    # ---- the collage: Bauhaus blocks in the real face's manner, a big record mid-backspin where the blob is
    d.rectangle([14, 270, 190, 392], fill=rgba(MUSTARD))                          # the mustard block under the first toggle
    d.rectangle([190, 270, 340, 332], fill=rgba(RED_M))                           # a red bar behind the second
    d.rectangle([340, 270, 604, 332], fill=rgba(BLACK_B))                         # and a black one behind the third
    cf = font(FONT_SEMI, 15)
    tracked(d, (COLS[0], 279), "DEPTH", cf, rgba(INK_D), track=1.8)
    tracked(d, (COLS[1], 279), "RATE", cf, rgba((250, 248, 244)), track=1.8)
    for k in range(6):                                                            # thin stripe block between MIX and FEEDBACK
        d.rectangle([396 + k * 8, 64, 396 + k * 8 + 4, 128], fill=rgba(MUSTARD))
    for k in range(6):                                                            # stripe block at the left edge, by the wordmark
        d.rectangle([28 + k * 8, 494, 28 + k * 8 + 4, 532], fill=rgba(MUSTARD))
    # the big record: a red disc (about 232 px) with a tail running down-left to the footswitches, clipped to the box
    rec = Image.new("RGBA", im.size, (0, 0, 0, 0))
    td = ImageDraw.Draw(rec)
    tail = [(392, 552), (252, 598)]
    for (tx_, ty_) in tail:
        td.ellipse([tx_ - 30, ty_ - 30, tx_ + 30, ty_ + 30], fill=rgba(RED_M))
    td.polygon([(392, 522), (392, 582), (252, 628), (252, 568)], fill=rgba(RED_M))
    record_mark(rec, 440, 500, 116, label=0.2, arrow_inside=True, grooves=(0.86, 0.80, 0.74, 0.68, 0.62, 0.56, 0.50, 0.44, 0.38))
    clip = Image.new("L", im.size, 0)
    ImageDraw.Draw(clip).rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=28, fill=255)
    rec.putalpha(ImageChops.multiply(rec.getchannel("A"), clip))
    im.alpha_composite(rec)
    d = ImageDraw.Draw(im, "RGBA")
    # hero lettering: Back in black on the white face, spin in white on the record, the Z in a mustard disc
    bf = mont(90, "ExtraBold")
    d.text((34, 488), "Back", font=bf, fill=rgba(INK_D), anchor="ls")
    sf = mont(60, "ExtraBold")
    d.text((498, 482), "spin", font=sf, fill=rgba((252, 250, 246)), anchor="rs")
    zc = (548, 458)
    d.ellipse([zc[0] - 31, zc[1] - 31, zc[0] + 31, zc[1] + 31], fill=rgba(MUSTARD), outline=rgba(INK_D), width=3)
    d.text((zc[0], zc[1] + 2), "Z", font=mont(42, "ExtraBold"), fill=rgba(INK_D), anchor="mm")
    # the maker mark between the footswitches: a mustard strip, the crate and our name, a black square beside it
    d.rectangle([236, 588, 412, 614], fill=rgba(MUSTARD))
    crate_mark(d, 262, 603, 0.55, INK_D, fill=MUSTARD)
    tracked(d, (280, 602), "GREASYCRATEZ", font(FONT_SEMI, 13), rgba(INK_D), track=0.5, anchor="lm")
    d.rectangle([418, 592, 432, 606], fill=rgba(BLACK_B))
    d.rectangle([166, 596, 178, 608], fill=rgba(RED_M))
    d.rectangle([186, 600, 198, 612], fill=rgba(BLACK_B))
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 18)
    names = (("TIME", "OFFSET"), ("MIX (RAMP)", "BALANCE"), ("FEEDBACK", "FILTER"))
    for col, rows in enumerate(names):
        for name, ky in zip(rows, (K1Y, K2Y)):
            tracked(d, (COLS[col], ky + KNOB // 2 + NAME_DY), name, lab, rgba(INK_D), track=1.4 if len(name) > 8 else 1.8)
    # the bracket linking TIME and OFFSET (the two share the delay's length)
    bx = COLS[0] - 58
    d.line([(bx + 10, K1Y), (bx, K1Y), (bx, K2Y), (bx + 10, K2Y)], fill=rgba(INK_D), width=2, joint="curve")
    # the printed ring round BALANCE: the knob's sweep, ticks at REV, FWD and the ALL zone
    bcx, bcy, br = COLS[1], K2Y, 49
    d.arc([bcx - br, bcy - br, bcx + br, bcy + br], -90 - 140, -90 + 140, fill=rgba(INK_D, 170), width=2)

    def ring(frac):
        a = math.radians(-90 - 150 + 300 * frac)
        return (bcx + math.cos(a) * br, bcy + math.sin(a) * br), (math.cos(a), math.sin(a))
    for frac in (0.0, 0.25, 0.5, 0.82):
        (px, py), (ux, uy) = ring(frac)
        out = 2 if frac == 0.0 else 6                     # the REV OCT tick stays short: BALANCE is printed just below it
        d.line([(px - ux * 3, py - uy * 3), (px + ux * out, py + uy * out)], fill=rgba(INK_D), width=2)
    # the ring words: upright and outside the ring at 14 px (they were 10 px letters bent along the inside of the ring,
    # too small to read on the MPC). REV OCT is stacked on the left, because BALANCE sits under its tick; FWD sits to
    # the right of the top tick, because MIX's value pill fills the space above the ring.
    sm = font(FONT_SEMI, 14)
    for (x, y), word, anc in (((268, 206), "REV", "rm"), ((268, 221), "OCT", "rm"), ((262, 168), "REV", "rm"),
                              ((357, 139), "FWD", "lm"), ((375, 194), "ALL", "lm")):
        tracked(d, (x, y), word, sm, rgba(INK_D), track=1.0, anchor=anc)
    d.arc([bcx - br - 3, bcy - br - 3, bcx + br + 3, bcy + br + 3], -90 - 150 + 300 * 0.62, -90 + 150, fill=rgba(INK_D), width=4)
    # tilde marks either side of FILTER (low-pass left, high-pass right)
    tilde(d, COLS[2] - 56, K2Y, 18, 4)
    tilde(d, COLS[2] + 58, K2Y, 18, 4)
    # jack labels on the sides
    jf = font(FONT_SEMI, 15)
    for txt, x, y, ccw in (("IN", x0 + 14, JACK_Y[0], True), ("MIDI", x0 + 14, JACK_Y[1], True),
                           ("OUT", x0 + w - 13, JACK_Y[0], False), ("EXP / TAP", x0 + w - 13, JACK_Y[1], False)):
        t = rotated_text(txt, jf, rgba(INK_D), track=1.0, pad=2, ccw=ccw)
        im.alpha_composite(t, (int(x - t.width / 2), int(y - t.height / 2)))
    d = ImageDraw.Draw(im, "RGBA")
    # MODULATION bracket under the first two toggles (the words sit in the gap below the Q-Link frames)
    by = LEV_TOP + LEV_H + 11
    xa, xb = COLS[0] - 46, COLS[1] + 46
    d.line([(xa, by - 6), (xa, by), (xb, by), (xb, by - 6)], fill=rgba(INK_D), width=2)
    tracked(d, ((xa + xb) / 2, by + 12), "MODULATION", font(FONT_SEMI, 15), rgba(INK_D), track=3.0)
    # footswitch captions under the LEDs, above the footswitches
    tracked(d, (COLS[0], 537), "TAP", font(FONT_SEMI, 15), rgba(INK_D), track=2)
    tracked(d, (COLS[2], 537), "BYPASS", font(FONT_SEMI, 15), rgba((252, 250, 246)), track=2)


# The small words round the hidden knobs: what the two ends of the travel do
HID_NAMES = (("SEQ RATE", "MOD DEPTH"), ("RAMP WAVE", "MOD RATE"), ("LEVEL", "RAMP"))
HID_PARAMS = (("Seq Rate", "Mod Depth"), ("Ramp Wave", "Mod Rate"), ("Level", "Ramp"))
HID_ENDS = {"SEQ RATE": ("x16", "1/8"), "MOD DEPTH": ("SUBTLE", "INTENSE"), "RAMP WAVE": ("TRI", "SMOOTH"),
            "MOD RATE": ("SLOWER", "FASTER"), "LEVEL": ("OFF", "+4 dB"), "RAMP": ("SLOW", "FAST"),
            "EXPRESSION": ("HEEL", "TOE"), "CLOCK DIV": ("2 BAR", "16TH")}
HID_KNOBS2 = (("EXPRESSION", 884, 462), ("CLOCK DIV", 1048, 462))


def hidden_panel(im, lit):
    """The right half: what the pedal keeps out of sight (the sequence rate, the modulation depth and rate, the octave
    type, the rest or skip, the dry kill, the ramp's waveform) where its face twin stands, and what we added."""
    x0, y0, w, h = HID_X, FACE_Y, HID_W, FACE_H
    enclosure(im, x0, y0, w, h, HID_TOP, HID_BOT, radius=24, seed=23)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0 + 8, y0 + 8, x0 + w - 9, y0 + h - 9], radius=17, outline=rgba(INK, 110), width=1)
    sp = rotated_text("HIDDEN OPTIONS", font(FONT_SEMI, 17), rgba(ACCENT if lit else INK_SOFT), track=4.0, pad=2)
    im.alpha_composite(sp, (int(SPINE_X - sp.width / 2), int(150 - sp.height / 2)))
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 18)
    note = font(FONT_SEMI, 14)

    def knob_words(cx, ky, name):
        tracked(d, (cx, ky + KNOB // 2 + NAME_DY), name, lab, rgba(INK), track=1.4 if len(name) > 8 else 1.8)
        lo, hi = HID_ENDS[name]
        for sgn, word, anc in ((-1, lo, "rm"), (1, hi, "lm")):
            tracked(d, (cx + sgn * (KNOB / 2 - 1), ky + 30), word, note, rgba(NOTE), track=0.3, anchor=anc)
    for col, rows in enumerate(HID_NAMES):
        for name, ky in zip(rows, (K1Y, K2Y)):
            knob_words(HCOLS[col], ky, name)
    for dx in ((HCOLS[0] + HCOLS[1]) // 2, (HCOLS[1] + HCOLS[2]) // 2):
        for yy in range(26, 394, 9):
            d.ellipse([dx - 1, yy, dx + 1, yy + 2], fill=rgba(INK, 120))
    for xx in range(x0 + 26, x0 + w - 24, 9):
        d.ellipse([xx, 402, xx + 2, 404], fill=rgba(INK, 120))
    # the bottom strip: SAVE L / SAVE R at the sides (on the pedal: hold both footswitches), our knobs between
    for cx, t in ((HCOLS[0], "LEFT SLOT"), (HCOLS[2], "RIGHT SLOT")):
        tracked(d, (cx, SAVE_Y - SAVE // 2 - 20), t, lab, rgba(INK), track=1.8)
    tracked(d, (HCOLS[1], 424), "OURS", mont(15, "ExtraBold"), rgba(ACCENT), track=3.0)
    for name, cx, cy in HID_KNOBS2:
        knob_words(cx, cy, name)
    tracked(d, (x0 + w / 2, 598), "LEVEL   RAMP   EXPRESSION   EXP ON   MPC SYNC   CLOCK DIV   SAVE L / R  are ours, not on the pedal",
            font(FONT_MED, 14), rgba(INK_SOFT), track=0.3)


def draw_pedal_tab(hidden_lit):
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    draw_face(im)
    hidden_panel(im, hidden_lit)
    return im


# --- DIPS: the back edge ------------------------------------------------------------------------------------------
DIP_W, DIP_H, DIP_PITCH = 46, 96, 56
DIP_Y = 268
DIP_BANKS = [
    ("RAMP (RED)", ["Ramp Time", "Ramp Offset", "Ramp Balance", "Ramp Filter", "Ramp Feed", "Bounce", "Sweep", "Polarity"],
     ["Time", "Offset", "Balance", "Filter", "Feed", "Bounce", "Sweep", "Polarity"]),
    ("OPTIONS", ["Swap", "Miso", "Spread", "Trails", "Latch", "Feed Type", "Fade Type", "Mod Type Alt"],
     ["Swap", "Miso", "Spread", "Trails", "Latch", "Feed Type", "Fade Type", "Mod Type"]),
]
UP_WHEN_ON = {p for _, ps, _ in DIP_BANKS for p in ps}
BLOCK_W = 8 * DIP_PITCH + 18
BLOCK_X = [168, 168 + BLOCK_W + 60]


def dip_x(bank, k):
    return BLOCK_X[bank] + 9 + k * DIP_PITCH + (DIP_PITCH - DIP_W) // 2


DIP_NOTES = [
    ("TIME ... FEED", "red bank: on = the knob rides the RAMP (or the expression pedal)"),
    ("BOUNCE", "On: the ramp goes up and back.  Off: one ramp, then holds"),
    ("SWEEP", "Up (top): knob .. full.  Down (bottom): 0 .. knob"),
    ("POLARITY", "Up: reverse the ramp's direction.  Down: forward"),
    ("MISO / SPREAD", "Mono in, stereo out  /  a wider stereo image"),
    ("TRAILS", "Echoes ring out after bypass"),
    ("FEED TYPE", "Up: the octave is added after the loop.  Down: inside it"),
    ("FADE / MOD TYPE", "Up: instant steps  /  alternate vibrato and tremolo shapes"),
    ("SWAP / LATCH", "Saved with the preset; no effect in this plugin"),
]


def draw_dips_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, (24, 23, 26), (9, 9, 11), 90).convert("RGBA"))
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (W / 2, 24), "THE BACK EDGE", mont(18, "ExtraBold"), rgba(ACCENT), track=2)
    tracked(d, (W / 2, 46), "dip switches as on the pedal (seen from the top)  -  saved with each preset", font(FONT_MED, 15),
            rgba(INK_SOFT), track=0.6)
    lab = font(FONT_SEMI, 18)
    for b, (bank, _, legends) in enumerate(DIP_BANKS):
        bx = BLOCK_X[b]
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([bx + 4, DIP_Y - 16 + 8, bx + BLOCK_W + 4, DIP_Y + DIP_H + 18 + 8], radius=6, fill=(0, 0, 0, 160))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
        body = linear(BLOCK_W, DIP_H + 34, DIP_RED_HI, DIP_RED, 90).convert("RGBA")
        m = Image.new("L", body.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, body.size[0] - 1, body.size[1] - 1], radius=6, fill=255)
        im.paste(body, (bx, DIP_Y - 16), m)
        d = ImageDraw.Draw(im, "RGBA")
        d.rounded_rectangle([bx, DIP_Y - 16, bx + BLOCK_W - 1, DIP_Y + DIP_H + 17], radius=6, outline=rgba(DIP_RED_LO), width=2)
        for k in range(8):
            x = dip_x(b, k)
            tracked(d, (x + DIP_W / 2, DIP_Y - 7), str(8 - k), font(FONT_SEMI, 13), (255, 220, 214, 220), track=0)
            t = rotated_text(legends[k], lab, rgba(INK), track=1.0)
            im.alpha_composite(t, (int(x + DIP_W / 2 - t.width / 2), DIP_Y - 36 - t.height))
        d = ImageDraw.Draw(im, "RGBA")
        if b == 0:                                     # the bracket over the five targets the ramp can ride
            p0 = dip_x(b, 0) + DIP_W / 2
            p1 = dip_x(b, 4) + DIP_W / 2
            ytop = DIP_Y - 36 - 76
            d.line([(p0 - 8, ytop), (p1 + 8, ytop)], fill=rgba(INK, 220), width=2)
            for k in range(0, 5):
                xx = dip_x(b, k) + DIP_W / 2
                d.line([(xx, ytop), (xx, ytop + 10)], fill=rgba(INK, 220), width=2)
            ey = ytop - 34
            xm = (p0 + p1) / 2
            d.rounded_rectangle([xm - 110, ey - 15, xm + 110, ey + 15], radius=6, outline=rgba(INK, 220), width=2)
            tracked(d, (xm, ey), "Ramp Targets", font(FONT_SEMI, 17), rgba(INK), track=0.8)
            d.line([(xm, ey + 15), (xm, ytop)], fill=rgba(INK, 200), width=2)
        sx = bx - 70 if b == 0 else bx + BLOCK_W + 14
        d.rounded_rectangle([sx, DIP_Y + 2, sx + 56, DIP_Y + DIP_H - 2], radius=6, outline=rgba(INK, 220), width=2)
        tracked(d, (sx + 28, DIP_Y + 26), "on", font(FONT_SEMI, 18), rgba(INK), track=1)
        tracked(d, (sx + 28, DIP_Y + DIP_H - 26), "off", font(FONT_SEMI, 18), rgba(INK), track=1)
        tracked(d, (bx + BLOCK_W / 2, DIP_Y + DIP_H + 40), bank, mont(16, "ExtraBold"), rgba(ACCENT), track=2)
    nf, bf = font(FONT_MED, 15), font(FONT_SEMI, 15)
    y0 = DIP_Y + DIP_H + 80
    for i, (k, txt) in enumerate(DIP_NOTES):
        col, row = i // 5, i % 5
        x = 24 + col * 628
        y = y0 + row * 22
        d.text((x, y), k, font=bf, fill=rgba(ACCENT))
        d.text((x + 140, y), txt, font=nf, fill=rgba(INK, 235))
    return im


# --- MIDI ---------------------------------------------------------------------------------------------------------
MIDI_ROW_Y = 150
MIDI_X = [150, 380, 610]


def draw_midi_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    enclosure(im, 10, 6, 740, HT - 12, HID_TOP, HID_BOT, radius=22, seed=5)
    enclosure(im, 768, 6, 502, HT - 12, OUT_TOP, OUT_BOT, radius=18, seed=6)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (380, 32), "MIDI  &  TEMPO", mont(19, "ExtraBold"), rgba(ACCENT), track=2)
    lab = font(FONT_SEMI, 17)
    for x, n in zip(MIDI_X, ("EXPRESSION", "CLOCK DIV", "MIDI CH")):
        tracked(d, (x, MIDI_ROW_Y + KNOB // 2 + NAME_DY), n, lab, rgba(INK), track=1.4)
    d.rounded_rectangle([40, 76, 720, 268], radius=10, outline=rgba(ACCENT, 200), width=2)
    cap = font(FONT_SEMI, 17)
    for (x, y, t) in ((150, 300, "MPC TEMPO (SYNC)"), (150, 400, "EXPRESSION PEDAL"), (520, 300, "SAVE PRESET SLOT")):
        tracked(d, (x, y), t, cap, rgba(INK), track=1.6)
    crate_mark(d, 590, 440, 1.6, ACCENT, fill=HID_BOT)
    tiny = font(FONT_MED, 15)
    notes = ["MPC Sync on: the delay time follows the MPC's tempo at CLOCK DIV while the song plays.",
             "Exp On: EXPRESSION moves the knobs whose red dip is on; with none on, it moves MIX.",
             "Save stores the current settings in the preset toggle's L or R slot (the toggle recalls them).",
             "The pedal's own CC chart is on the right (see docs/CC-MAP.md)."]
    for i, t in enumerate(notes):
        d.text((24, 518 + i * 22), t, font=tiny, fill=rgba(INK, 220))
    tracked(d, (1019, 30), "PEDAL CC MAP", mont(18, "ExtraBold"), rgba(ACCENT), track=2)
    tracked(d, (1019, 52), "as in the pedal's MIDI chart (knobs 0-127)", font(FONT_MED, 14), rgba(INK_SOFT), track=0.6)
    rows = [("14", "TIME"), ("15", "MIX"), ("16", "FEEDBACK"), ("17", "OFFSET"), ("18", "BALANCE"), ("19", "FILTER"),
            ("20", "RAMP"), ("21", "MOD CTRL 0-2"), ("22", "MOD TYPE 0-2"), ("23", "SEQUENCE 0-2"), ("24-33", "hidden knobs"),
            ("51", "MIDI CLOCK"), ("93", "TAP"), ("100", "EXPRESSION"), ("102", "ENGAGE"), ("105/106", "FREEZE / HALF"),
            ("61-78", "the dips")]
    cf, nf = font(FONT_SEMI, 15), font(FONT_SEMI, 15)
    for i, (c, n) in enumerate(rows):
        col, row = i // 9, i % 9
        x = 786 + col * 244
        y = 78 + row * 50
        d.rounded_rectangle([x, y, x + 64, y + 26], radius=6, fill=rgba(ACCENT))
        tracked(d, (x + 32, y + 13), c, cf, rgba(DARK), track=0.5)
        d.text((x + 72, y + 4), n, font=nf, fill=rgba(INK, 230))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table
# ------------------------------------------------------------------------------------------------------------------
LEVERS = {  # strip name -> (legend, positions, caption ink)
    "lev_mctrl": (("", INK_D, ["SYNC", "OFF", "FREE"], None, INK_D), [-1, 0, 1]),
    "lev_mtype": (("", INK_D, ["VIB", "TREM", "FREQ"], None, INK_D), [-1, 0, 1]),
    "lev_seq": (("", INK_D, ["RUN", "OFF", "ENV"], "SEQUENCE", INK_D), [-1, 0, 1]),
    "lev_oct": (("OCT TYPE", ACCENT, ["DOWN", "BOTH", "UP"], None, INK), [-1, 0, 1]),
    "lev_space": (("SEQ SPACE", ACCENT, ["REST", "SKIP"], None, INK), [-1, 1]),
    "lev_dry": (("DRY KILL", ACCENT, ["OFF", "KILL"], None, INK), [-1, 1]),
}


def face_widgets():
    """PEDAL / HIDDEN tabs (the same screen)."""
    wg = []
    face_knobs = (("Time", "Offset"), ("Mix", "Balance"), ("Feedback", "Filter"))
    for col in range(3):
        for r, ky in enumerate((K1Y, K2Y)):
            wg.append(dict(kind="knob", param=face_knobs[col][r], cx=COLS[col], cy=ky, size=KNOB, strip="knob_face.png"))
    for col, (p, strip) in enumerate((("Mod Ctrl", "lev_mctrl"), ("Mod Type", "lev_mtype"), ("Sequence", "lev_seq"))):
        wg.append(dict(kind="lever", param=p, cx=COLS[col], top=LEV_TOP, w=CELL_W, h=LEV_H, strip=strip + ".png", frames=3))
    wg.append(dict(kind="lever", param="Preset", cx=COLS[1], top=PRE_Y - PRE // 2, w=PRE, h=PRE, strip="lev_preset.png", frames=3))
    wg.append(dict(kind="led", param="Tap", cx=COLS[0], cy=LED_Y, size=LEDS, strip="led_red.png", frames=2))
    wg.append(dict(kind="led", param="Preset", cx=COLS[1], cy=LED_Y, size=LEDS, strip="led_preset.png", frames=3))
    wg.append(dict(kind="led", param="Engage", cx=COLS[2], cy=LED_Y, size=LEDS, strip="led_red.png", frames=2))
    wg.append(dict(kind="stomp", param="Tap", cx=COLS[0], cy=FS_Y, size=FS))
    wg.append(dict(kind="stomp", param="Engage", cx=COLS[2], cy=FS_Y, size=FS))
    wg.append(dict(kind="pill", param="Freeze", idx=1, n=1, x=158, y=552, w=80, h=26, img="pill_frz", text="FREEZE",
                   col=BLACK_B, text_on=(250, 248, 244)))
    wg.append(dict(kind="pill", param="Half Speed", idx=1, n=1, x=398, y=552, w=78, h=26, img="pill_half", text="HALF",
                   col=BLACK_B, text_on=(250, 248, 244)))
    for col, ps in enumerate(HID_PARAMS):
        for p, ky in zip(ps, (K1Y, K2Y)):
            wg.append(dict(kind="knob", param=p, cx=HCOLS[col], cy=ky, size=KNOB, strip="knob_face.png"))
    for col, (p, strip, fr) in enumerate((("Oct Type", "lev_oct", 3), ("Seq Space", "lev_space", 2), ("Dry Kill", "lev_dry", 2))):
        wg.append(dict(kind="lever", param=p, cx=HCOLS[col], top=LEV_TOP, w=140, h=LEV_H, strip=strip + ".png", frames=fr))
    for p, (nm, cx, cy) in zip(("Expression", "Clock Div"), HID_KNOBS2):
        wg.append(dict(kind="knob", param=p, cx=cx, cy=cy, size=KNOB, strip="knob_face.png"))
    wg.append(dict(kind="pill", param="Exp Active", idx=1, n=1, x=HID_KNOBS2[0][1] - 50, y=552, w=100, h=30, img="pill_exp", text="EXP ON"))
    wg.append(dict(kind="pill", param="MPC Sync", idx=1, n=1, x=HID_KNOBS2[1][1] - 54, y=552, w=108, h=30, img="pill_sync", text="MPC SYNC"))
    wg.append(dict(kind="button", param="Save Left", cx=HCOLS[0], cy=SAVE_Y, size=SAVE, on="btn_savel_on.png", off="btn_savel_off.png"))
    wg.append(dict(kind="button", param="Save Right", cx=HCOLS[2], cy=SAVE_Y, size=SAVE, on="btn_saver_on.png", off="btn_saver_off.png"))
    return wg


def dips_widgets():
    wg = []
    for b, (_, params, _) in enumerate(DIP_BANKS):
        for k, p in enumerate(params):
            wg.append(dict(kind="dip", param=p, x=dip_x(b, k), y=DIP_Y, w=DIP_W, h=DIP_H, up_on=p in UP_WHEN_ON))
    return wg


def midi_widgets():
    wg = []
    for x, p in zip(MIDI_X, ("Expression", "Clock Div", "MIDI Ch")):
        wg.append(dict(kind="knob", param=p, cx=x, cy=MIDI_ROW_Y, size=KNOB, strip="knob_face.png"))
    for k, t in enumerate(("FREE", "MPC")):
        wg.append(dict(kind="pill", param="MPC Sync", idx=k, n=2, x=40 + k * 122, y=322, w=114, h=40, img="pill_ms_%d" % k, text=t))
    wg.append(dict(kind="pill", param="Exp Active", idx=1, n=1, x=96, y=422, w=104, h=40, img="pill_exp2", text="EXP ON"))
    wg.append(dict(kind="pill", param="Save Left", idx=1, n=1, x=420, y=322, w=96, h=44, img="pill_savel", text="SAVE L"))
    wg.append(dict(kind="pill", param="Save Right", idx=1, n=1, x=526, y=322, w=96, h=44, img="pill_saver", text="SAVE R"))
    return wg




# Q-Link columns (one bank per column, Bank Direction "Column": each column read top to bottom)
FACE_COLS = [["Time", "Offset", "Mod Ctrl"], ["Mix", "Balance", "Mod Type"], ["Feedback", "Filter", "Sequence"],
             ["Tap", "Preset", "Engage", "Freeze"]]
HID_COLS = [["Seq Rate", "Mod Depth", "Oct Type"], ["Ramp Wave", "Mod Rate", "Seq Space"], ["Level", "Ramp", "Dry Kill"]]
COL_TOP = K1Y - KNOB // 2 - 6
COL_BOT = LEV_TOP + LEV_H + 3
FACE_FRAMES = [(40, COLS[0] + QHALF), (COLS[1] - QHALF, COLS[1] + QHALF), (COLS[2] - QHALF + 8, COLS[2] + QHALF - 8)]


def pedal_qrects():
    """One frame per strip of the pedal; the printed lettering all sits inside a frame or in the gaps between them."""
    rects = ["%d %d %d %d" % (l, COL_TOP, r - l, COL_BOT - COL_TOP) for l, r in FACE_FRAMES]
    l, r = COLS[0] - FS // 2 - 8, COLS[2] + FS // 2 + 8
    t, btm = LED_Y - LEDS // 2 - 3, FS_Y + FS // 2 + 3
    return rects + ["%d %d %d %d" % (l, t, r - l, btm - t)]


def hidden_qrects():
    return ["%d %d %d %d" % (cx - HHALF, COL_TOP, 2 * HHALF, COL_BOT - COL_TOP) for cx in HCOLS]


def dip_qrect(g):
    b, k0 = g // 2, (g % 2) * 4
    x0 = dip_x(b, k0) - 6
    x1 = dip_x(b, k0 + 3) + DIP_W + 6
    return "%d %d %d %d" % (x0, DIP_Y - 6, x1 - x0, DIP_H + 12)


def midi_qrect():
    x0 = MIDI_X[0] - CELL_W // 2 - 6
    x1 = MIDI_X[2] + CELL_W // 2 + 6
    y0 = MIDI_ROW_Y - KNOB // 2 - 6
    return "%d %d %d %d" % (x0, y0, x1 - x0, KNOB + PILL_DY + VAL_H + 12)


def build_qlinks():
    def qmap_cols(cols):
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    dips = [DIP_BANKS[0][1][0:4], DIP_BANKS[0][1][4:8], DIP_BANKS[1][1][0:4], DIP_BANKS[1][1][4:8]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(FACE_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(HID_COLS))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(dips))),
               obj(("Tab", 4), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols([["Expression", "Clock Div", "MIDI Ch"]]))),
               obj(("Tab", 5), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap_cols([["Level", "Time", "Mix", "Feedback"], ["Offset", "Balance", "Filter", "Ramp"],
                      ["Mod Depth", "Mod Rate", "Seq Rate", "Clock Div"], ["Mod Ctrl", "Mod Type", "Sequence", "Engage"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 100, "Time": 77, "Mix": 51, "Feedback": 64, "Offset": 0, "Balance": 48, "Filter": 64, "Mod Ctrl": 2, "Mod Type": 2,
        "Sequence": 0, "Tap": 0, "Preset": 1, "Engage": 1, "Freeze": 0, "Half Speed": 0, "Ramp Wave": 0, "Mod Depth": 64,
        "Seq Rate": 70, "Mod Rate": 56, "Oct Type": 1, "Seq Space": 1, "Dry Kill": 0, "Ramp": 64, "Expression": 0, "Exp Active": 0,
        "MPC Sync": 0, "Clock Div": 4, "Ramp Time": 1, "Bounce": 1, "Sweep": 1, "MIDI Ch": 2, "Miso": 1}
KNOB_RANGE = {"MIDI Ch": (1, 16), "Clock Div": (0, 8)}
DEMO_TEXT = {"Level": "+0.0 dB", "Time": "456 ms", "Mix": "40 %", "Feedback": "50 %", "Offset": "Off", "Balance": "Forward",
             "Filter": "Flat", "Ramp Wave": "Triangle", "Mod Depth": "50 %", "Seq Rate": "x1", "Mod Rate": "x3.2", "Ramp": "1.4 s",
             "Expression": "0", "Clock Div": "Eighth", "MIDI Ch": "2"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in KNOB_RANGE:
        lo, hi = KNOB_RANGE[p]
        return (v - lo) / (hi - lo)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    return v / 127.0




def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        n = p["name"]
        if n in CHOICES and p.get("choices") and p["choices"] != CHOICES[n]:
            sys.exit("make_skin: choices of %s differ: %s" % (n, p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_face.png", knob_strip(KNOB))
    for name, (legend, positions) in LEVERS.items():
        save(name + ".png", lever_strip(legend, positions, w=140 if name in ("lev_oct", "lev_space", "lev_dry") else CELL_W))
    save("lev_preset.png", small_lever_strip(PRE, [-1, 0, 1]))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_red.png", led_strip(LEDS, [None, RED_LED]))
    save("led_preset.png", led_strip(LEDS, [RED_LED, None, RED_LED]))
    for wd in face_widgets() + midi_widgets():
        if wd["kind"] == "pill":
            momentary = wd["param"] in ("Save Left", "Save Right")
            col = wd.get("col", ACCENT)
            ton = wd.get("text_on", DARK)
            save(wd["img"] + "_on.png", pill_button(wd["text"], not momentary, wd["w"], wd["h"], col, text_on=ton, lamp=not momentary))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], col, text_on=ton, lamp=not momentary))
    for side in "LR":
        save("btn_save%s_on.png" % side.lower(), round_button(SAVE, "SAVE " + side, True, colour=ACCENT, fpx=18))
        save("btn_save%s_off.png" % side.lower(), round_button(SAVE, "SAVE " + side, False, colour=ACCENT, fpx=18))
    save("dip_down.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_up.png", dip_switch(False, DIP_W, DIP_H))

    def pill_img(pw, rgba_):
        big = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=rgba_)
        return downsample(big, pw, VAL_H)

    bg_pedal, bg_hidden = draw_pedal_tab(False), draw_pedal_tab(True)
    bg_dips, bg_midi = draw_dips_tab(), draw_midi_tab()
    for bg, widgets in ((bg_pedal, face_widgets()), (bg_hidden, face_widgets()), (bg_midi, midi_widgets())):
        for wd in widgets:
            if wd["kind"] == "knob":
                x = wd["cx"] - PILL_W // 2
                y = wd["cy"] - wd["size"] // 2 + wd["size"] + PILL_DY
                bg.alpha_composite(pill_img(PILL_W, (28, 28, 32, 200)), (x, y))
                ImageDraw.Draw(bg, "RGBA").line([(x + 8, y + VAL_H), (x + PILL_W - 8, y + VAL_H)], fill=(255, 255, 255, 26), width=1)
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_hidden.png", bg_hidden), ("bg_dips.png", bg_dips), ("bg_midi.png", bg_midi)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in face_widgets() + midi_widgets():
        if wd["kind"] == "knob":
            name = "knob_%s_%d" % (wd["strip"].split(".")[0], wd["size"])
            cell_defs.setdefault(name, knob_cell_def(wd["strip"], wd["size"]))
        if wd["kind"] == "lever":
            name = "lever_%s" % wd["strip"].split(".")[0]
            cell_defs.setdefault(name, lever_def(wd["strip"], wd["w"], wd["h"], wd["frames"]))
    tui = build_tui({"face": face_widgets(), "dips": dips_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, face_widgets(), pedal_qrects()),
                                 ("HIDDEN", bg_hidden, face_widgets(), hidden_qrects()),
                                 ("DIPS", bg_dips, dips_widgets(), [dip_qrect(0)]),
                                 ("MIDI", bg_midi, midi_widgets(), [midi_qrect()])):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Backspinz - %s.png" % name))
            render_preview(bg, wg, assets).convert("RGB").save(os.path.join(a.preview, "Backspinz - %s (clean).png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Backspinz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
