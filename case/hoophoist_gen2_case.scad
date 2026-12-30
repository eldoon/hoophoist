// ============================================================================
// HoopHoist Gen 2 — Shared Hidden-Antenna Multi-Color Enclosure (Bambu H2D)
// Fits BOTH Gen 2 PCBs (60 x 68 mm, M3 holes at +/-25, +/-29):
//   - pcb/gen2_esp32_30pin   (30-pin DOIT ESP32 DEVKITV1 — Web BLE)
//   - pcb/gen2_d1mini_esp8266 (Wemos D1 Mini ESP8266 — Wi-Fi + Local Buttons)
//
// Features:
//   - 100% hidden internal CC1101 stubby antenna (65.1 mm clear bay!)
//   - Recessed DC barrel jack port (5.5 x 2.1 mm, fits DC-005 or panel-mount)
//   - Screwless top face (4x M3x10-12mm underside -> lid M3 heat-set inserts)
//   - 4x M3 heat-set insert PCB standoffs (4.0 mm hole, 4.6 mm chamfer)
//   - Flush 0.6 mm face-down Black / Red / White inlays (exact Z=0.00..0.60)
//   - Variant "stealth": 80 x 112 x 31 mm (no buttons; clears 8.5mm female sockets)
//   - Variant "console": 104 x 112 x 33 mm (3x 16mm LEFT-side buttons)
// ============================================================================

variant = "stealth";   // "stealth" | "console"
part = "all";          // "all" | "base" | "lid_black" | "lid_red" | "lid_white" | "assembly_check"

is_console = (variant == "console");
box_w = is_console ? 104.0 : 80.0;
box_l = 112.0;
base_h = is_console ? 30.0 : 28.0;   // Assembled height: 33mm Console / 31mm Stealth
lid_t = 3.0;
wall = 2.4;
floor_t = 2.6;
bevel = 1.3;
corner_r = 6.5;
inlay_h = 0.6;

// Shared 60 x 68 mm Gen 2 PCB placement
pcb_w = 60.0;
pcb_l = 68.0;
pcb_t = 1.6;
pcb_cx = is_console ? 12.0 : 0.0;    // Console shifts PCB right for left-side buttons
pcb_cy = -19.0;                      // PCB spans Y: -53.0..+15.0 (0.6mm from -Y wall; 65.1mm ant room!)
pcb_standoff_h = 6.0;
z_pcb_bot = floor_t + pcb_standoff_h; // 8.6 mm
z_pcb_top = z_pcb_bot + pcb_t;        // 10.2 mm

// Corner bosses (clear PCB X edges by >= 0.8mm!)
boss_x = box_w/2 - 5.0;              // +/-35.0 Stealth, +/-47.0 Console
boss_y = box_l/2 - 5.0;              // +/-51.0
insert_d = 4.0;
insert_ch_d = 4.6;
insert_ch_h = 0.8;

// DC Barrel Jack cutout (-Y bottom wall, aligned to DC-005 at x = pcb_cx - 11.5)
dc_x = pcb_cx - 11.5;
z_dc = z_pcb_top + 5.5;              // 15.7 mm
dc_hole_d = 8.6;
dc_recess_d = 11.6;

// Hidden internal antenna centerline (CC1101 on 8.5mm female socket at x = pcb_cx + 19.0, facing +Y)
ant_x = pcb_cx + 19.0;
z_ant = z_pcb_top + 10.3;            // 20.5 mm (matches 8.5mm female header + CC1101 SMA center)

// Console LEFT-side 16mm pushbuttons (aligned next to left-edge UP/DN/STP header)
btn_x = -35.0;
btn_d = 16.4;
btn_ys = [28, 0, -28];
btn_labels = ["UP", "DOWN", "STOP"];
art_cx = is_console ? 12.0 : 0.0;

$fn = 48;

module sleek_box(w, l, h, r = 6.5, ch = 1.3) {
  hull() {
    for (x = [-w/2 + r, w/2 - r])
      for (y = [-l/2 + r, l/2 - r]) {
        translate([x, y, ch]) cylinder(r = r, h = h - 2*ch);
        translate([x, y, 0])  cylinder(r = max(1, r - ch), h = h);
      }
  }
}

module rounded_prism(w, l, h, r = 4.5) {
  hull() {
    for (x = [-w/2 + r, w/2 - r])
      for (y = [-l/2 + r, l/2 - r])
        translate([x, y, 0]) cylinder(r = r, h = h);
  }
}

module redhawk_centered(w_mm = 42) {
  h_mm = w_mm * (13.49 / 26.0);
  translate([-w_mm/2, -h_mm/2, 0])
    resize([w_mm, 0, 0], auto = true)
      import("redhawk_logo.svg", center = true);
}

module red_logo_inlay(extra_h = 0.0) {
  translate([art_cx, 4.0, lid_t - inlay_h])
    linear_extrude(height = inlay_h + extra_h)
      redhawk_centered(is_console ? 44 : 42);
}

module white_text_inlay(extra_h = 0.0) {
  translate([0, 0, lid_t - inlay_h])
    linear_extrude(height = inlay_h + extra_h) {
      translate([art_cx, 32.0, 0])
        text("HOOPHOIST", size = 5.6, halign = "center", valign = "center", font = "Helvetica:style=Bold");
      translate([art_cx, -17.0, 0])
        text("hoophoist.com", size = 3.5, halign = "center", valign = "center", font = "Helvetica:style=Bold");
      if (is_console) {
        for (i = [0 : 2])
          translate([btn_x, btn_ys[i] - 14.2, 0])
            text(btn_labels[i], size = 3.8, halign = "center", valign = "center", font = "Helvetica:style=Bold");
      }
    }
}

module base_shell() {
  difference() {
    union() {
      // Chamfered outer shell (flat top rim at z = base_h)
      difference() {
        sleek_box(box_w, box_l, base_h + 6.0, r = corner_r, ch = bevel);
        translate([-box_w, -box_l, base_h]) cube([2*box_w, 2*box_l, 12]);
        translate([0, 0, floor_t])
          rounded_prism(box_w - 2*wall, box_l - 2*wall, base_h + 8, r = 4.4);
      }

      // 4x Corner M3 Pass-Through Towers (screwless top: screws enter from underside)
      for (x = [-boss_x, boss_x])
        for (y = [-boss_y, boss_y])
          translate([x, y, floor_t])
            cylinder(d = 8.4, h = base_h - floor_t);

      // 4x M3 Heat-Set Insert PCB Standoffs (60 x 68 mm PCB, holes at +/-25, +/-29)
      for (dx = [-25, 25])
        for (dy = [-29, 29])
          translate([pcb_cx + dx, pcb_cy + dy, floor_t])
            cylinder(d = 8.2, h = pcb_standoff_h);

      // Internal soft antenna U-cradle clip (supports hidden stubby antenna)
      translate([ant_x - 6.5, 20.0, floor_t])
        difference() {
          cube([13.0, 6.0, z_ant - floor_t + 2.0]);
          translate([6.5, -1, z_ant - floor_t])
            rotate([-90, 0, 0]) cylinder(d = 8.4, h = 8.5);
          translate([2.3, -1, z_ant - floor_t])
            cube([8.4, 8.5, 6.0]);
        }
    }

    // 4x Underside recessed M3 screw tunnels (sized for standard M3x10 or M3x12 screws!)
    shelf_z = base_h - 6.0;
    for (x = [-boss_x, boss_x])
      for (y = [-boss_y, boss_y]) {
        translate([x, y, -0.5]) cylinder(d = 6.2, h = shelf_z + 0.5);
        translate([x, y, shelf_z]) cylinder(d1 = 6.2, d2 = 3.4, h = 1.4); // 45-deg self-supporting taper
        translate([x, y, shelf_z]) cylinder(d = 3.4, h = 8.0);
      }

    // 4x PCB Standoff Heat-Set Insert Holes (4.0mm x 6.2mm deep, 2.4mm solid floor)
    for (dx = [-25, 25])
      for (dy = [-29, 29])
        translate([pcb_cx + dx, pcb_cy + dy, 0]) {
          translate([0, 0, floor_t - 0.2]) cylinder(d = insert_d, h = pcb_standoff_h + 0.5);
          translate([0, 0, z_pcb_bot - insert_ch_h])
            cylinder(d1 = insert_d, d2 = insert_ch_d, h = insert_ch_h + 0.05);
        }

    // Clean recessed DC Barrel Jack port on -Y bottom wall (ZERO antenna hole!)
    translate([dc_x, -box_l/2 + wall/2, z_dc])
      rotate([90, 0, 0])
        cylinder(d = dc_hole_d, h = wall + 4, center = true);
    translate([dc_x, -box_l/2 + 0.5, z_dc])
      rotate([90, 0, 0])
        cylinder(d = dc_recess_d, h = 1.6, center = true);
  }
}

module top_lid_black() {
  difference() {
    union() {
      // Chamfered top cap (z = 0..lid_t)
      difference() {
        translate([0, 0, -3.0])
          sleek_box(box_w, box_l, lid_t + 3.0, r = corner_r, ch = bevel);
        translate([-box_w, -box_l, -6]) cube([2*box_w, 2*box_l, 6]);
      }

      // Snug inner alignment lip (0.35mm wall clearance)
      translate([0, 0, -1.8])
        difference() {
          rounded_prism(box_w - 2*wall - 0.35, box_l - 2*wall - 0.35, 1.8, r = 4.2);
          translate([0, 0, -0.5])
            rounded_prism(box_w - 2*wall - 3.35, box_l - 2*wall - 3.35, 3.0, r = 3.4);
          for (x = [-boss_x, boss_x])
            for (y = [-boss_y, boss_y])
              translate([x, y, -0.5]) cylinder(d = 9.2, h = 3.0);
        }

      // 4x Downward M3 Heat-Set Insert Bosses (screwless top face!)
      for (x = [-boss_x, boss_x])
        for (y = [-boss_y, boss_y])
          translate([x, y, -7.5])
            cylinder(d = 8.2, h = 7.8);
    }

    // 4x Lid Heat-Set Insert Pockets (leaves 1.8mm solid top skin above insert)
    for (x = [-boss_x, boss_x])
      for (y = [-boss_y, boss_y])
        translate([x, y, 0]) {
          translate([0, 0, -7.8]) cylinder(d = insert_d, h = 8.5);
          translate([0, 0, -7.5 - 0.05])
            cylinder(d1 = insert_ch_d, d2 = insert_d, h = insert_ch_h + 0.05);
        }

    // Console LEFT-side 16mm pushbutton cutouts
    if (is_console) {
      for (y = btn_ys)
        translate([btn_x, y, -3]) cylinder(d = btn_d, h = lid_t + 5);
    }

    // Tiny status LED viewing pinhole above ESP32 / D1 Mini
    translate([art_cx - 8.5, -26.0, -3])
      cylinder(d = 2.8, h = lid_t + 5);

    // Subtract flush inlay pockets for Red Hawk & White Text (zero overlap for Bambu H2D)
    red_logo_inlay(extra_h = 0.5);
    white_text_inlay(extra_h = 0.5);
  }
}

module ghost_hardware() {
  color("#166534")
    translate([pcb_cx - pcb_w/2, pcb_cy - pcb_l/2, z_pcb_bot])
      cube([pcb_w, pcb_l, pcb_t]);
  color("#e2e8f0")
    for (dx = [-25, 25])
      for (dy = [-29, 29])
        translate([pcb_cx + dx, pcb_cy + dy, z_pcb_top])
          cylinder(d = 5.4, h = 1.6);
  // DC-005 barrel jack
  color("#0f172a")
    translate([dc_x - 4.5, pcb_cy - 34.0, z_pcb_top])
      cube([9.0, 14.4, 11.0]);
  // ESP32 / D1 Mini zone
  color("#1e293b")
    translate([pcb_cx - 8.5 - 14.0, pcb_cy - 15.5, z_pcb_top + 8.0])
      cube([28.0, 41.0, 3.2]);
  // CC1101 + hidden internal antenna
  color("#2563eb")
    translate([ant_x - 7.5, pcb_cy - 21.5, z_ant - 0.8])
      cube([15.0, 28.0, 1.6]);
  color("#eab308")
    translate([ant_x, pcb_cy + 6.5, z_ant])
      rotate([-90, 0, 0]) cylinder(d = 6.6, h = 11.0);
  color("#111827")
    translate([ant_x, pcb_cy + 17.5, z_ant])
      rotate([-90, 0, 0]) { cylinder(d = 7.8, h = 38.0); translate([0, 0, 38.0]) sphere(d = 7.8); }
  if (is_console) {
    for (y = btn_ys)
      color("#334155") translate([btn_x, y, base_h - 19.0]) cylinder(d = 15.8, h = 19.0);
  }
}

if (part == "base") {
  base_shell();
} else if (part == "lid_black") {
  translate([0, 0, lid_t]) rotate([0, 180, 0]) top_lid_black();
} else if (part == "lid_red") {
  translate([0, 0, lid_t]) rotate([0, 180, 0]) red_logo_inlay();
} else if (part == "lid_white") {
  translate([0, 0, lid_t]) rotate([0, 180, 0]) white_text_inlay();
} else if (part == "assembly_check") {
  color("#475569") base_shell();
  ghost_hardware();
} else {
  base_shell();
  translate([box_w + 14, 0, lid_t]) rotate([0, 180, 0]) {
    color("#1e293b") top_lid_black();
    color("#dc2626") red_logo_inlay();
    color("#f8fafc") white_text_inlay();
  }
}
