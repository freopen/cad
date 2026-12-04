# Parametric 3D Printing CAD Workspace

Each 3D-printable design lives in its own top-level folder (`<project>/model.py` + `<project>/test_model.py`). Use [desk-cable-clip/](desk-cable-clip/) as the template for new projects.

## Design Flow

1. **Model** in `<project>/model.py` (pure parametric `build123d` geometry).
2. **Preview & export** by pressing **`Ctrl+Shift+B`** (or **`F5`**) from *any* open file inside the project folder (`scripts/cad_run.py`). This:
   - Exports one `<Part.label>.3mf` per part in `EXPORTS`.
   - Runs overhang & hanging-edge checks and prints a summary.
   - Pushes both **`assembled`** (ON by default) and **`print_bed`** (OFF by default) groups to OCP CAD Viewer, preserving camera position and per-object visibility across reloads.
3. **Inspect** in OCP CAD Viewer:
   - **Tree**: Toggle `assembled` vs. `print_bed` and hide translucent fit-check references or individual mating parts.
   - **Clipping**: Slice X/Y through joints to check clearances; scrub **Z upward from `0`** like a slicer layer preview to catch islands appearing in mid-air.
   - **Orthographic + Measure**: Switch to Orthographic camera and use Distance / Shape Properties to verify exact BREP gaps and hole diameters.
   - **X-ray overhang overlay** (optional CLI): `python scripts/cad_run.py <project>/model.py --overhangs --no-export` highlights bed contact (green), bridges (cyan), `< 45°` overhangs (orange), flat ceilings (red), and hanging teeth (magenta).
4. **Test & ship**: Add fit/printability assertions in `<project>/test_model.py`, run `./scripts/check.sh` (`--fix` to auto-format/lint), and commit (`.githooks/pre-commit` enforces all checks). Pushes to `main` run CI and publish downloadable **`3mf-models`** artifacts under the Actions run summary.

## Project Conventions (`desk-cable-clip/` Template)

Define these typed module-level exports in `<project>/model.py` (see [desk-cable-clip/model.py](desk-cable-clip/model.py)):

- `PREVIEW: dict[str, Part | Compound]` — Assembled parts + optional translucent fit-check references (`assembled` group, ON by default).
- `PRINT_PLATE: dict[str, Part]` — Print-oriented copies spaced on `Z = 0` (`print_bed` group, OFF by default).
- `EXPORTS: list[Part]` — Print-oriented parts with unique, non-empty `Part.label` values; exported as `<Part.label>.3mf`.

Add project-specific assertions in `<project>/test_model.py` (see [desk-cable-clip/test_model.py](desk-cable-clip/test_model.py)) for assembly interference (`(a & b).volume == 0`), bed contact (`min.Z == 0`), `augura.find_overhangs()` / `find_tip_over()` / `find_brim_risk()`, and `find_hanging_edges()`. Generic repo tests in [tests/test_models.py](tests/test_models.py) automatically discover every `<project>/model.py`.

## Gotchas & Things Easy to Get Wrong

- **Keep `model.py` pure geometry (no `pathlib`, `os`, `ocp_vscode`)**: `build123d-mcp`'s `execute_file` scans the entire AST and blocks I/O and socket imports even inside `if __name__ == "__main__":`. All export/viewer logic belongs in `scripts/cad_run.py`.
- **Pin or lock the OCP CAD Viewer split group**: Switching between `.py` files in the left editor group does *not* reset the viewer, but closing or replacing the viewer tab disposes its backend and resets to the OCP logo on reopen. Keep OCP CAD Viewer in a locked/pinned right-hand editor group.
- **Face-angle checks miss hanging "stalactite" teeth**: `augura.find_overhangs()` checks face normals only (`>= 45°`), so a downward-pointing horizontal dovetail lip whose lowest edge starts in mid-air can still pass. Pair `augura.find_overhangs()` with `find_hanging_edges()` ([scripts/printability.py](scripts/printability.py)) and a Z-clipping-plane scrub.
- **Pre-orient `.3mf` exports onto `Z = 0`**: Always put print-oriented copies (not assembled parts) in `EXPORTS`. It eliminates manual slicer rotation later and ensures automated printability tests check the orientation actually sent to the printer.
- **Custom `Plane` right-hand rule**: `Plane(origin, x_dir, z_dir)` derives `y_dir = z_dir × x_dir`. For local `(+X, +Z)` (front XZ profile), `z_dir` must be `(0, -1, 0)`—using `(0, 1, 0)` flips local Y into `-Z`.
- **Don't re-parent an exported `Compound`**: Putting a `Compound` inside another `Compound` sets its `.parent`, which can break `export_step` / group cloning. Keep exported compounds unparented (or shallow-copy with `.parent = None`).
- **Strict Pylance/Pyright quirks with `build123d`**: `BuildPart.part` is typed as `Part | None` (narrow it with `assert part is not None`, as in `_require_part()`), and mixed `Part`/`Compound` dicts like `PREVIEW` need explicit annotations (`dict[str, Part | Compound]`).
- **Support-free FDM geometry patterns** (all used in [desk-cable-clip/model.py](desk-cable-clip/model.py)):
  - Cap internal grooves with a **`45°` cathedral-arch roof** instead of a flat ceiling/bridge.
  - Replace the top arc of horizontal slots/bores with **`45°` shoulders / teardrop peaks**.
  - Split opposing overhangs across a **`60°` dovetail (`~0.25 mm` per-side clearance)** so each part prints flat in its strongest layer orientation.
  - Chamfer bed-facing perimeters (`0.4 mm`) for elephant-foot relief, and avoid bottom fillets whose lower tangent approaches `0°`.

## License

Licensed under the [GNU General Public License v3.0](LICENSE).
