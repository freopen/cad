FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# Remove unused upstream yarn apt source (expired GPG key in base image) and
# install system libraries for OpenCASCADE (build123d), headless EGL/Mesa VTK
# rendering (build123d-mcp render_view), Cairo 2D output, and CAD Text() fonts
RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && apt-get update && export DEBIAN_FRONTEND=noninteractive \
    && apt-get install -y --no-install-recommends \
        libcairo2 \
        libegl1 \
        libexpat1 \
        libfontconfig1 \
        libfreetype6 \
        libgl1 \
        libgl1-mesa-dri \
        libglib2.0-0 \
        libglx-mesa0 \
        libgomp1 \
        libice6 \
        libopengl0 \
        libsm6 \
        libx11-6 \
        libxext6 \
        libxft2 \
        libxrender1 \
        libxt6 \
        xvfb \
        fonts-dejavu-core \
        fonts-liberation \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Install uv and uvx from official registry (fully-qualified name for Podman)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONUTF8=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PYRIGHT_PYTHON_CACHE_DIR=/opt/venv/.cache \
    PYVISTA_OFF_SCREEN=true \
    MPLBACKEND=Agg

RUN mkdir -p "${VIRTUAL_ENV}" && chown -R vscode:vscode "${VIRTUAL_ENV}"

USER vscode

RUN uv venv "${VIRTUAL_ENV}" --python /usr/local/bin/python3 \
    && uv pip install --no-cache \
        build123d \
        build123d-mcp \
        ocp-vscode \
        ipykernel \
        ruff \
        pyright \
        pytest \
    && pyright --version

USER root
RUN ln -sf "${VIRTUAL_ENV}/bin/build123d-mcp" /usr/local/bin/build123d-mcp
USER vscode
