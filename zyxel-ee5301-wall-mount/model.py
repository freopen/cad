"""Parametric Wall Mounting Bracket for Zyxel EE5301-00 (build123d).

Derived from the reference Zyxel PE5301-01 / EE5301-00 stadium-shaped cradle,
with user-requested modifications:
1. Clean bottom shelf only (no tall side cable-hiding flap).
2. Fiber channel notch on the right (+X) side only.
3. Thin back plate with parametric, support-free through-keyholes that hang
   directly on two existing protruding screw shafts — leaving open ventilation
   space between the back plate and the router (which also clears the screw heads).

Coordinate convention (assembled & print-ready — same orientation!):
  - X : Left (-X) to Right (+X) when facing the wall-mounted router; X = 0 centered.
        The right-side fiber channel notch is on the +X curved end wall.
  - Y : Wall plane is at Y = 0; bracket & router extend forward toward -Y.
        (Front view in OCP CAD Viewer looks from -Y toward +Y: +X is right, +Z is up.)
  - Z : Vertical (+Z up); flat bottom sits directly on the Z = 0 build plate.

Run via VS Code (`Ctrl+Shift+B` / `scripts/cad_run.py`) to inspect the bracket
with translucent router & protruding-screw fit-check references in OCP CAD Viewer
and export print-ready `zyxel_ee5301_wall_mount.3mf` and
`zyxel_ee5301_snugness_check.3mf` (a quick-print 20 mm fit-check ring with
matching thin keyhole tabs on the back side).
"""

from __future__ import annotations

import math

from build123d import (
    Axis,
    BuildLine,
    BuildPart,
    BuildSketch,
    Circle,
    Color,
    Compound,
    Locations,
    Mode,
    Part,
    Plane,
    Polyline,
    Rectangle,
    SlotOverall,
    ThreePointArc,
    chamfer,
    extrude,
    fillet,
    make_face,
)

# =============================================================================
# Parametric Dimensions (all units in mm)
# =============================================================================

# --- Existing Protruding Wall Screws (UPDATE THESE WITH YOUR MEASUREMENTS!) ---
SCREW_SPACING = 130.0  # Center-to-center horizontal distance between the two wall screws
SCREW_SHAFT_DIA = 3.0  # Outer diameter of the screw shank / thread
SCREW_HEAD_DIA = 6.0  # Outer diameter of the screw head
SCREW_HEAD_DEPTH = 3.0  # Head thickness from underside of head to front tip of head
SCREW_SHAFT_PROTRUSION = 5.0  # Exposed shaft length from wall to underside of screw head
KEYHOLE_SLOT_LENGTH = 6.0  # Vertical slide distance from entry center to hanging shaft center
KEYHOLE_CLEARANCE = 0.6  # Extra diametral FDM sliding clearance on shaft & entry openings
KEYHOLE_HEAD_CLEARANCE = 0.5  # Minimum extra Y clearance between screw head tip and router back
KEYHOLE_HANG_Z = 82.0  # Resting screw shaft center height above shelf bottom (Z = 0)
SCREW_RIGHT_Z_OFFSET = 0.0  # Optional vertical offset of right screw (+ = right screw higher)

# --- Router & Bottom Shelf (estimated from reference model + Zyxel EE5301-00 specs) ---
ROUTER_WIDTH = 190.0  # Nominal Zyxel EE5301-00 width (X) for fit-check reference
ROUTER_DEPTH = 65.0  # Nominal Zyxel EE5301-00 depth (Y) for fit-check reference
ROUTER_HEIGHT = 200.5  # Nominal Zyxel EE5301-00 height (Z) for fit-check reference

CAVITY_WIDTH = 190.0  # Inner stadium cavity width (X), matches proven reference bracket
CAVITY_DEPTH = 66.0  # Inner stadium cavity depth (Y = 65 + 1 mm clearance), matches reference
WALL_THICKNESS = 3.0  # Stadium perimeter wall thickness
FLOOR_THICKNESS = 3.0  # Bottom shelf floor thickness
SHELF_HEIGHT = 33.0  # Bottom shelf rim height (Z)
FLOOR_RIM_WIDTH = 5.0  # Solid bottom ledge around inner stadium perimeter
FLOOR_RIB_WIDTH = 5.0  # Transverse support rib width across bottom floor
FLOOR_RIB_COUNT = 3  # Number of transverse ribs (3 ribs -> 4 ventilation cutouts)
FLOOR_VENT_FILLET = 4.0  # Corner radius of bottom ventilation cutouts

# --- Right-Side Fiber Channel Notch (+X end only) ---
FIBER_CHANNEL_WIDTH = 10.0  # Parallel U-slot width for fiber cable exit
FIBER_CHANNEL_BOTTOM_Z = 16.0  # Lowest Z of the semicircular notch bottom
FIBER_CHANNEL_TOP_FILLET = 10.0  # Smooth lead-in fillet radius at top rim of notch

# --- Back Plate, Rear Ventilation Gap & Finishing ---
BACK_PLATE_THICKNESS = 4.0  # Thin back plate hanging on screw shaft (<= SCREW_SHAFT_PROTRUSION)
ROUTER_BACK_GAP = 5.0  # Minimum open ventilation air gap between back plate front and router back
BACK_PLATE_MIN_HEIGHT = 100.0  # Minimum back plate height (auto-expands if keyholes need more)
BACK_PLATE_CORNER_RADIUS = 10.0  # Rounding on top-left & top-right corners of back plate
KEYHOLE_TOP_MARGIN = 8.0  # Minimum solid material above highest keyhole shaft peak
KEYHOLE_EDGE_MARGIN = 7.0  # Minimum solid material outboard of each keyhole entry circle
BACK_TRANSITION_FILLET = 2.5  # Vertical stress-relief fillet where shelf standoff meets back plate
KEYHOLE_ROOF_ANGLE_DEG = 46.0  # Self-supporting teardrop peak slope (> 45 deg -> zero overhangs)
KEYHOLE_TAPER_ANGLE_DEG = 55.0  # Steep entry-to-slot funnel slope (crisp print, zero hanging edges)
BED_CHAMFER = 0.4  # Anti-elephant-foot 45-deg chamfer on Z = 0 build-plate edges
SNUGNESS_CHECK_HEIGHT = 20.0  # Base wall height (2 cm) of the quick-print fit & keyhole test ring
SNUGNESS_KEYHOLE_TOP_MARGIN = 5.0  # Solid margin above keyhole shaft peak on raised keyhole tabs


def _require_part(builder: BuildPart) -> Part:
    """Narrow BuildPart.part (typed as Part | None in build123d) to Part."""
    part = builder.part
    assert part is not None, "BuildPart produced no solid geometry"
    return part


# =============================================================================
# Derived Geometry & Parametric Validation
# =============================================================================


def compute_bracket_metrics(
    *,
    screw_spacing: float = SCREW_SPACING,
    screw_shaft_dia: float = SCREW_SHAFT_DIA,
    screw_head_dia: float = SCREW_HEAD_DIA,
    screw_head_depth: float = SCREW_HEAD_DEPTH,
    screw_shaft_protrusion: float = SCREW_SHAFT_PROTRUSION,
    back_plate_thickness: float = BACK_PLATE_THICKNESS,
    router_back_gap: float = ROUTER_BACK_GAP,
    keyhole_slot_length: float = KEYHOLE_SLOT_LENGTH,
    keyhole_clearance: float = KEYHOLE_CLEARANCE,
    keyhole_head_clearance: float = KEYHOLE_HEAD_CLEARANCE,
    keyhole_hang_z: float = KEYHOLE_HANG_Z,
    screw_right_z_offset: float = SCREW_RIGHT_Z_OFFSET,
) -> dict[str, float]:
    """Compute and validate all derived dimensions for a given screw configuration."""
    r_entry = (screw_head_dia + keyhole_clearance) / 2.0
    r_shaft = (screw_shaft_dia + keyhole_clearance) / 2.0
    alpha = math.radians(KEYHOLE_ROOF_ANGLE_DEG)
    taper = math.radians(KEYHOLE_TAPER_ANGLE_DEG)

    if r_entry <= r_shaft:
        raise ValueError("SCREW_HEAD_DIA must be larger than SCREW_SHAFT_DIA.")
    if back_plate_thickness < 2.0:
        raise ValueError("BACK_PLATE_THICKNESS must be >= 2.0 mm for structural strength.")
    if back_plate_thickness > screw_shaft_protrusion + 1e-6:
        raise ValueError(
            f"BACK_PLATE_THICKNESS ({back_plate_thickness:.1f} mm) exceeds "
            f"SCREW_SHAFT_PROTRUSION ({screw_shaft_protrusion:.1f} mm); "
            "the back plate would not fit behind the screw head."
        )
    if screw_spacing < 2.0 * r_entry + 6.0:
        raise ValueError("SCREW_SPACING is too small for the two keyhole openings not to overlap.")

    # Minimum slot travel so screw head is well-captured above the entry taper
    x_taper = max(r_shaft, r_entry * math.sin(taper))
    z_taper_rel = math.sqrt(max(0.0, r_entry**2 - x_taper**2)) + (x_taper - r_shaft) * math.tan(
        taper
    )
    if keyhole_slot_length < z_taper_rel + 1.5:
        raise ValueError(
            f"KEYHOLE_SLOT_LENGTH ({keyhole_slot_length:.1f} mm) is too short for "
            f"head/shaft geometry; must be >= {z_taper_rel + 1.5:.1f} mm."
        )

    # Router back standoff from wall (Y = 0) provides BOTH the requested ventilation gap
    # in front of the thin back plate AND guaranteed clearance past the protruding screw heads.
    router_standoff = max(
        back_plate_thickness + max(router_back_gap, WALL_THICKNESS + 1.0),
        screw_shaft_protrusion + screw_head_depth + keyhole_head_clearance,
    )
    actual_vent_gap = router_standoff - back_plate_thickness

    inner_radius = CAVITY_DEPTH / 2.0
    outer_radius = inner_radius + WALL_THICKNESS
    straight_span = CAVITY_WIDTH - CAVITY_DEPTH

    back_plate_width = max(
        straight_span,
        screw_spacing + 2.0 * (r_entry + KEYHOLE_EDGE_MARGIN),
    )

    z_hang_left = keyhole_hang_z
    z_hang_right = keyhole_hang_z + screw_right_z_offset
    z_entry_min = min(z_hang_left, z_hang_right) - keyhole_slot_length
    if z_entry_min - r_entry < SHELF_HEIGHT + 6.0:
        raise ValueError(
            "Keyhole entry opening sits too close to the shelf rim; increase KEYHOLE_HANG_Z."
        )

    z_shaft_peak_max = max(z_hang_left, z_hang_right) + r_shaft / math.cos(alpha)
    back_plate_height = max(
        BACK_PLATE_MIN_HEIGHT,
        z_shaft_peak_max + KEYHOLE_TOP_MARGIN,
    )

    y_cavity_back = -router_standoff
    y_cavity_center = y_cavity_back - inner_radius
    y_cavity_front = y_cavity_back - CAVITY_DEPTH
    y_outer_front = y_cavity_front - WALL_THICKNESS
    y_outer_back = y_cavity_back + WALL_THICKNESS

    return {
        "r_entry": r_entry,
        "r_shaft": r_shaft,
        "back_plate_thickness": back_plate_thickness,
        "router_standoff": router_standoff,
        "actual_vent_gap": actual_vent_gap,
        "back_plate_width": back_plate_width,
        "back_plate_height": back_plate_height,
        "inner_radius": inner_radius,
        "outer_radius": outer_radius,
        "straight_span": straight_span,
        "y_cavity_back": y_cavity_back,
        "y_cavity_center": y_cavity_center,
        "y_cavity_front": y_cavity_front,
        "y_outer_front": y_outer_front,
        "y_outer_back": y_outer_back,
        "z_hang_left": z_hang_left,
        "z_hang_right": z_hang_right,
        "z_shaft_peak_max": z_shaft_peak_max,
    }


Point2D = tuple[float, float]
Arc3Pt = tuple[Point2D, Point2D, Point2D]


def _keyhole_through_geometry(
    xc: float,
    z_hang: float,
    slot_length: float,
    r_entry: float,
    r_shaft: float,
) -> tuple[list[Arc3Pt], list[Point2D]]:
    """Compute through-plate keyhole arcs and polyline (entry circle + 55-deg taper + peak)."""
    alpha = math.radians(KEYHOLE_ROOF_ANGLE_DEG)
    taper = math.radians(KEYHOLE_TAPER_ANGLE_DEG)
    z_entry = z_hang - slot_length

    # Point on upper entry circle where tangent reaches taper (or meets r_shaft directly)
    if r_entry * math.sin(taper) > r_shaft:
        x_t = r_entry * math.sin(taper)
        z_t = z_entry + r_entry * math.cos(taper)
        z_taper_top = z_t + (x_t - r_shaft) * math.tan(taper)
    else:
        x_t = r_shaft
        z_t = z_entry + math.sqrt(r_entry**2 - r_shaft**2)
        z_taper_top = z_t

    # Teardrop roof of narrow shaft slot (tangent to circle of radius r_shaft at z_hang)
    z_shaft_peak = z_hang + r_shaft / math.cos(alpha)
    z_shaft_shoulder = z_shaft_peak - r_shaft * math.tan(alpha)

    arcs: list[Arc3Pt] = [
        ((xc + x_t, z_t), (xc + r_entry, z_entry), (xc, z_entry - r_entry)),
        ((xc, z_entry - r_entry), (xc - r_entry, z_entry), (xc - x_t, z_t)),
    ]
    pts: list[Point2D] = [(xc - x_t, z_t)]
    if x_t > r_shaft + 1e-6:
        pts.append((xc - r_shaft, z_taper_top))
    pts.extend(
        [
            (xc - r_shaft, z_shaft_shoulder),
            (xc, z_shaft_peak),
            (xc + r_shaft, z_shaft_shoulder),
        ]
    )
    if x_t > r_shaft + 1e-6:
        pts.append((xc + r_shaft, z_taper_top))
    pts.append((xc + x_t, z_t))
    return arcs, pts


# =============================================================================
# Main Printable Part: Zyxel EE5301-00 Wall Mount Bracket
# =============================================================================


def build_wall_bracket(
    *,
    screw_spacing: float = SCREW_SPACING,
    screw_shaft_dia: float = SCREW_SHAFT_DIA,
    screw_head_dia: float = SCREW_HEAD_DIA,
    screw_head_depth: float = SCREW_HEAD_DEPTH,
    screw_shaft_protrusion: float = SCREW_SHAFT_PROTRUSION,
    back_plate_thickness: float = BACK_PLATE_THICKNESS,
    router_back_gap: float = ROUTER_BACK_GAP,
    keyhole_slot_length: float = KEYHOLE_SLOT_LENGTH,
    keyhole_clearance: float = KEYHOLE_CLEARANCE,
    keyhole_head_clearance: float = KEYHOLE_HEAD_CLEARANCE,
    keyhole_hang_z: float = KEYHOLE_HANG_Z,
    screw_right_z_offset: float = SCREW_RIGHT_Z_OFFSET,
) -> Part:
    """Build the complete single-piece, support-free Zyxel EE5301-00 wall bracket."""
    m = compute_bracket_metrics(
        screw_spacing=screw_spacing,
        screw_shaft_dia=screw_shaft_dia,
        screw_head_dia=screw_head_dia,
        screw_head_depth=screw_head_depth,
        screw_shaft_protrusion=screw_shaft_protrusion,
        back_plate_thickness=back_plate_thickness,
        router_back_gap=router_back_gap,
        keyhole_slot_length=keyhole_slot_length,
        keyhole_clearance=keyhole_clearance,
        keyhole_head_clearance=keyhole_head_clearance,
        keyhole_hang_z=keyhole_hang_z,
        screw_right_z_offset=screw_right_z_offset,
    )

    bp_w = m["back_plate_width"]
    bp_h = m["back_plate_height"]
    bp_t = m["back_plate_thickness"]
    standoff = m["router_standoff"]
    straight_span = m["straight_span"]
    y_cav_c = m["y_cavity_center"]
    y_outer_back = m["y_outer_back"]
    r_entry = m["r_entry"]
    r_shaft = m["r_shaft"]

    outer_w = CAVITY_WIDTH + 2.0 * WALL_THICKNESS
    outer_d = CAVITY_DEPTH + 2.0 * WALL_THICKNESS

    # Front XZ plane with local_x = +X, local_y = +Z, normal = -Y (right-hand rule!)
    # Extruding +amount moves toward -Y (into the room / toward the router).
    wall_xz_plane = Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))

    # Right-side YZ plane for cutting the +X fiber channel notch
    # local_x = +Y, local_y = +Z, normal = +X
    right_cut_x = CAVITY_WIDTH / 2.0 - 2.0
    right_yz_plane = Plane(origin=(right_cut_x, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))

    # Floor ventilation cutout spacing (3 ribs at X = -37.5, 0, +37.5 for default 190 mm width)
    vent_w = CAVITY_WIDTH - 2.0 * FLOOR_RIM_WIDTH
    vent_d = CAVITY_DEPTH - 2.0 * FLOOR_RIM_WIDTH
    rib_pitch = (vent_w - 30.0) / (FLOOR_RIB_COUNT + 1)
    rib_xs = [(i - (FLOOR_RIB_COUNT - 1) / 2.0) * rib_pitch for i in range(FLOOR_RIB_COUNT)]

    # Screw centers (left at -spacing/2, right at +spacing/2)
    keyholes = [
        (-screw_spacing / 2.0, m["z_hang_left"]),
        (screw_spacing / 2.0, m["z_hang_right"]),
    ]

    with BuildPart() as bracket:
        # 1. Outer bottom shelf (stadium prism from Z = 0 to SHELF_HEIGHT)
        with BuildSketch(Plane.XY):
            with Locations((0, y_cav_c)):
                SlotOverall(outer_w, outer_d)
        extrude(amount=SHELF_HEIGHT)

        # 2. Central lower standoff bridge (Z = 0..SHELF_HEIGHT, X in [-62, +62])
        #    Rigidly connects the bottom shelf to the wall-mounted back plate while
        #    leaving open ventilation space above Z = SHELF_HEIGHT behind the router.
        with BuildSketch(wall_xz_plane):
            with Locations((0, SHELF_HEIGHT / 2.0)):
                Rectangle(straight_span, SHELF_HEIGHT)
        extrude(amount=standoff)

        # 3. Thin wall-mounting back plate (Y in [-bp_t, 0], Z in [0, bp_h])
        #    Hangs directly on the screw shafts; sits cleanly behind the outer stadium
        #    so wide screw spacings never collide with the curved shelf ends.
        with BuildSketch(wall_xz_plane) as bp_sk:
            with Locations((0, bp_h / 2.0)):
                Rectangle(bp_w, bp_h)
            top_verts = [v for v in bp_sk.vertices() if v.Y > bp_h - 1.0]
            fillet(top_verts, radius=BACK_PLATE_CORNER_RADIUS)
        extrude(amount=bp_t)

        # 4. Vertical stress-relief fillets where the central standoff meets the shelf & back plate
        standoff_step = abs(y_outer_back) - bp_t  # Clear Y gap from back plate front to stadium
        if abs(bp_w - straight_span) < 1e-3:
            # Back plate flush with standoff width: fillet concave seam against outer stadium
            r_fil = min(BACK_TRANSITION_FILLET, standoff_step * 0.65)
            if r_fil >= 0.4:
                seam_edges = [
                    e
                    for e in bracket.edges().filter_by(Axis.Z)
                    if abs(abs(e.center().X) - straight_span / 2.0) < 0.2
                    and abs(e.center().Y - y_outer_back) < 0.2
                    and e.bounding_box().max.Z <= SHELF_HEIGHT + 0.5
                ]
                if seam_edges:
                    fillet(seam_edges, radius=r_fil)
        elif standoff_step >= 0.8:
            # Wide back plate: fillet concave vertical seams where standoff meets back plate front
            r_fil = min(
                BACK_TRANSITION_FILLET,
                standoff_step * 0.45,
                (bp_w - straight_span) / 2.0 * 0.45,
            )
            if r_fil >= 0.4:
                seam_edges = [
                    e
                    for e in bracket.edges().filter_by(Axis.Z)
                    if abs(abs(e.center().X) - straight_span / 2.0) < 0.2
                    and abs(e.center().Y - (-bp_t)) < 0.2
                    and e.bounding_box().max.Z <= SHELF_HEIGHT + 0.5
                ]
                if seam_edges:
                    fillet(seam_edges, radius=r_fil)

        # 5. Hollow out the stadium router cavity (Z from FLOOR_THICKNESS upward)
        with BuildSketch(Plane.XY.offset(FLOOR_THICKNESS)):
            with Locations((0, y_cav_c)):
                SlotOverall(CAVITY_WIDTH, CAVITY_DEPTH)
        extrude(amount=SHELF_HEIGHT + 5.0, mode=Mode.SUBTRACT)

        # 6. Cut 4 rounded ventilation openings through the bottom floor (Z = 0..FLOOR_THICKNESS)
        with BuildSketch(Plane.XY.offset(-1.0)) as vent_sk:
            with Locations((0, y_cav_c)):
                SlotOverall(vent_w, vent_d)
            for rx in rib_xs:
                with Locations((rx, y_cav_c)):
                    Rectangle(FLOOR_RIB_WIDTH, CAVITY_DEPTH, mode=Mode.SUBTRACT)
            fillet(vent_sk.vertices(), radius=FLOOR_VENT_FILLET)
        extrude(amount=FLOOR_THICKNESS + 2.0, mode=Mode.SUBTRACT)

        # 7. Cut the fiber channel U-notch on the RIGHT (+X) curved end wall ONLY
        f_r = FIBER_CHANNEL_WIDTH / 2.0
        f_fillet = FIBER_CHANNEL_TOP_FILLET
        z_arc_c = FIBER_CHANNEL_BOTTOM_Z + f_r
        z_fillet_start = SHELF_HEIGHT - f_fillet
        if z_fillet_start < z_arc_c:
            raise ValueError(
                "FIBER_CHANNEL_TOP_FILLET overlaps the semicircular bottom of the fiber notch."
            )

        with BuildSketch(right_yz_plane):
            with BuildLine():
                ThreePointArc(
                    (y_cav_c - f_r, z_arc_c),
                    (y_cav_c, FIBER_CHANNEL_BOTTOM_Z),
                    (y_cav_c + f_r, z_arc_c),
                )
                if z_fillet_start > z_arc_c + 1e-6:
                    Polyline(
                        (y_cav_c + f_r, z_arc_c),
                        (y_cav_c + f_r, z_fillet_start),
                    )
                ThreePointArc(
                    (y_cav_c + f_r, z_fillet_start),
                    (
                        y_cav_c + f_r + f_fillet * (1.0 - math.sqrt(0.5)),
                        z_fillet_start + f_fillet * math.sqrt(0.5),
                    ),
                    (y_cav_c + f_r + f_fillet, SHELF_HEIGHT),
                )
                Polyline(
                    (y_cav_c + f_r + f_fillet, SHELF_HEIGHT),
                    (y_cav_c + f_r + f_fillet, SHELF_HEIGHT + 2.0),
                    (y_cav_c - f_r - f_fillet, SHELF_HEIGHT + 2.0),
                    (y_cav_c - f_r - f_fillet, SHELF_HEIGHT),
                )
                ThreePointArc(
                    (y_cav_c - f_r - f_fillet, SHELF_HEIGHT),
                    (
                        y_cav_c - f_r - f_fillet * (1.0 - math.sqrt(0.5)),
                        z_fillet_start + f_fillet * math.sqrt(0.5),
                    ),
                    (y_cav_c - f_r, z_fillet_start),
                )
                if z_fillet_start > z_arc_c + 1e-6:
                    Polyline(
                        (y_cav_c - f_r, z_fillet_start),
                        (y_cav_c - f_r, z_arc_c),
                    )
            make_face()
        extrude(amount=WALL_THICKNESS + 6.0, mode=Mode.SUBTRACT)

        # 8. Cut simple through-plate keyholes into the thin back plate
        #    (no front recess pocket needed — screw heads sit freely in the rear ventilation gap!)
        through_plane = wall_xz_plane.offset(-1.0)
        for xc, zh in keyholes:
            t_arcs, t_pts = _keyhole_through_geometry(
                xc=xc,
                z_hang=zh,
                slot_length=keyhole_slot_length,
                r_entry=r_entry,
                r_shaft=r_shaft,
            )
            with BuildSketch(through_plane):
                with BuildLine():
                    for p0, p1, p2 in t_arcs:
                        ThreePointArc(p0, p1, p2)
                    Polyline(*t_pts)
                make_face()
            extrude(amount=bp_t + 2.0, mode=Mode.SUBTRACT)

        # 9. Anti-elephant-foot 45-deg chamfer on the Z = 0 build-plate perimeter
        if BED_CHAMFER > 0.0:
            bed_faces = [
                f for f in bracket.faces().filter_by(Axis.Z) if abs(f.bounding_box().min.Z) < 0.05
            ]
            bed_edges = [e for f in bed_faces for e in f.edges()]
            if bed_edges:
                chamfer(bed_edges, length=BED_CHAMFER)

    part = _require_part(bracket)
    part.label = "zyxel_ee5301_wall_mount"
    part.color = Color(0.92, 0.93, 0.95)  # Matte white matching Zyxel chassis
    return part


# =============================================================================
# Quick-Print Fit-Check Ring: 20 mm Walls + Thin Shaft-Hung Keyhole Tabs
# =============================================================================


def build_snugness_check(
    height: float = SNUGNESS_CHECK_HEIGHT,
    *,
    screw_spacing: float = SCREW_SPACING,
    screw_shaft_dia: float = SCREW_SHAFT_DIA,
    screw_head_dia: float = SCREW_HEAD_DIA,
    screw_head_depth: float = SCREW_HEAD_DEPTH,
    screw_shaft_protrusion: float = SCREW_SHAFT_PROTRUSION,
    back_plate_thickness: float = BACK_PLATE_THICKNESS,
    router_back_gap: float = ROUTER_BACK_GAP,
    keyhole_slot_length: float = KEYHOLE_SLOT_LENGTH,
    keyhole_clearance: float = KEYHOLE_CLEARANCE,
    keyhole_head_clearance: float = KEYHOLE_HEAD_CLEARANCE,
    screw_right_z_offset: float = SCREW_RIGHT_Z_OFFSET,
) -> Part:
    """Build a 20 mm stadium fit-check ring with matching thin keyhole tabs on the back side.

    Matches the main bracket's exact router cavity (CAVITY_WIDTH x CAVITY_DEPTH), rear
    ventilation gap, thin back plate (BACK_PLATE_THICKNESS), and through-keyhole slots
    above Z = `height` so screw heads protrude freely into the ventilation air gap.
    """
    m = compute_bracket_metrics(
        screw_spacing=screw_spacing,
        screw_shaft_dia=screw_shaft_dia,
        screw_head_dia=screw_head_dia,
        screw_head_depth=screw_head_depth,
        screw_shaft_protrusion=screw_shaft_protrusion,
        back_plate_thickness=back_plate_thickness,
        router_back_gap=router_back_gap,
        keyhole_slot_length=keyhole_slot_length,
        keyhole_clearance=keyhole_clearance,
        keyhole_head_clearance=keyhole_head_clearance,
        screw_right_z_offset=screw_right_z_offset,
    )

    bp_w = m["back_plate_width"]
    bp_t = m["back_plate_thickness"]
    standoff = m["router_standoff"]
    straight_span = m["straight_span"]
    y_cav_c = m["y_cavity_center"]
    y_outer_back = m["y_outer_back"]
    r_entry = m["r_entry"]
    r_shaft = m["r_shaft"]
    alpha = math.radians(KEYHOLE_ROOF_ANGLE_DEG)

    outer_w = CAVITY_WIDTH + 2.0 * WALL_THICKNESS
    outer_d = CAVITY_DEPTH + 2.0 * WALL_THICKNESS

    # Place keyholes cleanly above the 20 mm standoff bridge inside the thin back-plate tabs
    # so the screw heads sit in open air in front of the thin plate, matching the full bracket.
    z_entry_base = height + 0.5 + r_entry
    z_entry_left = z_entry_base + max(0.0, -screw_right_z_offset)
    z_entry_right = z_entry_base + max(0.0, screw_right_z_offset)
    z_hang_left = z_entry_left + keyhole_slot_length
    z_hang_right = z_entry_right + keyhole_slot_length

    keyholes = [
        (-screw_spacing / 2.0, z_hang_left),
        (screw_spacing / 2.0, z_hang_right),
    ]

    tab_half_w = r_entry + KEYHOLE_EDGE_MARGIN
    z_top_left = z_hang_left + r_shaft / math.cos(alpha) + SNUGNESS_KEYHOLE_TOP_MARGIN
    z_top_right = z_hang_right + r_shaft / math.cos(alpha) + SNUGNESS_KEYHOLE_TOP_MARGIN
    inner_gap = screw_spacing - 2.0 * tab_half_w

    wall_xz_plane = Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))

    with BuildPart() as ring:
        # 1. Outer stadium perimeter (20 mm base height)
        with BuildSketch(Plane.XY):
            with Locations((0, y_cav_c)):
                SlotOverall(outer_w, outer_d)
        extrude(amount=height)

        # 2. Central lower standoff bridge connecting ring to back plate (Z = 0..height)
        with BuildSketch(wall_xz_plane):
            with Locations((0, height / 2.0)):
                Rectangle(straight_span, height)
        extrude(amount=standoff)

        # 3. Thin back plate (bp_t thick) with raised keyhole tabs rising above Z = height
        with BuildSketch(wall_xz_plane) as bp_sk:
            with Locations((0, height / 2.0)):
                Rectangle(bp_w, height)

            outer_gap = 0.0
            if inner_gap < 12.0:
                bar_h = max(z_top_left, z_top_right)
                x_outer = min(bp_w / 2.0, screw_spacing / 2.0 + tab_half_w)
                if bp_w / 2.0 - x_outer < 3.0:
                    x_outer = bp_w / 2.0
                outer_gap = bp_w / 2.0 - x_outer
                with Locations((0, bar_h / 2.0)):
                    Rectangle(2.0 * x_outer, bar_h)
            else:
                for sign, xc, z_top in [
                    (-1.0, -screw_spacing / 2.0, z_top_left),
                    (1.0, screw_spacing / 2.0, z_top_right),
                ]:
                    x_out_abs = min(bp_w / 2.0, abs(xc) + tab_half_w)
                    if bp_w / 2.0 - x_out_abs < 3.0:
                        x_out_abs = bp_w / 2.0
                    outer_gap = max(outer_gap, bp_w / 2.0 - x_out_abs)
                    x_in_abs = abs(xc) - tab_half_w
                    tab_w = x_out_abs - x_in_abs
                    tab_cx = sign * (x_in_abs + tab_w / 2.0)
                    with Locations((tab_cx, z_top / 2.0)):
                        Rectangle(tab_w, z_top)

            min_step_h = min(z_top_left - height, z_top_right - height)
            top_verts = [v for v in bp_sk.vertices() if v.Y > height + 0.5]
            r_top = min(6.0, tab_half_w * 0.45, min_step_h * 0.45)
            if top_verts and r_top >= 0.4:
                fillet(top_verts, radius=r_top)

            step_verts = [
                v
                for v in bp_sk.vertices()
                if abs(v.Y - height) < 0.2 and abs(abs(v.X) - bp_w / 2.0) > 0.2
            ]
            step_limits = [4.0, min_step_h * 0.45]
            if inner_gap >= 12.0:
                step_limits.append(inner_gap * 0.45)
            if outer_gap > 0.2:
                step_limits.append(outer_gap * 0.45)
            r_step = min(step_limits)
            if step_verts and r_step >= 0.4:
                fillet(step_verts, radius=r_step)
        extrude(amount=bp_t)

        # 4. Same vertical stress-relief fillets as the full wall bracket
        standoff_step = abs(y_outer_back) - bp_t
        if abs(bp_w - straight_span) < 1e-3:
            r_fil = min(BACK_TRANSITION_FILLET, standoff_step * 0.65)
            if r_fil >= 0.4:
                seam_edges = [
                    e
                    for e in ring.edges().filter_by(Axis.Z)
                    if abs(abs(e.center().X) - straight_span / 2.0) < 0.2
                    and abs(e.center().Y - y_outer_back) < 0.2
                    and e.bounding_box().max.Z <= height + 0.5
                ]
                if seam_edges:
                    fillet(seam_edges, radius=r_fil)
        elif standoff_step >= 0.8:
            r_fil = min(
                BACK_TRANSITION_FILLET,
                standoff_step * 0.45,
                (bp_w - straight_span) / 2.0 * 0.45,
            )
            if r_fil >= 0.4:
                seam_edges = [
                    e
                    for e in ring.edges().filter_by(Axis.Z)
                    if abs(abs(e.center().X) - straight_span / 2.0) < 0.2
                    and abs(e.center().Y - (-bp_t)) < 0.2
                    and e.bounding_box().max.Z <= height + 0.5
                ]
                if seam_edges:
                    fillet(seam_edges, radius=r_fil)

        # 5. Hollow out the full-through router stadium cavity (open top & bottom)
        with BuildSketch(Plane.XY.offset(-1.0)):
            with Locations((0, y_cav_c)):
                SlotOverall(CAVITY_WIDTH, CAVITY_DEPTH)
        extrude(amount=max(z_top_left, z_top_right) + 5.0, mode=Mode.SUBTRACT)

        # 6. Cut exact matching through-plate keyholes in the thin raised tabs
        through_plane = wall_xz_plane.offset(-1.0)
        for xc, zh in keyholes:
            t_arcs, t_pts = _keyhole_through_geometry(
                xc=xc,
                z_hang=zh,
                slot_length=keyhole_slot_length,
                r_entry=r_entry,
                r_shaft=r_shaft,
            )
            with BuildSketch(through_plane):
                with BuildLine():
                    for p0, p1, p2 in t_arcs:
                        ThreePointArc(p0, p1, p2)
                    Polyline(*t_pts)
                make_face()
            extrude(amount=bp_t + 2.0, mode=Mode.SUBTRACT)

        # 7. Anti-elephant-foot 45-deg bed chamfer on Z = 0
        if BED_CHAMFER > 0.0:
            bed_faces = [
                f for f in ring.faces().filter_by(Axis.Z) if abs(f.bounding_box().min.Z) < 0.05
            ]
            bed_edges = [e for f in bed_faces for e in f.edges()]
            if bed_edges:
                chamfer(bed_edges, length=BED_CHAMFER)

    part = _require_part(ring)
    part.label = "zyxel_ee5301_snugness_check"
    part.color = Color(0.90, 0.56, 0.16)  # Amber/orange to distinguish the test print
    return part


# =============================================================================
# Virtual Fit-Check References (Router + Protruding Screws + Fiber — Not Exported)
# =============================================================================


def build_fit_references() -> tuple[Part, Compound, Part]:
    """Translucent Zyxel EE5301-00 body, protruding wall screws, and right-side fiber cable."""
    m = compute_bracket_metrics()
    y_cav_c = m["y_cavity_center"]

    # 1. Zyxel EE5301-00 stadium body sitting inside the bottom shelf
    with BuildPart() as router:
        with BuildSketch(Plane.XY.offset(FLOOR_THICKNESS)):
            with Locations((0, y_cav_c)):
                SlotOverall(ROUTER_WIDTH, ROUTER_DEPTH)
        extrude(amount=ROUTER_HEIGHT)
    router_part = _require_part(router)
    router_part.label = "zyxel_ee5301_reference"
    router_part.color = Color(0.24, 0.46, 0.72, 0.22)

    # 2. Protruding wall screws seated in the resting (hanging) keyhole position:
    #    the thin back plate hangs on the screw shaft; the head protrudes freely into the air gap.
    screw_plane = Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
    screws: list[Part] = []
    for side, xc, zh in [
        ("left", -SCREW_SPACING / 2.0, m["z_hang_left"]),
        ("right", SCREW_SPACING / 2.0, m["z_hang_right"]),
    ]:
        with BuildPart() as screw:
            # Wall-embedded shank + exposed shaft protrusion (0..SCREW_SHAFT_PROTRUSION)
            with BuildSketch(screw_plane.offset(-10.0)):
                with Locations((xc, zh)):
                    Circle(radius=SCREW_SHAFT_DIA / 2.0)
            extrude(amount=10.0 + SCREW_SHAFT_PROTRUSION)

            # Protruding screw head sitting freely in the rear ventilation air gap
            with BuildSketch(screw_plane.offset(SCREW_SHAFT_PROTRUSION)):
                with Locations((xc, zh)):
                    Circle(radius=SCREW_HEAD_DIA / 2.0)
            extrude(amount=SCREW_HEAD_DEPTH)
        sp = _require_part(screw)
        sp.label = f"wall_screw_{side}"
        sp.color = Color(0.86, 0.46, 0.14, 0.80)
        screws.append(sp)
    screws_group = Compound(label="wall_screw_references", children=screws)

    # 3. Sample 3.0 mm fiber patch cord exiting through the right (+X) channel notch
    fiber_z = FIBER_CHANNEL_BOTTOM_Z + 2.5
    fiber_plane = Plane(
        origin=(CAVITY_WIDTH / 2.0 - 8.0, y_cav_c, fiber_z),
        x_dir=(0, 1, 0),
        z_dir=(1, 0, 0),
    )
    with BuildPart() as fiber:
        with BuildSketch(fiber_plane):
            Circle(radius=1.5)
        extrude(amount=38.0)
    fiber_part = _require_part(fiber)
    fiber_part.label = "fiber_cable_right_reference"
    fiber_part.color = Color(0.16, 0.72, 0.44, 0.70)

    return router_part, screws_group, fiber_part


# =============================================================================
# Build, Export & Live Preview
# =============================================================================

wall_bracket = build_wall_bracket()
snugness_check = build_snugness_check()
router_ref, screw_refs, fiber_ref = build_fit_references()

# Conventions consumed by scripts/cad_run.py (pure dicts — sandbox-safe for build123d-mcp)
PREVIEW: dict[str, Part | Compound] = {
    "zyxel_ee5301_wall_mount": wall_bracket,
    "zyxel_ee5301_reference": router_ref,
    "wall_screw_references": screw_refs,
    "fiber_cable_right_reference": fiber_ref,
}

# Both exports sit flat on Z = 0 in zero-support print orientation (spaced cleanly along Y)
_ring_y_offset = wall_bracket.bounding_box().min.Y - 14.0
PRINT_PLATE: dict[str, Part] = {
    "zyxel_ee5301_wall_mount_print": wall_bracket,
    "zyxel_ee5301_snugness_check_print": snugness_check.translate((0.0, _ring_y_offset, 0.0)),
}

EXPORTS: list[Part] = [wall_bracket, snugness_check]
