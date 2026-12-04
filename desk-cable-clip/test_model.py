"""Project-specific geometry, fit, and FDM printability tests for desk-cable-clip."""

from __future__ import annotations

import runpy
from pathlib import Path
from typing import cast

import augura
import pytest
from build123d import Part
from printability import find_hanging_edges

MODEL_PATH = Path(__file__).with_name("model.py")


def test_desk_cable_clip_fit_and_print_bed() -> None:
    """Verify watertight solids, zero dovetail interference, and flat bed placement."""
    ns = runpy.run_path(str(MODEL_PATH), run_name="desk_cable_clip_model")

    clamp = cast(Part, ns["clamp_body"])
    comb = cast(Part, ns["cable_comb"])
    clamp_print = cast(Part, ns["clamp_print"])
    comb_print = cast(Part, ns["comb_print"])

    # Single watertight solid per printable part
    assert len(clamp.solids()) == 1
    assert len(comb.solids()) == 1

    # Zero solid interference in assembled position
    overlap = clamp & comb
    assert len(overlap.solids()) == 0
    assert overlap.volume == pytest.approx(0.0, abs=1e-6)  # pyright: ignore[reportUnknownMemberType]

    # Print-oriented parts sit cleanly on Z = 0 build plate
    assert clamp_print.bounding_box().min.Z == pytest.approx(0.0, abs=1e-5)  # pyright: ignore[reportUnknownMemberType]
    assert comb_print.bounding_box().min.Z == pytest.approx(0.0, abs=1e-5)  # pyright: ignore[reportUnknownMemberType]


def test_desk_cable_clip_support_free_and_stable() -> None:
    """Verify every exported print-oriented part needs no supports and is bed-stable."""
    ns = runpy.run_path(str(MODEL_PATH), run_name="desk_cable_clip_model")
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
