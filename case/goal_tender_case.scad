// ============================================================================
// Goal Tender BLE Remote — Multi-Color 3D-Printed Enclosure (Bambu H2D)
// Black Case + Red Hawk Logo Inlay + White Text Inlay (Flush 0.6mm Face-Down)
// ============================================================================

part = "all"; // "all", "base", "lid_black", "lid_red", "lid_white"

// --- Enclosure Dimensions (mm) ---
box_w = 74;
box_l = 132;            // Spacious layout for Red Hawk header + 3x 16mm buttons
base_h = 44;            // Clearance for socketed headers + 16mm button bodies
lid_t = 3.0;
wall = 2.4;
corner_r = 5.0;
pcb_standoff_h = 5.0;
inlay_h = 0.6;          // 3 layers at 0.20mm layer height for crisp color

// --- 16mm R13-507 Pushbutton Cutouts ---
btn_d = 16.4;
btn_y_positions = [10, -17, -44]; // UP, DOWN, STOP
btn_labels = ["UP", "DOWN", "STOP"];

// --- Hardware Cutouts ---
sma_d = 6.6;
usb_w = 13.0;
usb_h = 8.0;
led_hole_d = 3.5;

$fn = 48;

module rounded_box(w, l, h, r) {
  hull() {
    for (x = [-w/2 + r, w/2 - r])
      for (y = [-l/2 + r, l/2 - r])
        translate([x, y, 0]) cylinder(r = r, h = h);
  }
}

module redhawk_2d() {
  // Force exact 58mm width (~30mm tall) and center at (0, 0)
  translate([-20, -5, 0])
    resize([40, 0, 0], auto = true)
      import("redhawk_logo.svg", center = true);
}

module white_text_2d() {
  // Centered header title above Red Hawk
  translate([0, 58, 0])
    text("HOOPHOIST", size = 5.6, halign = "center", valign = "center", font = "Helvetica:style=Bold");

  // Button labels
  for (i = [0 : 2]) {
    translate([0, btn_y_positions[i] - 12.2, 0])
      text(btn_labels[i], size = 4.4, halign = "center", valign = "center", font = "Helvetica:style=Bold");
  }
}

module red_logo_inlay() {
  translate([0, 34, lid_t - inlay_h])
    linear_extrude(height = inlay_h + 0.02)
      redhawk_2d();
}

module white_text_inlay() {
  translate([0, 0, lid_t - inlay_h])
    linear_extrude(height = inlay_h + 0.02)
      white_text_2d();
}

module base_shell() {
  difference() {
    union() {
      difference() {
        rounded_box(box_w, box_l, base_h, corner_r);
        translate([0, 0, wall])
          rounded_box(box_w - 2*wall, box_l - 2*wall, base_h, max(1, corner_r - wall));
      }

      // 4x Corner M3 Screw Bosses
      for (x = [-box_w/2 + 5.5, box_w/2 - 5.5])
        for (y = [-box_l/2 + 5.5, box_l/2 - 5.5])
          translate([x, y, wall])
            cylinder(d = 7.5, h = base_h - wall - 0.5);

      // 4x M3 PCB Mounting Standoffs for 62x96mm Carvera PCB (holes at +/-26, +/-44 from board center)
      // Board center at y = -7 -> board spans y = -55..41, clearing the 7.5mm corner bosses (~1.75mm)
      // v1 used y = [-60, 28], which pushed the USB end into the wall and corner bosses
      for (x = [-26, 26])
        for (y = [-51, 37])
          translate([x, y, wall])
            difference() {
              cylinder(d = 6.5, h = pcb_standoff_h);
              translate([0, 0, 0.5]) cylinder(d = 2.8, h = pcb_standoff_h);
            }
    }

    // M3 pilot holes in corner bosses
    for (x = [-box_w/2 + 5.5, box_w/2 - 5.5])
      for (y = [-box_l/2 + 5.5, box_l/2 - 5.5])
        translate([x, y, base_h - 14])
          cylinder(d = 2.9, h = 15);

    // Top wall: SMA Antenna Hole
    translate([0, box_l/2 - wall/2, wall + pcb_standoff_h + 16])
      rotate([-90, 0, 0])
        cylinder(d = sma_d, h = wall + 4, center = true);

    // Bottom wall: USB Power Cutout
    translate([0, -box_l/2 + wall/2, wall + pcb_standoff_h + 10.5])
      cube([usb_w, wall + 4, usb_h], center = true);
  }
}

module top_lid_black() {
  difference() {
    union() {
      rounded_box(box_w, box_l, lid_t, corner_r);
      translate([0, 0, -2.0])
        difference() {
          rounded_box(box_w - 2*wall - 0.35, box_l - 2*wall - 0.35, 2.0, max(1, corner_r - wall));
          translate([0, 0, -0.5])
            rounded_box(box_w - 2*wall - 3.35, box_l - 2*wall - 3.35, 3.0, max(1, corner_r - wall));
          // Corner boss relief: base M3 bosses (d=7.5) extend to 0.5mm below rim
          for (x = [-box_w/2 + 5.5, box_w/2 - 5.5])
            for (y = [-box_l/2 + 5.5, box_l/2 - 5.5])
              translate([x, y, -0.5])
                cylinder(d = 8.4, h = 3.0);
        }
    }

    // 3x 16mm Pushbutton Holes
    for (y = btn_y_positions)
      translate([0, y, -3]) cylinder(d = btn_d, h = lid_t + 5);

    // Status LED Viewing Hole (top-right)
    translate([box_w/2 - 11, box_l/2 - 20, -3])
      cylinder(d = led_hole_d, h = lid_t + 5);

    // 4x Corner M3 Countersunk Screw Holes
    for (x = [-box_w/2 + 5.5, box_w/2 - 5.5])
      for (y = [-box_l/2 + 5.5, box_l/2 - 5.5]) {
        translate([x, y, -3]) cylinder(d = 3.4, h = lid_t + 5);
        translate([x, y, lid_t - 1.6]) cylinder(d1 = 3.4, d2 = 6.2, h = 1.8);
      }

    // Subtract flush inlay pockets for Red Hawk and White Text
    translate([0, 34, lid_t - inlay_h])
      linear_extrude(height = inlay_h + 0.5)
        redhawk_2d();
    translate([0, 0, lid_t - inlay_h])
      linear_extrude(height = inlay_h + 0.5)
        white_text_2d();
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
} else {
  base_shell();
  translate([box_w + 14, 0, lid_t]) rotate([0, 180, 0]) {
    color("#1e293b") top_lid_black();
    color("#dc2626") red_logo_inlay();
    color("#f8fafc") white_text_inlay();
  }
}
