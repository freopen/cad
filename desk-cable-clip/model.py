"""Parametric Two-Part Desk-Edge Cable Organizer (build123d).

Two interlocking, support-free FDM-printable parts:
1. clamp_body : Spring C-clamp that grips a desk edge, with an integral
                top dovetail rail. Prints flat on its side (X-extrusion
                along Z) so perimeter loops wrap continuously around the
                C-bend for maximum spring strength.
2. cable_comb : Modular cable comb with graduated snap-in cable slots and
                a mating dovetail groove (+ blind end-stop). Slides onto
                the clamp rail with FDM-tuned clearance.

Run via VS Code (`Ctrl+Shift+B` / `scripts/cad_run.py`) to push the assembled
model + translucent desk/cable fit-check references to OCP CAD Viewer and
export print-ready `.3mf` files.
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
    Polygon,
    Polyline,
    Rectangle,
    ThreePointArc,
    chamfer,
    extrude,
    fillet,
    make_face,
)

# =============================================================================
# Parametric Dimensions (all units in mm)
# =============================================================================

# Desk interface
DESK_THICKNESS = 20.0  # Nominal desk thickness
DESK_CLEARANCE = 0.2  # Slight easing at the throat near the back spine
CLAMP_DEPTH = 30.0  # How far clamp jaws reach onto the desk (-Y)
WALL_THICKNESS = 4.5  # Top & bottom jaw thickness
BACK_THICKNESS = 5.5  # Front spine thickness (highest bending stress)
JAW_PINCH = 0.6  # Inward grip nib height near the lower jaw tip
INNER_FILLET = 2.5  # Stress-relief fillet at inside corners of C-clamp
OUTER_FILLET = 3.0  # Ergonomic rounding on outside spine corners
BED_CHAMFER = 0.4  # Elephant-foot relief on bed-facing edges

# Dovetail coupling (rail runs along X; 60-deg walls + 45-deg peaked groove roof)
DOVETAIL_NECK = 6.5  # Narrow base width of male dovetail rail (Y)
DOVETAIL_HEIGHT = 2.8  # Height of male dovetail rail (Z)
DOVETAIL_ANGLE_DEG = 60.0  # 30 deg from vertical -> zero-support when comb prints upright
FIT_CLEARANCE = 0.25  # Per-side FDM sliding clearance
END_STOP_THICKNESS = 2.4  # Blind stop wall at +X end of comb groove

# Cable comb slots (auto-sizes total X length of both parts)
CABLE_DIAMETERS = [4.5, 6.2, 8.0]  # USB-C, power brick cord, braided HDMI
SLOT_CLEARANCE = 0.4  # Extra bore diameter so cables slide freely
THROAT_RATIO = 0.78  # Snap-in throat opening = ratio * cable diameter
MIN_RIB_WIDTH = 5.0  # Solid wall between adjacent cable bores
END_MARGIN = 5.5  # Solid wall at left/right ends of comb
COMB_DEPTH = 24.0  # Front-to-back depth of comb (Y)
COMB_HEIGHT = 21.0  # Total height of comb block above clamp top (Z)
COMB_Y_CENTER = -12.0  # Y center of dovetail & comb (over the desk edge)
LEAD_IN_DEPTH = 2.2  # 45-deg top lead-in chamfer depth on cable throats

# Derived dimensions
_dt_dx = DOVETAIL_HEIGHT / math.tan(math.radians(DOVETAIL_ANGLE_DEG))
DOVETAIL_TOP = DOVETAIL_NECK + 2.0 * _dt_dx  # ~9.73 mm at 60 deg


def _require_part(builder: BuildPart) -> Part:
    """Narrow BuildPart.part (typed as Part | None in build123d) to Part."""
    part = builder.part
    assert part is not None, "BuildPart produced no solid geometry"
    return part


def compute_slot_layout(
    diameters: list[float],
    slot_clearance: float = SLOT_CLEARANCE,
    min_rib: float = MIN_RIB_WIDTH,
    end_margin: float = END_MARGIN,
) -> tuple[float, list[tuple[float, float]]]:
    """Return (total_length_x, [(x_center, cable_dia), ...]) centered at X=0."""
    bores = [d + slot_clearance for d in diameters]
    total_x = 2 * end_margin + sum(bores) + min_rib * (len(bores) - 1)
    cursor = -total_x / 2 + end_margin
    centers: list[tuple[float, float]] = []
    for d, b in zip(diameters, bores, strict=True):
        cx = cursor + b / 2
        centers.append((cx, d))
        cursor += b + min_rib
    return total_x, centers


TOTAL_LENGTH, SLOT_LAYOUT = compute_slot_layout(CABLE_DIAMETERS)


# =============================================================================
# Part 1: Desk Spring C-Clamp with Integral Dovetail Rail
# =============================================================================


def build_clamp_body() -> Part:
    """Build the C-clamp + top dovetail rail in assembled orientation.

    Coordinate convention (assembled):
      - X: along the desk edge (centered at 0, span TOTAL_LENGTH)
      - Y: front (+Y) to back into desk (-Y); desk front face is at Y = 0
      - Z: vertical; desk spans Z in [0, DESK_THICKNESS]
    """
    y_back = -CLAMP_DEPTH
    y_front = BACK_THICKNESS
    z_bot = -WALL_THICKNESS
    z_top = DESK_THICKNESS + WALL_THICKNESS

    # Dovetail rail coordinates (Y, Z)
    y_dt_neck_l = COMB_Y_CENTER - DOVETAIL_NECK / 2
    y_dt_neck_r = COMB_Y_CENTER + DOVETAIL_NECK / 2
    y_dt_top_l = COMB_Y_CENTER - DOVETAIL_TOP / 2
    y_dt_top_r = COMB_Y_CENTER + DOVETAIL_TOP / 2
    z_dt_top = z_top + DOVETAIL_HEIGHT

    # 2D profile in the YZ plane (Plane.YZ has local X -> global Y, local Y -> global Z)
    # Wait: verify Plane.YZ axes explicitly! We use Plane(origin, x_dir=(0,1,0), z_dir=(1,0,0))
    # so local_x = global Y, local_y = global Z, normal = global +X.
    yz_plane = Plane(origin=(0, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))

    # 1. C-clamp main body profile (full TOTAL_LENGTH along X)
    clamp_pts = [
        (y_back, z_bot),
        (y_front, z_bot),
        (y_front, z_top),
        (y_back, z_top),
        (y_back, DESK_THICKNESS + 1.0),
        (y_back + 2.5, DESK_THICKNESS),
        (0.0, DESK_THICKNESS),
        (0.0, 0.0),
        (y_back + 9.0, 0.0),
        (y_back + 5.5, JAW_PINCH),
        (y_back + 3.0, JAW_PINCH),
        (y_back, -1.2),
    ]

    # 2. Male dovetail rail stops short of +X end to clear the comb's blind end-stop
    rail_len = TOTAL_LENGTH - END_STOP_THICKNESS - FIT_CLEARANCE
    yz_rail_plane = Plane(origin=(-TOTAL_LENGTH / 2, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
    rail_pts = [
        (y_dt_neck_l, z_top - 0.5),
        (y_dt_neck_r, z_top - 0.5),
        (y_dt_neck_r, z_top),
        (y_dt_top_r, z_dt_top),
        (y_dt_top_l, z_dt_top),
        (y_dt_neck_l, z_top),
    ]

    with BuildPart() as clamp:
        with BuildSketch(yz_plane):
            Polygon(*clamp_pts, align=None)
        extrude(amount=TOTAL_LENGTH / 2, both=True)

        # Union male dovetail rail from -TOTAL_LENGTH/2 to (+TOTAL_LENGTH/2 - END_STOP - clearance)
        with BuildSketch(yz_rail_plane):
            Polygon(*rail_pts, align=None)
        extrude(amount=rail_len)

        # 1. Stress-relief fillets on the two inner C-clamp corners (Y=0, Z=0 and Z=DESK_THICKNESS)
        inner_edges = [
            e
            for e in clamp.edges().filter_by(Axis.X)
            if abs(e.center().Y - 0.0) < 0.1
            and (abs(e.center().Z - 0.0) < 0.1 or abs(e.center().Z - DESK_THICKNESS) < 0.1)
        ]
        fillet(inner_edges, radius=INNER_FILLET)

        # 2. Ergonomic outer fillets on front spine corners (Y=y_front, Z=z_bot and Z=z_top)
        outer_edges = [
            e
            for e in clamp.edges().filter_by(Axis.X)
            if abs(e.center().Y - y_front) < 0.1
            and (abs(e.center().Z - z_bot) < 0.1 or abs(e.center().Z - z_top) < 0.1)
        ]
        fillet(outer_edges, radius=OUTER_FILLET)

        # 3. Soften top/bottom back tips slightly
        tip_edges = [
            e
            for e in clamp.edges().filter_by(Axis.X)
            if abs(e.center().Y - y_back) < 0.1
            and (abs(e.center().Z - z_bot) < 0.1 or abs(e.center().Z - z_top) < 0.1)
        ]
        fillet(tip_edges, radius=1.2)

        # 4. Anti-elephant-foot chamfer on the -X print-bed face
        bed_faces = [
            f
            for f in clamp.faces().filter_by(Axis.X)
            if abs(f.center().X - (-TOTAL_LENGTH / 2)) < 0.1
        ]
        chamfer([e for f in bed_faces for e in f.edges()], length=BED_CHAMFER)

    part = _require_part(clamp)
    part.label = "clamp_body"
    part.color = Color(0.22, 0.45, 0.68)  # Steel blue
    return part


# =============================================================================
# Part 2: Snap-In 3-Slot Cable Comb with Mating Dovetail Groove
# =============================================================================


def build_cable_comb() -> Part:
    """Build the 3-slot cable comb in assembled orientation atop clamp_body.

    Sits at Z = DESK_THICKNESS + WALL_THICKNESS + FIT_CLEARANCE (actually flush
    on top of the clamp jaw with FIT_CLEARANCE gap on the mating dovetail faces).
    """
    z_base = DESK_THICKNESS + WALL_THICKNESS
    z_top = z_base + COMB_HEIGHT

    # Plane.XZ with local_x = global +X, local_y = global +Z, normal = global -Y
    xz_plane = Plane(
        origin=(0, COMB_Y_CENTER, 0),
        x_dir=(1, 0, 0),
        z_dir=(0, -1, 0),
    )

    # Plane for the dovetail groove (local_x = global Y, local_y = global Z, normal = global +X)
    yz_groove_plane = Plane(
        origin=(-TOTAL_LENGTH / 2 - 1.0, 0, 0),
        x_dir=(0, 1, 0),
        z_dir=(1, 0, 0),
    )

    # Dovetail female groove with per-side FIT_CLEARANCE + 45-deg cathedral-arch roof.
    # Printing upright (bottom on Z=0) makes the 60-deg dovetail walls grow upward
    # from the bed, while the 45-deg peaked roof eliminates any flat ceiling or bridge!
    c = FIT_CLEARANCE
    dy_side = c / math.sin(math.radians(DOVETAIL_ANGLE_DEG))
    y_g_neck_l = COMB_Y_CENTER - (DOVETAIL_NECK / 2 + dy_side)
    y_g_neck_r = COMB_Y_CENTER + (DOVETAIL_NECK / 2 + dy_side)
    z_g_top = z_base + DOVETAIL_HEIGHT + c
    dt_dx_g = (DOVETAIL_HEIGHT + c) / math.tan(math.radians(DOVETAIL_ANGLE_DEG))
    y_g_top_l = y_g_neck_l - dt_dx_g
    y_g_top_r = y_g_neck_r + dt_dx_g
    z_g_peak = z_g_top + (y_g_top_r - y_g_top_l) / 2.0  # exact 45-deg roof apex

    # Groove cut length along X (leaves END_STOP_THICKNESS blind wall at +X end)
    groove_len = TOTAL_LENGTH - END_STOP_THICKNESS + 1.0  # +1.0 starts outside -X face

    # Cable bore center Z (leaves >= 2.2 mm solid floor even right above the 45-deg apex)
    z_bore = z_base + COMB_HEIGHT - 6.2

    with BuildPart() as comb:
        # 1. Main comb block with self-supporting cable slots in the XZ profile
        with BuildSketch(xz_plane):
            with Locations((0, z_base + COMB_HEIGHT / 2)):
                Rectangle(TOTAL_LENGTH, COMB_HEIGHT)

            # Subtract each cable slot: smooth semicircular bottom cradle + 45-deg
            # self-supporting retention shoulders + vertical throat + 45-deg funnel
            for cx, dia in SLOT_LAYOUT:
                bore_r = (dia + SLOT_CLEARANCE) / 2
                throat_half = (dia * THROAT_RATIO) / 2
                funnel_half = throat_half + LEAD_IN_DEPTH
                z_shoulder_top = z_bore + (bore_r - throat_half)

                with BuildSketch(xz_plane, mode=Mode.SUBTRACT):
                    with BuildLine():
                        ThreePointArc(
                            (cx - bore_r, z_bore),
                            (cx, z_bore - bore_r),
                            (cx + bore_r, z_bore),
                        )
                        Polyline(
                            (cx + bore_r, z_bore),
                            (cx + throat_half, z_shoulder_top),
                            (cx + throat_half, z_top - LEAD_IN_DEPTH),
                            (cx + funnel_half, z_top + 0.5),
                            (cx - funnel_half, z_top + 0.5),
                            (cx - throat_half, z_top - LEAD_IN_DEPTH),
                            (cx - throat_half, z_shoulder_top),
                            (cx - bore_r, z_bore),
                        )
                    make_face()

        extrude(amount=COMB_DEPTH / 2, both=True)

        # 2. Subtract mating dovetail groove + 45-deg peaked roof along X
        with BuildSketch(yz_groove_plane):
            groove_pts = [
                (y_g_neck_l, z_base - 0.5),
                (y_g_neck_r, z_base - 0.5),
                (y_g_neck_r, z_base),
                (y_g_top_r, z_g_top),
                (COMB_Y_CENTER, z_g_peak),
                (y_g_top_l, z_g_top),
                (y_g_neck_l, z_base),
            ]
            Polygon(*groove_pts, align=None)
        extrude(amount=groove_len, mode=Mode.SUBTRACT)

        # 3. Fillet the 4 outer vertical corners of the comb block
        outer_vert = [
            e
            for e in comb.edges().filter_by(Axis.Z)
            if abs(abs(e.center().X) - TOTAL_LENGTH / 2) < 0.1
            and abs(abs(e.center().Y - COMB_Y_CENTER) - COMB_DEPTH / 2) < 0.1
        ]
        fillet(outer_vert, radius=2.0)

        # 4. Clean bevel on all top faces (softens grip & funnel rims)
        top_faces = [f for f in comb.faces().filter_by(Axis.Z) if abs(f.center().Z - z_top) < 0.1]
        chamfer([e for f in top_faces for e in f.edges()], length=0.4)

    part = _require_part(comb)
    part.label = "cable_comb"
    part.color = Color(0.90, 0.48, 0.14)  # Warm amber/orange
    return part


# =============================================================================
# Print-Plate Orientations (Zero-Support FDM Layout)
# =============================================================================


def orient_for_print(clamp: Part, comb: Part) -> tuple[Part, Part]:
    """Return copies of both parts laid flat on Z=0 in optimal print orientation.

    - clamp_print: rotated -90 deg around Y so the C-profile + dovetail lie flat on
                   the build plate (100% support-free, strongest layer alignment).
    - comb_print : prints upright on its flat bottom face (Z=0). The 60-deg dovetail
                   walls grow upward from the bed, the 45-deg peaked groove roof needs
                   no bridge/support, and the 45-deg cable shoulders are self-supporting.
    """
    clamp_p = clamp.rotate(Axis.Y, -90)
    bb_c = clamp_p.bounding_box()
    clamp_p = clamp_p.translate((-bb_c.center().X, -bb_c.center().Y, -bb_c.min.Z))
    clamp_p.label = clamp.label
    clamp_p.color = clamp.color

    bb_k = comb.bounding_box()
    comb_p = comb.translate((-bb_k.center().X, -bb_k.center().Y, -bb_k.min.Z))
    comb_p.label = comb.label
    comb_p.color = comb.color

    return clamp_p, comb_p


# =============================================================================
# Virtual Fit-Check References (Desk + Cables — Not Exported to STL)
# =============================================================================


def build_fit_references() -> tuple[Part, Compound]:
    """Translucent desk mockup & sample cables for visual inspection in OCP Viewer."""
    with BuildPart() as desk:
        with BuildSketch(Plane.XY):
            with Locations((0, -35.0)):
                Rectangle(TOTAL_LENGTH + 40.0, 70.0)
        extrude(amount=DESK_THICKNESS)
    desk_part = _require_part(desk)
    desk_part.label = "desk_reference"
    desk_part.color = Color(0.55, 0.55, 0.58, 0.25)

    z_bore = DESK_THICKNESS + WALL_THICKNESS + COMB_HEIGHT - 6.2
    cables: list[Part] = []
    for i, (cx, dia) in enumerate(SLOT_LAYOUT, start=1):
        with BuildPart() as cable:
            with BuildSketch(
                Plane(origin=(cx, COMB_Y_CENTER, z_bore), x_dir=(1, 0, 0), z_dir=(0, 1, 0))
            ):
                Circle(radius=dia / 2)
            extrude(amount=COMB_DEPTH + 18.0, both=True)
        cp = _require_part(cable)
        cp.label = f"cable_{i}_{dia:.1f}mm"
        cp.color = Color(0.20, 0.68, 0.45, 0.55)
        cables.append(cp)

    cables_group = Compound(label="cable_references", children=cables)
    return desk_part, cables_group


# =============================================================================
# Build, Export & Live Preview
# =============================================================================

clamp_body = build_clamp_body()
cable_comb = build_cable_comb()
clamp_print, comb_print = orient_for_print(clamp_body, cable_comb)
desk_ref, cable_refs = build_fit_references()

assembly = Compound(
    label="desk_cable_organizer",
    children=[clamp_body, cable_comb],
)

# Conventions consumed by scripts/cad_run.py (pure dicts — sandbox-safe for build123d-mcp)
PREVIEW: dict[str, Part | Compound] = {
    "clamp_body": clamp_body,
    "cable_comb": cable_comb,
    "desk_reference": desk_ref,
    "cable_references": cable_refs,
}

# Spaced side-by-side on Z=0 for inspecting bed contact & overhangs in OCP CAD Viewer
PRINT_PLATE: dict[str, Part] = {
    "clamp_body_print": clamp_print.translate((-26.0, 0, 0)),
    "cable_comb_print": comb_print.translate((26.0, 0, 0)),
}

EXPORTS: list[Part] = [clamp_print, comb_print]
