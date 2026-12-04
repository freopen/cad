"""Extra BREP FDM printability checks that complement augura."""

from __future__ import annotations

from dataclasses import dataclass

from build123d import Compound, Edge, Face, Part, Sketch, Solid, Vector

PrintableShape = Part | Compound | Solid | Sketch


@dataclass(frozen=True)
class HangingEdgeFinding:
    """A horizontal edge whose solid sits above it with empty air directly underneath."""

    edge: Edge
    location: tuple[float, float, float]
    length: float
    faces: tuple[Face, ...]

    @property
    def message(self) -> str:
        x, y, z = self.location
        return (
            f"Hanging stalactite/tooth edge ({self.length:.1f} mm) at "
            f"({x:.1f}, {y:.1f}, {z:.1f}) starts printing in mid-air"
        )


def find_hanging_edges(
    part: PrintableShape,
    *,
    z_tol: float = 0.05,
    eps: float = 0.08,
) -> list[HangingEdgeFinding]:
    """Detect local-Z-minimum edges hanging in mid-air (stalactites / floating teeth).

    Face-normal overhang checks (like augura.find_overhangs) miss a downward-pointing
    tooth bounded by >= 45 deg faces (e.g. a horizontal dovetail lip), because every
    face meets the angle threshold even though the tooth's lowest edge starts in air.
    """
    solids = part.solids()
    if not solids:
        return []
    solid = solids[0]
    z_min = part.bounding_box().min.Z
    faces = part.faces()
    findings: list[HangingEdgeFinding] = []

    for edge in part.edges():
        eb = edge.bounding_box()
        if eb.min.Z <= z_min + z_tol or eb.size.Z > 0.2:
            continue

        adj = [
            f
            for f in faces
            if any(
                fe.is_same(edge)  # pyright: ignore[reportUnknownMemberType]
                for fe in f.edges()
            )
        ]
        down_above = [
            f for f in adj if f.normal_at(f.center()).Z < -0.05 and f.center().Z > eb.max.Z + 0.05
        ]
        if not down_above:
            continue

        pt = edge.position_at(0.5)
        n_avg = Vector(0, 0, 0)
        for face in adj:
            n_avg = n_avg + face.normal_at(pt)
        if n_avg.length < 1e-6:
            continue

        inward = -n_avg.normalized()
        probe_in = pt + inward * eps
        probe_below = Vector(probe_in.X, probe_in.Y, pt.Z - eps)
        if solid.is_inside(probe_in) and not solid.is_inside(probe_below):
            findings.append(
                HangingEdgeFinding(
                    edge=edge,
                    location=(pt.X, pt.Y, pt.Z),
                    length=edge.length,
                    faces=tuple(down_above),
                )
            )

    return findings
