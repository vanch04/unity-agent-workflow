#!/usr/bin/env python3
"""
Token-Safe Offline Query CLI for Visual Reference Catalogs (`ref-catalog.json`).

Prevents LLM context overflow on large reference image libraries (400-5,000+ images):
  - Never read full `ref-catalog.json` or open dozens of raw images blindly.
  - Query by `style`, `category`, `roof`, `material`, `motif`, `quality`, or `--min-res` to pull
    only the Top-K matching visual anchors (optionally rendering a compact `--sheet-out` board so
    the agent inspects all Top-K refs in ONE image read!).

Usage:
    # Compact style x category summary
    python -B scripts/python/query_ref_catalog.py data/ref-catalog.json --summary

    # Pull Top-4 high-res Jiangnan village gates for Stage 2 turnaround anchoring
    python -B scripts/python/query_ref_catalog.py data/ref-catalog.json \
      --style wuxia_jiangnan_village --category gate_arch,wall_fence --min-res 400 --top 4

    # Render a single 2x2 visual board of the Top-4 matches
    python -B scripts/python/query_ref_catalog.py data/ref-catalog.json \
      --style wuxia_imperial_sect --category building_hero --min-res 1000 --top 4 \
      --root-dir data --sheet-out scratch/imperial_refs.png

    # Built-in self-test
    python -B scripts/python/query_ref_catalog.py --self-test
"""
import argparse
import json
import math
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _parse_csv(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    return [tok.strip().lower() for tok in raw.replace(";", ",").split(",") if tok.strip()]


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _render_result_board(items: List[Dict[str, Any]], root_dir: Path, out_png: Path, tile: int = 384) -> None:
    from PIL import Image, ImageDraw

    if not items:
        return
    cols = min(4, max(1, math.ceil(math.sqrt(len(items)))))
    rows = math.ceil(len(items) / cols)
    hdr_h = 24
    canvas = Image.new("RGB", (cols * tile, rows * tile), (128, 128, 128))
    draw = ImageDraw.Draw(canvas)
    for idx, it in enumerate(items):
        r, c = idx // cols, idx % cols
        x0, y0 = c * tile, r * tile
        p = root_dir / it["relPath"]
        if p.is_file():
            with Image.open(p) as im:
                rgba = im.convert("RGBA")
                bg = Image.new("RGBA", rgba.size, (128, 128, 128, 255))
                comp = Image.alpha_composite(bg, rgba).convert("RGB")
                comp.thumbnail((tile - 10, tile - hdr_h - 10), Image.Resampling.LANCZOS)
                canvas.paste(comp, (x0 + (tile - comp.width) // 2, y0 + hdr_h + (tile - hdr_h - comp.height) // 2))
        draw.rectangle([x0, y0, x0 + tile - 1, y0 + hdr_h - 1], fill=(24, 28, 34))
        draw.rectangle([x0, y0, x0 + tile - 1, y0 + tile - 1], outline=(70, 74, 82))
        lbl = f"[{it.get('id')}] {it.get('style','')}/{it.get('category','')} ({it.get('width')}x{it.get('height')})"
        draw.text((x0 + 5, y0 + 5), lbl[:54], fill=(245, 245, 245))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png, optimize=True)


def query_refs(doc: Dict[str, Any], args: argparse.Namespace) -> Tuple[str, List[Dict[str, Any]], int]:
    items = [it for it in (doc.get("items") or []) if not it.get("error")]
    if not args.include_duplicates:
        items = [it for it in items if "duplicateOf" not in it]

    if args.summary:
        by_style = Counter(it.get("style", "untagged") for it in items)
        by_cat = Counter(it.get("category", "untagged") for it in items)
        by_qual = Counter(it.get("quality", "?") for it in items)
        lines = [
            f"Ref Catalog Summary: {len(items)} unique images (total={doc.get('totalFiles', len(items))}, tagged={doc.get('taggedFiles', 0)})",
            f"Quality tiers: high={by_qual['high']}, medium={by_qual['medium']}, low={by_qual['low']}",
            "",
            "| Style | Count | Top Categories |",
            "| --- | ---: | --- |",
        ]
        for sty, cnt in by_style.most_common():
            cats = Counter(it.get("category", "other") for it in items if it.get("style", "untagged") == sty)
            cat_str = ", ".join(f"{k}:{v}" for k, v in cats.most_common(4))
            lines.append(f"| `{sty}` | {cnt} | {cat_str} |")
        lines.extend(["", "| Category | Count |", "| --- | ---: |"])
        for cat, cnt in by_cat.most_common():
            lines.append(f"| `{cat}` | {cnt} |")
        return "\n".join(lines), [], len(items)

    styles = _parse_csv(args.style)
    cats = _parse_csv(args.category)
    roofs = _parse_csv(args.roof)
    mats = _parse_csv(args.material)
    motifs = _parse_csv(args.motif)
    terms = _parse_csv(args.search)
    quals = _parse_csv(args.quality)

    hits: List[Tuple[int, Dict[str, Any]]] = []
    for it in items:
        if styles and str(it.get("style", "")).lower() not in styles:
            continue
        if cats and str(it.get("category", "")).lower() not in cats:
            continue
        if roofs and str(it.get("roof", "")).lower() not in roofs:
            continue
        if quals and str(it.get("quality", "")).lower() not in quals:
            continue
        max_dim = max(int(it.get("width", 0) or 0), int(it.get("height", 0) or 0))
        if args.min_res is not None and max_dim < args.min_res:
            continue
        if args.hero_only and not bool(it.get("usableAsHeroRef", False)):
            continue

        it_mats = [str(m).lower() for m in (it.get("materials") or [])]
        if mats and not any(any(q in m for m in it_mats) for q in mats):
            continue
        it_motifs = [str(m).lower() for m in (it.get("motifs") or [])]
        if motifs and not any(any(q in m for m in it_motifs) for q in motifs):
            continue

        if terms:
            hay = " ".join([
                str(it.get("id", "")),
                str(it.get("relPath", "")),
                str(it.get("style", "")),
                str(it.get("category", "")),
                str(it.get("roof", "")),
                " ".join(it_mats),
                " ".join(it_motifs),
                str(it.get("notes", "")),
            ]).lower()
            if not any(t in hay for t in terms):
                continue

        # Rank score: hero usability + resolution + keyword matches
        score = (2000 if it.get("usableAsHeroRef") else 0) + min(max_dim, 2500)
        hits.append((score, it))

    hits.sort(key=lambda pair: (-pair[0], str(pair[1].get("id", ""))))
    total = len(hits)
    sliced = [p[1] for p in hits[args.offset : args.offset + args.top]]

    if args.sheet_out and sliced:
        root_dir = args.root_dir.resolve() if args.root_dir else args.catalog.resolve().parent
        _render_result_board(sliced, root_dir, args.sheet_out.resolve())

    if args.format == "paths":
        return "\n".join(str(x.get("relPath", "")) for x in sliced), sliced, total
    if args.format == "json":
        compact = [
            {
                "id": x.get("id"),
                "relPath": x.get("relPath"),
                "style": x.get("style"),
                "category": x.get("category"),
                "roof": x.get("roof"),
                "res": f"{x.get('width')}x{x.get('height')}",
                "materials": x.get("materials", []),
                "motifs": x.get("motifs", []),
                "notes": x.get("notes", ""),
            }
            for x in sliced
        ]
        return json.dumps({"totalMatches": total, "returned": len(compact), "results": compact}, indent=2, ensure_ascii=False), sliced, total

    lines = [
        f"Matched {total} refs (showing {len(sliced)}, offset {args.offset}):",
        "| ID | Style | Category | Roof | Res | Materials | Rel Path | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for x in sliced:
        res = f"{x.get('width')}x{x.get('height')}"
        ms = ",".join((x.get("materials") or [])[:3]) or "-"
        notes = str(x.get("notes", ""))[:46]
        lines.append(
            f"| `{x.get('id')}` | `{x.get('style')}` | `{x.get('category')}` | `{x.get('roof','-')}` | {res} | {ms} | `{x.get('relPath')}` | {notes} |"
        )
    return "\n".join(lines), sliced, total


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("catalog", nargs="?", type=Path, help="Path to ref-catalog.json")
    p.add_argument("--summary", action="store_true")
    p.add_argument("--style", type=str, default=None, help="CSV style IDs")
    p.add_argument("--category", type=str, default=None, help="CSV category IDs")
    p.add_argument("--roof", type=str, default=None, help="CSV roof types")
    p.add_argument("--material", type=str, default=None, help="CSV material substrings")
    p.add_argument("--motif", type=str, default=None, help="CSV motif substrings")
    p.add_argument("--search", type=str, default=None, help="CSV free-text substrings")
    p.add_argument("--quality", type=str, default=None, help="CSV high,medium,low")
    p.add_argument("--min-res", type=int, default=None, help="Minimum longest edge in pixels")
    p.add_argument("--hero-only", action="store_true")
    p.add_argument("--include-duplicates", action="store_true")
    p.add_argument("--top", type=int, default=8)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=["table", "paths", "json"], default="table")
    p.add_argument("--root-dir", type=Path, default=None, help="Base folder for relative image paths when using --sheet-out")
    p.add_argument("--sheet-out", type=Path, default=None, help="Optional PNG visual board of Top-K matched refs")
    p.add_argument("--self-test", action="store_true")
    return p


def self_test() -> None:
    sample = {
        "schemaVersion": 1,
        "totalFiles": 3,
        "taggedFiles": 3,
        "items": [
            {"id": "R0001", "relPath": "a.png", "style": "wuxia_imperial_sect", "category": "building_hero", "roof": "xieshan", "width": 1600, "height": 1600, "quality": "high", "usableAsHeroRef": True, "materials": ["glazed_jade_tile", "red_lacquer"], "motifs": ["chiwen", "dougong"], "notes": "Grand jade hall"},
            {"id": "R0002", "relPath": "b.png", "style": "wuxia_jiangnan_village", "category": "wall_fence", "roof": "none", "width": 300, "height": 260, "quality": "low", "usableAsHeroRef": False, "materials": ["white_plaster", "grey_tile"], "motifs": ["coping"], "notes": "White wall"},
            {"id": "R0003", "relPath": "c.png", "style": "wuxia_frontier_desert", "category": "watchtower", "roof": "flat_battlement", "width": 1500, "height": 1500, "quality": "high", "usableAsHeroRef": True, "materials": ["rammed_earth"], "motifs": ["battlement"], "notes": "Desert tower"},
        ],
    }
    parser = _build_parser()
    with tempfile.TemporaryDirectory(prefix="u3d-query-ref-") as tmp:
        cat_p = Path(tmp) / "ref-catalog.json"
        cat_p.write_text(json.dumps(sample), encoding="utf-8")

        a1 = parser.parse_args([str(cat_p), "--summary"])
        t1, _, n1 = query_refs(_load_json(cat_p), a1)
        assert n1 == 3 and "wuxia_imperial_sect" in t1

        a2 = parser.parse_args([str(cat_p), "--style", "wuxia_imperial_sect", "--min-res", "1000", "--format", "json"])
        t2, rows2, n2 = query_refs(_load_json(cat_p), a2)
        assert n2 == 1 and rows2[0]["id"] == "R0001"

        a3 = parser.parse_args([str(cat_p), "--material", "rammed_earth", "--format", "paths"])
        t3, _, n3 = query_refs(_load_json(cat_p), a3)
        assert n3 == 1 and t3.strip() == "c.png"

    print("PASS query_ref_catalog self-test")


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if not args.catalog or not args.catalog.is_file():
        parser.error("Provide an existing ref-catalog.json path, or --self-test.")
    out, _, _ = query_refs(_load_json(args.catalog), args)
    print(out)


if __name__ == "__main__":
    main()
