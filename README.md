# Parametric 3D Printing CAD Workspace

Personal workspace for designing functional 3D-printable parts on demand. Each project lives in its own independent top-level folder and uses Python parametric CAD as the single source of truth.

## Stack

- **[build123d](https://github.com/gumyr/build123d)** — Python parametric BREP modeling built on OpenCASCADE (Python 3.12).
- **[build123d-mcp](https://github.com/pzfreo/build123d-mcp)** — Model Context Protocol (MCP) server providing persistent execution, geometric measurement (`measure`, `clearance`, `cross_sections`), headless visual rendering (`render_view`), feature detection, and FDM checks (`analyze_printability`).
- **[OCP CAD Viewer](https://marketplace.visualstudio.com/items?itemName=bernhard-42.ocp-cad-viewer)** (`ocp-vscode`) — Live Three.js 3D CAD viewer inside VS Code.
- **Podman Dev Container** — Rootless Podman image (`Containerfile` + `.devcontainer/devcontainer.json`) with OpenCASCADE, headless Mesa/EGL VTK rendering, Cairo, fonts, and `uv` pre-installed.

## Repository Layout

Designs are independent and live in separate top-level directories:

```text
.
├── .devcontainer/
│   └── devcontainer.json      # Podman-compatible VS Code Dev Container config
├── .vscode/
│   └── mcp.json               # VS Code MCP server config (build123d-mcp)
├── .mcp.json                  # Portable / Claude Code MCP server config
├── Containerfile              # Rootless-friendly Python 3.12 CAD image
├── cable-clip/                # Example design folder (created on demand)
│   └── model.py
└── phone-stand/               # Another unrelated design folder
    └── model.py
```

Exported meshes and CAD exchange files (`*.stl`, `*.step`, `*.3mf`, `*.gcode`) are ignored by Git via `.gitignore`—regenerate them directly from each folder's Python script (or use `git add -f` if you ever want to commit a specific export).

## Getting Started (Podman + VS Code)

### 1. Configure VS Code to use Podman

Ensure the **Dev Containers** extension (`ms-vscode-remote.remote-containers`) is installed and point it at `podman` in your user `settings.json`:

```json
{
  "dev.containers.dockerPath": "podman"
}
```

### 2. Open in Dev Container

Open this repository in VS Code and run **`Dev Containers: Reopen in Container`** from the Command Palette (`Ctrl+Shift+P`).

> **Note on Rootless Podman & SELinux:** `.devcontainer/devcontainer.json` uses `--userns=keep-id:uid=1000,gid=1000` (with `"updateRemoteUserUID": false`) and `--security-opt=label=disable`. Your workspace files stay owned by your host UID without changing host SELinux file labels, so desktop and Flatpak slicers (OrcaSlicer, PrusaSlicer, Bambu Studio) can open exported `.stl` / `.3mf` files directly.

## Designing a New Part

Create a new directory for the part and add a script (for example, `my-bracket/model.py`):

```python
from pathlib import Path
from build123d import *
from ocp_vscode import show

OUT_DIR = Path(__file__).parent

# Parametric dimensions (mm)
width = 40.0
depth = 25.0
thickness = 4.0
hole_dia = 4.2  # M4 clearance

with BuildPart() as bracket:
    with BuildSketch():
        RectangleRounded(width, depth, radius=3.0)
        with GridLocations(x_spacing=width - 12.0, y_spacing=0, x_count=2, y_count=1):
            Circle(radius=hole_dia / 2, mode=Mode.SUBTRACT)
    extrude(amount=thickness)
    chamfer(bracket.faces().sort_by(Axis.Z)[-1].edges(), length=0.6)

# Live preview in VS Code OCP CAD Viewer
show(bracket.part, names=["bracket"])

# Export for slicing / CAD exchange
export_stl(bracket.part, OUT_DIR / "bracket.stl")
export_step(bracket.part, OUT_DIR / "bracket.step")
```

### Viewing Models in OCP CAD Viewer

1. Open the **OCP CAD Viewer** icon in the VS Code Activity Bar to start the viewer panel (listens on port `3939`).
2. Run your `model.py` script (`python my-bracket/model.py` or via the Run button / `#%%` interactive cells) to inspect geometry, edges, faces, and clipping planes live.

### AI-Assisted Modeling with `build123d-mcp`

Inside the Dev Container, `build123d-mcp` is pre-installed on `PATH` with headless off-screen rendering enabled (`PYVISTA_OFF_SCREEN=true`, `MPLBACKEND=Agg`) and registered in both `.vscode/mcp.json` and `.mcp.json`.

If you want to connect a **host-side** AI coding tool (running outside the Dev Container) to the containerized `build123d-mcp` server:

1. Build and tag the image once on the host:
   ```bash
   podman build -t cad-dev -f Containerfile .
   ```
2. Run the MCP server over `stdio` via Podman (mounting the workspace):
   ```bash
   podman run -i --rm \
     --userns=keep-id:uid=1000,gid=1000 \
     --security-opt=label=disable \
     -v "${PWD}:/workspaces/cad" \
     -w /workspaces/cad \
     cad-dev build123d-mcp
   ```

## Adding Extra Python Packages

The container virtual environment at `/opt/venv` is owned by `vscode` (and already includes `build123d`, `bd-warehouse`, `build123d-mcp`, and `ocp-vscode`), so you can install additional CAD helpers right away without `sudo`:

```bash
uv pip install gridfinity-build123d
```

To keep a package permanently across container rebuilds, add it to the `uv pip install` list in `Containerfile`.

## License

Licensed under the [GNU General Public License v3.0](LICENSE).
