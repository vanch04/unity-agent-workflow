#!/usr/bin/env python3
"""
Unity Agent Workflow v4.7 -- Shared Library Auto-Register (`register_shared_asset.py`).

When a `blender-asset` step marked `"reusable": true` passes `qa-blender-asset`,
copies its approved assets into `<project>/Assets/_AI_Generated/Shared/Generated/<assetId>/`
and updates `<project>/Assets/_AI_Generated/Data/Catalogs/shared-assets-index.json`
so subsequent maps in a multi-map batch reuse them automatically (zero mutation to read-only source folders).
"""
import argparse
import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

# Exclude `.meta` so copying files within the same Unity `Assets/` tree never causes GUID conflicts!
ASSET_EXTS = {".fbx", ".prefab", ".mat", ".png", ".jpg", ".tga", ".shader", ".asset"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def register_shared_asset(
    project_path: Path,
    asset_id: str,
    source_dir: Path,
    source_map: str,
    tags: List[str],
    lod0_tris: int = 0,
) -> Dict[str, Any]:
    project_path = project_path.resolve()
    source_dir = source_dir.resolve()
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Asset source directory not found: {source_dir}")

    dst_dir = project_path / "Assets" / "_AI_Generated" / "Shared" / "Generated" / asset_id
    dst_dir.mkdir(parents=True, exist_ok=True)

    copied: List[str] = []
    for p in sorted(source_dir.rglob("*")):
        if p.is_file() and p.suffix.lower() in ASSET_EXTS:
            rel = p.relative_to(source_dir)
            out_p = dst_dir / rel
            out_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, out_p)
            copied.append(f"Assets/_AI_Generated/Shared/Generated/{asset_id}/{rel.as_posix()}")

    index_path = project_path / "Assets" / "_AI_Generated" / "Data" / "Catalogs" / "shared-assets-index.json"
    if index_path.is_file():
        idx = json.loads(index_path.read_text(encoding="utf-8-sig"))
    else:
        idx = {"version": "4.7", "assets": []}

    assets = [a for a in idx.get("assets", []) if a.get("assetId") != asset_id]
    entry = {
        "assetId": asset_id,
        "sharedRoot": f"Assets/_AI_Generated/Shared/Generated/{asset_id}",
        "sourceMap": source_map,
        "tags": sorted(set(t.strip().lower() for t in tags if t.strip())),
        "lod0Triangles": int(lod0_tris),
        "fileCount": len(copied),
        "registeredAt": _utc_now(),
    }
    assets.append(entry)
    idx["assets"] = assets
    idx["updatedAt"] = _utc_now()

    index_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = index_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(idx, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(index_path)
    return entry


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-shared-reg-") as tmp:
        proj = Path(tmp)
        src = proj / "Assets/_AI_Generated/Maps/map1/UniqueAssets/PF_Basalt_Tall"
        src.mkdir(parents=True)
        (src / "PF_Basalt_Tall.fbx").write_bytes(b"FBX")
        (src / "PF_Basalt_Tall.fbx.meta").write_text("guid: 1234567890abcdef\n", encoding="utf-8")
        (src / "PF_Basalt_Tall_D.png").write_bytes(b"PNG")
        res = register_shared_asset(proj, "PF_Basalt_Tall", src, "map1", ["rock", "basalt", "cliff"], 1850)
        assert res["fileCount"] == 2
        assert not (proj / "Assets/_AI_Generated/Shared/Generated/PF_Basalt_Tall/PF_Basalt_Tall.fbx.meta").exists()
        idx = json.loads((proj / "Assets/_AI_Generated/Data/Catalogs/shared-assets-index.json").read_text(encoding="utf-8"))
        assert len(idx["assets"]) == 1 and idx["assets"][0]["assetId"] == "PF_Basalt_Tall"
    print("PASS register_shared_asset self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description="Register QA-passed reusable asset into Shared library.")
    parser.add_argument("--project", type=Path)
    parser.add_argument("--asset-id")
    parser.add_argument("--source-dir", type=Path)
    parser.add_argument("--source-map", default="unknown")
    parser.add_argument("--tags", default="")
    parser.add_argument("--lod0-tris", type=int, default=0)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return
    if not (args.project and args.asset_id and args.source_dir):
        parser.error("--project, --asset-id, and --source-dir are required.")
    entry = register_shared_asset(
        args.project,
        args.asset_id,
        args.source_dir,
        args.source_map,
        [t for t in args.tags.split(",") if t.strip()],
        args.lod0_tris,
    )
    print(json.dumps(entry, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
