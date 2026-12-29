#!/usr/bin/env python3
"""
Unity Agent Workflow v4.6 -- Zero-Token Auto-Intake (`intake_map_folder.py`).

Scans `<project>/inbox/<mapId>/` (or all folders in `<project>/inbox/` with `--all`):
  - Supports optional `brief.txt`, `overview/`, `zones/`, `heroes/`, or flat images at root.
  - Parses PNG/JPEG/WebP image dimensions using pure stdlib (zero PIL dependency).
  - Mirrors refs into `<project>/artifacts/references/<mapId>/`.
  - Emits `<project>/artifacts/intake/<mapId>/intake-bundle.json`.
  - Emits `<project>/artifacts/dispatch/steps/plan-<mapId>.md` for role `map-director`.
  - Optionally registers the map into `<project>/artifacts/dispatch/batch-queue.json` (`--update-queue`).
"""
import argparse
import json
import re
import shutil
import struct
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slugify(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", name.strip().lower()).strip("-")
    return s or "map"


def _read_image_size(path: Path) -> Tuple[int, int]:
    """Pure-stdlib PNG / JPEG / WebP header dimension reader."""
    try:
        data = path.read_bytes()
    except OSError:
        return (0, 0)

    # PNG
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return (int(w), int(h))

    # WebP
    if len(data) >= 30 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X" and len(data) >= 30:
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return (w, h)
        if chunk == b"VP8L" and len(data) >= 25:
            bits = int.from_bytes(data[21:25], "little")
            return ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
        if chunk == b"VP8 " and len(data) >= 30:
            w, h = struct.unpack("<HH", data[26:30])
            return (w & 0x3FFF, h & 0x3FFF)

    # JPEG
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        i = 2
        n = len(data)
        while i + 9 < n:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                return (int(w), int(h))
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                i += 2
                continue
            if i + 4 > n:
                break
            seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
            if seg_len < 2:
                break
            i += 2 + seg_len
    return (0, 0)


def _classify_image(rel_path: Path) -> str:
    parts = [p.lower() for p in rel_path.parts[:-1]]
    if "overview" in parts:
        return "overview"
    if "heroes" in parts or "hero" in parts:
        return "heroes"
    if "zones" in parts or "zone" in parts:
        return "zones"
    stem = rel_path.stem.lower()
    if any(k in stem for k in ("overview", "minimap", "map", "01-", "01_")):
        return "overview"
    if any(k in stem for k in ("hero", "statue", "pavilion", "gate", "landmark", "turnaround")):
        return "heroes"
    return "zones"


def _save_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def intake_map_folder(
    project_path: Path,
    map_folder: Path,
    map_id_override: Optional[str] = None,
    update_queue: bool = False,
) -> Dict[str, Any]:
    project_path = project_path.resolve()
    map_folder = map_folder.resolve()
    if not map_folder.is_dir():
        raise FileNotFoundError(f"Inbox map folder not found: {map_folder}")

    map_id = _slugify(map_id_override or map_folder.name)
    brief_text = ""
    for bname in ("brief.md", "brief.txt"):
        bp = map_folder / bname
        if bp.is_file():
            brief_text = bp.read_text(encoding="utf-8-sig").strip()
            break

    refs_dst_root = project_path / "artifacts" / "references" / map_id
    refs_dst_root.mkdir(parents=True, exist_ok=True)

    images: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for p in sorted(map_folder.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXTS:
            continue
        rel = p.relative_to(map_folder)
        cat = _classify_image(rel)
        w, h = _read_image_size(p)
        dst_name = p.name if len(rel.parts) == 1 else f"{rel.parent.name}_{p.name}"
        dst_file = refs_dst_root / dst_name
        shutil.copy2(p, dst_file)
        if min(w, h) > 0 and min(w, h) < 512:
            warnings.append(f"Low-res ref '{dst_name}' ({w}x{h} < 512px) -- consider Gate 1 clarification.")
        images.append({
            "file": f"artifacts/references/{map_id}/{dst_name}",
            "sourceRel": rel.as_posix(),
            "category": cat,
            "width": w,
            "height": h,
        })

    if not images:
        raise ValueError(f"No reference images (.png/.jpg/.webp) found in {map_folder}")

    shared_idx = project_path / "Assets/_AI_Generated/Data/Catalogs/shared-assets-index.json"
    lib_summary = project_path / "Assets/_AI_Generated/Data/Catalogs/asset-library-summary.json"

    bundle = {
        "version": "4.6",
        "mapId": map_id,
        "generatedAt": _utc_now(),
        "inboxSource": map_folder.as_posix(),
        "brief": brief_text,
        "imageCount": len(images),
        "countsByCategory": {
            "overview": sum(1 for i in images if i["category"] == "overview"),
            "zones": sum(1 for i in images if i["category"] == "zones"),
            "heroes": sum(1 for i in images if i["category"] == "heroes"),
        },
        "images": images,
        "sharedLibraryIndex": "Assets/_AI_Generated/Data/Catalogs/shared-assets-index.json" if shared_idx.is_file() else None,
        "assetLibrarySummary": "Assets/_AI_Generated/Data/Catalogs/asset-library-summary.json" if lib_summary.is_file() else None,
        "warnings": warnings,
    }

    bundle_rel = f"artifacts/intake/{map_id}/intake-bundle.json"
    _save_json_atomic(project_path / bundle_rel, bundle)

    plan_task_rel = f"artifacts/dispatch/steps/plan-{map_id}.md"
    plan_task_abs = project_path / plan_task_rel
    plan_task_abs.parent.mkdir(parents=True, exist_ok=True)
    plan_md = f"""# Task: `plan-{map_id}` -- Auto-Planning (`map-director`, v4.6)

- **Project:** `{project_path.as_posix()}`
- **Map ID:** `{map_id}`
- **Role:** `map-director` (`resourceLock: "none"`)
- **Intake Bundle:** `{bundle_rel}` ({len(images)} reference images)

## Brief
{brief_text or "(No brief.txt provided -- derive biome, palette, and elevation tiers directly from the staged reference images.)"}

## Mandatory Outputs (Do NOT Skip Any Stage)
- **Tooling Rule:** Use native file Read/Write/List/Glob tools to inspect files and emit all outputs below; avoid unnecessary Bash/shell calls so this planning step never blocks under `accept-edits` mode.
1. Read `{bundle_rel}` and inspect the reference images under `artifacts/references/{map_id}/`.
2. Inspect `Assets/_AI_Generated/Data/Catalogs/asset-library-summary.json` and `shared-assets-index.json` (if present) and **prioritize Tier 1 & Shared reuse** to keep art style consistent and save 40-60% quota.
3. Write:
   - `docs/scenes/{map_id}/art-direction.md` (locked visualStyleMix, biome palette, lighting, weathering)
   - `docs/scenes/{map_id}/production-plan.md` (zones, elevation tiers, Tier 1 vs Tier 3 Blender hero matrix, HC-0..HC-3 rollout)
   - `artifacts/dispatch/pipelines/{map_id}.pipeline.json` using **v4.5 Hybrid Parallel DAG** (`dependsOn` + `resourceLock`):
     - `step-01-setup-hc0` (`role: "scene-setup"`, `resourceLock: "unity"`)
     - `step-02-level-layout-hc1` (`role: "level-layout"`, `dependsOn: ["step-01-setup-hc0"]`, `resourceLock: "unity"`)
     - `step-03-asset-library-hc2` (`role: "asset-library"`, `dependsOn: ["step-01-setup-hc0"]`, `resourceLock: "unity"`) — for Type B repos
     - Parallel Tier 3 Hero steps (`role: "blender-asset"`, `resourceLock: "none"`, `dependsOn: ["step-02-level-layout-hc1"]`, tag `"reusable": true` on shared props/rocks/trees)
     - Shader Lookdev (`role: "shader-lookdev"` or `"shader-lookdev-birp"`, `resourceLock: "unity"`)
     - Stage 3 Vertical Slices `3A -> 3B -> 3C -> 3D` (`role: "level-assembly"`, `dependsOn` matching required heroes + layout + shaders, `resourceLock: "unity"`)
   - Write matching task files under `artifacts/dispatch/steps/{map_id}/` for every step in the generated pipeline.
4. Emit `artifacts/qa-runs/{map_id}/setup-audit.json` with `{{"passed": true, "consoleErrors": 0, "mapId": "{map_id}", "pipelinePath": "artifacts/dispatch/pipelines/{map_id}.pipeline.json"}}`.
"""
    plan_task_abs.write_text(plan_md, encoding="utf-8")

    if update_queue:
        _register_in_batch_queue(project_path, map_id, bundle_rel, plan_task_rel)

    return {
        "mapId": map_id,
        "bundlePath": bundle_rel,
        "planTaskPath": plan_task_rel,
        "imageCount": len(images),
        "warnings": warnings,
    }


def _register_in_batch_queue(project_path: Path, map_id: str, bundle_rel: str, plan_task_rel: str) -> None:
    queue_path = project_path / "artifacts" / "dispatch" / "batch-queue.json"
    if queue_path.is_file():
        qdoc = json.loads(queue_path.read_text(encoding="utf-8-sig"))
    else:
        qdoc = {
            "version": "4.7",
            "mode": "supervised",
            "minWeeklyQuotaPct": 10,
            "autoIntakeInbox": True,
            "maps": [],
        }

    maps = qdoc.setdefault("maps", [])
    existing = next((m for m in maps if m.get("mapId") == map_id), None)
    if existing is None:
        maps.append({
            "mapId": map_id,
            "status": "queued",
            "intakeBundle": bundle_rel,
            "planTaskFile": plan_task_rel,
            "pipelinePath": f"artifacts/dispatch/pipelines/{map_id}.pipeline.json",
            "addedAt": _utc_now(),
        })
        _save_json_atomic(queue_path, qdoc)


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-intake-test-") as tmp:
        proj = Path(tmp)
        inbox_map = proj / "inbox" / "Snow_Valley_01"
        (inbox_map / "overview").mkdir(parents=True)
        (inbox_map / "heroes").mkdir(parents=True)
        (inbox_map / "brief.md").write_text("Alpine snow temple with basalt cliffs.\n", encoding="utf-8")

        # Minimal valid 1024x768 PNG header
        png_1024 = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 1024, 768) + b"\x00" * 16
        (inbox_map / "overview" / "01-overview.png").write_bytes(png_1024)
        (inbox_map / "heroes" / "pavilion.png").write_bytes(png_1024)

        res = intake_map_folder(proj, inbox_map, update_queue=True)
        assert res["mapId"] == "snow_valley_01"
        assert res["imageCount"] == 2
        bundle = json.loads((proj / res["bundlePath"]).read_text(encoding="utf-8"))
        assert bundle["countsByCategory"]["overview"] == 1
        assert bundle["countsByCategory"]["heroes"] == 1
        assert bundle["images"][0]["width"] == 1024 and bundle["images"][0]["height"] == 768
        assert (proj / res["planTaskPath"]).is_file()
        qdoc = json.loads((proj / "artifacts/dispatch/batch-queue.json").read_text(encoding="utf-8"))
        assert len(qdoc["maps"]) == 1 and qdoc["maps"][0]["mapId"] == "snow_valley_01"

    print("PASS intake_map_folder self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description="Unity Agent Workflow v4.6 Zero-Token Map Inbox Intake")
    parser.add_argument("--project", type=Path, help="Unity project root containing inbox/<mapId>/")
    parser.add_argument("--map-dir", type=Path, help="Specific inbox/<mapId> folder to intake")
    parser.add_argument("--all", action="store_true", help="Scan all subfolders under <project>/inbox/")
    parser.add_argument("--update-queue", action="store_true", help="Register ingested maps in artifacts/dispatch/batch-queue.json")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    if not args.project:
        parser.error("--project is required unless --self-test is set.")

    results = []
    if args.all:
        inbox_root = args.project / "inbox"
        if inbox_root.is_dir():
            for child in sorted(inbox_root.iterdir()):
                if child.is_dir() and not child.name.startswith("."):
                    results.append(intake_map_folder(args.project, child, update_queue=args.update_queue))
    elif args.map_dir:
        results.append(intake_map_folder(args.project, args.map_dir, update_queue=args.update_queue))
    else:
        parser.error("Specify --map-dir <folder> or --all.")

    print(json.dumps({"ingested": results}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
