#!/usr/bin/env python3
"""
Unity Agent Workflow v4.8 -- Golden Reference Script for `ARCH_SHELL` Multi-SubMesh Hero Assets (`golden_arch_hero.py`).

Demonstrates the locked Design-First Stage 2 (`L-MESH-10`, `L-MESH-19`) pattern in < 220 lines:
  - Loads verified PBR textures from `<map>/Materials/SharedPlates/material-library.json` (ZERO PIL/numpy texture drawing!).
  - Builds separate semantic single-material sub-meshes (`Plinth`, `TimberFrame`, `Roof`, `CarvedBalustrades`, `LanternGlow`)
    using `PartBuilder` + `organic_primitives.add_carved_balustrade_run` (ZERO monolithic `join_parts_to_hero`).
  - Exports 3 semantic LODs via `lod_export.build_and_export_lods(..., strip_in_lod2=[...])` with automatic
    0-token disk `.fbx` verification (`fbxVerified: true`).
  - Renders full-resolution 640x480+ per-tile turnaround & LOD wireframe sheets respecting `U3D_BLENDER_THREADS`.

Usage:
    blender --background --python scripts/blender/golden_arch_hero.py -- \
      --name PF_GoldenArchPavilion --out-dir /tmp/arch_out --tier C --demo [--material-lib path] [--render-studio]
    python -B scripts/blender/golden_arch_hero.py --self-test
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from u3d_blender_lib import arch_primitives, lod_export, mesh_ops, organic_primitives, studio_render  # noqa: E402


def build_arch_hero_submeshes(
    asset_name: str,
    mat_lib: Optional[Path] = None,
    project_root: Optional[Path] = None,
    blueprint: Optional[Dict[str, Any]] = None,
) -> List[Any]:
    """Build 5 semantic single-material sub-meshes (`ARCH_SHELL`, zero monolithic join)."""
    dims = (blueprint or {}).get("boundsMeters") or {}
    w = float(dims.get("widthX", 6.4))
    d = float(dims.get("depthZ", 4.8))
    h_wall = float(dims.get("wallHeightY", 3.4))
    skirt = float(dims.get("skirtDepth", 0.45))

    m_stone = organic_primitives.load_shared_material(
        "M_Arch_StonePlinth", mat_lib, "stone_masonry", project_root, (0.45, 0.46, 0.44, 1.0), roughness=0.84
    )
    m_timber = organic_primitives.load_shared_material(
        "M_Arch_WeatheredTimber", mat_lib, "dark_timber", project_root, (0.28, 0.21, 0.16, 1.0), roughness=0.78
    )
    m_roof = organic_primitives.load_shared_material(
        "M_Arch_ThatchRoof", mat_lib, "golden_thatch", project_root, (0.58, 0.50, 0.34, 1.0), roughness=0.88
    )
    m_trim = organic_primitives.load_shared_material(
        "M_Arch_CarvedStoneTrim", mat_lib, "carved_stone", project_root, (0.54, 0.56, 0.55, 1.0), roughness=0.76
    )
    m_glow = organic_primitives.load_shared_material(
        "M_Arch_LanternGlow", mat_lib, "lantern_glow", project_root, (0.95, 0.58, 0.22, 1.0), roughness=0.35
    )

    hw, hd = w * 0.5, d * 0.5
    plinth_h = 0.65

    # 1. Plinth & Front Entry Stairs (-skirt subterranean foundation)
    pb_plinth = arch_primitives.PartBuilder(f"{asset_name}_Plinth_LOD0", m_stone, uv_scale=0.45)
    pb_plinth.add_box(0.0, 0.0, (plinth_h - skirt) * 0.5, w, d, plinth_h + skirt)
    for si in range(3):
        st_h = plinth_h * (1.0 - si / 3.0)
        st_y = -hd - 0.32 * (si + 0.5)
        pb_plinth.add_box(0.0, st_y, (st_h - skirt) * 0.5, 2.2, 0.34, st_h + skirt)

    # 2. Timber Columns, Tie Beams (local_uv=True, rot_uv_90=True) & Recessed Walls
    pb_timber = arch_primitives.PartBuilder(f"{asset_name}_TimberFrame_LOD0", m_timber, uv_scale=0.42)
    for sx in (-hw + 0.32, -1.2, 1.2, hw - 0.32):
        for sy in (-hd + 0.32, hd - 0.32):
            pb_timber.add_cylinder(sx, sy, plinth_h - 0.02, plinth_h + h_wall + 0.05, 0.16, 0.14, segs=10)
    pb_timber.add_box(0.0, -hd + 0.32, plinth_h + h_wall - 0.15, w - 0.4, 0.22, 0.26, local_uv=True, rot_uv_90=True)
    pb_timber.add_box(0.0, hd - 0.32, plinth_h + h_wall - 0.15, w - 0.4, 0.22, 0.26, local_uv=True, rot_uv_90=True)
    # Recessed back & side walls leaving front central portal completely open (+Z Unity == -Y Blender)
    pb_timber.add_box(0.0, hd - 0.42, plinth_h + h_wall * 0.5, w - 0.9, 0.22, h_wall)
    pb_timber.add_box(-hw + 0.42, 0.15, plinth_h + h_wall * 0.5, 0.22, d - 1.1, h_wall)
    pb_timber.add_box(hw - 0.42, 0.15, plinth_h + h_wall * 0.5, 0.22, d - 1.1, h_wall)
    pb_timber.add_gable_triangle_wall(-hw + 0.42, 0.0, hd - 0.32, plinth_h + h_wall - 0.05, plinth_h + h_wall + 1.55)
    pb_timber.add_gable_triangle_wall(hw - 0.42, 0.0, hd - 0.32, plinth_h + h_wall - 0.05, plinth_h + h_wall + 1.55)

    # 3. 4-Slope Concave Hip Roof (world-tangent U projection -> 0% trapezoid shear, square-tile fascia)
    pb_roof = arch_primitives.PartBuilder(f"{asset_name}_Roof_LOD0", m_roof, uv_scale=0.38)
    pb_roof.add_hip_roof(
        cx=0.0,
        cy=0.0,
        eave_z=plinth_h + h_wall - 0.12,
        ridge_z=plinth_h + h_wall + 1.72,
        half_w_x=hw + 0.65,
        half_d_y=hd + 0.72,
        ridge_half_x=max(0.8, hw - hd + 0.65),
        thickness=0.28,
        sag=0.18,
        corner_lift_z=0.18,
        eave_trim_v_band=None,
    )

    # 4. Balustrades flanking the open front entrance + optional Template 4C 2.5D carved crest extrusion
    pb_trim = arch_primitives.PartBuilder(f"{asset_name}_Balustrades_LOD0", m_trim, uv_scale=0.50)
    pb_trim.add_railing_run((-hw + 0.2, -hd + 0.18, plinth_h), (-1.2, -hd + 0.18, plinth_h), height=0.86, bays=2)
    pb_trim.add_railing_run((1.2, -hd + 0.18, plinth_h), (hw - 0.2, -hd + 0.18, plinth_h), height=0.86, bays=2)
    contour_path = (blueprint or {}).get("ornamentContourJson")
    if contour_path and Path(contour_path).is_file():
        pb_trim.add_contour_extrusion(contour_path, 0.0, 0.0, plinth_h + h_wall + 1.70, height=0.85, depth=0.14, facing="-Y")

    # 5. Hanging Lantern Glow accents (stripped cleanly at LOD2 via strip_in_lod2)
    pb_glow = arch_primitives.PartBuilder(f"{asset_name}_LanternGlow_LOD0", m_glow, uv_scale=1.0)
    for lx in (-1.35, 1.35):
        pb_glow.add_cylinder(lx, -hd - 0.18, plinth_h + h_wall - 0.78, plinth_h + h_wall - 0.34, 0.18, 0.16, segs=8)

    return [pb.finalize()[0] for pb in (pb_plinth, pb_timber, pb_roof, pb_trim, pb_glow)]


def _self_test_no_blender() -> None:
    lib = organic_primitives.load_material_library(None)
    assert isinstance(lib, dict) and "materials" in lib
    assert hasattr(organic_primitives, "add_carved_balustrade_run")
    print("PASS golden_arch_hero self-test")


def _run_inside_blender(args: argparse.Namespace) -> None:
    mesh_ops.reset_metric_scene()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    bp = json.loads(Path(args.blueprint).read_text(encoding="utf-8-sig")) if args.blueprint and Path(args.blueprint).is_file() else None

    lod0_parts = build_arch_hero_submeshes(
        args.name,
        mat_lib=Path(args.material_lib) if args.material_lib else None,
        project_root=Path(args.project_root) if args.project_root else None,
        blueprint=bp,
    )
    meta0 = mesh_ops.finalize_submeshes_and_audit(lod0_parts)

    exported_groups, stats = lod_export.build_and_export_lods(
        lod0=lod0_parts,
        meta0=meta0,
        asset_name=args.name,
        tier=args.tier,
        out_dir=out_dir,
        strip_in_lod2=["LanternGlow"],
    )

    if args.render_studio:
        stats["studioRenders"] = studio_render.render_turnaround_and_lods(
            exported_groups, out_dir, args.name, res_x=args.render_width, res_y=args.render_height
        )
        (out_dir / "lod-stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(stats, indent=2))
    if not stats.get("passed"):
        raise SystemExit(1)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", default="PF_GoldenArchPavilion")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--tier", choices=["A", "B", "C", "D"], default="C")
    ap.add_argument("--material-lib", default="")
    ap.add_argument("--project-root", default="")
    ap.add_argument("--blueprint", default="")
    ap.add_argument("--render-studio", action="store_true")
    ap.add_argument("--render-width", type=int, default=640)
    ap.add_argument("--render-height", type=int, default=480)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        _self_test_no_blender()
        return
    try:
        import bpy  # noqa: F401
    except ImportError:
        print("ERROR: Run inside Blender headless: blender --background --python scripts/blender/golden_arch_hero.py -- --demo --out-dir <dir>")
        raise SystemExit(2)
    _run_inside_blender(args)


if __name__ == "__main__":
    main()
