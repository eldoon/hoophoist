#!/usr/bin/env python3
"""
Generates Carvera-ready single-sided Gerber (B_Cu, Edge_Cuts), Excellon Drill (.drl),
and an SVG visual preview for the Goal Tender 38-pin ESP32 + CC1101 carrier PCB.
"""
import os
import json
import re

OUT_DIR = "/Users/brent/Projects/bball/pcb"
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
    "GND", "CLK", "SD0", "SD1", "P15", "P2", "P0", "P4", "P16", "P17",
    "P5", "P18", "P19", "GND", "P21", "RX", "TX", "P22", "P23"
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
# P4 (GDO0, idx 7) -> inner-most channel
traces.append([
    esp_r["P4"],
    (4.0, esp_r["P4"][1]),
    (4.0, 14.0),
    (-1.27, 14.0),
    cc_pins["GDO0"],
])
# P5 (CSN, idx 10) -> routes around right edge of CC1101 to top
traces.append([
    esp_r["P5"],
    (16.5, esp_r["P5"][1]),
    (16.5, 31.5),
    (-1.27, 31.5),
    cc_pins["CSN"],
])
# P18 (SCK, idx 11)
traces.append([
    esp_r["P18"],
    (6.0, esp_r["P18"][1]),
    (6.0, 16.5),
    (1.27, 16.5),
    cc_pins["SCK"],
])
# P19 (MISO, idx 12)
traces.append([
    esp_r["P19"],
    (8.0, esp_r["P19"][1]),
    (8.0, 19.0),
    (3.81, 19.0),
    cc_pins["MISO"],
])
# P23 (MOSI, idx 18)
traces.append([
    esp_r["P23"],
    (11.43, 29.0),
    (1.27, 29.0),
    cc_pins["MOSI"],
])

# ============================================================================
# Export Gerber (RS-274X, mm, 4.4 format)
# ============================================================================
def gcoord(v):
    return f"{int(round(v * 10000))}"

bcu_lines = [
    "%FSLAX44Y44*%",
    "%MOMM*%",
    "%LPD*%",
    "%ADD10C,0.7000*%",  # Trace aperture: 0.7mm
    "%ADD11C,2.0000*%",  # Header pad: 2.0mm
    "%ADD12C,2.2000*%",  # Button terminal pad: 2.2mm
    "%ADD13C,5.4000*%",  # M3 mounting pad: 5.4mm
]
for x, y, pd, dd, _ in pads:
    ap = "D11" if pd == 2.0 else "D12" if pd == 2.2 else "D13"
    bcu_lines.append(f"{ap}*")
    bcu_lines.append(f"X{gcoord(x)}Y{gcoord(y)}D03*")

bcu_lines.append("D10*")
for tr in traces:
    bcu_lines.append(f"X{gcoord(tr[0][0])}Y{gcoord(tr[0][1])}D02*")
    for pt in tr[1:]:
        bcu_lines.append(f"X{gcoord(pt[0])}Y{gcoord(pt[1])}D01*")
bcu_lines.append("M02*")

with open(os.path.join(OUT_DIR, "goal_tender_carrier-B_Cu.gbr"), "w") as f:
    f.write("\n".join(bcu_lines) + "\n")

# Edge Cuts Gerber
x0, x1 = -BW / 2, BW / 2
y0, y1 = -BH / 2, BH / 2
edge_lines = [
    "%FSLAX44Y44*%",
    "%MOMM*%",
    "%LPD*%",
    "%ADD10C,0.2000*%",
    "D10*",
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

rig_path = "/Users/brent/Projects/bball/assets/redhawk-rig-data.js"
logo_polys_mm = []
if os.path.exists(rig_path):
    txt = open(rig_path).read()
    m = re.search(r"window\.REDHAWK_RIG_DATA\s*=\s*(\{.*\});", txt, re.S)
    if m:
        rig = json.loads(m.group(1))
        d_parts = []
        for s in rig["headSegs"]:
            if s[0] == "M":
                d_parts.append(f"M{s[1]},{s[2]}")
            else:
                d_parts.append(f"C{s[1]},{s[2]} {s[5]},{s[6]} {s[9]},{s[10]}")
        d_parts.append("Z")
        raw_polys = (
            parse_svg_path_to_polylines(" ".join(d_parts), steps=3)
            + parse_svg_path_to_polylines(rig["upperBeakD"], steps=3)
            + parse_svg_path_to_polylines(rig["lowerBeakD"], steps=3)
        )
        # Rig viewBox ~ 300..1050 x, 350..830 y -> scale to ~14mm wide at (-20.5, +36.0)
        cx_src, cy_src = 675.0, 590.0
        sc = 14.0 / 750.0
        tx, ty = -20.5, 36.0
        for poly in raw_polys:
            # Flip Y from SVG (+down) to PCB (+up)
            logo_polys_mm.append([(tx + (px - cx_src) * sc, ty - (py - cy_src) * sc) for px, py in poly])

silk_lines = [
    "%FSLAX44Y44*%",
    "%MOMM*%",
    "%LPD*%",
    "%ADD10C,0.2000*%",
    "D10*",
]
for poly in logo_polys_mm:
    if len(poly) >= 2:
        silk_lines.append(f"X{gcoord(poly[0][0])}Y{gcoord(poly[0][1])}D02*")
        for px, py in poly[1:]:
            silk_lines.append(f"X{gcoord(px)}Y{gcoord(py)}D01*")
silk_lines.append("M02*")
with open(os.path.join(OUT_DIR, "goal_tender_carrier-F_SilkS.gbr"), "w") as f:
    f.write("\n".join(silk_lines) + "\n")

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
    svg.append(f'<polyline points="{pts}" fill="none" stroke="#ef4444" stroke-width="0.28" stroke-linecap="round" stroke-linejoin="round"/>')
for x, y, pd, dd, lbl in pads:
    svg.append(f'<circle cx="{x:.2f}" cy="{-y:.2f}" r="{pd/2:.2f}" fill="#fbbf24"/>')
    svg.append(f'<circle cx="{x:.2f}" cy="{-y:.2f}" r="{dd/2:.2f}" fill="#0f172a"/>')
svg.append(f'<text x="0" y="47" fill="#94a3b8" font-size="3" text-anchor="middle" font-family="sans-serif">USB END</text>')
svg.append(f'<text x="0" y="-45" fill="#94a3b8" font-size="3" text-anchor="middle" font-family="sans-serif">SMA ANTENNA END</text>')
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

print(f"Crossing check: {crossings} crossings detected.")
print("Generated Carvera PCB files in /Users/brent/Projects/bball/pcb/:")
for fn in sorted(os.listdir(OUT_DIR)):
    print(" -", fn)
