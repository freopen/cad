#!/usr/bin/env python3
"""Shared preview, overhang check & 3MF export runner for build123d projects.

Usage:
    python scripts/cad_run.py <path-to-file-or-dir> [--overhangs] [--no-export]
    python scripts/cad_run.py --all --export-only [--out-dir dist]

Given any file inside a project folder (e.g. `desk-cable-clip/model.py` or a
helper module in a subdirectory), walks upward to find the project folder
containing `run.py` or `model.py`:

- If a custom `run.py` exists (and `--overhangs` is not passed), executes it.
- Otherwise loads `model.py` (pure geometry, safe for build123d-mcp) and:
  1. Exports one `<part.label>.3mf` per part listed in `EXPORTS`.
  2. Runs FDM overhang & hanging-edge checks on the print-oriented parts.
  3. Pushes BOTH `assembled` (ON by default) and `print_bed` (OFF by default)
     groups to OCP CAD Viewer, preserving your camera and every individual
     object's visibility across reloads.
"""

from __future__ import annotations

import argparse
import copy
import math
import runpy
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from build123d import Color, Compound, Face, Part, Sketch, Solid
from printability import find_hanging_edges

REPO_ROOT = Path(__file__).resolve().parent.parent

ExportableShape = Part | Compound | Solid | Sketch


def find_project_dir(target: Path) -> Path:
    """Walk upward from target to find the nearest folder with run.py or model.py."""
    cur = target.resolve()
    if cur.is_file():
        cur = cur.parent

    while True:
        if (cur / "run.py").is_file() or (cur / "model.py").is_file():
            return cur
        if cur == REPO_ROOT or cur == cur.parent:
            break
        cur = cur.parent

    raise SystemExit(
        f"No model.py or run.py found in {target} or its parent directories inside {REPO_ROOT}."
    )


def _is_shape(obj: object) -> bool:
    return isinstance(obj, (Part, Compound, Solid, Sketch))


def _extract_shape_dict(raw: object) -> list[tuple[str, Any]]:
    if not isinstance(raw, dict):
        return []
    raw_dict = cast(dict[object, object], raw)
    return [(k, v) for k, v in raw_dict.items() if isinstance(k, str) and _is_shape(v)]


def _extract_export_parts(ns: dict[str, Any]) -> list[ExportableShape]:
    raw = ns.get("EXPORTS")
    if isinstance(raw, (list, tuple)):
        raw_items = cast(list[object] | tuple[object, ...], raw)
        parts = [p for p in raw_items if _is_shape(p)]
        return cast(list[ExportableShape], parts)

    # Fallback: export top-level shapes that have a label
    return [
        cast(ExportableShape, val)
        for name, val in ns.items()
        if not name.startswith("_") and _is_shape(val) and getattr(val, "label", "")
    ]


def discover_project_dirs() -> list[Path]:
    """Return every top-level CAD project directory containing model.py."""
    return sorted(
        p.parent
        for p in REPO_ROOT.glob("*/model.py")
        if not p.parent.name.startswith(".") and p.parent.name not in {"scripts", "tests"}
    )


def _export_shapes(
    project_dir: Path,
    ns: dict[str, Any],
    out_dir: Path | None = None,
) -> list[Path]:
    from build123d import Mesher

    parts = _extract_export_parts(ns)
    seen_labels: set[str] = set()
    dest_dir = out_dir if out_dir is not None else project_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for part in parts:
        label = part.label.strip()
        if not label:
            raise ValueError("Every part in EXPORTS must have a non-empty `Part.label`.")
        if label in seen_labels:
            raise ValueError(f"Duplicate label {label!r} in EXPORTS.")
        seen_labels.add(label)

        out_path = dest_dir / f"{label}.3mf"
        mesher = Mesher()
        mesher.add_shape(part)  # pyright: ignore[reportUnknownMemberType]
        mesher.write(out_path)  # pyright: ignore[reportUnknownMemberType]
        try:
            display = out_path.relative_to(REPO_ROOT)
        except ValueError:
            display = out_path
        print(f"Exported {display}")
        written.append(out_path)

    return written


def _clone_for_group(shape: Any, label: str) -> Any:
    """Shallow-copy a shape with its group label so shared parts can live in fresh Compounds."""
    cloned = copy.copy(shape)
    cloned.parent = None
    cloned.label = label
    return cloned


def _layout_print_bed(ns: dict[str, Any]) -> list[tuple[str, ExportableShape]]:
    """Return print-oriented parts spaced on Z=0 for the print_bed group."""
    plate_items = _extract_shape_dict(ns.get("PRINT_PLATE"))
    if plate_items:
        return [(n, cast(ExportableShape, s)) for n, s in plate_items]

    parts = _extract_export_parts(ns)
    laid_out: list[tuple[str, ExportableShape]] = []
    cursor_x = 0.0
    gap = 10.0
    for idx, part in enumerate(parts, start=1):
        bb = part.bounding_box()
        shifted = part.translate((cursor_x - bb.min.X, -bb.center().Y, -bb.min.Z))
        label = part.label.strip() or f"part_{idx}"
        laid_out.append((label, shifted))
        cursor_x += bb.size.X + gap
    return laid_out


def _analyze_print_bed_overhangs(
    items: list[tuple[str, ExportableShape]],
    support_angle: float,
) -> tuple[list[Face], list[Face], list[Face], list[Face], list[Face]]:
    """Run augura + hanging-edge checks and classify faces for visualization."""
    import augura

    bed_faces: list[Face] = []
    bridge_faces: list[Face] = []
    angled_overhangs: list[Face] = []
    flat_ceilings: list[Face] = []
    hanging_faces: list[Face] = []

    print(f"Overhang check (support_angle={support_angle:.1f} deg, +Z up):")
    for name, part in items:
        z_min = part.bounding_box().min.Z
        part_warnings = 0
        part_bridges = 0
        bed_area = 0.0

        for finding in find_hanging_edges(part):
            hanging_faces.extend(finding.faces)
            part_warnings += 1
            print(f"  [HANGING ] {name}: {finding.message}")

        for face in part.faces():
            nz = face.normal_at(face.center()).Z
            if nz >= -1e-6:
                continue

            if abs(face.bounding_box().min.Z - z_min) < 1e-3 and nz < -0.99:
                bed_faces.append(face)
                bed_area += face.area
                continue

            findings = augura.find_overhangs(part, support_angle=support_angle, faces=[face])
            for finding in findings:
                if finding.kind == "bridge":
                    bridge_faces.append(face)
                    part_bridges += 1
                    print(f"  [BRIDGE]   {name}: {finding.message}")
                elif finding.kind == "overhang":
                    beta = math.degrees(math.acos(min(1.0, -nz)))
                    if beta < 1.0:
                        flat_ceilings.append(face)
                        tag = "CEILING"
                    else:
                        angled_overhangs.append(face)
                        tag = "OVERHANG"
                    part_warnings += 1
                    print(f"  [{tag:8s}] {name}: {finding.message}")

        if part_warnings == 0 and part_bridges == 0:
            print(f"  [OK]       {name}: 0 overhangs (bed contact: {bed_area:.1f} mm^2)")
        else:
            print(
                f"  [SUMMARY]  {name}: {part_warnings} support warning(s), "
                f"{part_bridges} bridge(s), bed contact: {bed_area:.1f} mm^2"
            )

    return bed_faces, bridge_faces, angled_overhangs, flat_ceilings, hanging_faces


def _collect_leaf_paths(obj: Any, prefix: str) -> list[str]:
    """Compute OCP CAD Viewer tree paths for a Compound/Part hierarchy."""
    if isinstance(obj, Compound):
        children = cast(
            tuple[Any, ...],
            obj.children,  # pyright: ignore[reportUnknownMemberType]
        )
        if children:
            paths: list[str] = []
            for idx, child in enumerate(children):
                child_label = getattr(child, "label", "")
                child_name = str(child_label) if child_label else f"Shape_{idx}"
                paths.extend(_collect_leaf_paths(child, f"{prefix}/{child_name}"))
            return paths
    return [prefix]


def _read_viewer_states(ocp_status: Callable[[], dict[str, Any]]) -> dict[str, list[int]]:
    try:
        raw_states = ocp_status().get("states")
        if isinstance(raw_states, dict):
            result: dict[str, list[int]] = {}
            for k, v in cast(dict[object, object], raw_states).items():
                if isinstance(k, str) and isinstance(v, list):
                    vals = [int(x) for x in cast(list[Any], v)]
                    if len(vals) == 2:
                        result[k] = vals
            return result
    except Exception:
        pass
    return {}


def _push_scene_with_state(
    shapes: list[Any],
    names: list[str],
    default_hidden_prefixes: tuple[str, ...],
    mode_label: str,
) -> None:
    try:
        import ocp_vscode

        ocp_show = cast(
            Callable[..., None],
            ocp_vscode.show,  # pyright: ignore[reportUnknownMemberType]
        )
        ocp_status = cast(
            Callable[[], dict[str, Any]],
            ocp_vscode.status,  # pyright: ignore[reportUnknownMemberType]
        )
        ocp_set_config = cast(
            Callable[..., None],
            ocp_vscode.set_viewer_config,  # pyright: ignore[reportUnknownMemberType]
        )
        camera_cls: Any = ocp_vscode.Camera
        render_cls: Any = ocp_vscode.Render

        prev_states = _read_viewer_states(ocp_status)

        expected_paths: list[str] = []
        for shape, name in zip(shapes, names, strict=True):
            expected_paths.extend(_collect_leaf_paths(shape, f"/Group/{name}"))

        # Reuse camera & per-object visibility when reloading the same scene;
        # center camera & apply defaults when replacing OCP logo or switching view mode.
        prev_top = {k.split("/")[2] for k in prev_states if len(k.split("/")) >= 3}
        is_reload = bool(prev_states) and "OCP" not in prev_top and prev_top == set(names)
        cam: Any = camera_cls.KEEP if is_reload else camera_cls.CENTER

        # Set initial group visibility cleanly on first load (no flash of hidden groups)
        modes: list[Any] | None = None
        if not is_reload and default_hidden_prefixes:
            modes = [
                render_cls.NONE
                if any(f"/Group/{name}/".startswith(p) for p in default_hidden_prefixes)
                else render_cls.ALL
                for name in names
            ]

        ocp_show(*shapes, names=names, modes=modes, reset_camera=cam)

        # Wait briefly for the Three.js webview to register the new tree, then apply
        # exact per-object visibility (restoring previous states on reload).
        deadline = time.monotonic() + 1.5
        live_states: dict[str, list[int]] = {}
        while time.monotonic() < deadline:
            time.sleep(0.08)
            live_states = _read_viewer_states(ocp_status)
            if expected_paths and all(p in live_states for p in expected_paths):
                break

        target_keys = list(live_states.keys()) if live_states else expected_paths
        desired_states: dict[str, list[int]] = {}
        for key in target_keys:
            if is_reload and key in prev_states:
                desired_states[key] = prev_states[key]
            elif any(key.startswith(p) for p in default_hidden_prefixes):
                desired_states[key] = [0, 0]
            else:
                desired_states[key] = [1, 1]

        if desired_states:
            ocp_set_config(states=desired_states)

        print(f"Pushed {mode_label} ({', '.join(names)}) to OCP CAD Viewer.")
    except Exception as exc:
        print(f"OCP CAD Viewer not connected (open it in VS Code to preview live): {exc}")


def _preview_combined(ns: dict[str, Any], support_angle: float) -> None:
    """Push both `assembled` (ON by default) and `print_bed` (OFF by default)."""
    preview_items = _extract_shape_dict(ns.get("PREVIEW"))
    if not preview_items:
        preview_items = [
            (name, val) for name, val in ns.items() if not name.startswith("_") and _is_shape(val)
        ]

    print_items = _layout_print_bed(ns)
    if not preview_items and not print_items:
        print("No build123d shapes found to preview.")
        return

    viewer_shapes: list[Any] = []
    viewer_names: list[str] = []

    if preview_items:
        assembled_children = [_clone_for_group(shape, name) for name, shape in preview_items]
        viewer_shapes.append(Compound(label="assembled", children=assembled_children))
        viewer_names.append("assembled")

    if print_items:
        _, bridge_faces, angled_overhangs, flat_ceilings, hanging_faces = (
            _analyze_print_bed_overhangs(print_items, support_angle)
        )
        print_children: list[Any] = [_clone_for_group(shape, name) for name, shape in print_items]

        warning_groups: list[tuple[str, list[Face], Color]] = [
            ("bridges_cyan", bridge_faces, Color(0.12, 0.72, 0.88)),
            ("angled_overhangs_orange", angled_overhangs, Color(0.95, 0.52, 0.08)),
            ("unsupported_ceilings_red", flat_ceilings, Color(0.92, 0.14, 0.18)),
            ("hanging_teeth_magenta", hanging_faces, Color(0.86, 0.12, 0.74)),
        ]
        for label, faces, color in warning_groups:
            if faces:
                overlay = Compound(label=label, children=faces)
                overlay.color = color
                print_children.append(overlay)

        viewer_shapes.append(Compound(label="print_bed", children=print_children))
        viewer_names.append("print_bed")

    _push_scene_with_state(
        viewer_shapes,
        viewer_names,
        default_hidden_prefixes=("/Group/print_bed/",),
        mode_label="assembled + print_bed",
    )


def _inspect_overhangs(ns: dict[str, Any], support_angle: float) -> None:
    """Dedicated translucent X-ray overhang & bed-contact visualization."""
    items = _layout_print_bed(ns)
    if not items:
        print("No print-oriented shapes found for overhang inspection.")
        return

    bed_faces, bridge_faces, angled_overhangs, flat_ceilings, hanging_faces = (
        _analyze_print_bed_overhangs(items, support_angle)
    )

    viewer_shapes: list[Any] = []
    viewer_names: list[str] = []
    for name, part in items:
        ghost = _clone_for_group(part, name)
        ghost.color = Color(0.68, 0.72, 0.76, 0.30)
        viewer_shapes.append(ghost)
        viewer_names.append(name)

    overlay_groups: list[tuple[str, list[Face], Color]] = [
        ("bed_contact_green", bed_faces, Color(0.18, 0.75, 0.36)),
        ("bridges_cyan", bridge_faces, Color(0.12, 0.72, 0.88)),
        ("angled_overhangs_orange", angled_overhangs, Color(0.95, 0.52, 0.08)),
        ("unsupported_ceilings_red", flat_ceilings, Color(0.92, 0.14, 0.18)),
        ("hanging_teeth_magenta", hanging_faces, Color(0.86, 0.12, 0.74)),
    ]
    for label, faces, color in overlay_groups:
        if faces:
            group = Compound(label=label, children=faces)
            group.color = color
            viewer_shapes.append(group)
            viewer_names.append(label)

    _push_scene_with_state(
        viewer_shapes,
        viewer_names,
        default_hidden_prefixes=(),
        mode_label="overhang X-ray",
    )


def _run_project(
    project_dir: Path,
    *,
    export: bool,
    preview: bool,
    overhangs: bool,
    support_angle: float,
    out_dir: Path | None,
) -> list[Path]:
    project_str = str(project_dir)
    added_path = project_str not in sys.path
    if added_path:
        sys.path.insert(0, project_str)

    try:
        custom_run = project_dir / "run.py"
        if custom_run.is_file() and preview and not overhangs and out_dir is None:
            runpy.run_path(str(custom_run), run_name="__main__")
            return []

        model_py = project_dir / "model.py"
        if not model_py.is_file():
            raise SystemExit(f"Expected {model_py} in {project_dir}.")

        print(f"Building {model_py.relative_to(REPO_ROOT)} ...")
        ns = runpy.run_path(str(model_py), run_name="model")

        written = _export_shapes(project_dir, ns, out_dir=out_dir) if export else []

        if preview:
            if overhangs:
                _inspect_overhangs(ns, support_angle=support_angle)
            else:
                _preview_combined(ns, support_angle=support_angle)
        return written
    finally:
        if added_path and project_str in sys.path:
            sys.path.remove(project_str)


def main() -> None:
    parser = argparse.ArgumentParser(description="Preview & export a build123d project.")
    parser.add_argument(
        "target",
        nargs="?",
        help="Any file or directory inside a CAD project folder (omit with --all).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="all_projects",
        help="Build/export every top-level <project>/model.py in the repository.",
    )
    parser.add_argument(
        "--overhangs",
        action="store_true",
        help="Show dedicated translucent X-ray overhang & bed-contact overlay.",
    )
    parser.add_argument(
        "--support-angle",
        type=float,
        default=45.0,
        help="Overhang threshold in degrees from horizontal (default: 45.0).",
    )
    parser.add_argument(
        "--no-export",
        action="store_true",
        help="Skip writing 3MF files.",
    )
    parser.add_argument(
        "--export-only",
        action="store_true",
        help="Export 3MF files without connecting to OCP CAD Viewer (ideal for CI).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Optional root output directory (writes <out-dir>/<project>/<label>.3mf).",
    )
    args = parser.parse_args()

    if args.all_projects:
        projects = discover_project_dirs()
        if not projects:
            raise SystemExit("No top-level <project>/model.py files found.")
        for project_dir in projects:
            dest = (args.out_dir / project_dir.name) if args.out_dir is not None else None
            _run_project(
                project_dir,
                export=not args.no_export,
                preview=not args.export_only,
                overhangs=args.overhangs,
                support_angle=args.support_angle,
                out_dir=dest,
            )
        return

    if not args.target:
        parser.error("Provide a target file/folder, or pass --all.")

    project_dir = find_project_dir(Path(args.target))
    dest = (args.out_dir / project_dir.name) if args.out_dir is not None else None
    _run_project(
        project_dir,
        export=not args.no_export,
        preview=not args.export_only,
        overhangs=args.overhangs,
        support_angle=args.support_angle,
        out_dir=dest,
    )


if __name__ == "__main__":
    main()
