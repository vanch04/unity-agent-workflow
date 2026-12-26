#!/usr/bin/env python3
"""
Incremental Visual Reference Catalog Indexer & Contact-Sheet Batch Packer ("Analyze Once, Index Forever").

Turns a large raw reference folder (e.g. 400-5,000+ architecture/prop/foliage images) into:
  1. Deduplicated, SHA256-fingerprinted `ref-catalog.json` (incremental: re-running skips already-tagged hashes!).
  2. Numbered 4x4 contact sheets (`sheet_001.png`...) for ONLY newly added/untagged unique images (~16x fewer Vision calls).
  3. Merged tagged catalog + tiny `< 4 KB` `ref-catalog-summary.json` + golden exemplars per style & category.

Dependencies: Pillow (PIL). Pure stdlib fallback for `merge` & `--self-test` still requires PIL for sheet rendering.

Usage:
    # Step 1: Scan folder incrementally & generate contact sheets for untagged unique images
    python -B scripts/python/index_ref_catalog.py scan data \
      --out data/ref-catalog.json --sheets-dir data/_sheets --cols 4 --rows 4 --tile 352

    # Step 2: Merge per-sheet Vision JSON tags into ref-catalog.json & emit ref-catalog-summary.json
    python -B scripts/python/index_ref_catalog.py merge data/ref-catalog.json \
      --tags-dir data/_tags --summary-out data/ref-catalog-summary.json

    # Self-test
    python -B scripts/python/index_ref_catalog.py --self-test
"""
import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tga"}
SKIP_DIR_PREFIXES = ("_", ".")

CANONICAL_STYLES = {
    "wuxia_imperial_sect",
    "wuxia_jiangnan_village",
    "wuxia_timber_town",
    "wuxia_frontier_desert",
    "wuxia_nomad_tribal",
    "wuxia_ruined_ancient",
    "other",
}

CANONICAL_CATEGORIES = {
    "building_hero",
    "building_house",
    "gate_arch",
    "roof_module",
    "watchtower",
    "wall_fence",
    "window_balcony",
    "corridor_pavilion",
    "ruined_prop",
    "other",
}


def _sha256_short(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()[:16]


def _quality_tier(w: int, h: int) -> str:
    m = max(w, h)
    if m >= 1000:
        return "high"
    if m >= 400:
        return "medium"
    return "low"


def _infer_folder_hint(rel_path: str) -> str:
    low = rel_path.lower()
    if "cổng" in low or "cong" in low or "gate" in low:
        return "gate_arch"
    if "mái" in low or "mai" in low or "roof" in low:
        return "roof_module"
    if "trạm gác" in low or "tram gac" in low or "tower" in low or "watch" in low:
        return "watchtower"
    if "tường" in low or "tuong" in low or "wall" in low or "fence" in low:
        return "wall_fence"
    if "cửa sổ" in low or "ban công" in low or "window" in low or "balcony" in low:
        return "window_balcony"
    return "building"


def _dominant_hex_and_alpha(im: Image.Image) -> Tuple[str, bool]:
    rgba = im.convert("RGBA")
    thumb = rgba.copy()
    thumb.thumbnail((48, 48))
    pixels = list(getattr(thumb, "get_flattened_data", thumb.getdata)())
    has_alpha = any(p[3] < 245 for p in pixels)
    opaque = [p for p in pixels if p[3] >= 128] or pixels
    r = int(round(sum(p[0] for p in opaque) / len(opaque)))
    g = int(round(sum(p[1] for p in opaque) / len(opaque)))
    b = int(round(sum(p[2] for p in opaque) / len(opaque)))
    return f"#{r:02x}{g:02x}{b:02x}", has_alpha


def _render_contact_sheet(
    items: List[Dict[str, Any]],
    root_dir: Path,
    out_png: Path,
    cols: int,
    rows: int,
    tile: int,
) -> None:
    hdr_h = 24
    canvas = Image.new("RGB", (cols * tile, rows * tile), (128, 128, 128))
    draw = ImageDraw.Draw(canvas)
    for idx, item in enumerate(items):
        r = idx // cols
        c = idx % cols
        x0 = c * tile
        y0 = r * tile
        img_path = root_dir / item["relPath"]
        try:
            with Image.open(img_path) as im:
                rgba = im.convert("RGBA")
                bg = Image.new("RGBA", rgba.size, (128, 128, 128, 255))
                comp = Image.alpha_composite(bg, rgba).convert("RGB")
                comp.thumbnail((tile - 10, tile - hdr_h - 10), Image.Resampling.LANCZOS)
                px = x0 + (tile - comp.width) // 2
                py = y0 + hdr_h + (tile - hdr_h - comp.height) // 2
                canvas.paste(comp, (px, py))
        except Exception as exc:
            draw.text((x0 + 8, y0 + hdr_h + 16), f"ERR: {exc}"[:32], fill=(255, 80, 80))

        draw.rectangle([x0, y0, x0 + tile - 1, y0 + hdr_h - 1], fill=(24, 28, 34))
        draw.rectangle([x0, y0, x0 + tile - 1, y0 + tile - 1], outline=(70, 74, 82))
        fname = Path(item["relPath"]).name
        label = f"[{item['id']}] {fname[:22]} ({item['width']}x{item['height']})"
        draw.text((x0 + 5, y0 + 5), label, fill=(245, 245, 245))

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png, optimize=True)


def cmd_scan(args: argparse.Namespace) -> Dict[str, Any]:
    root_dir = args.root_dir.resolve()
    if not root_dir.is_dir():
        raise FileNotFoundError(f"Reference folder not found: {root_dir}")

    out_catalog = args.out.resolve()
    sheets_dir = args.sheets_dir.resolve()

    existing_by_hash: Dict[str, Dict[str, Any]] = {}
    if out_catalog.is_file():
        prev = json.loads(out_catalog.read_text(encoding="utf-8-sig"))
        for it in prev.get("items", []):
            h = it.get("sha256")
            if h and it.get("visionTagged") and h not in existing_by_hash:
                existing_by_hash[h] = it

    discovered: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(SKIP_DIR_PREFIXES))
        for fn in sorted(filenames):
            if fn.startswith("."):
                continue
            p = Path(dirpath) / fn
            if p.suffix.lower() in IMAGE_EXTS:
                discovered.append(p)

    seen_hash_to_id: Dict[str, str] = {}
    items: List[Dict[str, Any]] = []
    untagged_unique: List[Dict[str, Any]] = []
    dup_count = 0
    reused_count = 0

    for idx, p in enumerate(discovered, 1):
        rel = p.relative_to(root_dir).as_posix()
        sha = _sha256_short(p)
        rid = f"R{idx:04d}"

        try:
            with Image.open(p) as im:
                w, h = im.size
                dom_hex, has_alpha = _dominant_hex_and_alpha(im)
        except Exception as exc:
            items.append({
                "id": rid,
                "relPath": rel,
                "sha256": sha,
                "error": str(exc),
                "visionTagged": False,
            })
            continue

        entry: Dict[str, Any] = {
            "id": rid,
            "relPath": rel,
            "folder": Path(rel).parent.as_posix() if "/" in rel else ".",
            "folderHint": _infer_folder_hint(rel),
            "sha256": sha,
            "width": w,
            "height": h,
            "aspect": round(w / max(1, h), 3),
            "hasAlpha": has_alpha,
            "dominantHex": dom_hex,
            "quality": _quality_tier(w, h),
            "fileSizeBytes": p.stat().st_size,
            "visionTagged": False,
        }

        if sha in seen_hash_to_id:
            entry["duplicateOf"] = seen_hash_to_id[sha]
            dup_count += 1
        else:
            seen_hash_to_id[sha] = rid

        if sha in existing_by_hash:
            prev_it = existing_by_hash[sha]
            for k in ("category", "style", "roof", "materials", "motifs", "notes", "usableAsHeroRef", "visionTagged"):
                if k in prev_it:
                    entry[k] = prev_it[k]
            reused_count += 1
        elif "duplicateOf" not in entry:
            untagged_unique.append(entry)

        items.append(entry)

    per_sheet = max(1, args.cols * args.rows)
    sheets_manifest: List[Dict[str, Any]] = []
    if untagged_unique:
        sheets_dir.mkdir(parents=True, exist_ok=True)
        for old in sheets_dir.glob("sheet_*.png"):
            old.unlink()
        for s_idx in range(0, len(untagged_unique), per_sheet):
            chunk = untagged_unique[s_idx : s_idx + per_sheet]
            sheet_num = (s_idx // per_sheet) + 1
            sheet_png = sheets_dir / f"sheet_{sheet_num:03d}.png"
            _render_contact_sheet(chunk, root_dir, sheet_png, args.cols, args.rows, args.tile)
            sheets_manifest.append({
                "sheetIndex": sheet_num,
                "sheetPath": sheet_png.as_posix(),
                "count": len(chunk),
                "ids": [c["id"] for c in chunk],
                "items": [
                    {
                        "id": c["id"],
                        "relPath": c["relPath"],
                        "folderHint": c["folderHint"],
                        "res": f"{c['width']}x{c['height']}",
                        "quality": c["quality"],
                    }
                    for c in chunk
                ],
            })

    catalog = {
        "schemaVersion": 1,
        "generatedUtc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rootDirName": root_dir.name,
        "totalFiles": len(items),
        "uniqueImages": len(seen_hash_to_id),
        "duplicatesSkipped": dup_count,
        "reusedTagged": reused_count,
        "pendingVisionTag": len(untagged_unique),
        "sheetsGenerated": len(sheets_manifest),
        "items": items,
    }
    out_catalog.parent.mkdir(parents=True, exist_ok=True)
    out_catalog.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")

    manifest_path = sheets_dir / "sheets-manifest.json"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps({"totalSheets": len(sheets_manifest), "sheets": sheets_manifest}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    result = {
        "catalogPath": out_catalog.as_posix(),
        "manifestPath": manifest_path.as_posix(),
        "totalFiles": len(items),
        "uniqueImages": len(seen_hash_to_id),
        "duplicatesSkipped": dup_count,
        "reusedTagged": reused_count,
        "pendingVisionTag": len(untagged_unique),
        "sheetsGenerated": len(sheets_manifest),
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


def _normalize_tag_list(val: Any) -> List[str]:
    if not val:
        return []
    if isinstance(val, str):
        val = [v.strip() for v in val.split(",")]
    out = []
    for x in val:
        tok = str(x).strip().lower().replace(" ", "_")
        if tok and tok not in out:
            out.append(tok)
    return out


def cmd_merge(args: argparse.Namespace) -> Dict[str, Any]:
    catalog_path = args.catalog.resolve()
    doc = json.loads(catalog_path.read_text(encoding="utf-8-sig"))
    items: List[Dict[str, Any]] = doc.get("items", [])

    tags_by_id: Dict[str, Dict[str, Any]] = {}
    tags_dir = args.tags_dir.resolve()
    tag_files = sorted(tags_dir.glob("*.json")) if tags_dir.is_dir() else [tags_dir]
    for tf in tag_files:
        raw = json.loads(tf.read_text(encoding="utf-8-sig"))
        rows = raw if isinstance(raw, list) else (raw.get("items") or raw.get("tags") or [])
        for row in rows:
            rid = str(row.get("id", "")).strip()
            if rid:
                tags_by_id[rid] = row

    # Apply direct Vision tags and collect by sha256 so exact duplicates inherit cleanly
    tagged_by_hash: Dict[str, Dict[str, Any]] = {}
    for it in items:
        rid = it.get("id")
        if rid in tags_by_id:
            t = tags_by_id[rid]
            cat = str(t.get("category", it.get("folderHint", "other"))).strip().lower()
            sty = str(t.get("style", "other")).strip().lower()
            roof = str(t.get("roof", "none")).strip().lower()
            it["category"] = cat if cat in CANONICAL_CATEGORIES else "other"
            it["style"] = sty if sty in CANONICAL_STYLES else "other"
            it["roof"] = roof
            it["materials"] = _normalize_tag_list(t.get("materials"))
            it["motifs"] = _normalize_tag_list(t.get("motifs"))
            it["notes"] = str(t.get("notes", "")).strip()[:160]
            it["usableAsHeroRef"] = bool(t.get("usableAsHeroRef", it.get("quality") == "high"))
            it["visionTagged"] = True
        if it.get("visionTagged") and it.get("sha256"):
            tagged_by_hash[it["sha256"]] = it

    # Propagate tags to exact duplicates
    for it in items:
        if not it.get("visionTagged") and it.get("sha256") in tagged_by_hash:
            src = tagged_by_hash[it["sha256"]]
            for k in ("category", "style", "roof", "materials", "motifs", "notes", "usableAsHeroRef", "visionTagged"):
                if k in src:
                    it[k] = src[k]

    tagged_count = sum(1 for it in items if it.get("visionTagged"))
    missing_ids = [it["id"] for it in items if not it.get("visionTagged") and not it.get("error")]

    by_style = Counter()
    by_cat = Counter()
    by_style_cat: Dict[str, Counter] = defaultdict(Counter)
    by_roof = Counter()
    mat_by_style: Dict[str, Counter] = defaultdict(Counter)
    motif_by_style: Dict[str, Counter] = defaultdict(Counter)
    exemplars_by_style: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for it in items:
        if not it.get("visionTagged") or "duplicateOf" in it:
            continue
        sty = it.get("style", "other")
        cat = it.get("category", "other")
        roof = it.get("roof", "none")
        by_style[sty] += 1
        by_cat[cat] += 1
        by_style_cat[sty][cat] += 1
        if roof and roof != "none":
            by_roof[roof] += 1
        for m in it.get("materials", []):
            mat_by_style[sty][m] += 1
        for mf in it.get("motifs", []):
            motif_by_style[sty][mf] += 1
        exemplars_by_style[sty].append(it)

    golden_exemplars: Dict[str, List[Dict[str, Any]]] = {}
    for sty, group in exemplars_by_style.items():
        # Prefer high-res hero/building/gate/watchtower exemplars with distinct categories
        ranked = sorted(
            group,
            key=lambda x: (
                0 if x.get("usableAsHeroRef") else 1,
                0 if x.get("quality") == "high" else (1 if x.get("quality") == "medium" else 2),
                -max(int(x.get("width", 0)), int(x.get("height", 0))),
            ),
        )
        picked = []
        seen_cats = Counter()
        for cand in ranked:
            c = cand.get("category", "other")
            if seen_cats[c] >= 2 and len(picked) >= 4:
                continue
            picked.append({
                "id": cand["id"],
                "relPath": cand["relPath"],
                "category": c,
                "roof": cand.get("roof", "none"),
                "res": f"{cand.get('width')}x{cand.get('height')}",
                "notes": cand.get("notes", ""),
            })
            seen_cats[c] += 1
            if len(picked) >= 8:
                break
        golden_exemplars[sty] = picked

    summary = {
        "schemaVersion": 1,
        "updatedUtc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "totalFiles": len(items),
        "uniqueImages": int(doc.get("uniqueImages", len(items))),
        "taggedFiles": tagged_count,
        "missingUniqueCount": len(missing_ids),
        "byStyle": dict(by_style.most_common()),
        "byCategory": dict(by_cat.most_common()),
        "byRoof": dict(by_roof.most_common()),
        "styleProfiles": {
            sty: {
                "count": cnt,
                "categories": dict(by_style_cat[sty].most_common()),
                "topMaterials": [k for k, _ in mat_by_style[sty].most_common(8)],
                "topMotifs": [k for k, _ in motif_by_style[sty].most_common(8)],
                "goldenExemplars": golden_exemplars.get(sty, [])[:5],
            }
            for sty, cnt in by_style.most_common()
        },
    }

    doc["updatedUtc"] = summary["updatedUtc"]
    doc["taggedFiles"] = tagged_count
    doc["pendingVisionTag"] = len(missing_ids)
    doc["summary"] = summary
    catalog_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.summary_out:
        sp = args.summary_out.resolve()
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    result = {
        "catalogPath": catalog_path.as_posix(),
        "taggedFiles": tagged_count,
        "totalFiles": len(items),
        "missingIds": missing_ids[:20],
        "missingCount": len(missing_ids),
        "byStyle": summary["byStyle"],
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="u3d-ref-idx-") as tmp:
        root = Path(tmp) / "data"
        (root / "KT_nhà" / "Cổng").mkdir(parents=True)
        (root / "KT_nhà" / "Tường").mkdir(parents=True)

        img1 = Image.new("RGBA", (1200, 1200), (60, 110, 90, 255))
        img2 = Image.new("RGBA", (240, 240), (210, 205, 195, 255))
        p1 = root / "KT_nhà" / "Cổng" / "g_1.png"
        p1_dup = root / "KT_nhà" / "Cổng" / "g_1_copy.png"
        p2 = root / "KT_nhà" / "Tường" / "w_1.png"
        img1.save(p1)
        img1.save(p1_dup)
        img2.save(p2)

        cat_p = Path(tmp) / "ref-catalog.json"
        sheets_p = Path(tmp) / "_sheets"
        tags_p = Path(tmp) / "_tags"
        sum_p = Path(tmp) / "ref-catalog-summary.json"
        tags_p.mkdir()

        # 1. Scan + dedupe + contact sheet generation
        r1 = cmd_scan(argparse.Namespace(root_dir=root, out=cat_p, sheets_dir=sheets_p, cols=2, rows=2, tile=128))
        assert r1["totalFiles"] == 3 and r1["uniqueImages"] == 2 and r1["duplicatesSkipped"] == 1
        assert r1["pendingVisionTag"] == 2 and r1["sheetsGenerated"] == 1
        assert (sheets_p / "sheet_001.png").is_file()

        # 2. Merge Vision tags (duplicates inherit automatically!)
        doc = json.loads(cat_p.read_text(encoding="utf-8"))
        uniques = [it for it in doc["items"] if "duplicateOf" not in it]
        batch = [
            {"id": uniques[0]["id"], "category": "gate_arch", "style": "wuxia_imperial_sect", "roof": "xieshan", "materials": ["jade_tile", "stone"], "motifs": ["chiwen"], "notes": "Imperial stone gate"},
            {"id": uniques[1]["id"], "category": "wall_fence", "style": "wuxia_jiangnan_village", "roof": "none", "materials": ["white_plaster", "grey_tile"], "motifs": ["coping"], "notes": "Jiangnan white wall"},
        ]
        (tags_p / "batch_001.json").write_text(json.dumps(batch), encoding="utf-8")
        r2 = cmd_merge(argparse.Namespace(catalog=cat_p, tags_dir=tags_p, summary_out=sum_p))
        assert r2["taggedFiles"] == 3 and r2["missingCount"] == 0
        assert sum_p.is_file()

        # 3. Incremental re-scan must report 0 pendingVisionTag & reuse all hashes!
        r3 = cmd_scan(argparse.Namespace(root_dir=root, out=cat_p, sheets_dir=sheets_p, cols=2, rows=2, tile=128))
        assert r3["pendingVisionTag"] == 0 and r3["reusedTagged"] == 3 and r3["sheetsGenerated"] == 0

    print("PASS index_ref_catalog self-test")


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    ps = sub.add_parser("scan", help="Incrementally scan image folder & emit contact sheets for untagged images")
    ps.add_argument("root_dir", type=Path)
    ps.add_argument("--out", type=Path, required=True)
    ps.add_argument("--sheets-dir", type=Path, required=True)
    ps.add_argument("--cols", type=int, default=4)
    ps.add_argument("--rows", type=int, default=4)
    ps.add_argument("--tile", type=int, default=352)

    pm = sub.add_parser("merge", help="Merge Vision tag JSON batch files into ref-catalog.json")
    pm.add_argument("catalog", type=Path)
    pm.add_argument("--tags-dir", type=Path, required=True)
    pm.add_argument("--summary-out", type=Path, default=None)
    return p


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.cmd == "scan":
        cmd_scan(args)
    elif args.cmd == "merge":
        cmd_merge(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
