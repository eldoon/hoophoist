#!/usr/bin/env python3
"""
Generates true outside-isolation Carvera G-code (.nc) files for BOTH Gen 2
60x68mm PCBs centered on a 70x100x1.6mm single-sided FR4 blank.

Tools (matching user's Carvera ATC slots):
  T2 = 0.2mm 30-deg V-bit (2-pass outside isolation at Z = -0.10mm)
  T5 = 1.0mm PCB Drill (all header/component pin holes at Z = -1.80mm)
  T3 = 0.8mm Corn bit (helical M3 / DC-005 holes + 60x68mm outline with 4 tabs)
"""
import json
import math
import os

PCB_BASE = os.path.dirname(os.path.abspath(__file__))
DX, DY = 35.0, 50.0
RES = 0.10


def build_nc(subdir, out_name):
    folder = os.path.join(PCB_BASE, subdir)
    g = json.load(open(os.path.join(folder, "geom.json")))
    bw, bh = g["bw"], g["bh"]

    def mx(x): return DX - x   # Mirror X for bottom-copper face-up
    def my(y): return DY + y

    pads = [(mx(x), my(y), pd, dd, lbl) for (x, y, pd, dd, lbl) in g["pads"]]
    traces = [[(mx(x), my(y)) for (x, y) in tr] for tr in g["traces"]]
    widths = g["widths"]

    x_min, x_max = DX - bw/2, DX + bw/2
    y_min, y_max = DY - bh/2, DY + bh/2
    nx = int(round((x_max - x_min) / RES)) + 1
    ny = int(round((y_max - y_min) / RES)) + 1
    dist2 = [[1e6] * nx for _ in range(ny)]

    def stamp_disk(cx, cy, r, margin=0.7):
        R = r + margin
        ix0 = max(0, int((cx - R - x_min) / RES))
        ix1 = min(nx - 1, int((cx + R - x_min) / RES) + 1)
        iy0 = max(0, int((cy - R - y_min) / RES))
        iy1 = min(ny - 1, int((cy + R - y_min) / RES) + 1)
        for iy in range(iy0, iy1 + 1):
            py = y_min + iy * RES
            row = dist2[iy]
            for ix in range(ix0, ix1 + 1):
                px = x_min + ix * RES
                d = math.hypot(px - cx, py - cy) - r
                if d < row[ix]:
                    row[ix] = d

    def stamp_seg(x1, y1, x2, y2, r, margin=0.7):
        R = r + margin
        ix0 = max(0, int((min(x1, x2) - R - x_min) / RES))
        ix1 = min(nx - 1, int((max(x1, x2) + R - x_min) / RES) + 1)
        iy0 = max(0, int((min(y1, y2) - R - y_min) / RES))
        iy1 = min(ny - 1, int((max(y1, y2) + R - y_min) / RES) + 1)
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy
        for iy in range(iy0, iy1 + 1):
            py = y_min + iy * RES
            row = dist2[iy]
            for ix in range(ix0, ix1 + 1):
                px = x_min + ix * RES
                if l2 == 0:
                    d = math.hypot(px - x1, py - y1) - r
                else:
                    t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / l2))
                    d = math.hypot(px - (x1 + t * vx), py - (y1 + t * vy)) - r
                if d < row[ix]:
                    row[ix] = d

    for px, py, pd, _, _ in pads:
        stamp_disk(px, py, pd / 2.0)
    for tr, tw in zip(traces, widths):
        for i in range(len(tr) - 1):
            stamp_seg(tr[i][0], tr[i][1], tr[i + 1][0], tr[i + 1][1], tw / 2.0)

    def marching_squares(iso):
        segs = []
        def interp(p1, p2, v1, v2):
            t = 0.5 if abs(v2 - v1) < 1e-9 else (iso - v1) / (v2 - v1)
            return (round(p1[0] + t * (p2[0] - p1[0]), 3), round(p1[1] + t * (p2[1] - p1[1]), 3))
        for iy in range(ny - 1):
            y0 = y_min + iy * RES; y1 = y0 + RES
            r0 = dist2[iy]; r1 = dist2[iy + 1]
            for ix in range(nx - 1):
                v00, v10, v11, v01 = r0[ix], r0[ix + 1], r1[ix + 1], r1[ix]
                if (v00 > iso and v10 > iso and v11 > iso and v01 > iso) or (v00 <= iso and v10 <= iso and v11 <= iso and v01 <= iso):
                    continue
                x0 = x_min + ix * RES; x1 = x0 + RES
                pts = []
                if (v00 > iso) != (v10 > iso): pts.append(interp((x0, y0), (x1, y0), v00, v10))
                if (v10 > iso) != (v11 > iso): pts.append(interp((x1, y0), (x1, y1), v10, v11))
                if (v11 > iso) != (v01 > iso): pts.append(interp((x1, y1), (x0, y1), v11, v01))
                if (v01 > iso) != (v00 > iso): pts.append(interp((x0, y1), (x0, y0), v01, v00))
                if len(pts) == 2:
                    segs.append((pts[0], pts[1]))
                elif len(pts) == 4:
                    segs.append((pts[0], pts[1])); segs.append((pts[2], pts[3]))
        adj = {}
        for idx, (a, b) in enumerate(segs):
            adj.setdefault(a, []).append((b, idx))
            adj.setdefault(b, []).append((a, idx))
        used, paths = set(), []
        for idx, (a, b) in enumerate(segs):
            if idx in used: continue
            used.add(idx); chain = [a, b]; cur = b
            while True:
                nxt = None
                for nb, eidx in adj.get(cur, []):
                    if eidx not in used: used.add(eidx); nxt = nb; break
                if nxt is None: break
                chain.append(nxt); cur = nxt
            cur = a
            while True:
                nxt = None
                for nb, eidx in adj.get(cur, []):
                    if eidx not in used: used.add(eidx); nxt = nb; break
                if nxt is None: break
                chain.insert(0, nxt); cur = nxt
            simp = [chain[0]]
            for p in chain[1:-1]:
                if math.hypot(p[0] - simp[-1][0], p[1] - simp[-1][1]) >= 0.06:
                    simp.append(p)
            simp.append(chain[-1])
            if len(simp) >= 3:
                paths.append(simp)
        return paths

    iso1 = marching_squares(0.11)
    iso2 = marching_squares(0.28)

    nc = [
        f"; HoopHoist {out_name} - Outside Isolation Milling (70x100x1.6mm blank)",
        "; Origin: (0,0) = Bottom-Left corner of 70x100mm blank, Z=0 = top copper",
        "; Tools: T2 = 0.2mm 30-deg V-bit, T5 = 1.0mm Drill, T3 = 0.8mm Corn",
    ]
    if g.get("top_note"):
        nc.append(f"; NOTE: {g['top_note']}")
    nc += [
        "G90 G21 G17", "G0 Z15.000", "",
        "; === STEP 1: COPPER ISOLATION (T2: 0.2mm 30-deg V-bit, Z=-0.10mm) ===",
        "M6 T2", "M3 S12000", "G4 P2",
    ]
    for label, plist in [("Pass 1 (0.11mm)", iso1), ("Pass 2 (0.28mm)", iso2)]:
        nc.append(f"; {label} - {len(plist)} contours")
        for p in plist:
            nc += [f"G0 X{p[0][0]:.3f} Y{p[0][1]:.3f}", "G0 Z1.500", "G1 Z-0.100 F180"]
            nc += [f"G1 X{px:.3f} Y{py:.3f} F420" for px, py in p[1:]]
            nc.append("G0 Z3.000")

    nc += ["M5", "G0 Z15.000", "", "; === STEP 2: PIN HEADER DRILLING (T5: 1.0mm Drill) ===", "M6 T5", "M3 S10000", "G4 P2"]
    for px, py, _, dd, _ in pads:
        if dd <= 1.1:
            nc += [f"G0 X{px:.3f} Y{py:.3f}", "G0 Z2.000", "G1 Z-1.800 F150", "G0 Z3.000"]

    nc += ["M5", "G0 Z15.000", "", "; === STEP 3: HELICAL DC/M3 HOLES & OUTLINE (T3: 0.8mm Corn) ===", "M6 T3", "M3 S12000", "G4 P2"]
    for px, py, _, dd, lbl in pads:
        if dd > 1.1:
            r_h = round((dd - 0.8) / 2.0, 3)
            nc += [f"; {lbl} d={dd:.2f}mm", f"G0 X{px + r_h:.3f} Y{py:.3f}", "G0 Z1.500"]
            for z_pass in [-0.45, -0.90, -1.35, -1.80]:
                nc.append(f"G2 X{px + r_h:.3f} Y{py:.3f} I{-r_h:.3f} J0.000 Z{z_pass:.3f} F240")
            nc += [f"G2 X{px + r_h:.3f} Y{py:.3f} I{-r_h:.3f} J0.000 F240", "G0 Z3.000"]

    ox0, ox1 = x_min - 0.40, x_max + 0.40
    oy0, oy1 = y_min - 0.40, y_max + 0.40
    tab_hw = 1.50
    outline_segs = [
        ((ox0, oy0), (DX - tab_hw, oy0)), ((DX + tab_hw, oy0), (ox1, oy0)),
        ((ox1, oy0), (ox1, DY - tab_hw)), ((ox1, DY + tab_hw), (ox1, oy1)),
        ((ox1, oy1), (DX + tab_hw, oy1)), ((DX - tab_hw, oy1), (ox0, oy1)),
        ((ox0, oy1), (ox0, DY + tab_hw)), ((ox0, DY - tab_hw), (ox0, oy0)),
    ]
    for z_pass in [-0.45, -0.90, -1.35, -1.80]:
        nc.append(f"; Outline Z={z_pass:.2f}")
        for a, b in outline_segs:
            nc += [f"G0 X{a[0]:.3f} Y{a[1]:.3f}", "G0 Z1.500", f"G1 Z{z_pass:.3f} F160", f"G1 X{b[0]:.3f} Y{b[1]:.3f} F280", "G0 Z3.000"]
    nc += ["M5", "G0 Z15.000", "M6 T-1", "M30"]

    nc_path = os.path.join(folder, f"{out_name}_70x100.nc")
    with open(nc_path, "w") as f:
        f.write("\n".join(nc) + "\n")
    print(f"Wrote {nc_path} ({len(nc)} lines, pass1={len(iso1)}, pass2={len(iso2)})")


if __name__ == "__main__":
    build_nc("gen2_esp32_30pin", "hoophoist_gen2_esp32")
    build_nc("gen2_d1mini_esp8266", "hoophoist_gen2_d1mini")
