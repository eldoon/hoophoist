#!/usr/bin/env python3
"""
HoopHoist Gen 2 PCB #1 — 30-Pin DOIT ESP32 DEVKITV1 (60 x 68 mm)
Exports:
  - 8-file 2-layer PTH Gerber + Excellon drill package (all traces on B_Cu)
  - pcb/gen2_esp32_30pin/hoophoist_gen2_esp32_pcbway_gerbers.zip
  - pcb/gen2_esp32_30pin/wiring_preview.svg
Shared mechanical envelope with Gen 2 D1 Mini PCB:
  - 60.0 x 68.0 mm, M3 holes at (+/-25.0, +/-29.0)
  - DC-005 5.5x2.1mm 5V barrel jack flush at y=-34.0 (x=-11.5)
  - Backup 5V/GND solder pads, 1N5819 Schottky diode, 100uF cap
  - Left-side 6-pin button header (x=-26.2)
  - Right-side E07-M1101D CC1101 2x4 header (x=+19.0, y=-20.5/-17.96)
"""
import json
import math
import os
import re
import zipfile
import xml.etree.ElementTree as ET

PCB_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(PCB_DIR)
OUT_DIR = os.path.join(PCB_DIR, "gen2_esp32_30pin")
os.makedirs(OUT_DIR, exist_ok=True)

BW, BH = 60.0, 68.0
MOUNT_HOLES = [(-25.0, -29.0), (25.0, -29.0), (-25.0, 29.0), (25.0, 29.0)]
PITCH = 2.54

# 30-pin DOIT ESP32 DEVKITV1 (15 pins/side, 25.4mm row spacing, USB pointing -Y)
ESP_CX = -8.5
ESP_X_L = ESP_CX - 12.7   # -21.2
ESP_X_R = ESP_CX + 12.7   # +4.2
ESP_Y0 = -12.0            # idx 0 (USB end) -> idx 14 at +23.56

LEFT_NAMES = [
    "VIN", "GND", "D13", "D12", "D14", "D27", "D26", "D25",
    "D33", "D32", "D35", "D34", "VN", "VP", "EN"
]
RIGHT_NAMES = [
    "3V3", "GND", "D15", "D2", "D4", "RX2", "TX2", "D5",
    "D18", "D19", "D21", "RX0", "TX0", "D22", "D23"
]

pads = []   # (x, y, pad_d, drill_d, label)
traces = [] # (net, [(x, y), ...], width)

esp_l, esp_r = {}, {}
for i in range(15):
    y = ESP_Y0 + i * PITCH
    esp_l[LEFT_NAMES[i]] = (ESP_X_L, y)
    esp_r[RIGHT_NAMES[i]] = (ESP_X_R, y)
    pads.append((ESP_X_L, y, 1.9, 0.95, f"L:{LEFT_NAMES[i]}"))
    pads.append((ESP_X_R, y, 1.9, 0.95, f"R:{RIGHT_NAMES[i]}"))

# Shared E07-M1101D CC1101 2x4 Header (facing +Y into copper-free antenna bay)
CC_CX = 19.0
CC_Y_BOT = -20.5
CC_Y_TOP = CC_Y_BOT + PITCH  # -17.96
cc_pins = {
    "GND":  (CC_CX - 3.81, CC_Y_BOT),
    "3V3":  (CC_CX - 3.81, CC_Y_TOP),
    "GDO0": (CC_CX - 1.27, CC_Y_BOT),
    "CSN":  (CC_CX - 1.27, CC_Y_TOP),
    "SCK":  (CC_CX + 1.27, CC_Y_BOT),
    "MOSI": (CC_CX + 1.27, CC_Y_TOP),
    "MISO": (CC_CX + 3.81, CC_Y_BOT),
    "GDO2": (CC_CX + 3.81, CC_Y_TOP),
}
for name, (x, y) in cc_pins.items():
    pads.append((x, y, 1.9, 0.95, f"CC:{name}"))

# Shared Left-Side 6-Pin Button Header
BTN_X = -26.2
btn_pins = {
    "GND0": (BTN_X, -9.46),
    "UP":   (BTN_X, -6.92),
    "DN":   (BTN_X, -4.38),
    "STP":  (BTN_X, -1.84),
    "GND1": (BTN_X,  0.70),
    "GND2": (BTN_X,  3.24),
}
for name, (x, y) in btn_pins.items():
    pads.append((x, y, 2.0, 1.0, f"BTN:{name}"))

# Shared DC-005 5.5x2.1mm 5V Barrel Jack (front flush at y=-34.0)
DC_CX = -11.5
dc_pins = {
    "POS": (DC_CX, -20.5),
    "NEG": (DC_CX, -26.7),
    "SW":  (DC_CX + 4.7, -24.0),
}
pads.append((dc_pins["POS"][0], dc_pins["POS"][1], 3.0, 1.6, "DC:+5V"))
pads.append((dc_pins["NEG"][0], dc_pins["NEG"][1], 3.0, 1.6, "DC:GND"))
pads.append((dc_pins["SW"][0],  dc_pins["SW"][1],  2.8, 1.5, "DC:SW"))

# Shared Backup 5V / GND Solder Pads (left of DC-005)
pw_pos = (-19.2, -20.5)
pw_gnd = (-19.2, -23.04)
pads.append((pw_pos[0], pw_pos[1], 2.2, 1.05, "PAD:+5V"))
pads.append((pw_gnd[0], pw_gnd[1], 2.2, 1.05, "PAD:GND"))

# 1N5819 Schottky Diode (DO-41 axial)
d_anode = (-16.0, -18.5)
d_cathode = (-16.0, -12.0)
pads.append((d_anode[0], d_anode[1], 2.0, 0.95, "D1:A"))
pads.append((d_cathode[0], d_cathode[1], 2.0, 0.95, "D1:K"))

# 100uF 3V3 Decoupling Cap near CC1101
cap_p = (10.5, -14.0)
cap_n = (10.5, -16.54)
pads.append((cap_p[0], cap_p[1], 1.8, 0.85, "C1:+"))
pads.append((cap_n[0], cap_n[1], 1.8, 0.85, "C1:-"))

# Shared 4x M3 Mounting Holes
for mx, my in MOUNT_HOLES:
    pads.append((mx, my, 5.2, 3.2, "M3"))

# ============================================================================
# Single-Sided B_Cu Traces (Zero Crossings)
# ============================================================================
# 1. Left-side buttons
traces.append(("GND",  [btn_pins["GND0"], esp_l["GND"]], 0.70))
traces.append(("UP",   [btn_pins["UP"],   esp_l["D13"]], 0.65))
traces.append(("DN",   [btn_pins["DN"],   esp_l["D12"]], 0.65))
traces.append(("STP",  [btn_pins["STP"],  esp_l["D14"]], 0.65))
traces.append(("GND",  [btn_pins["GND0"], (-28.3, -9.46), (-28.3, 3.24), btn_pins["GND2"]], 0.70))
traces.append(("GND",  [(-28.3, 0.70), btn_pins["GND1"]], 0.70))

# 2. Power: DC-005 + Backup 5V -> 1N5819 -> ESP32 VIN
traces.append(("5V",   [dc_pins["POS"], (-16.0, -20.5), d_anode], 0.85))
traces.append(("5V",   [pw_pos, (-16.0, -20.5)], 0.80))
traces.append(("VIN",  [d_cathode, esp_l["VIN"]], 0.85))
traces.append(("GND",  [pw_gnd, (-19.2, -26.7), dc_pins["NEG"]], 0.80))
traces.append(("GND",  [dc_pins["NEG"], (-6.8, -26.7), dc_pins["SW"]], 0.80))
traces.append(("GND",  [dc_pins["SW"], (-6.8, -9.46), esp_l["GND"]], 0.75))

# 3. CC1101 Upper Bundle (3V3, CSN, MOSI)
traces.append(("3V3",  [esp_r["3V3"], (15.19, -12.00), cc_pins["3V3"]], 0.75))
traces.append(("3V3",  [(10.5, -12.00), cap_p], 0.65))
traces.append(("CSN",  [esp_r["D5"], (9.0, 5.78), (9.0, -9.8), (17.73, -9.8), cc_pins["CSN"]], 0.65))
traces.append(("MOSI", [esp_r["D23"], (11.0, 23.56), (11.0, -7.8), (20.27, -7.8), cc_pins["MOSI"]], 0.65))

# 4. CC1101 Lower Bundle (GND, GDO0, SCK, MISO)
traces.append(("GND",  [esp_r["GND"], (1.5, -9.46), (1.5, -22.2), (15.19, -22.2), cc_pins["GND"]], 0.70))
traces.append(("GND",  [(10.5, -22.2), cap_n], 0.60))
traces.append(("GDO0", [esp_r["D4"], (-0.2, -1.84), (-0.2, -23.6), (17.73, -23.6), cc_pins["GDO0"]], 0.65))
traces.append(("SCK",  [esp_r["D18"], (-1.9, 8.32), (-1.9, -25.0), (20.27, -25.0), cc_pins["SCK"]], 0.65))
traces.append(("MISO", [esp_r["D19"], (-3.6, 10.86), (-3.6, -26.4), (22.81, -26.4), cc_pins["MISO"]], 0.65))

# Export flat list for Carvera script compatibility
export_traces = [pts for _, pts, _ in traces]

# ============================================================================
# Silkscreen (Red Hawk Logo + hoophoist.com + GEN2 ESP32 + Labels)
# ============================================================================
def parse_svg_path_to_polylines(d_str, steps=3):
    tokens = re.findall(r"[MCLZ]|[-+]?\d*\.?\d+", d_str)
    polys, cur, idx, cmd, last_pt = [], [], 0, None, (0.0, 0.0)
    while idx < len(tokens):
        t = tokens[idx]
        if t in ("M", "C", "L", "Z"):
            cmd = t; idx += 1
            if cmd == "Z" and cur:
                cur.append(cur[0]); polys.append(cur); cur = []
            continue
        if cmd in ("M", "L"):
            x, y = float(tokens[idx]), float(tokens[idx + 1]); idx += 2
            if cmd == "M":
                if cur: polys.append(cur)
                cur = [(x, y)]
            else:
                cur.append((x, y))
            last_pt = (x, y)
        elif cmd == "C":
            x1, y1, x2, y2, x3, y3 = map(float, tokens[idx:idx + 6]); idx += 6
            x0, y0 = last_pt
            for s in range(1, steps + 1):
                u = s / steps; mu = 1.0 - u
                cur.append((
                    (mu**3)*x0 + 3*(mu**2)*u*x1 + 3*mu*(u**2)*x2 + (u**3)*x3,
                    (mu**3)*y0 + 3*(mu**2)*u*y1 + 3*mu*(u**2)*y2 + (u**3)*y3
                ))
            last_pt = (x3, y3)
    if cur: polys.append(cur)
    return polys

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
    'V': [[(0, 1), (0.42, 0), (0.85, 1)]],
    'G': [[(0.85, 0.82), (0.6, 1), (0.25, 1), (0.02, 0.7), (0.02, 0.3), (0.25, 0), (0.65, 0), (0.85, 0.2), (0.85, 0.45), (0.5, 0.45)]],
    '5': [[(0.85, 1), (0.05, 1), (0.05, 0.55), (0.65, 0.55), (0.85, 0.38), (0.85, 0.18), (0.65, 0), (0.15, 0), (0.02, 0.15)]],
    'M': [[(0, 0), (0, 1), (0.42, 0.45), (0.85, 1), (0.85, 0)]],
    'I': [[(0.42, 0), (0.42, 1)], [(0.15, 1), (0.7, 1)], [(0.15, 0), (0.7, 0)]],
    ' ': [],
}

def make_text_paths(text, x_start, y_base, char_w=1.2, char_h=2.0, gap=0.35):
    paths, cx = [], x_start
    for ch in text:
        strokes = FONT.get(ch, [])
        w_scale = 0.55 * char_w if ch in ('i', '.', ' ') else char_w
        for st in strokes:
            paths.append([(cx + px * char_w, y_base + py * char_h) for (px, py) in st])
        cx += w_scale + gap
    return paths

logo_polys = []
svg_logo = os.path.join(REPO_DIR, "case", "redhawk_logo.svg")
if os.path.exists(svg_logo):
    tree = ET.parse(svg_logo)
    scale, cx, cy = 0.50, -10.5, 29.5
    for pel in tree.getroot().findall(".//{http://www.w3.org/2000/svg}path"):
        for sub in parse_svg_path_to_polylines(pel.attrib.get("d", ""), steps=3):
            if len(sub) >= 2:
                pts = [(cx + sx * scale, cy - sy * scale) for sx, sy in sub]
                simp = [pts[0]]
                for pt in pts[1:]:
                    if math.hypot(pt[0] - simp[-1][0], pt[1] - simp[-1][1]) >= 0.10:
                        simp.append(pt)
                if len(simp) >= 2:
                    logo_polys.append(simp)

url_polys = make_text_paths("hoophoist.com", x_start=-2.5, y_base=28.5, char_w=1.25, char_h=2.2, gap=0.30)
rev_polys = make_text_paths("GEN2 ESP32", x_start=4.0, y_base=-32.5, char_w=1.05, char_h=1.8, gap=0.30)
label_polys = (
    make_text_paths("ESP32", x_start=-12.5, y_base=5.0, char_w=1.2, char_h=2.0, gap=0.35)
    + make_text_paths("CC1101", x_start=14.3, y_base=-6.0, char_w=1.15, char_h=1.9, gap=0.32)
    + make_text_paths("DC 5V", x_start=-15.5, y_base=-32.5, char_w=1.05, char_h=1.8, gap=0.30)
    + make_text_paths("D1", x_start=-19.8, y_base=-16.0, char_w=0.95, char_h=1.6, gap=0.25)
    + make_text_paths("UP", x_start=-27.8, y_base=-12.6, char_w=0.95, char_h=1.6, gap=0.25)
    + make_text_paths("STP", x_start=-27.8, y_base=5.4, char_w=0.95, char_h=1.6, gap=0.25)
)

f_silk_polys = logo_polys + url_polys + rev_polys + label_polys
b_silk_polys = logo_polys + url_polys + rev_polys

# ============================================================================
# Automated DRC Checks (Must Pass With 0 Errors)
# ============================================================================
def segs_intersect(a, b, c, d):
    def ccw(p1, p2, p3):
        return (p3[1] - p1[1]) * (p2[0] - p1[0]) > (p2[1] - p1[1]) * (p3[0] - p1[0])
    if a in (c, d) or b in (c, d):
        return False
    return (ccw(a, c, d) != ccw(b, c, d)) and (ccw(a, b, c) != ccw(a, b, d))

def point_to_seg_dist(px, py, a, b):
    ax, ay = a; bx, by = b
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 == 0.0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))

def is_same_pt(p, q, tol=1e-3):
    return abs(p[0] - q[0]) < tol and abs(p[1] - q[1]) < tol

all_segs = []
for net, pts, _ in traces:
    for j in range(len(pts) - 1):
        all_segs.append((net, pts[j], pts[j + 1]))

crossings = 0
for i in range(len(all_segs)):
    for j in range(i + 1, len(all_segs)):
        n1, a, b = all_segs[i]; n2, c, d = all_segs[j]
        if n1 != n2 and segs_intersect(a, b, c, d):
            print(f"DRC ERROR: Crossing {n1} ({a}->{b}) x {n2} ({c}->{d})")
            crossings += 1

pad_violations = 0
min_pad_clearance = float("inf")
for net, pts, tw in traces:
    for px, py, pd, dd, lbl in pads:
        if is_same_pt((px, py), pts[0]) or is_same_pt((px, py), pts[-1]):
            continue
        if net == "GND" and "GND" in lbl:
            continue
        if net == "5V" and "+5V" in lbl:
            continue
        if net == "3V3" and ("3V3" in lbl or "C1:+" in lbl):
            continue
        for j in range(len(pts) - 1):
            d = point_to_seg_dist(px, py, pts[j], pts[j + 1]) - (pd / 2.0 + tw / 2.0)
            min_pad_clearance = min(min_pad_clearance, d)
            if d < 0.40:
                print(f"DRC ERROR: Trace {net} too close to {lbl} ({px:.2f},{py:.2f}): {d:.3f}mm")
                pad_violations += 1

silk_hits = 0
for layer_name, polys, mirror_x in [("F_SilkS", f_silk_polys, False), ("B_SilkS", b_silk_polys, True)]:
    for poly in polys:
        pts = [(-p[0] if mirror_x else p[0], p[1]) for p in poly]
        for j in range(len(pts) - 1):
            for px, py, pd, dd, lbl in pads:
                d = point_to_seg_dist(px, py, pts[j], pts[j + 1])
                if d < (pd / 2.0 + 0.15):
                    print(f"DRC ERROR: {layer_name} overlaps {lbl} ({px:.2f},{py:.2f}): {d:.3f}mm")
                    silk_hits += 1

print(f"[GEN2 ESP32] Crossings: {crossings} | Pad violations: {pad_violations} (min edge clearance: {min_pad_clearance:.3f}mm) | Silk hits: {silk_hits}")
if crossings or pad_violations or silk_hits:
    raise SystemExit(1)

# ============================================================================
# Export 8-File 2-Layer PTH Gerber Package + Zip + Preview SVG
# ============================================================================
def gcoord(v): return f"{int(round(v * 10000))}"

def pad_apt(pd):
    if abs(pd - 1.8) < 0.05: return "D11"
    if abs(pd - 1.9) < 0.05: return "D12"
    if abs(pd - 2.0) < 0.05: return "D13"
    if abs(pd - 2.2) < 0.05: return "D14"
    if abs(pd - 2.8) < 0.05: return "D15"
    if abs(pd - 3.0) < 0.05: return "D16"
    return "D17"

APT_HEADER = [
    "%FSLAX44Y44*%", "%MOMM*%", "%LPD*%",
    "%ADD10C,0.6500*%",
    "%ADD11C,1.8000*%", "%ADD12C,1.9000*%", "%ADD13C,2.0000*%",
    "%ADD14C,2.2000*%", "%ADD15C,2.8000*%", "%ADD16C,3.0000*%",
    "%ADD17C,5.2000*%",
    "%ADD18C,0.8500*%",
    "G01*",
]
bcu = list(APT_HEADER)
for x, y, pd, dd, _ in pads:
    bcu += [f"{pad_apt(pd)}*", f"X{gcoord(x)}Y{gcoord(y)}D03*"]
for _, pts, tw in traces:
    bcu.append("D18*" if tw >= 0.78 else "D10*")
    bcu.append(f"X{gcoord(pts[0][0])}Y{gcoord(pts[0][1])}D02*")
    for pt in pts[1:]:
        bcu.append(f"X{gcoord(pt[0])}Y{gcoord(pt[1])}D01*")
bcu.append("M02*")
with open(os.path.join(OUT_DIR, "hoophoist_gen2_esp32-B_Cu.gbr"), "w") as f:
    f.write("\n".join(bcu) + "\n")

fcu = list(APT_HEADER)
for x, y, pd, dd, _ in pads:
    fcu += [f"{pad_apt(pd)}*", f"X{gcoord(x)}Y{gcoord(y)}D03*"]
fcu.append("M02*")
with open(os.path.join(OUT_DIR, "hoophoist_gen2_esp32-F_Cu.gbr"), "w") as f:
    f.write("\n".join(fcu) + "\n")

mask = [
    "%FSLAX44Y44*%", "%MOMM*%", "%LPD*%",
    "%ADD11C,1.9000*%", "%ADD12C,2.0000*%", "%ADD13C,2.1000*%",
    "%ADD14C,2.3000*%", "%ADD15C,2.9000*%", "%ADD16C,3.1000*%",
    "%ADD17C,5.3000*%", "G01*",
]
for x, y, pd, dd, _ in pads:
    mask += [f"{pad_apt(pd)}*", f"X{gcoord(x)}Y{gcoord(y)}D03*"]
mask.append("M02*")
mask_txt = "\n".join(mask) + "\n"
for mf in ("hoophoist_gen2_esp32-F_Mask.gbr", "hoophoist_gen2_esp32-B_Mask.gbr"):
    with open(os.path.join(OUT_DIR, mf), "w") as f:
        f.write(mask_txt)

x0, x1, y0, y1 = -BW/2, BW/2, -BH/2, BH/2
edge = [
    "%FSLAX44Y44*%", "%MOMM*%", "%LPD*%", "%ADD10C,0.2000*%", "D10*", "G01*",
    f"X{gcoord(x0)}Y{gcoord(y0)}D02*", f"X{gcoord(x1)}Y{gcoord(y0)}D01*",
    f"X{gcoord(x1)}Y{gcoord(y1)}D01*", f"X{gcoord(x0)}Y{gcoord(y1)}D01*",
    f"X{gcoord(x0)}Y{gcoord(y0)}D01*", "M02*",
]
with open(os.path.join(OUT_DIR, "hoophoist_gen2_esp32-Edge_Cuts.gbr"), "w") as f:
    f.write("\n".join(edge) + "\n")

def emit_silk(fn, polys, mirror_x=False):
    lines = ["%FSLAX44Y44*%", "%MOMM*%", "%LPD*%", "%ADD10C,0.1800*%", "D10*", "G01*"]
    for poly in polys:
        if len(poly) >= 2:
            xp = -poly[0][0] if mirror_x else poly[0][0]
            lines.append(f"X{gcoord(xp)}Y{gcoord(poly[0][1])}D02*")
            for px, py in poly[1:]:
                lines.append(f"X{gcoord(-px if mirror_x else px)}Y{gcoord(py)}D01*")
    lines.append("M02*")
    with open(os.path.join(OUT_DIR, fn), "w") as f:
        f.write("\n".join(lines) + "\n")

emit_silk("hoophoist_gen2_esp32-F_SilkS.gbr", f_silk_polys, False)
emit_silk("hoophoist_gen2_esp32-B_SilkS.gbr", b_silk_polys, True)

drl = ["M48", "METRIC,TZ", "T1C0.850", "T2C0.950", "T3C1.000", "T4C1.050", "T5C1.500", "T6C1.600", "T7C3.200", "%"]
for tool, td in [("T1", 0.85), ("T2", 0.95), ("T3", 1.00), ("T4", 1.05), ("T5", 1.50), ("T6", 1.60), ("T7", 3.20)]:
    drl.append(tool)
    for x, y, pd, dd, _ in pads:
        if abs(dd - td) < 0.01:
            drl.append(f"X{x:.3f}Y{y:.3f}")
drl.append("M30")
with open(os.path.join(OUT_DIR, "hoophoist_gen2_esp32.drl"), "w") as f:
    f.write("\n".join(drl) + "\n")

gfiles = [
    "hoophoist_gen2_esp32-F_Cu.gbr", "hoophoist_gen2_esp32-B_Cu.gbr",
    "hoophoist_gen2_esp32-F_Mask.gbr", "hoophoist_gen2_esp32-B_Mask.gbr",
    "hoophoist_gen2_esp32-F_SilkS.gbr", "hoophoist_gen2_esp32-B_SilkS.gbr",
    "hoophoist_gen2_esp32-Edge_Cuts.gbr", "hoophoist_gen2_esp32.drl",
]
zip_path = os.path.join(OUT_DIR, "hoophoist_gen2_esp32_pcbway_gerbers.zip")
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for gf in gfiles:
        zf.write(os.path.join(OUT_DIR, gf), arcname=gf)

svg = [
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-BW/2-6} {-BH/2-8} {BW+12} {BH+16}" width="720" height="840" style="background:#0f172a;font-family:Helvetica,Arial,sans-serif;">',
    f'<text x="0" y="{-BH/2-3.2}" fill="#f8fafc" font-size="3.0" font-weight="bold" text-anchor="middle">GEN 2 — 30-PIN ESP32 (60 × 68 mm)</text>',
    f'<rect x="{-BW/2}" y="{-BH/2}" width="{BW}" height="{BH}" fill="#14532d" stroke="#facc15" stroke-width="0.4" rx="2"/>',
]
for _, pts, tw in traces:
    pstr = " ".join(f"{x:.2f},{-y:.2f}" for x, y in pts)
    svg.append(f'<polyline points="{pstr}" fill="none" stroke="#f59e0b" stroke-width="{tw:.2f}" stroke-linecap="round" stroke-linejoin="round"/>')
for poly in logo_polys:
    pstr = " ".join(f"{x:.2f},{-y:.2f}" for x, y in poly)
    svg.append(f'<polyline points="{pstr}" fill="none" stroke="#ef4444" stroke-width="0.22" stroke-linejoin="round"/>')
for poly in url_polys + rev_polys + label_polys:
    pstr = " ".join(f"{x:.2f},{-y:.2f}" for x, y in poly)
    svg.append(f'<polyline points="{pstr}" fill="none" stroke="#f8fafc" stroke-width="0.20" stroke-linecap="round" stroke-linejoin="round"/>')
for x, y, pd, dd, lbl in pads:
    svg.append(f'<circle cx="{x:.2f}" cy="{-y:.2f}" r="{pd/2:.2f}" fill="#fbbf24"/>')
    svg.append(f'<circle cx="{x:.2f}" cy="{-y:.2f}" r="{dd/2:.2f}" fill="#0f172a"/>')
svg.append(f'<text x="0" y="{BH/2+4.4}" fill="#86efac" font-size="2.0" text-anchor="middle">0 crossings • min clearance {min_pad_clearance:.2f}mm • 0 silk hits</text>')
svg.append("</svg>")
with open(os.path.join(OUT_DIR, "wiring_preview.svg"), "w") as f:
    f.write("\n".join(svg) + "\n")

# Export geometry JSON for Carvera generator
with open(os.path.join(OUT_DIR, "geom.json"), "w") as f:
    json.dump({"bw": BW, "bh": BH, "pads": pads, "traces": export_traces, "widths": [tw for _, _, tw in traces]}, f)
print(f"[GEN2 ESP32] Wrote Gerbers, zip, and preview to {OUT_DIR}")
