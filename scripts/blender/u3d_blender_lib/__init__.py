"""
Unity Agent Workflow v5.0 -- Universal Blender 5.2+ Headless Asset Library (`u3d_blender_lib`).

Modules:
  - `mesh_ops`           : Metric setup, Blender 5.x compat, pivot Y=0 + skirt, normals, sub-mesh audit, Cycles thread cap.
  - `arch_primitives`    : Universal `PartBuilder` (boxes, cylinders, Bishop tubes, framed panels, gable/shed/cupola roofs, railings).
  - `organic_primitives` : Shared `material-library.json` loader, spline evaluators (`eval_catmull_rom`, `eval_catmull_rom_f`, `eval_bezier`),
                           universal sculpt operators (`sweep_profile`, `make_bishop_tube`, `make_bezier_tube`, `build_skin_network`,
                           `carve_boolean`, `remesh_and_polish`, `displace_surface_relief`), 3D Object-space shader (`make_object_space_surface`
                           with Pointiness + AO + underside wave bands), `CollapsePriority` painting, and `.glb` import.
  - `uv_bake`            : Non-overlapping UV unwrap + metallic-safe Cycles PBR & scale-adaptive HP->LP baking with AO cavity multiply
                           (`ao_cavity_strength`, emissive-safe), normal boost (`normal_boost`), and Unity RGBA `_M`.
  - `lod_export`         : Tier A-D semantic sub-mesh 3-LOD export (`-Z/+Y`), HP->LP retopo (`priority_regions`), `CollapsePriority` LODs,
                           `finalize_and_render_asset()`, and 0-token post-export disk `.fbx` verification (`fbxVerified`).
  - `studio_render`      : Headless Cycles CPU 5-view turnaround (with Y=0 skirt mask) + 3-LOD wireframe sheets.
"""

from . import arch_primitives, highpoly_bake, lod_export, mesh_ops, organic_primitives, studio_render, uv_bake

__all__ = [
    "mesh_ops",
    "arch_primitives",
    "organic_primitives",
    "uv_bake",
    "lod_export",
    "studio_render",
    "highpoly_bake",
]
