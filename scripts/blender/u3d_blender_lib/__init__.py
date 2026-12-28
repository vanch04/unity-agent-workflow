"""
Unity Agent Workflow v4.4 -- Shared Blender 5.2+ Headless Asset Library (`u3d_blender_lib`).

Modules:
  - `mesh_ops`        : Metric setup, Blender 5.x compat, pivot Y=0 + skirt, normals, topology & UV coverage audit.
  - `arch_primitives` : Reusable `PartBuilder`, true slope-UV thatch/gable/shed/cupola roofs, Bishop tubes, framed panels.
  - `uv_bake`         : Non-overlapping UV unwrap + Cycles CPU PBR & Multires Level-0 cage normal baking (`_D/_N/_M/_AO`).
  - `lod_export`      : Complexity Tier A-D 3-LOD generation, Unity FBX export (`-Z/+Y`), `lod-stats.json`.
  - `studio_render`   : Headless Cycles CPU 5-view turnaround (with built-in Y=0 skirt mask) + 3-LOD wireframe & closeups.
"""

from . import arch_primitives, lod_export, mesh_ops, studio_render, uv_bake

__all__ = ["mesh_ops", "arch_primitives", "uv_bake", "lod_export", "studio_render"]
