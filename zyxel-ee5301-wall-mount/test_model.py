"""Project-specific geometry, fit, parametric keyhole, and FDM printability tests."""

from __future__ import annotations

import runpy
from collections.abc import Callable
from pathlib import Path
from typing import cast

import augura
import pytest
from build123d import Compound, Part, Vector
from printability import find_hanging_edges

MODEL_PATH = Path(__file__).with_name("model.py")


def _load_model() -> dict[str, object]:
    return runpy.run_path(str(MODEL_PATH), run_name="zyxel_ee5301_wall_mount_model")


def test_zyxel_wall_mount_geometry_and_fit() -> None:
    """Verify watertight solid, Z=0 bed contact, thin shaft-hung back plate, rear ventilation
    air gap, zero reference interference, right-only fiber notch, and no cable-hiding flap.
    """
    ns = _load_model()

    bracket = cast(Part, ns["wall_bracket"])
    router_ref = cast(Part, ns["router_ref"])
    screw_refs = cast(Compound, ns["screw_refs"])
    fiber_ref = cast(Part, ns["fiber_ref"])
    shelf_height = cast(float, ns["SHELF_HEIGHT"])
    cavity_width = cast(float, ns["CAVITY_WIDTH"])
    wall_thickness = cast(float, ns["WALL_THICKNESS"])

    assert bracket.is_valid
    assert len(bracket.solids()) == 1
    bb = bracket.bounding_box()
    assert bb.min.Z == pytest.approx(0.0, abs=1e-5)  # pyright: ignore[reportUnknownMemberType]
    assert bb.max.Y == pytest.approx(0.0, abs=1e-5)  # pyright: ignore[reportUnknownMemberType]

    # Symmetric X footprint (no side cable-hiding flap!)
    metrics_fn = cast(Callable[..., dict[str, float]], ns["compute_bracket_metrics"])
    m = metrics_fn()
    expected_half_x = max(cavity_width / 2.0 + wall_thickness, m["back_plate_width"] / 2.0)
    assert bb.min.X == pytest.approx(-expected_half_x, abs=0.05)  # pyright: ignore[reportUnknownMemberType]
    assert bb.max.X == pytest.approx(expected_half_x, abs=0.05)  # pyright: ignore[reportUnknownMemberType]

    # Zero interference with router body, protruding screws, and right-side fiber cable
    for name, ref in [
        ("router_ref", router_ref),
        ("screw_refs", screw_refs),
        ("fiber_ref", fiber_ref),
    ]:
        overlap = bracket & ref
        assert len(overlap.solids()) == 0, f"Bracket interferes with {name}"
        assert overlap.volume == pytest.approx(0.0, abs=1e-5)  # pyright: ignore[reportUnknownMemberType]

    # Screw heads also must not touch the router body
    screw_router_overlap = screw_refs & router_ref
    assert len(screw_router_overlap.solids()) == 0

    solid = bracket.solids()[0]
    y_cav_c = m["y_cavity_center"]
    bp_t = m["back_plate_thickness"]
    y_vent_mid = -(bp_t + m["actual_vent_gap"] / 2.0)

    # Thin upper back plate is solid in [-bp_t, 0] and leaves open ventilation air gap before router
    assert solid.is_inside(Vector(0.0, -bp_t / 2.0, shelf_height + 20.0))
    assert not solid.is_inside(Vector(0.0, y_vent_mid, shelf_height + 20.0))

    # Right (+X) end has the fiber channel cutout; left (-X) end is solid wall!
    probe_x = cavity_width / 2.0 + wall_thickness / 2.0
    probe_z = shelf_height - 5.0
    assert not solid.is_inside(Vector(probe_x, y_cav_c, probe_z)), (
        "Expected open fiber channel notch on the right (+X) curved end wall."
    )
    assert solid.is_inside(Vector(-probe_x, y_cav_c, probe_z)), (
        "Expected solid left (-X) curved end wall (fiber channel must be right side only)."
    )

    # Confirm no tall cable-hiding flap above SHELF_HEIGHT on the left (-X) side
    assert not solid.is_inside(Vector(-probe_x, y_cav_c, shelf_height + 20.0))


def test_snugness_check_ring_dimensions_and_fit() -> None:
    """Verify the 20 mm snugness check ring + thin shaft-hung keyhole tabs match the bracket."""
    ns = _load_model()

    ring = cast(Part, ns["snugness_check"])
    router_ref = cast(Part, ns["router_ref"])
    cavity_width = cast(float, ns["CAVITY_WIDTH"])
    cavity_depth = cast(float, ns["CAVITY_DEPTH"])
    wall_thickness = cast(float, ns["WALL_THICKNESS"])
    check_height = cast(float, ns["SNUGNESS_CHECK_HEIGHT"])
    screw_spacing = cast(float, ns["SCREW_SPACING"])
    slot_length = cast(float, ns["KEYHOLE_SLOT_LENGTH"])
    metrics_fn = cast(Callable[..., dict[str, float]], ns["compute_bracket_metrics"])
    m = metrics_fn()

    assert ring.is_valid
    assert len(ring.solids()) == 1
    bb = ring.bounding_box()
    assert bb.min.Z == pytest.approx(0.0, abs=1e-5)  # pyright: ignore[reportUnknownMemberType]
    assert bb.max.Y == pytest.approx(0.0, abs=1e-5)  # pyright: ignore[reportUnknownMemberType]
    assert bb.size.X == pytest.approx(
        max(cavity_width + 2.0 * wall_thickness, m["back_plate_width"]), abs=0.05
    )  # pyright: ignore[reportUnknownMemberType]
    assert bb.size.Y == pytest.approx(
        m["router_standoff"] + cavity_depth + wall_thickness, abs=0.05
    )  # pyright: ignore[reportUnknownMemberType]
    assert bb.max.Z > check_height  # Thin keyhole tabs rise above the 20 mm base ring

    solid = ring.solids()[0]
    y_cav_c = m["y_cavity_center"]
    y_front_wall = m["y_cavity_front"] - wall_thickness / 2.0
    bp_t = m["back_plate_thickness"]
    y_vent_mid = -(bp_t + m["actual_vent_gap"] / 2.0)

    # Open through the center (no floor), front wall is 20 mm tall (solid below, air above)
    assert not solid.is_inside(Vector(0.0, y_cav_c, 1.0))
    assert solid.is_inside(Vector(0.0, y_front_wall, check_height - 1.0))
    assert not solid.is_inside(Vector(0.0, y_front_wall, check_height + 1.0))

    # Thin raised tabs have matching through-keyholes with open air gap in front
    z_entry = check_height + 0.5 + m["r_entry"]
    z_hang = z_entry + slot_length
    for xc in (-screw_spacing / 2.0, screw_spacing / 2.0):
        assert not solid.is_inside(Vector(xc, -bp_t / 2.0, z_entry)), "Entry hole must be open"
        assert not solid.is_inside(Vector(xc, -bp_t / 2.0, z_hang)), "Shaft slot must be open"
        assert solid.is_inside(Vector(xc, -bp_t / 2.0, bb.max.Z - 1.5)), "Solid top above keyhole"
        assert not solid.is_inside(Vector(xc, y_vent_mid, z_hang)), "Air gap in front of thin tab"

    # Zero interference with router_ref in native aligned coordinates
    overlap = ring & router_ref
    assert len(overlap.solids()) == 0
    assert overlap.volume == pytest.approx(0.0, abs=1e-5)  # pyright: ignore[reportUnknownMemberType]


def test_zyxel_wall_mount_support_free_and_stable() -> None:
    """Verify every exported part is 100% support-free, zero hanging edges, and bed-stable."""
    ns = _load_model()
    exports = cast(list[Part], ns["EXPORTS"])

    for part in exports:
        overhangs = [
            f for f in augura.find_overhangs(part, support_angle=45.0) if f.kind == "overhang"
        ]
        assert not overhangs, (
            f"{part.label} has unsupported overhangs: {[f.message for f in overhangs]}"
        )

        hanging = find_hanging_edges(part)
        assert not hanging, (
            f"{part.label} has hanging stalactite edges: {[h.message for h in hanging]}"
        )

        tip_over = augura.find_tip_over(part)
        assert not tip_over, f"{part.label} has tip-over risk: {[f.message for f in tip_over]}"

        brim = augura.find_brim_risk(part)
        assert not brim, f"{part.label} has brim risk: {[f.message for f in brim]}"


@pytest.mark.parametrize(
    ("label", "kwargs"),
    [
        (
            "zyxel_official_72mm",
            {
                "screw_spacing": 72.0,
                "screw_shaft_dia": 4.0,
                "screw_head_dia": 8.0,
                "screw_shaft_protrusion": 5.0,
                "keyhole_slot_length": 10.0,
            },
        ),
        (
            "compact_screws_130mm",
            {
                "screw_spacing": 130.0,
                "screw_shaft_dia": 3.0,
                "screw_head_dia": 6.0,
                "screw_head_depth": 3.0,
                "screw_shaft_protrusion": 5.0,
                "keyhole_slot_length": 6.0,
            },
        ),
        (
            "wide_spacing_145mm",
            {
                "screw_spacing": 145.0,
                "screw_shaft_dia": 5.0,
                "screw_head_dia": 10.5,
                "screw_shaft_protrusion": 6.0,
                "keyhole_slot_length": 12.0,
            },
        ),
        (
            "deep_protruding_screws",
            {
                "screw_spacing": 90.0,
                "screw_shaft_dia": 5.0,
                "screw_head_dia": 11.0,
                "screw_head_depth": 5.5,
                "screw_shaft_protrusion": 6.0,
                "keyhole_slot_length": 13.0,
            },
        ),
        (
            "narrow_merged_tabs_30mm",
            {
                "screw_spacing": 30.0,
                "screw_shaft_dia": 4.0,
                "screw_head_dia": 8.0,
                "screw_shaft_protrusion": 5.0,
                "keyhole_slot_length": 10.0,
            },
        ),
        (
            "uneven_screw_heights",
            {
                "screw_spacing": 100.0,
                "screw_shaft_dia": 4.5,
                "screw_head_dia": 9.0,
                "screw_shaft_protrusion": 5.0,
                "keyhole_slot_length": 11.0,
                "screw_right_z_offset": 6.0,
            },
        ),
    ],
)
def test_parametric_keyhole_variants_stay_valid_and_printable(
    label: str,
    kwargs: dict[str, float],
) -> None:
    """Verify user-supplied screw spacings, diameters, depths, and offsets build cleanly."""
    ns = _load_model()
    build_bracket_fn = cast(Callable[..., Part], ns["build_wall_bracket"])
    build_check_fn = cast(Callable[..., Part], ns["build_snugness_check"])

    for kind, fn in [("bracket", build_bracket_fn), ("snugness_check", build_check_fn)]:
        part = fn(**kwargs)
        assert part.is_valid, f"Variant {label} ({kind}) produced invalid BREP"
        assert len(part.solids()) == 1, f"Variant {label} ({kind}) did not produce a single solid"
        assert part.bounding_box().min.Z == pytest.approx(0.0, abs=1e-5)  # pyright: ignore[reportUnknownMemberType]

        overhangs = [
            f for f in augura.find_overhangs(part, support_angle=45.0) if f.kind == "overhang"
        ]
        assert not overhangs, (
            f"Variant {label} ({kind}) has overhangs: {[f.message for f in overhangs]}"
        )

        hanging = find_hanging_edges(part)
        assert not hanging, (
            f"Variant {label} ({kind}) has hanging edges: {[h.message for h in hanging]}"
        )
