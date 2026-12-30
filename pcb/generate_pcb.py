#!/usr/bin/env python3
"""
Generates Carvera-ready single-sided Gerber (B_Cu, Edge_Cuts), Excellon Drill (.drl),
and an SVG visual preview for the Goal Tender 38-pin ESP32 + CC1101 carrier PCB.
"""
import os
import json
import math
import re
import zipfile
import xml.etree.ElementTree as ET

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(OUT_DIR)
os.makedirs(OUT_DIR, exist_ok=True)

# Board dimensions (mm), centered at (0, 0) -> matches goal_tender_case.scad standoffs
BW, BH = 62.0, 96.0
MOUNT_HOLES = [(-26.0, -44.0), (26.0, -44.0), (-26.0, 44.0), (26.0, 44.0)]

# ESP32 38-pin (0.9" = 22.86mm row spacing, 19 pins/side, USB at bottom -Y)
# Pin index 0 = bottom (-Y, near USB), Pin index 18 = top (+Y, near antenna)
ESP_X_L = -11.43
ESP_X_R = 11.43
ESP_Y0 = -43.0
PITCH = 2.54

LEFT_NAMES = [
    "5V", "CMD", "SD3", "SD2", "P13", "GND", "P12", "P14", "P27", "P26",
    "P25", "P33", "P32", "P35", "P34", "SVN", "SVP", "EN", "3V3"
]
RIGHT_NAMES = [
    "CLK", "SD0", "SD1", "P15", "P2", "P0", "P4", "P16", "P17",
    "P5", "P18", "P19", "GND", "P21", "RX", "TX", "P22", "P23", "GND"
]

pads = []  # (x, y, pad_d, drill_d, label)
traces = []  # list of [(x, y), ...]

esp_l = {}
esp_r = {}
for i in range(19):
    y = ESP_Y0 + i * PITCH
    esp_l[LEFT_NAMES[i] if LEFT_NAMES[i] != "GND" else f"GND_L{i}"] = (ESP_X_L, y)
    esp_r[RIGHT_NAMES[i] if RIGHT_NAMES[i] != "GND" else f"GND_R{i}"] = (ESP_X_R, y)
    pads.append((ESP_X_L, y, 2.0, 0.95, f"L{i+1}:{LEFT_NAMES[i]}"))
    pads.append((ESP_X_R, y, 2.0, 0.95, f"R{i+1}:{RIGHT_NAMES[i]}"))

# CC1101 2x4 Header at top (SMA pointing +Y)
# Looking from TOP of PCB:
# Bottom row (y=24): Pin1=GND(-3.81), Pin3=GDO0(-1.27), Pin5=SCK(+1.27), Pin7=MISO(+3.81)
# Top row    (y=26.54): Pin2=3V3(-3.81), Pin4=CSN(-1.27), Pin6=MOSI(+1.27), Pin8=GDO2(+3.81)
CC_Y_BOT = 24.0
CC_Y_TOP = CC_Y_BOT + PITCH
cc_pins = {
    "GND":  (-3.81, CC_Y_BOT),
    "3V3":  (-3.81, CC_Y_TOP),
    "GDO0": (-1.27, CC_Y_BOT),
    "CSN":  (-1.27, CC_Y_TOP),
    "SCK":  (1.27,  CC_Y_BOT),
    "MOSI": (1.27,  CC_Y_TOP),
    "MISO": (3.81,  CC_Y_BOT),
    "GDO2": (3.81,  CC_Y_TOP),
}
for name, (x, y) in cc_pins.items():
    pads.append((x, y, 2.0, 0.95, f"CC:{name}"))

# 3x 2-pin Button Headers along left edge (x = -24.5, 2.54mm pitch)
btn_headers = {
    "UP":   ((-24.5, -32.84), (-24.5, -30.30)),  # P13, GND
    "DOWN": ((-24.5, -27.76), (-24.5, -25.22)),  # P12, GND
    "STOP": ((-24.5, -22.68), (-24.5, -20.14)),  # P14, GND
}
for bname, (p_sig, p_gnd) in btn_headers.items():
    pads.append((p_sig[0], p_sig[1], 2.2, 1.0, f"{bname}_SIG"))
    pads.append((p_gnd[0], p_gnd[1], 2.2, 1.0, f"{bname}_GND"))

# 4x M3 Mounting Holes
for mx, my in MOUNT_HOLES:
    pads.append((mx, my, 5.4, 3.2, "M3"))

# ============================================================================
# Single-Sided Bottom Copper Traces (Mathematically Zero Crossings!)
# ============================================================================
# 1. Button signals (left side: P13, P12, P14 -> UP, DOWN, STOP)
traces.append([esp_l["P13"], btn_headers["UP"][0]])
traces.append([esp_l["P12"], btn_headers["DOWN"][0]])
traces.append([esp_l["P14"], btn_headers["STOP"][0]])

# Button GND bus -> ESP32 GND_L5 (stays strictly on left side of ESP32)
traces.append([
    btn_headers["UP"][1],
    esp_l["GND_L5"],
])
traces.append([
    btn_headers["UP"][1],
    (-27.5, btn_headers["UP"][1][1]),
    (-27.5, btn_headers["DOWN"][1][1]),
    btn_headers["DOWN"][1],
])
traces.append([
    (-27.5, btn_headers["DOWN"][1][1]),
    (-27.5, btn_headers["STOP"][1][1]),
    btn_headers["STOP"][1],
])

# 2. CC1101 Power:
# 3V3 goes LEFT around top-left of ESP32 -> top row of CC1101 (never crosses GND)
traces.append([
    esp_l["3V3"],
    (-16.0, esp_l["3V3"][1]),
    (-16.0, CC_Y_TOP),
    cc_pins["3V3"],
])
# GND goes RIGHT from GND_L5 into the empty center corridor (x = -3.81) -> straight up to CC:GND
traces.append([
    esp_l["GND_L5"],
    (-3.81, esp_l["GND_L5"][1]),
    cc_pins["GND"],
])

# 3. CC1101 SPI & GDO0 (all from right side of ESP32, >= 2.0mm center-to-center spacing)
# P4 (GDO0, idx 6) -> inner-most channel
traces.append([
    esp_r["P4"],
    (4.0, esp_r["P4"][1]),
    (4.0, 14.0),
    (-1.27, 14.0),
    cc_pins["GDO0"],
])
# P5 (CSN, idx 9) -> outer-right channel around top of CC1101
traces.append([
    esp_r["P5"],
    (17.0, esp_r["P5"][1]),
    (17.0, 31.5),
    (-1.27, 31.5),
    cc_pins["CSN"],
])
# P18 (SCK, idx 10)
traces.append([
    esp_r["P18"],
    (6.0, esp_r["P18"][1]),
    (6.0, 16.5),
    (1.27, 16.5),
    cc_pins["SCK"],
])
# P19 (MISO, idx 11)
traces.append([
    esp_r["P19"],
    (8.0, esp_r["P19"][1]),
    (8.0, 19.0),
    (3.81, 19.0),
    cc_pins["MISO"],
])
# P23 (MOSI, idx 17) -> exits right to x=14.5 to clear top-right GND (idx 18)
traces.append([
    esp_r["P23"],
    (14.5, esp_r["P23"][1]),
    (14.5, 29.0),
    (1.27, 29.0),
    cc_pins["MOSI"],
])

# ============================================================================
# Export Gerber (RS-274X, mm, 4.4 format) — Full 2-Layer PTH Fab Package
# (All traces stay on B_Cu so it works for both PCBWay 2-layer PTH & Carvera!)
# ============================================================================
def gcoord(v):
    return f"{int(round(v * 10000))}"

def pad_aperture(pd):
    return "D11" if abs(pd - 2.0) < 0.05 else "D12" if abs(pd - 2.2) < 0.05 else "D13"

# 1. Bottom Copper (B_Cu): all pads + all traces
bcu_lines = [
    "%FSLAX44Y44*%",
    "%MOMM*%",
    "%LPD*%",
    "%ADD10C,0.7000*%",  # Trace aperture: 0.7mm
    "%ADD11C,2.0000*%",  # Header pad: 2.0mm
    "%ADD12C,2.2000*%",  # Button terminal pad: 2.2mm
    "%ADD13C,5.4000*%",  # M3 mounting pad: 5.4mm
    "G01*",
]
for x, y, pd, dd, _ in pads:
    bcu_lines.append(f"{pad_aperture(pd)}*")
    bcu_lines.append(f"X{gcoord(x)}Y{gcoord(y)}D03*")

bcu_lines.append("D10*")
for tr in traces:
    bcu_lines.append(f"X{gcoord(tr[0][0])}Y{gcoord(tr[0][1])}D02*")
    for pt in tr[1:]:
        bcu_lines.append(f"X{gcoord(pt[0])}Y{gcoord(pt[1])}D01*")
bcu_lines.append("M02*")

with open(os.path.join(OUT_DIR, "goal_tender_carrier-B_Cu.gbr"), "w") as f:
    f.write("\n".join(bcu_lines) + "\n")

# 2. Top Copper (F_Cu): matching PTH pads for strong 2-layer solder joints
fcu_lines = [
    "%FSLAX44Y44*%",
    "%MOMM*%",
    "%LPD*%",
    "%ADD11C,2.0000*%",  # Header pad: 2.0mm
    "%ADD12C,2.2000*%",  # Button terminal pad: 2.2mm
    "%ADD13C,5.4000*%",  # M3 mounting pad: 5.4mm
    "G01*",
]
for x, y, pd, dd, _ in pads:
    fcu_lines.append(f"{pad_aperture(pd)}*")
    fcu_lines.append(f"X{gcoord(x)}Y{gcoord(y)}D03*")
fcu_lines.append("M02*")

with open(os.path.join(OUT_DIR, "goal_tender_carrier-F_Cu.gbr"), "w") as f:
    f.write("\n".join(fcu_lines) + "\n")

# 3. Top & Bottom Soldermask Openings (F_Mask, B_Mask): pad + 0.10mm expansion
mask_lines = [
    "%FSLAX44Y44*%",
    "%MOMM*%",
    "%LPD*%",
    "%ADD11C,2.1000*%",  # Header mask opening
    "%ADD12C,2.3000*%",  # Button terminal mask opening
    "%ADD13C,5.5000*%",  # M3 mounting mask opening
    "G01*",
]
for x, y, pd, dd, _ in pads:
    mask_lines.append(f"{pad_aperture(pd)}*")
    mask_lines.append(f"X{gcoord(x)}Y{gcoord(y)}D03*")
mask_lines.append("M02*")
mask_text = "\n".join(mask_lines) + "\n"
for mfile in ("goal_tender_carrier-F_Mask.gbr", "goal_tender_carrier-B_Mask.gbr"):
    with open(os.path.join(OUT_DIR, mfile), "w") as f:
        f.write(mask_text)

# 4. Edge Cuts Gerber
x0, x1 = -BW / 2, BW / 2
y0, y1 = -BH / 2, BH / 2
edge_lines = [
    "%FSLAX44Y44*%",
    "%MOMM*%",
    "%LPD*%",
    "%ADD10C,0.2000*%",
    "D10*",
    "G01*",
    f"X{gcoord(x0)}Y{gcoord(y0)}D02*",
    f"X{gcoord(x1)}Y{gcoord(y0)}D01*",
    f"X{gcoord(x1)}Y{gcoord(y1)}D01*",
    f"X{gcoord(x0)}Y{gcoord(y1)}D01*",
    f"X{gcoord(x0)}Y{gcoord(y0)}D01*",
    "M02*",
]
with open(os.path.join(OUT_DIR, "goal_tender_carrier-Edge_Cuts.gbr"), "w") as f:
    f.write("\n".join(edge_lines) + "\n")

# Excellon Drill File (Metric)
drl_lines = [
    "M48",
    "METRIC,TZ",
    "T1C0.950",
    "T2C1.000",
    "T3C3.200",
    "%",
]
for tool, target_d in [("T1", 0.95), ("T2", 1.0), ("T3", 3.2)]:
    drl_lines.append(tool)
    for x, y, pd, dd, _ in pads:
        if abs(dd - target_d) < 0.01:
            drl_lines.append(f"X{x:.3f}Y{y:.3f}")
drl_lines.append("M30")
with open(os.path.join(OUT_DIR, "goal_tender_carrier.drl"), "w") as f:
    f.write("\n".join(drl_lines) + "\n")

# ============================================================================
# Red Hawk Logo Gerber (Top Silkscreen / Carvera V-Bit Engrave Layer)
# Placed in open top-left area (-20.5, +36.0), ~14mm wide
# ============================================================================
def parse_svg_path_to_polylines(d_str, steps=4):
    tokens = re.findall(r"[MCLZ]|[-+]?\d*\.?\d+", d_str)
    polys = []
    cur = []
    idx = 0
    cmd = None
    last_pt = (0.0, 0.0)
    while idx < len(tokens):
        t = tokens[idx]
        if t in ("M", "C", "L", "Z"):
            cmd = t
            idx += 1
            if cmd == "Z":
                if cur:
                    cur.append(cur[0])
                    polys.append(cur)
                    cur = []
            continue
        if cmd in ("M", "L"):
            x, y = float(tokens[idx]), float(tokens[idx + 1])
            idx += 2
            if cmd == "M":
                if cur:
                    polys.append(cur)
                cur = [(x, y)]
            else:
                cur.append((x, y))
            last_pt = (x, y)
        elif cmd == "C":
            x1, y1 = float(tokens[idx]), float(tokens[idx + 1])
            x2, y2 = float(tokens[idx + 2]), float(tokens[idx + 3])
            x3, y3 = float(tokens[idx + 4]), float(tokens[idx + 5])
            idx += 6
            x0, y0 = last_pt
            for s in range(1, steps + 1):
                u = s / steps
                mu = 1.0 - u
                px = (mu**3)*x0 + 3*(mu**2)*u*x1 + 3*mu*(u**2)*x2 + (u**3)*x3
                py = (mu**3)*y0 + 3*(mu**2)*u*y1 + 3*mu*(u**2)*y2 + (u**3)*y3
                cur.append((px, py))
            last_pt = (x3, y3)
    if cur:
        polys.append(cur)
    return polys

svg_logo_path = os.path.join(REPO_DIR, "case", "redhawk_logo.svg")
logo_polys_mm = []
if os.path.exists(svg_logo_path):
    svg_tree = ET.parse(svg_logo_path)
    LOGO_SCALE = 0.68
    LOGO_CX, LOGO_CY = -12.5, 40.5
    for p_el in svg_tree.getroot().findall(".//{http://www.w3.org/2000/svg}path"):
        d_attr = p_el.attrib.get("d", "")
        for sub in parse_svg_path_to_polylines(d_attr, steps=3):
            if len(sub) >= 2:
                pts = [(LOGO_CX + sx * LOGO_SCALE, LOGO_CY - sy * LOGO_SCALE) for (sx, sy) in sub]
                simp = [pts[0]]
                for pt in pts[1:]:
                    if math.hypot(pt[0] - simp[-1][0], pt[1] - simp[-1][1]) >= 0.10:
                        simp.append(pt)
                if len(simp) >= 2:
                    logo_polys_mm.append(simp)

FONT = {
    'h': [[(0, 0), (0, 1)], [(0, 0.55), (0.25, 0.65), (0.7, 0.65), (0.85, 0.5), (0.85, 0)]],
    'o': [[(0.42, 0.65), (0.12, 0.58), (0, 0.32), (0.12, 0.07), (0.42, 0), (0.72, 0.07), (0.85, 0.32), (0.72, 0.58), (0.42, 0.65)]],
    'p': [[(0, -0.35), (0, 0.65)], [(0, 0.52), (0.25, 0.65), (0.65, 0.65), (0.85, 0.45), (0.85, 0.2), (0.65, 0), (0.25, 0), (0, 0.13)]],
    'i': [[(0.35, 0), (0.35, 0.65)], [(0.35, 0.85), (0.35, 0.96)]],
    's': [[(0.8, 0.55), (0.55, 0.65), (0.2, 0.65), (0.05, 0.5), (0.2, 0.35), (0.65, 0.3), (0.82, 0.15), (0.65, 0), (0.2, 0), (0.02, 0.1)]],
    't': [[(0.35, 0.92), (0.35, 0.12), (0.5, 0), (0.75, 0.05)], [(0.1, 0.65), (0.65, 0.65)]],
    '.': [[(0.25, 0), (0.40, 0), (0.40, 0.12), (0.25, 0.12), (0.25, 0)]],
    'c': [[(0.8, 0.52), (0.55, 0.65), (0.2, 0.65), (0.02, 0.35), (0.2, 0), (0.55, 0), (0.8, 0.13)]],
    'm': [[(0, 0), (0, 0.65)], [(0, 0.52), (0.2, 0.65), (0.42, 0.52), (0.42, 0)], [(0.42, 0.52), (0.65, 0.65), (0.85, 0.52), (0.85, 0)]],
    'E': [[(0.85, 1), (0, 1), (0, 0), (0.85, 0)], [(0, 0.5), (0.65, 0.5)]],
    'S': [[(0.85, 0.85), (0.65, 1), (0.2, 1), (0.02, 0.8), (0.2, 0.55), (0.7, 0.45), (0.88, 0.2), (0.65, 0), (0.2, 0), (0, 0.15)]],
    'P': [[(0, 0), (0, 1), (0.65, 1), (0.85, 0.82), (0.85, 0.62), (0.65, 0.48), (0, 0.48)]],
    '3': [[(0.05, 0.85), (0.25, 1), (0.65, 1), (0.85, 0.82), (0.65, 0.55), (0.35, 0.55)], [(0.65, 0.55), (0.88, 0.35), (0.88, 0.18), (0.65, 0), (0.25, 0), (0.05, 0.15)]],
    '2': [[(0.05, 0.82), (0.25, 1), (0.65, 1), (0.85, 0.82), (0.85, 0.6), (0.02, 0), (0.88, 0)]],
    'C': [[(0.85, 0.82), (0.6, 1), (0.25, 1), (0.02, 0.7), (0.02, 0.3), (0.25, 0), (0.6, 0), (0.85, 0.18)]],
    '1': [[(0.2, 0.8), (0.45, 1), (0.45, 0)], [(0.15, 0), (0.75, 0)]],
    '0': [[(0.45, 1), (0.12, 0.85), (0, 0.5), (0.12, 0.15), (0.45, 0), (0.78, 0.15), (0.9, 0.5), (0.78, 0.85), (0.45, 1)]],
    'U': [[(0, 1), (0, 0.2), (0.2, 0), (0.65, 0), (0.85, 0.2), (0.85, 1)]],
    'D': [[(0, 0), (0, 1), (0.55, 1), (0.85, 0.72), (0.85, 0.28), (0.55, 0), (0, 0)]],
    'N': [[(0, 0), (0, 1), (0.85, 0), (0.85, 1)]],
    'T': [[(0.42, 0), (0.42, 1)], [(0, 1), (0.85, 1)]],
    'B': [[(0, 0), (0, 1), (0.6, 1), (0.8, 0.85), (0.8, 0.65), (0.6, 0.52), (0, 0.52)], [(0.6, 0.52), (0.85, 0.38), (0.85, 0.15), (0.6, 0), (0, 0)]],
    'V': [[(0, 1), (0.42, 0), (0.85, 1)]],
    'G': [[(0.85, 0.82), (0.6, 1), (0.25, 1), (0.02, 0.7), (0.02, 0.3), (0.25, 0), (0.65, 0), (0.85, 0.2), (0.85, 0.45), (0.5, 0.45)]],
}

def make_text_paths(text, x_start, y_base, char_w=1.55, char_h=2.8, gap=0.35):
    paths = []
    cx = x_start
    for ch in text:
        strokes = FONT.get(ch, [])
        w_scale = 0.6 * char_w if ch in ('i', '.') else char_w
        for st in strokes:
            paths.append([(cx + px * char_w, y_base + py * char_h) for (px, py) in st])
        cx += w_scale + gap
    return paths

url_polys_mm = make_text_paths("hoophoist.com", x_start=-1.5, y_base=39.0, char_w=1.55, char_h=2.8, gap=0.35)

rev_polys_mm = make_text_paths("V2", x_start=16.5, y_base=-45.5, char_w=1.3, char_h=2.2, gap=0.4)

label_polys_mm = (
    make_text_paths("ESP32", x_start=-4.2, y_base=-22.0, char_w=1.3, char_h=2.2, gap=0.4)
    + make_text_paths("USB", x_start=-2.5, y_base=-46.8, char_w=1.3, char_h=2.2, gap=0.4)
    + make_text_paths("CC1101", x_start=-5.0, y_base=18.5, char_w=1.3, char_h=2.2, gap=0.4)
    + make_text_paths("UP", x_start=-20.5, y_base=-32.6, char_w=1.3, char_h=2.2, gap=0.4)
    + make_text_paths("DN", x_start=-20.5, y_base=-27.5, char_w=1.3, char_h=2.2, gap=0.4)
    + make_text_paths("STP", x_start=-20.5, y_base=-22.4, char_w=1.3, char_h=2.2, gap=0.4)
    + make_text_paths("3V3", x_start=-21.0, y_base=1.8, char_w=1.3, char_h=2.2, gap=0.4)
    + rev_polys_mm
)

def emit_silkscreen(filename, polys, mirror_x=False):
    lines = [
        "%FSLAX44Y44*%",
        "%MOMM*%",
        "%LPD*%",
        "%ADD10C,0.2000*%",
        "D10*",
        "G01*",
    ]
    for poly in polys:
        if len(poly) >= 2:
            x0_p = -poly[0][0] if mirror_x else poly[0][0]
            lines.append(f"X{gcoord(x0_p)}Y{gcoord(poly[0][1])}D02*")
            for px, py in poly[1:]:
                px_m = -px if mirror_x else px
                lines.append(f"X{gcoord(px_m)}Y{gcoord(py)}D01*")
    lines.append("M02*")
    with open(os.path.join(OUT_DIR, filename), "w") as f:
        f.write("\n".join(lines) + "\n")

f_silk_polys = logo_polys_mm + url_polys_mm + label_polys_mm
b_silk_polys = logo_polys_mm + url_polys_mm + rev_polys_mm

emit_silkscreen("goal_tender_carrier-F_SilkS.gbr", f_silk_polys, mirror_x=False)
emit_silkscreen("goal_tender_carrier-B_SilkS.gbr", b_silk_polys, mirror_x=True)

# 5. Package 8-file PCBWay Gerber Zip
gerber_files = [
    "goal_tender_carrier-F_Cu.gbr",
    "goal_tender_carrier-B_Cu.gbr",
    "goal_tender_carrier-F_Mask.gbr",
    "goal_tender_carrier-B_Mask.gbr",
    "goal_tender_carrier-F_SilkS.gbr",
    "goal_tender_carrier-B_SilkS.gbr",
    "goal_tender_carrier-Edge_Cuts.gbr",
    "goal_tender_carrier.drl",
]
zip_path = os.path.join(OUT_DIR, "hoophoist_pcbway_gerbers.zip")
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for gf in gerber_files:
        zf.write(os.path.join(OUT_DIR, gf), arcname=gf)

# SVG Visual Preview (Top-down X-ray view)
svg = [
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-BW/2-6} {-BH/2-6} {BW+12} {BH+12}" width="420" height="620" style="background:#0f172a;">',
    f'<rect x="{-BW/2}" y="{-BH/2}" width="{BW}" height="{BH}" fill="#14532d" stroke="#facc15" stroke-width="0.4" rx="2"/>',
]
# Flip Y for SVG (+Y up in PCB -> -Y in SVG)
for tr in traces:
    pts = " ".join(f"{x:.2f},{-y:.2f}" for x, y in tr)
    svg.append(f'<polyline points="{pts}" fill="none" stroke="#f59e0b" stroke-width="0.7" stroke-linecap="round" stroke-linejoin="round"/>')
for poly in logo_polys_mm:
    pts = " ".join(f"{x:.2f},{-y:.2f}" for x, y in poly)
    svg.append(f'<polyline points="{pts}" fill="none" stroke="#ef4444" stroke-width="0.24" stroke-linecap="round" stroke-linejoin="round"/>')
for poly in url_polys_mm + label_polys_mm:
    pts = " ".join(f"{x:.2f},{-y:.2f}" for x, y in poly)
    svg.append(f'<polyline points="{pts}" fill="none" stroke="#f8fafc" stroke-width="0.22" stroke-linecap="round" stroke-linejoin="round"/>')
for x, y, pd, dd, lbl in pads:
    svg.append(f'<circle cx="{x:.2f}" cy="{-y:.2f}" r="{pd/2:.2f}" fill="#fbbf24"/>')
    svg.append(f'<circle cx="{x:.2f}" cy="{-y:.2f}" r="{dd/2:.2f}" fill="#0f172a"/>')
svg.append("</svg>")
with open(os.path.join(OUT_DIR, "wiring_preview.svg"), "w") as f:
    f.write("\n".join(svg) + "\n")

# Verify zero segment crossings between non-adjacent traces
def segs_intersect(a, b, c, d):
    def ccw(p1, p2, p3):
        return (p3[1]-p1[1])*(p2[0]-p1[0]) > (p2[1]-p1[1])*(p3[0]-p1[0])
    # Skip if sharing an endpoint (same net junction)
    if a in (c, d) or b in (c, d):
        return False
    return (ccw(a, c, d) != ccw(b, c, d)) and (ccw(a, b, c) != ccw(a, b, d))

all_segs = []
for ti, tr in enumerate(traces):
    for j in range(len(tr) - 1):
        all_segs.append((ti, tr[j], tr[j+1]))

crossings = 0
for i in range(len(all_segs)):
    for j in range(i + 1, len(all_segs)):
        ti, a, b = all_segs[i]
        tj, c, d = all_segs[j]
        if ti != tj and segs_intersect(a, b, c, d):
            print(f"WARNING: Crossing between trace {ti} ({a}->{b}) and trace {tj} ({c}->{d})")
            crossings += 1

def point_to_seg_dist(px, py, a, b):
    ax, ay = a
    bx, by = b
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 == 0.0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))

def is_same_pt(p, q, tol=1e-3):
    return abs(p[0] - q[0]) < tol and abs(p[1] - q[1]) < tol

# Trace-to-non-endpoint-pad edge clearance check (trace half-width = 0.35mm)
TRACE_HALF_W = 0.35
MIN_CLEARANCE = 0.40
pad_violations = 0
min_pad_clearance = float("inf")
for ti, tr in enumerate(traces):
    start_pt, end_pt = tr[0], tr[-1]
    for px, py, pd, dd, lbl in pads:
        if is_same_pt((px, py), start_pt) or is_same_pt((px, py), end_pt):
            continue
        for j in range(len(tr) - 1):
            d = point_to_seg_dist(px, py, tr[j], tr[j + 1]) - (pd / 2.0 + TRACE_HALF_W)
            if d < min_pad_clearance:
                min_pad_clearance = d
            if d < MIN_CLEARANCE:
                print(f"DRC ERROR: Trace {ti} too close to pad {lbl} ({px:.2f}, {py:.2f}): clearance={d:.3f}mm")
                pad_violations += 1

# Silkscreen-to-pad clearance check (silkscreen half-width + margin = 0.15mm)
silk_hits = 0
for layer_name, polys, mirror_x in [("F_SilkS", f_silk_polys, False), ("B_SilkS", b_silk_polys, True)]:
    for poly in polys:
        pts = [(-p[0] if mirror_x else p[0], p[1]) for p in poly]
        for j in range(len(pts) - 1):
            for px, py, pd, dd, lbl in pads:
                d = point_to_seg_dist(px, py, pts[j], pts[j + 1])
                if d < (pd / 2.0 + 0.15):
                    print(f"DRC ERROR: {layer_name} overlaps pad {lbl} ({px:.2f}, {py:.2f}): dist={d:.3f}mm")
                    silk_hits += 1

print(f"Crossing check: {crossings} crossings detected.")
print(f"Pad clearance check: {pad_violations} violations (min edge clearance: {min_pad_clearance:.3f}mm).")
print(f"Silkscreen check: {silk_hits} silkscreen pad hits.")

# Netlist confirmation (right-row pins numbered #1..#19 from top, opposite 3V3)
print("Verified right-row pinout (#1 = top opposite 3V3, #19 = bottom near USB):")
for target in ["GND", "P23", "P19", "P18", "P5", "P4"]:
    matches = [f"#{19 - i} (idx {i})" for i, name in enumerate(RIGHT_NAMES) if name == target]
    print(f"  {target:>3}: {', '.join(matches)}")

if crossings > 0 or pad_violations > 0 or silk_hits > 0:
    raise SystemExit(1)

print(f"Generated Carvera PCB files in {OUT_DIR}:")
for fn in sorted(os.listdir(OUT_DIR)):
    print(" -", fn)
