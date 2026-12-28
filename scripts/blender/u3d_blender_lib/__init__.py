"""
Unity Agent Workflow v4.4 -- Shared Blender 5.2+ Headless Asset Library (`u3d_blender_lib`).

Modules:
  - `mesh_ops`      : Metric setup, pivot Y=0 + -0.40m skirt, hero bevel, outward normals, manifold/bounds check.
  - `uv_bake`       : Non-overlapping UV unwrap + Cycles CPU PBR baking (`_D`, `_N`, `_M`, `_AO`).
  - `lod_export`    : Complexity Tier A-D 3-LOD generation, Unity FBX export (`-Z/+Y`), `lod-stats.json`.
  - `studio_render` : Headless Cycles CPU 5-view turnaround + 3-LOD wireframe renders & contact sheet.
"""

from . import lod_export, mesh_ops, studio_render, uv_bake

__all__ = ["mesh_ops", "uv_bake", "lod_export", "studio_render"]
