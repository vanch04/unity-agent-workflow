#!/usr/bin/env python3
"""
Token-Safe Offline Query CLI for Unity Asset Library Catalogs & AI Asset Reports.

Prevents LLM context overflow on large Unity libraries (500 to 20,000+ assets):
  - Never read full `asset-library-catalog.json` (100K-1M+ tokens) or `artifacts/ai-asset-report.json`
    into context. Read `asset-library-summary.json` (< 3 KB) first, then run this script to return
    only the Top-K matching candidates (~300-600 tokens) or a CSV path list ready for
    `IndexAssetLibrary.RenderSpecificPathsJson`.

Zero external pip dependencies (pure Python stdlib, UTF-8 BOM safe).

Usage:
    # Compact summary of categories & regions
    python -B scripts/python/query_asset_catalog.py <catalog.json> --summary

    # Match library buildings closest to a 10m x 8m x 6m graybox slot (rotation-aware W/D!)
    python -B scripts/python/query_asset_catalog.py <catalog.json> \
      --category Architecture --region BaLangHuyen,Shared --target-size 10x8x6 --max-tris 6500 --top 12

    # Emit comma-separated asset paths ready for IndexAssetLibrary.RenderSpecificPathsJson
    python -B scripts/python/query_asset_catalog.py <catalog.json> \
      --category Nature --min-h 3 --max-h 10 --top 16 --format paths

    # Query TerrainLayers
    python -B scripts/python/query_asset_catalog.py <catalog.json> --terrain-layers --search grass,dirt --top 15

    # Query AI Asset Report (artifacts/ai-asset-report.json) without loading all rows
    python -B scripts/python/query_asset_catalog.py artifacts/ai-asset-report.json \
      --mode report --category Prefab --top 20

    # Built-in self-test
    python -B scripts/python/query_asset_catalog.py --self-test
"""
import argparse
import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _parse_csv(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    return [tok.strip().lower() for tok in raw.replace(";", ",").split(",") if tok.strip()]


def _parse_target_size(raw: Optional[str]) -> Optional[Tuple[float, float, float]]:
    if not raw:
        return None
    parts = [p.strip() for p in raw.lower().replace("*", "x").replace(",", "x").split("x") if p.strip()]
    if len(parts) != 3:
        raise ValueError(f"--target-size must be WxDxH (meters), got: {raw!r}")
    w, d, h = (float(parts[0]), float(parts[1]), float(parts[2]))
    if w <= 0 or d <= 0 or h <= 0:
        raise ValueError(f"--target-size dimensions must be > 0, got: {raw!r}")
    return (w, d, h)


def _size_match_score(entry: Dict[str, Any], target: Tuple[float, float, float]) -> float:
    """Rotation-invariant normalized 3D bounding-box error (checks both WxD and DxW)."""
    tw, td, th = target
    w = float(entry.get("width", 0.0) or 0.0)
    d = float(entry.get("depth", 0.0) or 0.0)
    h = float(entry.get("height", 0.0) or 0.0)
    if w <= 0.001 and d <= 0.001 and h <= 0.001:
        return 999.0
    err_straight = math.hypot((w - tw) / max(tw, 0.25), (d - td) / max(td, 0.25))
    err_rotated = math.hypot((d - tw) / max(tw, 0.25), (w - td) / max(td, 0.25))
    err_h = abs(h - th) / max(th, 0.25)
    return round(min(err_straight, err_rotated) + err_h * 1.15, 4)


def _needs_optimization(entry: Dict[str, Any]) -> bool:
    tris = int(entry.get("lod0Triangles", 0) or 0)
    has_lod = bool(entry.get("hasLodGroup", False))
    has_mesh_col = bool(entry.get("hasMeshCollider", False))
    instanced = bool(entry.get("allMaterialsInstanced", False))
    pivot_y = abs(float(entry.get("pivotMinY", 0.0) or 0.0))
    return has_mesh_col or (not instanced) or (tris >= 600 and not has_lod) or (pivot_y > 0.08)


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def query_catalog(doc: Dict[str, Any], args: argparse.Namespace) -> Tuple[str, List[Dict[str, Any]], int]:
    if args.terrain_layers:
        layers = doc.get("terrainLayers", []) or []
        terms = _parse_csv(args.search)
        hits = []
        for tl in layers:
            hay = " ".join([
                str(tl.get("name", "")),
                str(tl.get("assetPath", "")),
                str(tl.get("diffuseTexture", "")),
            ]).lower()
            if terms and not any(t in hay for t in terms):
                continue
            hits.append(tl)
        total = len(hits)
        sliced = hits[args.offset : args.offset + args.top]
        if args.format == "paths":
            return ",".join(str(x.get("assetPath", "")) for x in sliced), sliced, total
        if args.format == "json":
            return json.dumps({"totalMatches": total, "returned": len(sliced), "terrainLayers": sliced}, indent=2), sliced, total
        lines = [
            f"Matched {total} TerrainLayers (showing {len(sliced)}, offset {args.offset}):",
            "| Name | Tile (m) | Diffuse | Asset Path |",
            "| --- | --- | --- | --- |",
        ]
        for tl in sliced:
            tile = f"{float(tl.get('tileSizeX', 0)):.1f}x{float(tl.get('tileSizeY', 0)):.1f}"
            diff = Path(str(tl.get("diffuseTexture", ""))).name if tl.get("diffuseTexture") else "-"
            lines.append(f"| `{tl.get('name', '')}` | {tile} | `{diff}` | `{tl.get('assetPath', '')}` |")
        return "\n".join(lines), sliced, total

    assets = doc.get("assets", []) or []
    if args.summary:
        by_cat: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        by_cat_reg: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        for a in assets:
            cat = str(a.get("category", "Other"))
            reg = str(a.get("regionTag", "Shared"))
            by_cat[cat].append(a)
            by_cat_reg[(cat, reg)].append(a)
        lines = [
            f"Catalog Summary: {len(assets)} assets, {len(doc.get('terrainLayers', []) or [])} TerrainLayers, pipeline={doc.get('activePipeline', '?')}",
            "",
            "| Category | Count | Height (m) | Max Tris | Instanced | MeshCol |",
            "| --- | ---: | --- | ---: | ---: | ---: |",
        ]
        for cat, grp in sorted(by_cat.items(), key=lambda kv: -len(kv[1])):
            hs = [float(x.get("height", 0) or 0) for x in grp]
            max_t = max((int(x.get("lod0Triangles", 0) or 0) for x in grp), default=0)
            inst = sum(1 for x in grp if x.get("allMaterialsInstanced"))
            mcol = sum(1 for x in grp if x.get("hasMeshCollider"))
            lines.append(f"| `{cat}` | {len(grp)} | {min(hs):.1f}..{max(hs):.1f} | {max_t} | {inst} | {mcol} |")
        lines.extend(["", "| Category / Region | Count | Height (m) |", "| --- | ---: | --- |"])
        for (cat, reg), grp in sorted(by_cat_reg.items(), key=lambda kv: (kv[0][0], -len(kv[1]))):
            hs = [float(x.get("height", 0) or 0) for x in grp]
            lines.append(f"| `{cat}/{reg}` | {len(grp)} | {min(hs):.1f}..{max(hs):.1f} |")
        return "\n".join(lines), [], len(assets)

    cats = _parse_csv(args.category)
    regs = _parse_csv(args.region)
    terms = _parse_csv(args.search)
    tags = _parse_csv(args.tag)
    target = _parse_target_size(args.target_size)

    filtered: List[Tuple[float, Dict[str, Any]]] = []
    for a in assets:
        if cats and str(a.get("category", "")).lower() not in cats:
            continue
        if regs and str(a.get("regionTag", "")).lower() not in regs:
            continue
        w = float(a.get("width", 0.0) or 0.0)
        d = float(a.get("depth", 0.0) or 0.0)
        h = float(a.get("height", 0.0) or 0.0)
        tris = int(a.get("lod0Triangles", 0) or 0)

        if args.min_w is not None and max(w, d) < args.min_w:
            continue
        if args.max_w is not None and min(w, d) > args.max_w:
            continue
        if args.min_d is not None and min(w, d) < args.min_d:
            continue
        if args.max_d is not None and max(w, d) > args.max_d:
            continue
        if args.min_h is not None and h < args.min_h:
            continue
        if args.max_h is not None and h > args.max_h:
            continue
        if args.min_tris is not None and tris < args.min_tris:
            continue
        if args.max_tris is not None and tris > args.max_tris:
            continue
        if args.has_lod == "true" and not bool(a.get("hasLodGroup", False)):
            continue
        if args.has_lod == "false" and bool(a.get("hasLodGroup", False)):
            continue
        if args.needs_opt and not _needs_optimization(a):
            continue

        if terms:
            hay = " ".join([
                str(a.get("name", "")),
                str(a.get("assetPath", "")),
                str(a.get("category", "")),
                str(a.get("regionTag", "")),
                str(a.get("semanticRole", "")),
                " ".join(str(x) for x in (a.get("semanticTags") or [])),
                " ".join(str(x) for x in (a.get("shaders") or [])),
            ]).lower()
            if not any(t in hay for t in terms):
                continue

        if tags:
            tag_hay = " ".join([
                str(a.get("semanticRole", "")),
                " ".join(str(x) for x in (a.get("semanticTags") or [])),
                str(a.get("name", "")),
            ]).lower()
            if not any(t in tag_hay for t in tags):
                continue

        score = _size_match_score(a, target) if target else 0.0
        filtered.append((score, a))

    sort_key = args.sort or ("match" if target else "tris")
    if sort_key == "match":
        filtered.sort(key=lambda pair: (pair[0], int(pair[1].get("lod0Triangles", 0) or 0)))
    elif sort_key == "name":
        filtered.sort(key=lambda pair: str(pair[1].get("name", "")).lower())
    elif sort_key == "height":
        filtered.sort(key=lambda pair: -float(pair[1].get("height", 0.0) or 0.0))
    elif sort_key == "width":
        filtered.sort(key=lambda pair: -max(float(pair[1].get("width", 0.0) or 0.0), float(pair[1].get("depth", 0.0) or 0.0)))
    elif sort_key == "footprint":
        filtered.sort(key=lambda pair: -(float(pair[1].get("width", 0.0) or 0.0) * float(pair[1].get("depth", 0.0) or 0.0)))
    else:
        filtered.sort(key=lambda pair: -int(pair[1].get("lod0Triangles", 0) or 0))

    total = len(filtered)
    sliced_pairs = filtered[args.offset : args.offset + args.top]
    sliced = [p[1] for p in sliced_pairs]

    if args.format == "paths":
        return ",".join(str(a.get("assetPath", "")) for a in sliced), sliced, total

    if args.format == "json":
        compact = []
        for score, a in sliced_pairs:
            row = {
                "name": a.get("name"),
                "category": a.get("category"),
                "regionTag": a.get("regionTag"),
                "sizeM": [a.get("width"), a.get("depth"), a.get("height")],
                "pivotMinY": a.get("pivotMinY"),
                "lod0Triangles": a.get("lod0Triangles"),
                "hasLodGroup": a.get("hasLodGroup"),
                "allMaterialsInstanced": a.get("allMaterialsInstanced"),
                "assetPath": a.get("assetPath"),
            }
            if target:
                row["sizeError"] = score
            if a.get("semanticRole"):
                row["semanticRole"] = a.get("semanticRole")
            compact.append(row)
        return json.dumps({"totalMatches": total, "returned": len(compact), "offset": args.offset, "results": compact}, indent=2), sliced, total

    hdr = f"Matched {total} assets (showing {len(sliced)}, offset {args.offset}, sort={sort_key}):"
    if target:
        cols_h = "| # | Err | Name | Region | WxDxH (m) | PivY | Tris | Flags | Asset Path |"
        cols_s = "| ---: | ---: | --- | --- | --- | ---: | ---: | --- | --- |"
    else:
        cols_h = "| # | Name | Region | WxDxH (m) | PivY | Tris | Flags | Asset Path |"
        cols_s = "| ---: | --- | --- | --- | ---: | ---: | --- | --- |"
    lines = [hdr, cols_h, cols_s]
    for idx, (score, a) in enumerate(sliced_pairs, args.offset + 1):
        size_s = f"{float(a.get('width', 0)):.1f}x{float(a.get('depth', 0)):.1f}x{float(a.get('height', 0)):.1f}"
        piv = f"{float(a.get('pivotMinY', 0)):+.2f}"
        flags = []
        if a.get("hasLodGroup"):
            flags.append(f"LOD{a.get('lodTierCount', 1)}")
        if a.get("hasMeshCollider"):
            flags.append("MeshCol")
        if a.get("allMaterialsInstanced"):
            flags.append("Inst")
        if a.get("semanticRole"):
            flags.append(str(a.get("semanticRole")))
        fstr = ",".join(flags) if flags else "-"
        if target:
            lines.append(
                f"| {idx} | {score:.2f} | `{a.get('name', '')}` | `{a.get('regionTag', '')}` | {size_s} | {piv} | {a.get('lod0Triangles', 0)} | {fstr} | `{a.get('assetPath', '')}` |"
            )
        else:
            lines.append(
                f"| {idx} | `{a.get('name', '')}` | `{a.get('regionTag', '')}` | {size_s} | {piv} | {a.get('lod0Triangles', 0)} | {fstr} | `{a.get('assetPath', '')}` |"
            )
    return "\n".join(lines), sliced, total


def query_report(doc: Dict[str, Any], args: argparse.Namespace) -> Tuple[str, List[Dict[str, Any]], int]:
    if args.delta_only:
        delta = doc.get("delta", {}) or {}
        if args.format == "json":
            return json.dumps(delta, indent=2), [], int(delta.get("addedCount", 0)) + int(delta.get("modifiedCount", 0)) + int(delta.get("removedCount", 0))
        lines = [
            f"Delta vs {delta.get('previousReportUtc') or 'initial'}: +{delta.get('addedCount', 0)} ~{delta.get('modifiedCount', 0)} -{delta.get('removedCount', 0)}",
        ]
        for label, key in (("Added", "added"), ("Modified", "modified"), ("Removed", "removed")):
            arr = delta.get(key) or []
            if arr:
                lines.append(f"  {label} (top {args.top}):")
                for p in arr[: args.top]:
                    lines.append(f"    - {p}")
        return "\n".join(lines), [], len(delta.get("added") or []) + len(delta.get("modified") or []) + len(delta.get("removed") or [])

    items = doc.get("items", []) or []
    cats = _parse_csv(args.category)
    origins = _parse_csv(args.origin)
    terms = _parse_csv(args.search)

    hits: List[Dict[str, Any]] = []
    for it in items:
        if cats and str(it.get("assetCategory", "")).lower() not in cats:
            continue
        if origins and str(it.get("originType", "")).lower() not in origins:
            continue
        if args.min_tris is not None and int(it.get("lod0Triangles", 0) or 0) < args.min_tris:
            continue
        if args.max_tris is not None and int(it.get("lod0Triangles", 0) or 0) > args.max_tris:
            continue
        if terms:
            hay = " ".join([
                str(it.get("aiAssetPath", "")),
                str(it.get("sourceAssetPath", "")),
                str(it.get("assetCategory", "")),
                str(it.get("originType", "")),
                str(it.get("shaderName", "")),
                str(it.get("mapScope", "")),
            ]).lower()
            if not any(t in hay for t in terms):
                continue
        hits.append(it)

    sort_key = args.sort or "tris"
    if sort_key == "name":
        hits.sort(key=lambda x: str(x.get("aiAssetPath", "")).lower())
    else:
        hits.sort(key=lambda x: (-int(x.get("lod0Triangles", 0) or 0), -int(x.get("fileSizeBytes", 0) or 0)))

    total = len(hits)
    sliced = hits[args.offset : args.offset + args.top]

    if args.format == "paths":
        return ",".join(str(x.get("aiAssetPath", "")) for x in sliced), sliced, total
    if args.format == "json":
        return json.dumps({"totalMatches": total, "returned": len(sliced), "items": sliced}, indent=2), sliced, total

    lines = [
        f"AI Report ({doc.get('projectName', '?')} · {doc.get('activePipeline', '?')} · allOriginalsIntact={doc.get('allOriginalsIntact')}): matched {total} items (showing {len(sliced)}):",
        "| Asset Path | Category | Origin | Tris | Info |",
        "| --- | --- | --- | ---: | --- |",
    ]
    for it in sliced:
        info = it.get("dimensionsOrRes") or it.get("shaderName") or f"{int(it.get('fileSizeBytes', 0))/1024.0:.1f} KB"
        lines.append(f"| `{it.get('aiAssetPath', '')}` | `{it.get('assetCategory', '')}` | `{it.get('originType', '')}` | {it.get('lod0Triangles', 0)} | {info} |")
    return "\n".join(lines), sliced, total


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?", type=Path, help="Path to asset-library-catalog.json or artifacts/ai-asset-report.json")
    p.add_argument("--mode", choices=["auto", "catalog", "report"], default="auto")
    p.add_argument("--summary", action="store_true", help="Print compact category/region summary")
    p.add_argument("--terrain-layers", action="store_true", help="Query terrainLayers[] instead of assets[]")
    p.add_argument("--category", type=str, default=None, help="CSV categories, e.g. Architecture,Nature")
    p.add_argument("--region", type=str, default=None, help="CSV regions, e.g. BaLangHuyen,Shared")
    p.add_argument("--origin", type=str, default=None, help="(Report mode) CSV origins, e.g. ClonedOptimized,GeneratedFromScratch")
    p.add_argument("--search", type=str, default=None, help="CSV substring terms matched against name/path/shader/tags")
    p.add_argument("--tag", type=str, default=None, help="CSV semantic role/tag terms")
    p.add_argument("--target-size", type=str, default=None, help="Target WxDxH in meters (rotation-aware ranking), e.g. 10x8x6")
    p.add_argument("--min-w", type=float, default=None)
    p.add_argument("--max-w", type=float, default=None)
    p.add_argument("--min-d", type=float, default=None)
    p.add_argument("--max-d", type=float, default=None)
    p.add_argument("--min-h", type=float, default=None)
    p.add_argument("--max-h", type=float, default=None)
    p.add_argument("--min-tris", type=int, default=None)
    p.add_argument("--max-tris", type=int, default=None)
    p.add_argument("--has-lod", choices=["true", "false"], default=None)
    p.add_argument("--needs-opt", action="store_true", help="Only assets missing LOD / having MeshCollider / non-instanced / off-pivot")
    p.add_argument("--delta-only", action="store_true", help="(Report mode) Print only Added/Modified/Removed delta")
    p.add_argument("--sort", choices=["match", "tris", "height", "width", "footprint", "name"], default=None)
    p.add_argument("--top", type=int, default=15, help="Max rows returned (default 15 to keep context tiny)")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=["table", "paths", "json"], default="table")
    p.add_argument("--self-test", action="store_true")
    return p


def self_test() -> None:
    sample_catalog = {
        "schemaVersion": 2,
        "activePipeline": "BIRP",
        "assets": [
            {
                "guid": "aaa1",
                "dependencyHash": "h1",
                "assetPath": "Assets/ArtResources/Environment/SM/1_Architecture/BaLangHuyen/Hall.fbx",
                "name": "Hall",
                "category": "Architecture",
                "regionTag": "BaLangHuyen",
                "width": 7.8,
                "depth": 10.2,
                "height": 6.1,
                "pivotMinY": -0.02,
                "lod0Triangles": 2400,
                "hasLodGroup": False,
                "hasMeshCollider": False,
                "allMaterialsInstanced": False,
                "shaders": ["Standard"],
                "semanticRole": "hall",
                "semanticTags": ["roof-green", "wood"],
            },
            {
                "guid": "bbb2",
                "dependencyHash": "h2",
                "assetPath": "Assets/ArtResources/Environment/SM/3_Nature/Shared/PeachTree.fbx",
                "name": "PeachTree",
                "category": "Nature",
                "regionTag": "Shared",
                "width": 4.2,
                "depth": 4.1,
                "height": 5.5,
                "pivotMinY": 0.0,
                "lod0Triangles": 950,
                "hasLodGroup": True,
                "lodTierCount": 3,
                "hasMeshCollider": False,
                "allMaterialsInstanced": True,
                "shaders": ["Standard"],
                "semanticRole": "tree",
                "semanticTags": ["peach", "blossom"],
            },
            {
                "guid": "ccc3",
                "dependencyHash": "h3",
                "assetPath": "Assets/ArtResources/Environment/SM/1_Architecture/LamAn/SmallGate.fbx",
                "name": "SmallGate",
                "category": "Architecture",
                "regionTag": "LamAn",
                "width": 3.2,
                "depth": 1.1,
                "height": 3.4,
                "pivotMinY": -0.5,
                "lod0Triangles": 520,
                "hasLodGroup": False,
                "hasMeshCollider": True,
                "allMaterialsInstanced": False,
                "shaders": ["Standard"],
                "semanticRole": "gate",
                "semanticTags": ["stone"],
            },
        ],
        "terrainLayers": [
            {"name": "TL_Grass", "assetPath": "Assets/Art/Terrain/TL_Grass.terrainlayer", "tileSizeX": 8, "tileSizeY": 8, "diffuseTexture": "Assets/Art/T_Grass.png"},
            {"name": "TL_Dirt", "assetPath": "Assets/Art/Terrain/TL_Dirt.terrainlayer", "tileSizeX": 6, "tileSizeY": 6, "diffuseTexture": "Assets/Art/T_Dirt.png"},
        ],
    }
    sample_report = {
        "projectName": "demo",
        "activePipeline": "URP",
        "allOriginalsIntact": True,
        "delta": {"previousReportUtc": "2026-01-01T00:00:00Z", "addedCount": 1, "modifiedCount": 0, "removedCount": 0, "added": ["Assets/_AI_Generated/A.prefab"], "modified": [], "removed": []},
        "items": [
            {"aiAssetPath": "Assets/_AI_Generated/Prefabs/Hero.prefab", "assetCategory": "Prefab", "originType": "GeneratedFromScratch", "lod0Triangles": 5400, "fileSizeBytes": 12000, "dimensionsOrRes": "10x8x7m"},
            {"aiAssetPath": "Assets/_AI_Generated/Materials/M.mat", "assetCategory": "Material", "originType": "ClonedOptimized", "lod0Triangles": 0, "fileSizeBytes": 2000, "shaderName": "Standard"},
        ],
    }

    parser = _build_parser()
    with tempfile.TemporaryDirectory(prefix="u3d-query-cat-") as tmp:
        cat_p = Path(tmp) / "catalog.json"
        rep_p = Path(tmp) / "report.json"
        cat_p.write_text(json.dumps(sample_catalog), encoding="utf-8")
        # Write report with UTF-8 BOM to verify BOM tolerance
        rep_p.write_text(json.dumps(sample_report), encoding="utf-8-sig")

        # 1. Rotation-invariant target-size match: 10x8x6 should rank Hall (7.8x10.2x6.1) #1 with tiny error!
        a1 = parser.parse_args([str(cat_p), "--category", "Architecture", "--target-size", "10x8x6", "--top", "5"])
        txt1, items1, tot1 = query_catalog(_load_json(cat_p), a1)
        assert tot1 == 2 and items1[0]["name"] == "Hall", txt1
        assert _size_match_score(items1[0], (10, 8, 6)) < 0.08 and _size_match_score(items1[1], (10, 8, 6)) > 0.8

        # 2. CSV paths output for RenderSpecificPathsJson
        a2 = parser.parse_args([str(cat_p), "--tag", "peach", "--format", "paths"])
        txt2, _, tot2 = query_catalog(_load_json(cat_p), a2)
        assert tot2 == 1 and txt2.endswith("PeachTree.fbx"), txt2

        # 3. --needs-opt should exclude clean PeachTree and include Hall & SmallGate
        a3 = parser.parse_args([str(cat_p), "--needs-opt", "--format", "json"])
        txt3, items3, tot3 = query_catalog(_load_json(cat_p), a3)
        assert tot3 == 2 and all(x["name"] != "PeachTree" for x in items3), txt3

        # 4. --terrain-layers search
        a4 = parser.parse_args([str(cat_p), "--terrain-layers", "--search", "grass"])
        txt4, _, tot4 = query_catalog(_load_json(cat_p), a4)
        assert tot4 == 1 and "TL_Grass" in txt4, txt4

        # 5. --summary mode
        a5 = parser.parse_args([str(cat_p), "--summary"])
        txt5, _, _ = query_catalog(_load_json(cat_p), a5)
        assert "Architecture/BaLangHuyen" in txt5, txt5

        # 6. Report mode + BOM safety + --delta-only
        a6 = parser.parse_args([str(rep_p), "--mode", "report", "--category", "Prefab"])
        txt6, items6, tot6 = query_report(_load_json(rep_p), a6)
        assert tot6 == 1 and items6[0]["lod0Triangles"] == 5400, txt6

        a7 = parser.parse_args([str(rep_p), "--mode", "report", "--delta-only"])
        txt7, _, _ = query_report(_load_json(rep_p), a7)
        assert "Assets/_AI_Generated/A.prefab" in txt7, txt7

    print("PASS query_asset_catalog self-test")


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if not args.input or not args.input.is_file():
        parser.error("Provide an existing catalog or AI report JSON path, or --self-test.")

    doc = _load_json(args.input)
    mode = args.mode
    if mode == "auto":
        mode = "report" if ("items" in doc and "assets" not in doc) else "catalog"

    if mode == "report":
        output, _, _ = query_report(doc, args)
    else:
        output, _, _ = query_catalog(doc, args)
    print(output)


if __name__ == "__main__":
    main()
