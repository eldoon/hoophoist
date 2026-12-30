#!/usr/bin/env python3
"""
Generates a true outside-isolation-milled Carvera G-code (.nc) file for the
70x100x1.6mm single-sided FR4 blank, plus an SVG verification preview.

Tools matched to the user's Carvera ATC slots:
  T2 = 0.2mm 30-deg V-bit (2-pass outside isolation at Z = -0.10mm)
  T5 = 1.0mm PCB Drill bit (all header pin holes at Z = -1.80mm)
  T3 = 0.8mm Corn bit (helical 3.2mm M3 holes + Edge_Cuts outline with 4 tabs)
"""
import math
import os
import sys

PCB_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(PCB_DIR)
OUT_DIR = os.path.join(PCB_DIR, "carvera_70x100")
os.makedirs(OUT_DIR, exist_ok=True)

sys.path.insert(0, PCB_DIR)
import generate_pcb as gp  # noqa: E402

DX, DY = 35.0, 50.0
def mx(x): return DX - x   # Mirror X for bottom-copper face-up
def my(y): return DY + y

pads = [(mx(x), my(y), pd, dd, lbl) for (x, y, pd, dd, lbl) in gp.pads]
traces = [[(mx(x), my(y)) for (x, y) in tr] for tr in gp.traces]

# ============================================================================
# 1. Exact Local SDF + Marching Squares for Outside Isolation Contours
# ============================================================================
RES = 0.08  # 0.08mm grid resolution (crisp & fast)
X_MIN, X_MAX = 4.0, 66.0
Y_MIN, Y_MAX = 2.0, 98.0
NX = int(round((X_MAX - X_MIN) / RES)) + 1
NY = int(round((Y_MAX - Y_MIN) / RES)) + 1

# Initialize distance^2 field to large value
dist2 = [[1e6] * NX for _ in range(NY)]

def stamp_disk(cx, cy, r, margin=0.8):
    R = r + margin
    ix0 = max(0, int((cx - R - X_MIN) / RES))
    ix1 = min(NX - 1, int((cx + R - X_MIN) / RES) + 1)
    iy0 = max(0, int((cy - R - Y_MIN) / RES))
    iy1 = min(NY - 1, int((cy + R - Y_MIN) / RES) + 1)
    for iy in range(iy0, iy1 + 1):
        py = Y_MIN + iy * RES
        dy = py - cy
        row = dist2[iy]
        for ix in range(ix0, ix1 + 1):
            px = X_MIN + ix * RES
            dx = px - cx
            d = math.hypot(dx, dy) - r
            if d < row[ix]:
                row[ix] = d

def stamp_seg(x1, y1, x2, y2, r=0.35, margin=0.8):
    R = r + margin
    ix0 = max(0, int((min(x1, x2) - R - X_MIN) / RES))
    ix1 = min(NX - 1, int((max(x1, x2) + R - X_MIN) / RES) + 1)
    iy0 = max(0, int((min(y1, y2) - R - Y_MIN) / RES))
    iy1 = min(NY - 1, int((max(y1, y2) + R - Y_MIN) / RES) + 1)
    vx, vy = x2 - x1, y2 - y1
    l2 = vx * vx + vy * vy
    for iy in range(iy0, iy1 + 1):
        py = Y_MIN + iy * RES
        row = dist2[iy]
        for ix in range(ix0, ix1 + 1):
            px = X_MIN + ix * RES
            if l2 == 0:
                d = math.hypot(px - x1, py - y1) - r
            else:
                t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / l2))
                d = math.hypot(px - (x1 + t * vx), py - (y1 + t * vy)) - r
            if d < row[ix]:
                row[ix] = d

for (px, py, pd, dd, _) in pads:
    stamp_disk(px, py, pd / 2.0)

for tr in traces:
    for i in range(len(tr) - 1):
        stamp_seg(tr[i][0], tr[i][1], tr[i + 1][0], tr[i + 1][1], r=0.35)

def marching_squares(iso):
    """Extract stitched polylines at signed distance == iso."""
    segs = []
    def interp(p1, p2, v1, v2):
        if abs(v2 - v1) < 1e-9:
            t = 0.5
        else:
            t = (iso - v1) / (v2 - v1)
        return (round(p1[0] + t * (p2[0] - p1[0]), 3),
                round(p1[1] + t * (p2[1] - p1[1]), 3))

    for iy in range(NY - 1):
        y0 = Y_MIN + iy * RES
        y1 = y0 + RES
        r0 = dist2[iy]
        r1 = dist2[iy + 1]
        for ix in range(NX - 1):
            v00 = r0[ix]
            v10 = r0[ix + 1]
            v11 = r1[ix + 1]
            v01 = r1[ix]
            # Fast reject if all same side
            if (v00 > iso and v10 > iso and v11 > iso and v01 > iso) or \
               (v00 <= iso and v10 <= iso and v11 <= iso and v01 <= iso):
                continue
            x0 = X_MIN + ix * RES
            x1 = x0 + RES
            pts = []
            if (v00 > iso) != (v10 > iso): pts.append(interp((x0, y0), (x1, y0), v00, v10))
            if (v10 > iso) != (v11 > iso): pts.append(interp((x1, y0), (x1, y1), v10, v11))
            if (v11 > iso) != (v01 > iso): pts.append(interp((x1, y1), (x0, y1), v11, v01))
            if (v01 > iso) != (v00 > iso): pts.append(interp((x0, y1), (x0, y0), v01, v00))
            if len(pts) == 2:
                segs.append((pts[0], pts[1]))
            elif len(pts) == 4:
                segs.append((pts[0], pts[1]))
                segs.append((pts[2], pts[3]))

    # Stitch segments into continuous paths
    adj = {}
    for idx, (a, b) in enumerate(segs):
        adj.setdefault(a, []).append((b, idx))
        adj.setdefault(b, []).append((a, idx))

    used = set()
    paths = []
    for idx, (a, b) in enumerate(segs):
        if idx in used:
            continue
        used.add(idx)
        chain = [a, b]
        # Extend forward
        cur = b
        while True:
            nxt = None
            for nb, eidx in adj.get(cur, []):
                if eidx not in used:
                    used.add(eidx)
                    nxt = nb
                    break
            if nxt is None:
                break
            chain.append(nxt)
            cur = nxt
        # Extend backward
        cur = a
        while True:
            nxt = None
            for nb, eidx in adj.get(cur, []):
                if eidx not in used:
                    used.add(eidx)
                    nxt = nb
                    break
            if nxt is None:
                break
            chain.insert(0, nxt)
            cur = nxt
        # Simplify collinear points
        simp = [chain[0]]
        for p in chain[1:-1]:
            ax, ay = simp[-1]
            cx, cy = p
            if math.hypot(cx - ax, cy - ay) >= 0.05:
                simp.append(p)
        simp.append(chain[-1])
        if len(simp) >= 3:
            paths.append(simp)
    return paths

iso_pass1 = marching_squares(0.11)  # 0.11mm outside copper edge (V-bit kerf ~0.22mm)
iso_pass2 = marching_squares(0.28)  # 2nd widening pass (~0.5mm total moat)

# Single-stroke vector font (normalized 0..1 width x 0..1 height) for "hoophoist.com"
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
}

def make_text_paths(text, x_start, y_base, char_w=2.4, char_h=3.6, gap=0.55):
    paths = []
    cx = x_start
    for ch in text:
        strokes = FONT.get(ch, [])
        w_scale = 0.6 * char_w if ch in ('i', '.') else char_w
        for st in strokes:
            paths.append([(round(cx + px * char_w, 3), round(y_base + py * char_h, 3)) for (px, py) in st])
        cx += w_scale + gap
    return paths

# Centered in top open copper zone (X: 13..57mm, Y: 84..96mm, completely clear of traces & M3 holes)
# Left side: Red Hawk logo (~18 x 9.3mm), Right side: "hoophoist.com" (~22mm wide)
import xml.etree.ElementTree as ET
logo_paths = []
svg_tree = ET.parse(os.path.join(REPO_DIR, "case", "redhawk_logo.svg"))
LOGO_SCALE = 0.68
LOGO_CX, LOGO_CY = 22.5, 90.5
for p_el in svg_tree.getroot().findall(".//{http://www.w3.org/2000/svg}path"):
    d_attr = p_el.attrib.get("d", "")
    for sub in gp.parse_svg_path_to_polylines(d_attr, steps=3):
        if len(sub) >= 2:
            # SVG Y is down; invert Y for Carvera +Y up
            pts = [(round(LOGO_CX + sx * LOGO_SCALE, 3), round(LOGO_CY - sy * LOGO_SCALE, 3)) for (sx, sy) in sub]
            # Simplify tiny segments < 0.12mm so G-code stays fast
            simp = [pts[0]]
            for pt in pts[1:]:
                if math.hypot(pt[0] - simp[-1][0], pt[1] - simp[-1][1]) >= 0.12:
                    simp.append(pt)
            if len(simp) >= 2:
                logo_paths.append(simp)

text_paths = make_text_paths("hoophoist.com", x_start=33.5, y_base=89.0, char_w=1.55, char_h=2.8, gap=0.35)

# ============================================================================
# 2. Emit Carvera G-Code (.nc)
# ============================================================================
nc = [
    "; HoopHoist Carrier PCB - Rev 2 Pinout - True Outside Isolation Milling (70x100x1.6mm)",
    "; Origin: (0,0) = Bottom-Left corner of 70x100mm blank, Z=0 = top copper",
    "; Tools: T2 = 0.2mm 30-deg V-bit, T5 = 1.0mm Drill, T3 = 0.8mm Corn",
    "G90 G21 G17",
    "G0 Z15.000",
    "",
    "; === STEP 1: COPPER ISOLATION (T2: 0.2mm 30-deg V-bit, Z=-0.10mm) ===",
    "M6 T2",
    "M3 S12000",
    "G4 P2",
]

for label, plist in [("Pass 1 (0.11mm)", iso_pass1), ("Pass 2 (0.28mm)", iso_pass2), ("Red Hawk Logo", logo_paths), ("URL Engraving (hoophoist.com)", text_paths)]:
    nc.append(f"; {label} - {len(plist)} contours")
    for p in plist:
        nc.append(f"G0 X{p[0][0]:.3f} Y{p[0][1]:.3f}")
        nc.append("G0 Z1.500")
        nc.append("G1 Z-0.100 F180")
        for (px, py) in p[1:]:
            nc.append(f"G1 X{px:.3f} Y{py:.3f} F420")
        nc.append("G0 Z3.000")

nc += [
    "M5",
    "G0 Z15.000",
    "",
    "; === STEP 2: PIN HEADER DRILLING (T5: 1.0mm Drill, Z=-1.80mm) ===",
    "M6 T5",
    "M3 S10000",
    "G4 P2",
]

for (px, py, pd, dd, lbl) in pads:
    if dd < 2.0:  # 0.95mm and 1.00mm header pins
        nc.append(f"G0 X{px:.3f} Y{py:.3f}")
        nc.append("G0 Z2.000")
        nc.append("G1 Z-1.800 F150")
        nc.append("G0 Z3.000")

nc += [
    "M5",
    "G0 Z15.000",
    "",
    "; === STEP 3: M3 HELICAL HOLES & OUTLINE CUTOUT (T3: 0.8mm Corn) ===",
    "M6 T3",
    "M3 S12000",
    "G4 P2",
]

# Helical 3.2mm M3 mounting holes (r_path = (3.2 - 0.8)/2 = 1.20mm)
for (px, py, pd, dd, lbl) in pads:
    if dd >= 3.0:
        r_h = 1.20
        nc.append(f"; M3 hole at ({px:.2f}, {py:.2f})")
        nc.append(f"G0 X{px + r_h:.3f} Y{py:.3f}")
        nc.append("G0 Z1.500")
        for z_pass in [-0.45, -0.90, -1.35, -1.80]:
            nc.append(f"G2 X{px + r_h:.3f} Y{py:.3f} I{-r_h:.3f} J0.000 Z{z_pass:.3f} F240")
        nc.append(f"G2 X{px + r_h:.3f} Y{py:.3f} I{-r_h:.3f} J0.000 F240")
        nc.append("G0 Z3.000")

# Edge_Cuts 62x96mm outline (4..66, 2..98) offset outward by 0.40mm -> 3.6..66.4, 1.6..98.4
# 4 holding tabs (3.0mm wide) at midpoints of each edge
ox0, ox1 = 3.600, 66.400
oy0, oy1 = 1.600, 98.400
xm, ym = 35.000, 50.000
tab_hw = 1.500

# Perimeter segments leaving 3mm gaps at midpoints for tabs
outline_segs = [
    ((ox0, oy0), (xm - tab_hw, oy0)),
    ((xm + tab_hw, oy0), (ox1, oy0)),
    ((ox1, oy0), (ox1, ym - tab_hw)),
    ((ox1, ym + tab_hw), (ox1, oy1)),
    ((ox1, oy1), (xm + tab_hw, oy1)),
    ((xm - tab_hw, oy1), (ox0, oy1)),
    ((ox0, oy1), (ox0, ym + tab_hw)),
    ((ox0, ym - tab_hw), (ox0, oy0)),
]

for z_pass in [-0.45, -0.90, -1.35, -1.80]:
    nc.append(f"; Outline pass Z={z_pass:.2f}")
    for (a, b) in outline_segs:
        nc.append(f"G0 X{a[0]:.3f} Y{a[1]:.3f}")
        nc.append("G0 Z1.500")
        nc.append(f"G1 Z{z_pass:.3f} F160")
        nc.append(f"G1 X{b[0]:.3f} Y{b[1]:.3f} F280")
        nc.append("G0 Z3.000")

nc += [
    "M5",
    "G0 Z15.000",
    "M6 T-1",
    "M30",
]

OUT_TAG = "v3_rev2_pinout_fix"
nc_path = os.path.join(OUT_DIR, f"hoophoist_carrier_70x100_{OUT_TAG}.nc")
with open(nc_path, "w") as f:
    f.write("\n".join(nc) + "\n")

# ============================================================================
# 3. Export SVG Verification Preview
# ============================================================================
svg = [
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 70 100" width="420" height="600" style="background:#78350f;">',
    '<!-- Brown = kept copper, White = milled grooves/holes, Yellow = outline -->',
]
for (px, py, pd, dd, _) in pads:
    svg.append(f'<circle cx="{px:.2f}" cy="{100 - py:.2f}" r="{pd/2:.2f}" fill="#b45309"/>')
for tr in traces:
    pts = " ".join(f"{p[0]:.2f},{100 - p[1]:.2f}" for p in tr)
    svg.append(f'<polyline points="{pts}" fill="none" stroke="#b45309" stroke-width="0.70" stroke-linecap="round" stroke-linejoin="round"/>')
for plist in (iso_pass1, iso_pass2, logo_paths, text_paths):
    for p in plist:
        pts = " ".join(f"{pt[0]:.2f},{100 - pt[1]:.2f}" for pt in p)
        svg.append(f'<polyline points="{pts}" fill="none" stroke="#f8fafc" stroke-width="0.22" stroke-linecap="round" stroke-linejoin="round"/>')
for (px, py, pd, dd, _) in pads:
    svg.append(f'<circle cx="{px:.2f}" cy="{100 - py:.2f}" r="{dd/2:.2f}" fill="#0f172a"/>')
for (a, b) in outline_segs:
    svg.append(f'<line x1="{a[0]:.2f}" y1="{100 - a[1]:.2f}" x2="{b[0]:.2f}" y2="{100 - b[1]:.2f}" stroke="#facc15" stroke-width="0.8"/>')
svg.append("</svg>")

svg_path = os.path.join(OUT_DIR, f"gcode_preview_{OUT_TAG}.svg")
with open(svg_path, "w") as f:
    f.write("\n".join(svg) + "\n")

print(f"Wrote {nc_path} ({len(nc)} lines)")
print(f"Isolation contours: pass1={len(iso_pass1)}, pass2={len(iso_pass2)}")
