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
import gc_mark     # noqa: E402  the Greasy.wtf mark
import face3d      # noqa: E402  the PEDAL / HIDDEN page as a 3D scene (tools/stomp3d)
import stomp3d     # noqa: E402
import skin        # noqa: E402  (tools/stomp3d/skin.py)

CHASSIS = os.path.join(HERE, "chassis")
CH = None           # stomp3d.Chassis, loaded in main()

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

# The PEDAL / HIDDEN geometry lives in tools/face3d.py; these are the DIPS and MIDI pages
KNOB = 78
NAME_DY = 10                  # printed name centre below the knob's bottom edge
PILL_DY, VAL_H, PILL_W = 21, 18, 92
CELL_W = 110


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


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        return wd["cx"] - CELL_W // 2, wd["cy"] - wd["size"] // 2, CELL_W, wd["size"] + PILL_DY + VAL_H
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
            if skin.baked(wd):
                ch.append(skin.entry_for(wd, H, remap))
                continue
            x, y, w, h = widget_box(wd)
            if k == "knob":
                ch.append(entry(p, "knob_%s_%d" % (wd["strip"].split(".")[0], wd["size"]), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k in ("pill", "legend"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k == "dip":
                on, off = ("dip_up.png", "dip_down.png") if wd["up_on"] else ("dip_down.png", "dip_up.png")
                ch.append(entry(p, "Button", button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"], pedal_qrects(widgets_by_tab["face"])),
             ("HIDDEN", 1, "bg_pedal.png", widgets_by_tab["face"], hidden_qrects(widgets_by_tab["face"])),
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
        if skin.baked(wd):
            skin.preview(im, wd, assets, norm_of, DEMO_TEXT.get(p, str(DEMO.get(p, ""))), font(FONT_SEMI, 20), VALUE_COL)
            continue
        x, y, w, h = widget_box(wd)
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], y + s + PILL_DY + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(INK), track=0.5)
        elif k in ("pill", "legend"):
            on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"] if wd["n"] > 1 else norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (x, y))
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


def draw_pedal_tab():
    return CH.background()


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
    gc_mark.stamp(im, 540, 420, 104, ACCENT)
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
def face_widgets():
    """PEDAL / HIDDEN tabs (the same screen), in FLAT page positions: tools/face3d.py builds the 3D scene from this table
    and skin.place() moves every control to where it landed on the baked page."""
    F, wg = face3d, []

    def knob(param, x, y, size=F.KNOB, dy=F.KN_DY):
        wg.append(dict(kind="knob", param=param, cx=x, cy=y + dy, wy=y + F.WIN_DY - (0 if dy else 6), size=size,
                       style="chrome", ww=F.WIN_W, wh=F.WIN_H))

    def toggle(param, x, words, img, ink, hi, on_ink, pos=(-1, 0, 1)):
        """A chrome toggle and its choices under it (each lights up when chosen, and can be touched)."""
        wg.append(dict(kind="lever", param=param, cx=x, cy=F.TOG_Y, pos=pos, s=.92, frames=len(words)))
        for k, (t, dx, w) in enumerate(words):
            wg.append(dict(kind="legend", param=param, idx=k, n=len(words), x=int(x + dx - w / 2), y=F.LEG_Y - F.LEG_H // 2, w=w, h=F.LEG_H,
                           img="%s_%d" % (img, k), text=t, fg=ink, hi=hi, on_fg=on_ink, size=18, track=.6))

    for col, names in enumerate((("Time", "Offset"), ("Mix", "Balance"), ("Feedback", "Filter"))):
        knob(names[0], F.COLS[col], F.K1Y)
        knob(names[1], F.COLS[col], F.K2Y, F.RING_KNOB if names[1] == "Balance" else F.KNOB)
    toggle("Mod Ctrl", F.COLS[0], (("SYNC", -50, 52), ("OFF", 0, 44), ("FREE", 49, 50)), "lg_mctrl", F.INK, F.INK, F.PAPER)
    toggle("Mod Type", F.COLS[1], (("VIB", -51, 42), ("TREM", -1, 54), ("FREQ", 54, 52)), "lg_mtype", F.INK, F.INK, F.PAPER)
    toggle("Sequence", F.COLS[2], (("RUN", -48, 46), ("OFF", 0, 46), ("ENV", 46, 44)), "lg_seq", F.INK, F.INK, F.PAPER)
    wg.append(dict(kind="lever", param="Preset", cx=F.COLS[1], cy=F.PRE_Y, pos=(-1, 0, 1), s=.8, frames=3))
    wg.append(dict(kind="led", param="Tap", id="Tap led", cx=F.COLS[0], cy=F.LED_Y, colors=[RED_LED], strip="led_tap.png", frames=2))
    wg.append(dict(kind="led", param="Preset", id="Preset led", cx=F.COLS[1], cy=F.LED_Y, colors=[RED_LED], strip="led_preset.png", frames=3,
                   order=(1, 0, 1)))                                      # lit on both stored slots, dark on LIVE
    wg.append(dict(kind="led", param="Engage", id="Engage led", cx=F.COLS[2], cy=F.LED_Y, colors=[RED_LED], strip="led_engage.png", frames=2))
    wg.append(dict(kind="stomp", param="Tap", cx=F.COLS[0], cy=F.FS_Y, size=F.FS))
    wg.append(dict(kind="stomp", param="Engage", cx=F.COLS[2], cy=F.FS_Y, size=F.FS))

    def key(param, text, img, x0, w, y, h):
        """A push key with its lamp at the left end."""
        wg.append(dict(kind="led", param=param, id=param + " lamp", cx=x0 + 9, cy=y, r=5.4, colors=[RED_LED], strip="led_%s.png" % img, frames=2))
        wg.append(dict(kind="button", param=param, cx=x0 + 19 + (w - 19) / 2, cy=y, w=w - 19, h=h, text=text, sizes=[17], lit=(246, 196, 96), glow=.7,
                       ink=F.PAPER, ink_on=F.INK, on="pill_%s_on.png" % img, off="pill_%s_off.png" % img))

    key("Freeze", "FREEZE", "frz", 161, 94, F.KEY_Y, 30)
    key("Half Speed", "HALF", "half", 396, 80, F.KEY_Y, 30)
    for col, (a, b) in enumerate((("Seq Rate", "Mod Depth"), ("Ramp Wave", "Mod Rate"), ("Level", "Ramp"))):
        knob(a, F.HCOLS[col], F.K1Y, F.HKNOB)
        knob(b, F.HCOLS[col], F.K2Y, F.HKNOB)
    hid = (F.HTEXT, F.ACCENT, F.INK)
    toggle("Oct Type", F.HCOLS[0], (("DOWN", -57, 58), ("BOTH", 2, 54), ("UP", 51, 38)), "lg_oct", *hid)
    toggle("Seq Space", F.HCOLS[1], (("REST", -34, 54), ("SKIP", 34, 54)), "lg_space", *hid, pos=(-1, 1))
    toggle("Dry Kill", F.HCOLS[2], (("OFF", -34, 54), ("KILL", 34, 54)), "lg_dry", *hid, pos=(-1, 1))
    for p, x in zip(("Expression", "Clock Div"), F.O_X):
        knob(p, x, F.O_KY, F.SMALL_KNOB, 0)
    key("Exp Active", "EXP ON", "exp", F.O_X[0] - 52, 100, F.O_KEY_Y, 30)
    key("MPC Sync", "MPC SYNC", "sync", F.O_X[1] - 58, 112, F.O_KEY_Y, 30)
    for p, x, t in (("Save Left", F.HCOLS[0], "SAVE L"), ("Save Right", F.HCOLS[2], "SAVE R")):
        wg.append(dict(kind="button", param=p, cx=x, cy=F.SAVE_Y, size=F.SAVE, text=t, sizes=[18.5], lit=(246, 196, 96), ink=F.ACCENT, ink_on=F.INK,
                       on="btn_%s_on.png" % p.lower().replace(" ", ""), off="btn_%s_off.png" % p.lower().replace(" ", "")))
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
VALUE_COL = (245, 243, 236)


def pedal_qrects(face):
    """One frame per strip of the pedal, round the controls as they landed; SEQUENCE is inside its column's frame."""
    out = [skin.qrect(face, c, pad=4, ch=CH) for c in FACE_COLS]
    x, y, w, h = map(int, out[2].split())
    bottom = CH.at(face3d.COLS[2], face3d.LEG_Y + 22 + 7)[1] + 4
    out[2] = "%d %d %d %d" % (x, y, w, max(h, int(bottom - y)))
    return out


def hidden_qrects(face):
    return [skin.qrect(face, c, ch=CH) for c in HID_COLS]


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
    ap.add_argument("--scene", help="only write the 3D scene for tools/stomp3d/bake.py into this folder")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if a.scene:
        face3d.build(face_widgets()).export(a.scene)
        return
    global CH
    CH = stomp3d.Chassis(CHASSIS)
    face = skin.place(CH, face_widgets())
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_face.png", knob_strip(KNOB))
    skin.save_parts(CH, face, save, {"chrome": dict(color=(24, 24, 28), width=4.6, edge=(255, 255, 255, 120), r1=.77)}, FONT_SEMI)
    for wd in midi_widgets():
        if wd["kind"] == "pill":
            momentary = wd["param"] in ("Save Left", "Save Right")
            col = wd.get("col", ACCENT)
            ton = wd.get("text_on", DARK)
            save(wd["img"] + "_on.png", pill_button(wd["text"], not momentary, wd["w"], wd["h"], col, text_on=ton, lamp=not momentary))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], col, text_on=ton, lamp=not momentary))
    save("dip_down.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_up.png", dip_switch(False, DIP_W, DIP_H))

    def pill_img(pw, rgba_):
        big = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=rgba_)
        return downsample(big, pw, VAL_H)

    bg_pedal = draw_pedal_tab()
    bg_dips, bg_midi = draw_dips_tab(), draw_midi_tab()
    for bg, widgets in ((bg_midi, midi_widgets()),):
        for wd in widgets:
            if wd["kind"] == "knob":
                x = wd["cx"] - PILL_W // 2
                y = wd["cy"] - wd["size"] // 2 + wd["size"] + PILL_DY
                bg.alpha_composite(pill_img(PILL_W, (28, 28, 32, 200)), (x, y))
                ImageDraw.Draw(bg, "RGBA").line([(x + 8, y + VAL_H), (x + PILL_W - 8, y + VAL_H)], fill=(255, 255, 255, 26), width=1)
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_dips.png", bg_dips), ("bg_midi.png", bg_midi)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in midi_widgets():
        if wd["kind"] == "knob":
            name = "knob_%s_%d" % (wd["strip"].split(".")[0], wd["size"])
            cell_defs.setdefault(name, knob_cell_def(wd["strip"], wd["size"]))
    cell_defs.update(skin.defs(face, VALUE_COL, 22.0))
    tui = build_tui({"face": face, "dips": dips_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, face, pedal_qrects(face)),
                                 ("HIDDEN", bg_pedal, face, hidden_qrects(face)),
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
