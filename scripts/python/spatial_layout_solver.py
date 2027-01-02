#!/usr/bin/env python3
"""
Spatial Architecture Constraint Solver & Micro-Layout Auditor (Gate 2.5).

Bridges raw pixel-measured reference anchors (rectify_ground_plane.py) and
Graybox/Final level assembly by regularizing micro-jitter according to classical
architectural & game level-design laws while enforcing a strict drift guardrail
against the visual reference.

Capabilities:
  --analyze       Auto-detect near-symmetric pairs, shared axes & colinear chains
  --solve         Apply declarative architectural constraints from spatial-constraints.json
  --audit         Check overlaps, front-entry clearance, wall corner gaps, hierarchy & iso occlusion
  --out-audit-png Render a crisp top-down spatial blueprint highlighting axes, mirrors & defects
  --self-test     Run deterministic built-in verification suite

Usage:
  python -B scripts/python/spatial_layout_solver.py --catalog placement-catalog.json --analyze
  python -B scripts/python/spatial_layout_solver.py --catalog raw.json --constraints rules.json \
      --calib calib.json --out-catalog solved.json --out-report audit.json --out-audit-png audit.png
  python -B scripts/python/spatial_layout_solver.py --self-test
"""
import argparse
import copy
import json
import math
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None
    ImageDraw = None


# ---------------------------------------------------------------------------
# Entity Indexing & Geometry Helpers
# ---------------------------------------------------------------------------

RECT_COLLECTIONS = ("plazas", "ponds", "buildings", "stairs", "bridges", "docks")


def world_half_extents(ent: Dict[str, Any]) -> Tuple[float, float]:
    """Returns axis-aligned XZ half extents accounting for 90/-90 yaw rotation."""
    w = float(ent.get("width", ent.get("cols", 2) * 2.6))
    d = float(ent.get("depth", ent.get("length", ent.get("rows", 2) * 2.0)))
    yaw = float(ent.get("yawDeg", 0.0))
    rad = math.radians(yaw)
    c, s = abs(math.cos(rad)), abs(math.sin(rad))
    hx = 0.5 * (w * c + d * s)
    hz = 0.5 * (w * s + d * c)
    return hx, hz


def entity_bounds(ent: Dict[str, Any]) -> Tuple[float, float, float, float]:
    """Returns (minX, maxX, minZ, maxZ)."""
    cx, cz = float(ent["x"]), float(ent["z"])
    hx, hz = world_half_extents(ent)
    return cx - hx, cx + hx, cz - hz, cz + hz


def entity_front_dir(ent: Dict[str, Any], canonical_front: str = "-Z") -> Tuple[float, float]:
    """Returns world XZ unit vector pointing out of the entity's front facade (Unity LH)."""
    yaw = math.radians(float(ent.get("yawDeg", 0.0)))
    # Unity LH Euler(0, yaw, 0): local (0,0,1) -> (sin(yaw), cos(yaw)), local (0,0,-1) -> (-sin(yaw), -cos(yaw))
    sign = -1.0 if canonical_front.strip().upper() == "-Z" else 1.0
    return sign * math.sin(yaw), sign * math.cos(yaw)


def build_index(catalog: Dict[str, Any]) -> Dict[str, Tuple[str, Dict[str, Any]]]:
    idx: Dict[str, Tuple[str, Dict[str, Any]]] = {}
    for col in RECT_COLLECTIONS + ("walls", "props", "heroTrees"):
        for item in catalog.get(col, []) or []:
            eid = item.get("id")
            if eid:
                idx[eid] = (col, item)
    return idx


def get_edge(ent: Dict[str, Any], edge: str) -> float:
    minx, maxx, minz, maxz = entity_bounds(ent)
    if edge == "minX":
        return minx
    if edge == "maxX":
        return maxx
    if edge == "minZ":
        return minz
    if edge == "maxZ":
        return maxz
    if edge == "centerX":
        return float(ent["x"])
    if edge == "centerZ":
        return float(ent["z"])
    raise ValueError(f"Unsupported edge '{edge}'")


def set_edge(ent: Dict[str, Any], edge: str, val: float) -> None:
    hx, hz = world_half_extents(ent)
    if edge == "minX":
        ent["x"] = round(val + hx, 3)
    elif edge == "maxX":
        ent["x"] = round(val - hx, 3)
    elif edge == "minZ":
        ent["z"] = round(val + hz, 3)
    elif edge == "maxZ":
        ent["z"] = round(val - hz, 3)
    elif edge == "centerX":
        ent["x"] = round(val, 3)
    elif edge == "centerZ":
        ent["z"] = round(val, 3)
    else:
        raise ValueError(f"Unsupported edge '{edge}'")


def box_overlap_2d(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> Tuple[float, float]:
    ox = min(a[1], b[1]) - max(a[0], b[0])
    oz = min(a[3], b[3]) - max(a[2], b[2])
    return max(0.0, ox), max(0.0, oz)


def seg_dist_to_box(ax: float, az: float, bx: float, bz: float, box: Tuple[float, float, float, float]) -> float:
    """Samples 9 points along segment AB to measure distance to an axis-aligned box."""
    best = 1e9
    for i in range(9):
        t = i / 8.0
        px = ax + (bx - ax) * t
        pz = az + (bz - az) * t
        dx = max(box[0] - px, 0.0, px - box[1])
        dz = max(box[2] - pz, 0.0, pz - box[3])
        d = math.hypot(dx, dz)
        if d < best:
            best = d
    return best


def same_elevation_tier(a: Dict[str, Any], b: Dict[str, Any], tol: float = 2.0) -> bool:
    return abs(float(a.get("yOffset", 0.0)) - float(b.get("yOffset", 0.0))) <= tol


def calib_relief_shift_xz(
    calib_doc: Optional[Dict[str, Any]],
    catalog: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[float, float]]:
    """Returns signed (dx/dy, dz/dy) shift per +1m elevation from calibration.json (or legacy catalog)."""
    if calib_doc:
        if "reliefShiftXZPerMeter" in calib_doc and len(calib_doc["reliefShiftXZPerMeter"]) == 2:
            return float(calib_doc["reliefShiftXZPerMeter"][0]), float(calib_doc["reliefShiftXZPerMeter"][1])
        if "azimuthDeg" in calib_doc and "elevationDeg" in calib_doc:
            az = math.radians(float(calib_doc["azimuthDeg"]))
            el = math.radians(float(calib_doc["elevationDeg"]))
            cot_el = 1.0 / max(1e-4, math.tan(el))
            return cot_el * math.sin(az), -cot_el * math.cos(az)
    if catalog and "reliefShiftPerMeter" in catalog:
        s = float(catalog["reliefShiftPerMeter"])
        return s, -s
    return None


def _implied_dy_for_axis_split(
    delta_val: float,
    axis: str,
    calib_doc: Optional[Dict[str, Any]],
    catalog: Optional[Dict[str, Any]] = None,
) -> Optional[float]:
    shift = calib_relief_shift_xz(calib_doc, catalog)
    if shift is None:
        return None
    s_axis = shift[0] if axis.lower() == "x" else shift[1]
    if abs(s_axis) < 1e-4:
        return None
    return round(-delta_val / s_axis, 2)


# ---------------------------------------------------------------------------
# 1. AUTO-ANALYZE (DETECT ARCHITECTURAL CANDIDATES IN RAW ANCHORS)
# ---------------------------------------------------------------------------

def analyze_catalog(
    catalog: Dict[str, Any],
    tol_axis: float = 2.2,
    tol_mirror: float = 2.8,
    calib_doc: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Scans a raw catalog to suggest primary axes, bilateral mirror pairs, and colinear rows."""
    rects: List[Tuple[str, Dict[str, Any]]] = []
    for col in ("plazas", "buildings", "ponds"):
        for item in catalog.get(col, []) or []:
            rects.append((col, item))

    # Candidate axes from plazas and large buildings
    candidate_x: List[Tuple[str, float]] = []
    candidate_z: List[Tuple[str, float]] = []
    for col, it in rects:
        if col == "plazas" or float(it.get("width", 0)) >= 9.0:
            candidate_x.append((it["id"], float(it["x"])))
            candidate_z.append((it["id"], float(it["z"])))

    axis_groups: List[Dict[str, Any]] = []
    seen_axes = set()
    for axis_name, cands in (("x", candidate_x), ("z", candidate_z)):
        for anchor_id, val in cands:
            key = (axis_name, round(val / 2.0))
            if key in seen_axes:
                continue
            members = []
            for col, it in rects:
                if abs(float(it[axis_name]) - val) <= tol_axis:
                    members.append({"id": it["id"], "collection": col, "delta": round(float(it[axis_name]) - val, 3)})
            if len(members) >= 3:
                seen_axes.add(key)
                axis_groups.append({
                    "axis": axis_name,
                    "suggestedValue": round(val, 3),
                    "anchorHint": anchor_id,
                    "members": members,
                })

    # Detect bilateral mirror pairs across top candidate X axes
    mirror_candidates: List[Dict[str, Any]] = []
    seen_pairs = set()
    for ag in axis_groups:
        if ag["axis"] != "x":
            continue
        ax = ag["suggestedValue"]
        for col in ("buildings", "ponds", "plazas"):
            items = catalog.get(col, []) or []
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    a, b = items[i], items[j]
                    if not same_elevation_tier(a, b, 1.5):
                        continue
                    da = float(a["x"]) - ax
                    db = float(b["x"]) - ax
                    if da * db >= -4.0:  # must sit on opposite sides of axis
                        continue
                    mirror_err = abs((float(a["x"]) + float(b["x"])) * 0.5 - ax)
                    cross_err = abs(float(a["z"]) - float(b["z"]))
                    if mirror_err <= tol_mirror and cross_err <= tol_mirror:
                        pair_key = tuple(sorted((a["id"], b["id"])))
                        if pair_key not in seen_pairs:
                            seen_pairs.add(pair_key)
                            left, right = (a, b) if float(a["x"]) < float(b["x"]) else (b, a)
                            mirror_candidates.append({
                                "collection": col,
                                "axis": "x",
                                "axisValue": ax,
                                "leftId": left["id"],
                                "rightId": right["id"],
                                "mirrorErrorMeters": round(mirror_err, 3),
                                "crossAlignErrorMeters": round(cross_err, 3),
                            })

    # Detect near-colinear parallel axis groups (classic elevation-parallax split warning)
    suspect_split_axes: List[Dict[str, Any]] = []
    for i in range(len(axis_groups)):
        for j in range(i + 1, len(axis_groups)):
            a1, a2 = axis_groups[i], axis_groups[j]
            if a1["axis"] != a2["axis"]:
                continue
            dv = float(a2["suggestedValue"]) - float(a1["suggestedValue"])
            if 0.8 <= abs(dv) <= 8.0:
                entry: Dict[str, Any] = {
                    "axis": a1["axis"],
                    "axisA": a1["anchorHint"],
                    "valueA": a1["suggestedValue"],
                    "axisB": a2["anchorHint"],
                    "valueB": a2["suggestedValue"],
                    "offsetMeters": round(abs(dv), 3),
                }
                idy = _implied_dy_for_axis_split(dv, a1["axis"], calib_doc, catalog)
                if idy is not None:
                    entry["impliedDeltaY"] = idy
                suspect_split_axes.append(entry)

    return {
        "suggestedAxes": axis_groups,
        "suggestedMirrorPairs": mirror_candidates,
        "suspectSplitAxes": suspect_split_axes,
        "summary": {
            "axesFound": len(axis_groups),
            "mirrorPairsFound": len(mirror_candidates),
            "suspectSplitAxesFound": len(suspect_split_axes),
        },
    }


# ---------------------------------------------------------------------------
# 2. CONSTRAINT SOLVER (REGULARIZE CATALOG WITH DRIFT GUARDRAIL)
# ---------------------------------------------------------------------------

def solve_constraints(
    raw_catalog: Dict[str, Any],
    constraints_doc: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    solved = copy.deepcopy(raw_catalog)
    orig_idx = build_index(raw_catalog)
    idx = build_index(solved)

    applied: List[Dict[str, Any]] = []
    warnings: List[str] = []

    def require_ent(eid: str) -> Optional[Dict[str, Any]]:
        if eid not in idx:
            warnings.append(f"Constraint target '{eid}' not found in catalog.")
            return None
        return idx[eid][1]

    # Lookup map for named primaryAxes
    axis_map: Dict[str, Tuple[str, float]] = {}
    for pa in constraints_doc.get("primaryAxes", []) or []:
        axis_map[pa["id"]] = (pa["axis"], float(pa["value"]))

    def resolve_axis(rule: Dict[str, Any]) -> Tuple[str, float]:
        if "axisId" in rule and rule["axisId"] in axis_map:
            return axis_map[rule["axisId"]]
        axis = rule.get("axis", "x")
        if "axisValue" in rule:
            return axis, float(rule["axisValue"])
        if "value" in rule:
            return axis, float(rule["value"])
        if "axisFromId" in rule and rule["axisFromId"] in idx:
            return axis, float(idx[rule["axisFromId"]][1][axis])
        raise ValueError(f"Cannot resolve axis value for rule: {rule}")

    for rule in constraints_doc.get("constraints", []) or []:
        rtype = rule.get("type", "").upper()

        if rtype == "AXIS_ALIGN":
            axis, val = resolve_axis(rule)
            moved = []
            for tid in rule.get("targets", []):
                ent = require_ent(tid)
                if ent is None:
                    continue
                old = float(ent[axis])
                ent[axis] = round(val, 3)
                moved.append({"id": tid, "before": old, "after": ent[axis]})
            applied.append({"type": rtype, "axis": axis, "value": val, "moved": moved})

        elif rtype == "MIRROR_PAIR":
            axis, ax_val = resolve_axis(rule)
            cross = "z" if axis == "x" else "x"
            a = require_ent(rule["leftId"])
            b = require_ent(rule["rightId"])
            if a is None or b is None:
                continue
            # Preserve average offset distance from symmetry axis
            off = float(rule.get("offset", (abs(float(a[axis]) - ax_val) + abs(float(b[axis]) - ax_val)) * 0.5))
            a[axis] = round(ax_val - off, 3)
            b[axis] = round(ax_val + off, 3)
            if rule.get("syncCrossCoord", True):
                avg_c = float(rule.get("crossValue", (float(a[cross]) + float(b[cross])) * 0.5))
                a[cross] = round(avg_c, 3)
                b[cross] = round(avg_c, 3)
            if rule.get("syncSize", True):
                for dim in ("width", "depth", "height"):
                    if dim in a and dim in b:
                        avg_d = round((float(a[dim]) + float(b[dim])) * 0.5, 3)
                        a[dim] = avg_d
                        b[dim] = avg_d
            applied.append({
                "type": rtype,
                "leftId": rule["leftId"],
                "rightId": rule["rightId"],
                "axis": axis,
                "axisValue": ax_val,
                "offset": round(off, 3),
            })

        elif rtype == "EQUAL_MARGIN_FLANK":
            axis = rule.get("axis", "x")
            cross = "z" if axis == "x" else "x"
            center = require_ent(rule["centerId"])
            left = require_ent(rule["leftId"])
            right = require_ent(rule["rightId"])
            if center is None or left is None or right is None:
                continue
            cmin, cmax = (get_edge(center, "minX"), get_edge(center, "maxX")) if axis == "x" else (get_edge(center, "minZ"), get_edge(center, "maxZ"))
            l_hx, l_hz = world_half_extents(left)
            r_hx, r_hz = world_half_extents(right)
            l_half = l_hx if axis == "x" else l_hz
            r_half = r_hx if axis == "x" else r_hz
            if "gap" in rule:
                gap = float(rule["gap"])
            else:
                g_l = cmin - (float(left[axis]) + l_half)
                g_r = (float(right[axis]) - r_half) - cmax
                gap = max(0.0, (g_l + g_r) * 0.5)
            left[axis] = round(cmin - gap - l_half, 3)
            right[axis] = round(cmax + gap + r_half, 3)
            if rule.get("syncCrossCoord", False):
                avg_c = round((float(left[cross]) + float(right[cross])) * 0.5, 3)
                left[cross] = avg_c
                right[cross] = avg_c
            applied.append({"type": rtype, "centerId": rule["centerId"], "leftId": rule["leftId"], "rightId": rule["rightId"], "gap": round(gap, 3)})

        elif rtype == "CENTER_BETWEEN":
            axis = rule.get("axis", "x")
            ent = require_ent(rule["targetId"])
            a = require_ent(rule["aId"])
            b = require_ent(rule["bId"])
            if ent is None or a is None or b is None:
                continue
            ent[axis] = round((float(a[axis]) + float(b[axis])) * 0.5, 3)
            applied.append({"type": rtype, "targetId": rule["targetId"], "axis": axis, "value": ent[axis]})

        elif rtype == "COLINEAR_EDGE":
            anchor = require_ent(rule["anchorId"])
            target = require_ent(rule["targetId"])
            if anchor is None or target is None:
                continue
            ref_val = get_edge(anchor, rule["anchorEdge"])
            gap = float(rule.get("gap", 0.0))
            t_edge = rule["targetEdge"]
            # Positive gap moves target away from anchor along its edge direction
            if t_edge in ("minX", "minZ"):
                set_edge(target, t_edge, ref_val + gap)
            elif t_edge in ("maxX", "maxZ"):
                set_edge(target, t_edge, ref_val - gap)
            else:
                set_edge(target, t_edge, ref_val + gap)
            applied.append({"type": rtype, "anchorId": rule["anchorId"], "targetId": rule["targetId"], "targetEdge": t_edge})

        elif rtype == "FLUSH_STAIR":
            stair = require_ent(rule["stairId"])
            anchor = require_ent(rule["anchorId"])
            if stair is None or anchor is None:
                continue
            edge = rule["anchorEdge"]
            overlap = float(rule.get("overlap", 0.15))
            if edge == "minZ":
                set_edge(stair, "maxZ", get_edge(anchor, "minZ") + overlap)
                stair["x"] = round(float(anchor["x"]), 3)
            elif edge == "maxZ":
                set_edge(stair, "minZ", get_edge(anchor, "maxZ") - overlap)
                stair["x"] = round(float(anchor["x"]), 3)
            elif edge == "minX":
                set_edge(stair, "maxX", get_edge(anchor, "minX") + overlap)
                stair["z"] = round(float(anchor["z"]), 3)
            elif edge == "maxX":
                set_edge(stair, "minX", get_edge(anchor, "maxX") - overlap)
                stair["z"] = round(float(anchor["z"]), 3)
            if "maxWidthFromId" in rule and rule["maxWidthFromId"] in idx:
                ref_p = idx[rule["maxWidthFromId"]][1]
                max_w = float(ref_p.get("width", 99.0)) if edge in ("minZ", "maxZ") else float(ref_p.get("depth", 99.0))
                if float(stair["width"]) > max_w - 0.4:
                    stair["width"] = round(max_w - 0.6, 3)
            applied.append({"type": rtype, "stairId": rule["stairId"], "anchorId": rule["anchorId"], "anchorEdge": edge})

        elif rtype == "WALL_OPENING_SYMMETRY":
            gate = require_ent(rule["gateId"])
            wl = require_ent(rule["leftWallId"])
            wr = require_ent(rule["rightWallId"])
            if gate is None or wl is None or wr is None:
                continue
            line_axis = rule.get("lineAxis", "z")  # walls run along X at fixed Z, or along Z at fixed X
            jamb_overlap = float(rule.get("jambOverlap", 0.35))
            hx, hz = world_half_extents(gate)
            if line_axis == "z":
                gz = float(gate["z"])
                gx = float(gate["x"])
                wl["az"] = round(gz, 3)
                wl["bz"] = round(gz, 3)
                wr["az"] = round(gz, 3)
                wr["bz"] = round(gz, 3)
                # Ensure wall left ends flush at gx - hx + overlap, wall right starts at gx + hx - overlap
                if float(wl["ax"]) < float(wl["bx"]):
                    wl["bx"] = round(gx - hx + jamb_overlap, 3)
                else:
                    wl["ax"] = round(gx - hx + jamb_overlap, 3)
                if float(wr["ax"]) < float(wr["bx"]):
                    wr["ax"] = round(gx + hx - jamb_overlap, 3)
                else:
                    wr["bx"] = round(gx + hx - jamb_overlap, 3)
            else:
                gx = float(gate["x"])
                gz = float(gate["z"])
                wl["ax"] = round(gx, 3)
                wl["bx"] = round(gx, 3)
                wr["ax"] = round(gx, 3)
                wr["bx"] = round(gx, 3)
                if float(wl["az"]) < float(wl["bz"]):
                    wl["bz"] = round(gz - hz + jamb_overlap, 3)
                else:
                    wl["az"] = round(gz - hz + jamb_overlap, 3)
                if float(wr["az"]) < float(wr["bz"]):
                    wr["az"] = round(gz + hz - jamb_overlap, 3)
                else:
                    wr["bz"] = round(gz + hz - jamb_overlap, 3)
            applied.append({"type": rtype, "gateId": rule["gateId"], "leftWallId": rule["leftWallId"], "rightWallId": rule["rightWallId"]})

        elif rtype == "WALL_CLOSE_CORNER":
            wa = require_ent(rule["wallA"])
            wb = require_ent(rule["wallB"])
            if wa is None or wb is None:
                continue
            ea = rule.get("endA", "a")
            eb = rule.get("endB", "a")
            # Determine dominant axis of each Manhattan wall
            a_is_x = abs(float(wa["bx"]) - float(wa["ax"])) >= abs(float(wa["bz"]) - float(wa["az"]))
            b_is_x = abs(float(wb["bx"]) - float(wb["ax"])) >= abs(float(wb["bz"]) - float(wb["az"]))
            if a_is_x != b_is_x:
                # Exact 90-deg intersection!
                if a_is_x:
                    cx = (float(wb["ax"]) + float(wb["bx"])) * 0.5
                    cz = (float(wa["az"]) + float(wa["bz"])) * 0.5
                    wa["az"] = wa["bz"] = round(cz, 3)
                    wb["ax"] = wb["bx"] = round(cx, 3)
                else:
                    cx = (float(wa["ax"]) + float(wa["bx"])) * 0.5
                    cz = (float(wb["az"]) + float(wb["bz"])) * 0.5
                    wa["ax"] = wa["bx"] = round(cx, 3)
                    wb["az"] = wb["bz"] = round(cz, 3)
                wa[f"{ea}x"] = round(cx, 3)
                wa[f"{ea}z"] = round(cz, 3)
                wb[f"{eb}x"] = round(cx, 3)
                wb[f"{eb}z"] = round(cz, 3)
                applied.append({"type": rtype, "wallA": rule["wallA"], "wallB": rule["wallB"], "cornerXZ": [round(cx, 3), round(cz, 3)]})
            else:
                mx = round((float(wa[f"{ea}x"]) + float(wb[f"{eb}x"])) * 0.5, 3)
                mz = round((float(wa[f"{ea}z"]) + float(wb[f"{eb}z"])) * 0.5, 3)
                wa[f"{ea}x"] = wb[f"{eb}x"] = mx
                wa[f"{ea}z"] = wb[f"{eb}z"] = mz
                applied.append({"type": rtype, "wallA": rule["wallA"], "wallB": rule["wallB"], "cornerXZ": [mx, mz]})

        elif rtype == "BRIDGE_SPAN":
            br = require_ent(rule["bridgeId"])
            wa = require_ent(rule["wallA"])
            wb = require_ent(rule["wallB"])
            if br is None or wa is None or wb is None:
                continue
            overlap = float(rule.get("overlap", 1.1))
            # Determine span axis (between parallel walls along Z or along X)
            za = (float(wa["az"]) + float(wa["bz"])) * 0.5
            zb = (float(wb["az"]) + float(wb["bz"])) * 0.5
            xa = (float(wa["ax"]) + float(wa["bx"])) * 0.5
            xb = (float(wb["ax"]) + float(wb["bx"])) * 0.5
            if abs(za - zb) >= abs(xa - xb):
                br["z"] = round((za + zb) * 0.5, 3)
                br["length"] = round(abs(za - zb) + 2.0 * overlap, 3)
                if "alignX" in rule:
                    br["x"] = round(float(rule["alignX"]), 3)
            else:
                br["x"] = round((xa + xb) * 0.5, 3)
                br["length"] = round(abs(xa - xb) + 2.0 * overlap, 3)
                if "alignZ" in rule:
                    br["z"] = round(float(rule["alignZ"]), 3)
            applied.append({"type": rtype, "bridgeId": rule["bridgeId"], "length": br["length"]})

        else:
            warnings.append(f"Unknown constraint type '{rtype}' skipped.")

    # Measure drift against original reference-anchored coordinates!
    max_drift_cap = float(constraints_doc.get("maxDriftMeters", 2.5))
    allow_large = set(constraints_doc.get("allowLargeDriftIds", []) or [])
    deltas: List[Dict[str, Any]] = []
    drift_violations: List[Dict[str, Any]] = []
    max_observed_drift = 0.0

    for eid, (col, ent) in idx.items():
        if eid not in orig_idx:
            continue
        orig = orig_idx[eid][1]
        if col == "walls":
            da = math.hypot(float(ent["ax"]) - float(orig["ax"]), float(ent["az"]) - float(orig["az"]))
            db = math.hypot(float(ent["bx"]) - float(orig["bx"]), float(ent["bz"]) - float(orig["bz"]))
            drift = max(da, db)
        elif "x" in ent and "z" in ent:
            drift = math.hypot(float(ent["x"]) - float(orig["x"]), float(ent["z"]) - float(orig["z"]))
        else:
            continue
        if drift > 0.01:
            rec = {"id": eid, "collection": col, "driftMeters": round(drift, 3)}
            if col != "walls":
                rec["fromXZ"] = [orig["x"], orig["z"]]
                rec["toXZ"] = [ent["x"], ent["z"]]
            deltas.append(rec)
            max_observed_drift = max(max_observed_drift, drift)
            if drift > max_drift_cap and eid not in allow_large:
                drift_violations.append({
                    "code": "DRIFT_EXCEEDED",
                    "id": eid,
                    "driftMeters": round(drift, 3),
                    "limitMeters": max_drift_cap,
                    "message": f"{eid} drifted {drift:.2f}m from raw ref anchor (cap {max_drift_cap:.2f}m).",
                })

    solve_meta = {
        "constraintsApplied": len(applied),
        "entitiesAdjusted": len(deltas),
        "maxObservedDriftMeters": round(max_observed_drift, 3),
        "maxDriftCapMeters": max_drift_cap,
        "deltas": deltas,
        "driftViolations": drift_violations,
        "warnings": warnings,
    }
    return solved, solve_meta


# ---------------------------------------------------------------------------
# 3. SPATIAL SANITY AUDITOR (DETECT MICRO-DEFECTS BEFORE UNITY)
# ---------------------------------------------------------------------------

def _sample_terrain_mask_char(mask_doc: Dict[str, Any], wx: float, wz: float) -> str:
    rows = mask_doc.get("rowsBottomUp") or []
    gs = int(mask_doc.get("gridSize", len(rows)))
    if not rows or gs <= 1:
        return "."
    min_x = float(mask_doc.get("worldMinX", -180.0))
    max_x = float(mask_doc.get("worldMaxX", 180.0))
    min_z = float(mask_doc.get("worldMinZ", -180.0))
    max_z = float(mask_doc.get("worldMaxZ", 180.0))
    gx = max(0, min(gs - 1, int(round((wx - min_x) / max(0.01, max_x - min_x) * (gs - 1)))))
    gy = max(0, min(len(rows) - 1, int(round((wz - min_z) / max(0.01, max_z - min_z) * (len(rows) - 1)))))
    row = rows[gy]
    return row[gx] if gx < len(row) else "."


def audit_catalog(
    catalog: Dict[str, Any],
    constraints_doc: Optional[Dict[str, Any]] = None,
    calib_doc: Optional[Dict[str, Any]] = None,
    terrain_mask_doc: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    canonical_front = (constraints_doc or {}).get("canonicalFrontAxis", catalog.get("canonicalFrontAxis", "-Z"))

    buildings = catalog.get("buildings", []) or []
    ponds = catalog.get("ponds", []) or []
    walls = catalog.get("walls", []) or []
    idx = build_index(catalog)

    # 1. Building-Building 2D AABB Overlap & Eave Pinch Check (same elevation tier)
    min_bld_gap = float((constraints_doc or {}).get("minBuildingGapMeters", 1.2))
    attached_pairs = set()
    for pair in (constraints_doc or {}).get("allowedAttachedPairs", []) or []:
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            attached_pairs.add(tuple(sorted((str(pair[0]), str(pair[1])))))
        elif isinstance(pair, dict) and "a" in pair and "b" in pair:
            attached_pairs.add(tuple(sorted((str(pair["a"]), str(pair["b"])))))
    for i in range(len(buildings)):
        for j in range(i + 1, len(buildings)):
            a, b = buildings[i], buildings[j]
            if not same_elevation_tier(a, b, 2.2):
                continue
            ba, bb = entity_bounds(a), entity_bounds(b)
            ox, oz = box_overlap_2d(ba, bb)
            if min(ox, oz) > 0.25:
                errors.append({
                    "code": "OVERLAP_BUILDING",
                    "ids": [a["id"], b["id"]],
                    "overlapMeters": [round(ox, 2), round(oz, 2)],
                    "posXZ": [round((a["x"] + b["x"]) * 0.5, 2), round((a["z"] + b["z"]) * 0.5, 2)],
                    "message": f"Buildings {a['id']} and {b['id']} overlap by {ox:.2f}x{oz:.2f}m.",
                })
            elif tuple(sorted((a["id"], b["id"]))) not in attached_pairs:
                gx = max(0.0, max(ba[0] - bb[1], bb[0] - ba[1]))
                gz = max(0.0, max(ba[2] - bb[3], bb[2] - ba[3]))
                edge_gap = math.hypot(gx, gz)
                if 0.0 <= edge_gap < min_bld_gap:
                    warnings.append({
                        "code": "BUILDING_TOO_CLOSE",
                        "ids": [a["id"], b["id"]],
                        "gapMeters": round(edge_gap, 2),
                        "minGapMeters": min_bld_gap,
                        "posXZ": [round((a["x"] + b["x"]) * 0.5, 2), round((a["z"] + b["z"]) * 0.5, 2)],
                        "message": (
                            f"Buildings {a['id']} and {b['id']} sit only {edge_gap:.2f}m apart (< {min_bld_gap:.2f}m eave/alley clearance; "
                            f"verify high-res closeup ref or add to allowedAttachedPairs if intentionally joined)."
                        ),
                    })

    # 2. Building-Pond Overlap
    for b in buildings:
        bb = entity_bounds(b)
        for p in ponds:
            if not same_elevation_tier(b, p, 2.0):
                continue
            ox, oz = box_overlap_2d(bb, entity_bounds(p))
            if min(ox, oz) > 0.20:
                errors.append({
                    "code": "OVERLAP_BUILDING_POND",
                    "ids": [b["id"], p["id"]],
                    "overlapMeters": [round(ox, 2), round(oz, 2)],
                    "posXZ": [b["x"], b["z"]],
                    "message": f"Building {b['id']} overlaps pond {p['id']} by {ox:.2f}x{oz:.2f}m.",
                })

    # 3. Building Front-Entry Clearance (>= 2.0m clear corridor in front of canonical -Z/+Z facade)
    clearance_boxes: List[Dict[str, Any]] = []
    for b in buildings:
        fx, fz = entity_front_dir(b, canonical_front)
        hx, hz = world_half_extents(b)
        front_dist = (hx * abs(fx) + hz * abs(fz))
        clear_depth = 2.0
        clear_half_w = 1.0
        cx = float(b["x"]) + fx * (front_dist + clear_depth * 0.5 + 0.15)
        cz = float(b["z"]) + fz * (front_dist + clear_depth * 0.5 + 0.15)
        cbox = (
            cx - (clear_depth * 0.5 if abs(fx) > 0.5 else clear_half_w),
            cx + (clear_depth * 0.5 if abs(fx) > 0.5 else clear_half_w),
            cz - (clear_depth * 0.5 if abs(fz) > 0.5 else clear_half_w),
            cz + (clear_depth * 0.5 if abs(fz) > 0.5 else clear_half_w),
        )
        blocked_by: List[str] = []
        # Check other buildings blocking front doorway
        for ob in buildings:
            if ob["id"] == b["id"] or not same_elevation_tier(b, ob, 2.0):
                continue
            ox, oz = box_overlap_2d(cbox, entity_bounds(ob))
            if min(ox, oz) > 0.35:
                blocked_by.append(ob["id"])
        # Check ponds blocking front doorway (unless pond has a stone bridge across it!)
        for p in ponds:
            if p.get("hasBridge", False) or not same_elevation_tier(b, p, 2.0):
                continue
            ox, oz = box_overlap_2d(cbox, entity_bounds(p))
            if min(ox, oz) > 0.35:
                blocked_by.append(p["id"])
        # Check walls cutting straight across a building's doorway (ignore gates which intentionally sit inline with walls!)
        is_gate = "gate" in b["id"].lower() or "arch" in b["id"].lower() or "paifang" in b["id"].lower()
        wall_embed_exempt = set((constraints_doc or {}).get("allowedWallEmbeddedIds", []) or [])
        if not is_gate:
            bb_inner = (
                entity_bounds(b)[0] + 0.35,
                entity_bounds(b)[1] - 0.35,
                entity_bounds(b)[2] + 0.35,
                entity_bounds(b)[3] - 0.35,
            )
            has_inner = (bb_inner[1] > bb_inner[0] and bb_inner[3] > bb_inner[2])
            for w in walls:
                if not same_elevation_tier(b, w, 1.8):
                    continue
                if seg_dist_to_box(float(w["ax"]), float(w["az"]), float(w["bx"]), float(w["bz"]), cbox) < 0.25:
                    blocked_by.append(w["id"])
                # Non-gate buildings/towers must NOT be sliced through by a perimeter wall (L-LAY-05 foreground wall occlusion check!)
                if has_inner and b["id"] not in wall_embed_exempt:
                    if seg_dist_to_box(float(w["ax"]), float(w["az"]), float(w["bx"]), float(w["bz"]), bb_inner) < 0.05:
                        errors.append({
                            "code": "BUILDING_WALL_INTERSECTION",
                            "ids": [b["id"], w["id"]],
                            "posXZ": [round(float(b["x"]), 2), round(float(b["z"]), 2)],
                            "message": (
                                f"Non-gate building/tower {b['id']} is sliced through by wall '{w['id']}'. "
                                f"Check high-res closeup ref: if wall coping runs unbroken in front of the base, move {b['id']} cleanly BEHIND (inside) the wall (L-LAY-05)."
                            ),
                        })

        clearance_boxes.append({"id": b["id"], "box": cbox, "blocked": bool(blocked_by)})
        if blocked_by:
            errors.append({
                "code": "ENTRY_BLOCKED",
                "id": b["id"],
                "blockedBy": blocked_by,
                "posXZ": [round(cx, 2), round(cz, 2)],
                "message": f"Front entrance of {b['id']} is blocked within 2.0m by {', '.join(blocked_by)}.",
            })

        # 3B. Hero Gate / Paifang Ceremonial Avenue Clearance (>= 4.5m open avenue in front of major gates/archways)
        explicit_gates = set((constraints_doc or {}).get("heroGateIds", []) or [])
        hero_gate_clear = float((constraints_doc or {}).get("heroGateClearanceMeters", 4.5))
        if (is_gate or b["id"] in explicit_gates) and hero_gate_clear > 2.0:
            span_w = 2.0 * (hz if abs(fx) > 0.5 else hx)
            ave_half_w = max(1.5, min(span_w * 0.38, 3.6))
            acx = float(b["x"]) + fx * (front_dist + hero_gate_clear * 0.5 + 0.15)
            acz = float(b["z"]) + fz * (front_dist + hero_gate_clear * 0.5 + 0.15)
            abox = (
                acx - (hero_gate_clear * 0.5 if abs(fx) > 0.5 else ave_half_w),
                acx + (hero_gate_clear * 0.5 if abs(fx) > 0.5 else ave_half_w),
                acz - (hero_gate_clear * 0.5 if abs(fz) > 0.5 else ave_half_w),
                acz + (hero_gate_clear * 0.5 if abs(fz) > 0.5 else ave_half_w),
            )
            choked_by: List[str] = []
            for ob in buildings:
                if ob["id"] == b["id"] or not same_elevation_tier(b, ob, 2.0):
                    continue
                ox, oz = box_overlap_2d(abox, entity_bounds(ob))
                if min(ox, oz) > 0.35:
                    choked_by.append(ob["id"])
            if choked_by:
                errors.append({
                    "code": "HERO_GATE_AVENUE_CHOKED",
                    "id": b["id"],
                    "blockedBy": choked_by,
                    "clearanceMeters": hero_gate_clear,
                    "posXZ": [round(acx, 2), round(acz, 2)],
                    "message": (
                        f"Hero gate/archway {b['id']} front avenue (< {hero_gate_clear:.1f}m) is choked by {', '.join(choked_by)}. "
                        f"Re-measure foreground buildings on high-res closeup refs (avoid low-res overview roof-pick parallax, L-LAY-05)."
                    ),
                })

    # 4. Wall Dangling Micro-Gap Check (0.18m .. 2.2m between wall endpoints unless allowed or bridged by a gate)
    allowed_gap_pairs = set()
    for ag in (constraints_doc or {}).get("allowedWallGaps", []) or []:
        allowed_gap_pairs.add(tuple(sorted((ag["wallA"], ag["wallB"]))))

    gate_boxes = [entity_bounds(b) for b in buildings if any(k in b["id"].lower() for k in ("gate", "arch", "paifang"))]
    endpoints: List[Tuple[str, str, float, float, float]] = []
    for w in walls:
        yoff = float(w.get("yOffset", 0.0))
        endpoints.append((w["id"], "a", float(w["ax"]), float(w["az"]), yoff))
        endpoints.append((w["id"], "b", float(w["bx"]), float(w["bz"]), yoff))

    for i in range(len(endpoints)):
        for j in range(i + 1, len(endpoints)):
            w1, e1, x1, z1, y1 = endpoints[i]
            w2, e2, x2, z2, y2 = endpoints[j]
            if w1 == w2 or abs(y1 - y2) > 2.2:
                continue
            pair = tuple(sorted((w1, w2)))
            if pair in allowed_gap_pairs:
                continue
            d = math.hypot(x1 - x2, z1 - z2)
            if 0.18 < d < 2.2:
                mx, mz = (x1 + x2) * 0.5, (z1 + z2) * 0.5
                near_gate = any(gb[0] - 1.5 <= mx <= gb[1] + 1.5 and gb[2] - 1.5 <= mz <= gb[3] + 1.5 for gb in gate_boxes)
                if not near_gate:
                    warnings.append({
                        "code": "WALL_DANGLING_GAP",
                        "ids": [w1, w2],
                        "gapMeters": round(d, 3),
                        "posXZ": [round(mx, 2), round(mz, 2)],
                        "message": f"Wall endpoints {w1}.{e1} and {w2}.{e2} have a {d:.2f}m dangling micro-gap.",
                    })

    # 5. Massing Hierarchy Check
    tiers = (constraints_doc or {}).get("hierarchyTiers", []) or []
    for t_idx in range(len(tiers) - 1):
        hi_tier = tiers[t_idx]
        lo_tier = tiers[t_idx + 1]
        hi_heights = [(i, float(idx[i][1].get("height", 0))) for i in hi_tier.get("ids", []) if i in idx]
        lo_heights = [(i, float(idx[i][1].get("height", 0))) for i in lo_tier.get("ids", []) if i in idx]
        for hi_id, hi_h in hi_heights:
            for lo_id, lo_h in lo_heights:
                if lo_h > hi_h + 0.05:
                    errors.append({
                        "code": "HIERARCHY_VIOLATION",
                        "ids": [hi_id, lo_id],
                        "message": f"{lo_tier['label']} '{lo_id}' ({lo_h:.1f}m) is taller than {hi_tier['label']} '{hi_id}' ({hi_h:.1f}m).",
                    })

    # 6. Isometric Foreground Occlusion Check (when calibration is provided)
    if calib_doc and "azimuthDeg" in calib_doc and "elevationDeg" in calib_doc:
        az = math.radians(float(calib_doc["azimuthDeg"]))
        el = math.radians(float(calib_doc["elevationDeg"]))
        cot_el = 1.0 / max(0.1, math.tan(el))
        # Camera looks along (-sin(az), +cos(az)) in XZ, so roof of height H casts visual screen shadow
        # diagonally toward (-sin(az)*cot_el*H, +cos(az)*cot_el*H)
        sx_dir = -math.sin(az) * cot_el
        sz_dir = math.cos(az) * cot_el
        for fg in buildings:
            fg_h = float(fg.get("height", 4.0))
            fg_y = float(fg.get("yOffset", 0.0))
            # Center of fg's projected roof shadow on rear plane
            sh_x = float(fg["x"]) + sx_dir * fg_h * 0.65
            sh_z = float(fg["z"]) + sz_dir * fg_h * 0.65
            for bg in buildings:
                if bg["id"] == fg["id"]:
                    continue
                bg_y = float(bg.get("yOffset", 0.0))
                if fg_y + fg_h < bg_y + 2.5:
                    continue
                fx, fz = entity_front_dir(bg, canonical_front)
                hx, hz = world_half_extents(bg)
                door_x = float(bg["x"]) + fx * (hx * abs(fx) + hz * abs(fz))
                door_z = float(bg["z"]) + fz * (hx * abs(fx) + hz * abs(fz))
                if math.hypot(sh_x - door_x, sh_z - door_z) < 2.2:
                    warnings.append({
                        "code": "ISOMETRIC_OCCLUSION",
                        "ids": [fg["id"], bg["id"]],
                        "posXZ": [round(door_x, 2), round(door_z, 2)],
                        "message": f"Foreground roof of {fg['id']} may partially occlude doorway of {bg['id']} at elevation {calib_doc['elevationDeg']} deg.",
                    })

    # 7. Common-Sense Plausibility Audit: SUSPECT_SPLIT_AXIS (near-colinear parallel axes 0.8..8.0m apart)
    split_axis_overlays: List[Dict[str, Any]] = []
    primary_axes = (constraints_doc or {}).get("primaryAxes", []) or []
    all_zs = [float(b["z"]) for b in buildings] or [0.0]
    all_xs = [float(b["x"]) for b in buildings] or [0.0]
    mid_z = (min(all_zs) + max(all_zs)) * 0.5
    mid_x = (min(all_xs) + max(all_xs)) * 0.5
    for i in range(len(primary_axes)):
        for j in range(i + 1, len(primary_axes)):
            pa1, pa2 = primary_axes[i], primary_axes[j]
            if pa1.get("axis") != pa2.get("axis"):
                continue
            if pa1.get("intentionalAxisShiftReason") or pa2.get("intentionalAxisShiftReason"):
                continue
            v1, v2 = float(pa1["value"]), float(pa2["value"])
            dv = v2 - v1
            if 0.8 <= abs(dv) <= 8.0:
                ax = pa1["axis"]
                idy = _implied_dy_for_axis_split(dv, ax, calib_doc, catalog)
                pos = [round((v1 + v2) * 0.5, 2), round(mid_z, 2)] if ax == "x" else [round(mid_x, 2), round((v1 + v2) * 0.5, 2)]
                hint = (
                    f" Matches uncompensated elevation parallax dY={idy:+.2f}m!"
                    if idy is not None
                    else " Suspect uncompensated elevation parallax across terraced ground!"
                )
                err = {
                    "code": "SUSPECT_SPLIT_AXIS",
                    "axes": [pa1["id"], pa2["id"]],
                    "axis": ax,
                    "values": [v1, v2],
                    "offsetMeters": round(abs(dv), 3),
                    "posXZ": pos,
                    "message": (
                        f"Parallel {ax}-axes '{pa1['id']}' ({v1:.2f}m) and '{pa2['id']}' ({v2:.2f}m) split by {abs(dv):.2f}m.{hint} "
                        f"Re-project anchors with per-tier groundY in rectify_ground_plane.py, or justify with 'intentionalAxisShiftReason'."
                    ),
                }
                if idy is not None:
                    err["impliedDeltaY"] = idy
                errors.append(err)
                split_axis_overlays.append({"axis": ax, "v1": v1, "v2": v2, "offset": round(abs(dv), 2), "impliedDeltaY": idy})

    # 7b. Undeclared multi-tier ceremonial gate/hall lateral split check (even when primaryAxes aren't split)
    if not split_axis_overlays:
        gate_like = [b for b in buildings if any(k in b["id"].lower() for k in ("gate", "arch", "paifang"))]
        hero_like = [b for b in buildings if any(k in b["id"].lower() for k in ("grandhall", "mainhall", "palace"))] + [
            p for p in (catalog.get("plazas", []) or []) if "cross" in p["id"].lower() or "main" in p["id"].lower()
        ]
        for g in gate_like:
            gy = float(g.get("yOffset", 0.0))
            for h in hero_like:
                hy = float(h.get("yOffset", 0.0))
                if abs(gy - hy) < 1.0:
                    continue
                yaw_diff = abs(((float(g.get("yawDeg", 0.0)) - float(h.get("yawDeg", 0.0)) + 180.0) % 360.0) - 180.0)
                if yaw_diff > 15.0:
                    continue
                is_z_facing = abs(round(float(g.get("yawDeg", 0.0))) % 180) < 15
                dv = float(g["x"]) - float(h["x"]) if is_z_facing else float(g["z"]) - float(h["z"])
                ax = "x" if is_z_facing else "z"
                if 1.0 <= abs(dv) <= 7.5:
                    idy = _implied_dy_for_axis_split(dv, ax, calib_doc, catalog)
                    warnings.append({
                        "code": "SUSPECT_TIER_AXIS_SHIFT",
                        "ids": [h["id"], g["id"]],
                        "axis": ax,
                        "offsetMeters": round(abs(dv), 3),
                        "impliedDeltaY": idy,
                        "posXZ": [round(float(g["x"]), 2), round(float(g["z"]), 2)],
                        "message": f"Lower-tier {g['id']} (y={gy:+.1f}m) is offset {abs(dv):.2f}m laterally from {h['id']} (y={hy:+.1f}m) along {ax} (implied parallax dY={idy}).",
                    })

    # 8. Common-Sense Plausibility Audit: WALL_STEP_JOG & Legacy Screen-Projected Relief Mix
    has_legacy_relief = float(catalog.get("reliefShiftPerMeter", 0.0)) > 0.05 and catalog.get("coordinateSpace") != "world3d"
    legacy_relief_flagged = False
    for i in range(len(walls)):
        for j in range(i + 1, len(walls)):
            w1, w2 = walls[i], walls[j]
            y1, y2 = float(w1.get("yOffset", 0.0)), float(w2.get("yOffset", 0.0))
            if abs(y1 - y2) < 0.8:
                continue
            pair = tuple(sorted((w1["id"], w2["id"])))
            if pair in allowed_gap_pairs:
                continue
            w1_is_x = abs(float(w1["bx"]) - float(w1["ax"])) >= abs(float(w1["bz"]) - float(w1["az"]))
            w2_is_x = abs(float(w2["bx"]) - float(w2["ax"])) >= abs(float(w2["bz"]) - float(w2["az"]))
            if w1_is_x != w2_is_x:
                continue
            if w1_is_x:
                c1 = (float(w1["az"]) + float(w1["bz"])) * 0.5
                c2 = (float(w2["az"]) + float(w2["bz"])) * 0.5
                r1 = (min(float(w1["ax"]), float(w1["bx"])), max(float(w1["ax"]), float(w1["bx"])))
                r2 = (min(float(w2["ax"]), float(w2["bx"])), max(float(w2["ax"]), float(w2["bx"])))
                along_gap = max(0.0, max(r1[0], r2[0]) - min(r1[1], r2[1]))
                lat = abs(c1 - c2)
                mid_pos = [round((max(r1[0], r2[0]) + min(r1[1], r2[1])) * 0.5, 2), round((c1 + c2) * 0.5, 2)]
            else:
                c1 = (float(w1["ax"]) + float(w1["bx"])) * 0.5
                c2 = (float(w2["ax"]) + float(w2["bx"])) * 0.5
                r1 = (min(float(w1["az"]), float(w1["bz"])), max(float(w1["az"]), float(w1["bz"])))
                r2 = (min(float(w2["az"]), float(w2["bz"])), max(float(w2["az"]), float(w2["bz"])))
                along_gap = max(0.0, max(r1[0], r2[0]) - min(r1[1], r2[1]))
                lat = abs(c1 - c2)
                mid_pos = [round((c1 + c2) * 0.5, 2), round((max(r1[0], r2[0]) + min(r1[1], r2[1])) * 0.5, 2)]

            if along_gap <= 6.0 and 0.45 <= lat <= 6.0:
                errors.append({
                    "code": "WALL_STEP_JOG",
                    "ids": [w1["id"], w2["id"]],
                    "jogMeters": round(lat, 3),
                    "deltaY": round(y2 - y1, 3),
                    "posXZ": mid_pos,
                    "message": f"Continuous perimeter wall jumps sideways by {lat:.2f}m between {w1['id']} (y={y1:+.1f}m) and {w2['id']} (y={y2:+.1f}m) across an elevation step.",
                })
            elif has_legacy_relief and not legacy_relief_flagged and along_gap <= 0.5 and lat < 0.25:
                runtime_jog = round(float(catalog["reliefShiftPerMeter"]) * abs(y2 - y1), 2)
                errors.append({
                    "code": "CATALOG_MIXES_SCREEN_RELIEF",
                    "ids": [w1["id"], w2["id"]],
                    "runtimeJogMeters": runtime_jog,
                    "posXZ": mid_pos,
                    "message": (
                        f"Catalog carries legacy 'reliefShiftPerMeter' while joining {w1['id']} (y={y1:+.1f}m) and {w2['id']} (y={y2:+.1f}m) "
                        f"at identical XZ — runtime relief shift will tear the wall apart by {runtime_jog:.2f}m! Store True 3D World XZ ('coordinateSpace': 'world3d') instead."
                    ),
                })
                legacy_relief_flagged = True

    # 9. Common-Sense Plausibility Audit: ENCLOSURE_ASYMMETRY (gate off-center inside flanking walls)
    for rule in (constraints_doc or {}).get("constraints", []) or []:
        if rule.get("type", "").upper() != "WALL_OPENING_SYMMETRY" or rule.get("allowAsymmetricEnclosure"):
            continue
        lid, rid, gid = rule.get("leftWallId"), rule.get("rightWallId"), rule.get("gateId")
        if lid in idx and rid in idx and gid in idx:
            wl, wr, g = idx[lid][1], idx[rid][1], idx[gid][1]
            len_l = math.hypot(float(wl["bx"]) - float(wl["ax"]), float(wl["bz"]) - float(wl["az"]))
            len_r = math.hypot(float(wr["bx"]) - float(wr["ax"]), float(wr["bz"]) - float(wr["az"]))
            diff = abs(len_l - len_r)
            if diff > max(2.5, 0.18 * max(len_l, len_r, 1.0)):
                warnings.append({
                    "code": "ENCLOSURE_ASYMMETRY",
                    "ids": [gid, lid, rid],
                    "leftWallMeters": round(len_l, 2),
                    "rightWallMeters": round(len_r, 2),
                    "posXZ": [round(float(g["x"]), 2), round(float(g["z"]), 2)],
                    "message": f"Gate {gid} sits asymmetrically inside its flanking walls ({lid}={len_l:.1f}m vs {rid}={len_r:.1f}m, diff={diff:.1f}m).",
                })

    # 10. Common-Sense Plausibility Audit: STAIR_SLOPE_IMPLAUSIBLE
    for st in catalog.get("stairs", []) or []:
        length = float(st.get("length", 0.0))
        rise = float(st.get("rise", 0.0))
        if length > 0.1 and rise > 0.05:
            slope = rise / length
            if slope < 0.16 or slope > 0.78:
                warnings.append({
                    "code": "STAIR_SLOPE_IMPLAUSIBLE",
                    "id": st["id"],
                    "riseMeters": round(rise, 2),
                    "lengthMeters": round(length, 2),
                    "slopeRatio": round(slope, 3),
                    "posXZ": [round(float(st["x"]), 2), round(float(st["z"]), 2)],
                    "message": f"Stair {st['id']} slope rise/run={slope:.2f} ({rise:.2f}m/{length:.2f}m) falls outside plausible architectural range (0.16-0.78).",
                })

    # 11. Level-Design Road-Graph Connectivity, Building Frontage & Carriageway Clearance (L-LAY-06)
    road_segs = _iter_road_segments(catalog)
    if road_segs:
        plaza_boxes = [(pl["id"], entity_bounds(pl)) for pl in (catalog.get("plazas", []) or [])]
        # 11A. Road-Graph Connectivity (group by road_id + plaza hubs)
        road_ids = list(dict.fromkeys(s[0] for s in road_segs))
        r_idx_map = {rid: i for i, rid in enumerate(road_ids)}
        n_nodes = len(road_ids) + len(plaza_boxes)
        adj: List[List[int]] = [[] for _ in range(n_nodes)]
        for i in range(len(road_segs)):
            r1, a1x, a1z, a2x, a2z, w1 = road_segs[i]
            u = r_idx_map[r1]
            for j in range(i + 1, len(road_segs)):
                r2, b1x, b1z, b2x, b2z, w2 = road_segs[j]
                if r1 == r2:
                    continue
                v = r_idx_map[r2]
                if _seg_to_seg_dist(a1x, a1z, a2x, a2z, b1x, b1z, b2x, b2z) <= 0.55 * (w1 + w2) + 1.5:
                    adj[u].append(v)
                    adj[v].append(u)
            for p_i, (_, pbox) in enumerate(plaza_boxes):
                pv = len(road_ids) + p_i
                if seg_dist_to_box(a1x, a1z, a2x, a2z, pbox) <= 0.55 * w1 + 1.5:
                    adj[u].append(pv)
                    adj[pv].append(u)
        # Connect adjacent/flush plazas to each other
        for p1 in range(len(plaza_boxes)):
            for p2 in range(p1 + 1, len(plaza_boxes)):
                b1, b2 = plaza_boxes[p1][1], plaza_boxes[p2][1]
                gx = max(0.0, max(b1[0] - b2[1], b2[0] - b1[1]))
                gz = max(0.0, max(b1[2] - b2[3], b2[2] - b1[3]))
                if math.hypot(gx, gz) <= 2.5:
                    adj[len(road_ids) + p1].append(len(road_ids) + p2)
                    adj[len(road_ids) + p2].append(len(road_ids) + p1)

        # BFS from largest connected component (or first road)
        visited = [False] * n_nodes
        comps: List[List[int]] = []
        for start in range(len(road_ids)):
            if visited[start]:
                continue
            comp: List[int] = []
            q = [start]
            visited[start] = True
            while q:
                cur = q.pop()
                comp.append(cur)
                for nb in adj[cur]:
                    if not visited[nb]:
                        visited[nb] = True
                        q.append(nb)
            comps.append(comp)
        if len(comps) > 1:
            comps.sort(key=len, reverse=True)
            for iso in comps[1:]:
                iso_roads = [road_ids[ni] for ni in iso if ni < len(road_ids)]
                if not iso_roads:
                    continue
                first_seg = next(s for s in road_segs if s[0] == iso_roads[0])
                errors.append({
                    "code": "ROAD_NETWORK_DISCONNECTED",
                    "ids": iso_roads,
                    "posXZ": [round((first_seg[1] + first_seg[3]) * 0.5, 2), round((first_seg[2] + first_seg[4]) * 0.5, 2)],
                    "message": f"Road group {iso_roads} is disconnected from the main village road/plaza network (L-LAY-06).",
                })

        # 11B. Building Frontage Connectivity (every building door connects to a road or plaza!)
        max_road_access = float((constraints_doc or {}).get("maxRoadAccessMeters", 3.5))
        for b in buildings:
            fx, fz = entity_front_dir(b, canonical_front)
            hx, hz = world_half_extents(b)
            door_x = float(b["x"]) + fx * (hx * abs(fx) + hz * abs(fz) + 0.5)
            door_z = float(b["z"]) + fz * (hx * abs(fx) + hz * abs(fz) + 0.5)
            best_d = 1e9
            for _, pbox in plaza_boxes:
                best_d = min(best_d, _pt_to_box_dist(door_x, door_z, pbox))
            for _, ax, az, bx, bz, rw in road_segs:
                best_d = min(best_d, max(0.0, _pt_to_seg_dist(door_x, door_z, ax, az, bx, bz) - rw * 0.5))
            if best_d > max_road_access:
                errors.append({
                    "code": "DOOR_DISCONNECTED_FROM_ROAD",
                    "id": b["id"],
                    "distanceMeters": round(best_d, 2),
                    "limitMeters": max_road_access,
                    "posXZ": [round(door_x, 2), round(door_z, 2)],
                    "message": (
                        f"Front entrance of {b['id']} is {best_d:.2f}m away from the nearest road or plaza (> {max_road_access:.1f}m). "
                        f"FIRST check if {b['id']} is facing backwards away from the main street/gate (L-LAY-10) before adding any feeder path!"
                    ),
                })

        # 11D. Urban Frontage, Street-Facing & Perimeter-Backing Sanity Audit (L-LAY-10)
        # Never turn a building's back to a main street/plaza while facing a perimeter wall or inventing a fake back-alley!
        frontage_exempt = set((constraints_doc or {}).get("frontageExemptIds", []) or [])
        for b in buildings:
            bid = b["id"]
            if bid in frontage_exempt:
                continue
            is_gate = any(k in bid.lower() for k in ("gate", "arch", "paifang", "tower"))
            if is_gate:
                continue
            fx, fz = entity_front_dir(b, canonical_front)
            hx, hz = world_half_extents(b)
            ext_f = hx * abs(fx) + hz * abs(fz)
            front_x, front_z = float(b["x"]) + fx * (ext_f + 0.6), float(b["z"]) + fz * (ext_f + 0.6)
            rear_x, rear_z = float(b["x"]) - fx * (ext_f + 0.6), float(b["z"]) - fz * (ext_f + 0.6)

            # Check distance & width of best road/plaza on FRONT vs STRICTLY-REAR side (ignore corner-lot side roads equidistant to front & rear!)
            def _best_access(px: float, pz: float, opp_x: Optional[float] = None, opp_z: Optional[float] = None) -> Tuple[float, float, str]:
                bd, bw, bname = 1e9, 0.0, ""
                for pid, pbox in plaza_boxes:
                    d = _pt_to_box_dist(px, pz, pbox)
                    if opp_x is not None and d >= _pt_to_box_dist(opp_x, opp_z, pbox) - 0.4:
                        continue
                    if d < bd - 0.1 or (abs(d - bd) <= 0.1 and 12.0 > bw):
                        bd, bw, bname = d, 12.0, pid
                for rid, ax, az, bx, bz, rw in road_segs:
                    d = max(0.0, _pt_to_seg_dist(px, pz, ax, az, bx, bz) - rw * 0.5)
                    if opp_x is not None:
                        d_opp = max(0.0, _pt_to_seg_dist(opp_x, opp_z, ax, az, bx, bz) - rw * 0.5)
                        if d >= d_opp - 0.4:
                            continue
                    if d < bd - 0.1 or (abs(d - bd) <= 0.1 and rw > bw):
                        bd, bw, bname = d, rw, rid
                return bd, bw, bname

            f_dist, f_width, f_name = _best_access(front_x, front_z)
            r_dist, r_width, r_name = _best_access(rear_x, rear_z, front_x, front_z)

            # Check if a same-tier wall sits directly in front of the doorway ray (0.5m .. 8.5m)
            front_wall_hit: Optional[Tuple[str, float]] = None
            ray_ax, ray_az = front_x, front_z
            ray_bx, ray_bz = float(b["x"]) + fx * (ext_f + 8.5), float(b["z"]) + fz * (ext_f + 8.5)
            for w in walls:
                if not same_elevation_tier(b, w, 1.8):
                    continue
                if _seg_to_seg_dist(ray_ax, ray_az, ray_bx, ray_bz, float(w["ax"]), float(w["az"]), float(w["bx"]), float(w["bz"])) < 0.35:
                    # Estimate approximate wall distance along front ray
                    wx_m = 0.5 * (float(w["ax"]) + float(w["bx"]))
                    wz_m = 0.5 * (float(w["az"]) + float(w["bz"]))
                    # Use closest point on wall to front_x, front_z
                    d_w = _pt_to_seg_dist(front_x, front_z, float(w["ax"]), float(w["az"]), float(w["bx"]), float(w["bz"])) + 0.6
                    if front_wall_hit is None or d_w < front_wall_hit[1]:
                        front_wall_hit = (w["id"], d_w)

            # Skip buildings legitimately facing an interior courtyard plaza directly in front of their door
            faces_plaza = (f_width >= 11.5 and f_dist <= 2.5)
            if faces_plaza:
                continue

            if front_wall_hit is not None and r_dist <= 6.5 and (r_width >= max(4.0, f_width) or f_dist > 3.5):
                errors.append({
                    "code": "DOOR_FACING_PERIMETER_WALL",
                    "id": bid,
                    "wallId": front_wall_hit[0],
                    "wallDistMeters": round(front_wall_hit[1], 2),
                    "rearRoad": r_name,
                    "rearRoadDistMeters": round(r_dist, 2),
                    "posXZ": [round(float(b["x"]), 2), round(float(b["z"]), 2)],
                    "message": (
                        f"Building {bid} faces perimeter wall '{front_wall_hit[0]}' ({front_wall_hit[1]:.1f}m ahead) "
                        f"while turning its back to road/plaza '{r_name}' ({r_dist:.1f}m behind). "
                        f"Rotate {bid} ~180 deg to face the main street/gate & delete any fake back-alley (L-LAY-10)."
                    ),
                })
            elif r_dist <= 5.5 and r_width >= 4.2 and (f_dist > r_dist + 2.0 or f_width + 0.35 < r_width):
                warnings.append({
                    "code": "BUILDING_BACK_TO_MAIN_ROAD",
                    "id": bid,
                    "rearRoad": r_name,
                    "rearRoadWidth": round(r_width, 2),
                    "frontRoad": f_name,
                    "frontRoadWidth": round(f_width, 2),
                    "posXZ": [round(float(b["x"]), 2), round(float(b["z"]), 2)],
                    "message": (
                        f"Building {bid} turns its back to wider street/plaza '{r_name}' (w={r_width:.1f}m, {r_dist:.1f}m behind) "
                        f"instead of facing the main street/opposite row/grand gate (L-LAY-10)."
                    ),
                })

        # 11C. Building Encroaching on Road Carriageway (skip gates/archways spanning roads)
        for b in buildings:
            is_gate = any(k in b["id"].lower() for k in ("gate", "arch", "paifang"))
            if is_gate or float(b.get("yOffset", 0.0)) > 0.35:
                continue
            bb = entity_bounds(b)
            for rid, ax, az, bx, bz, rw in road_segs:
                if seg_dist_to_box(ax, az, bx, bz, bb) < max(0.35, rw * 0.32):
                    errors.append({
                        "code": "BUILDING_ON_ROAD",
                        "ids": [b["id"], rid],
                        "roadWidth": rw,
                        "posXZ": [round(float(b["x"]), 2), round(float(b["z"]), 2)],
                        "message": f"Building {b['id']} intrudes into carriageway of road '{rid}' (width {rw:.1f}m). Decompress lot setback or reroute road (L-LAY-06).",
                    })
                    break

        # 11E. Surface-Typed Roads, Anti-Fabricated Dry-Land Boardwalk & Uncovered Bridge Gate (L-LAY-12)
        if terrain_mask_doc and any("W" in str(r) for r in (terrain_mask_doc.get("rowsBottomUp") or [])):
            valid_surfaces = {"boardwalk", "short_bridge", "land_trail"}
            dry_exempt = set((constraints_doc or {}).get("dryLandBoardwalkExemptIds", []) or [])
            if len(dry_exempt) > 2:
                errors.append({
                    "code": "EXCESSIVE_BOARDWALK_EXEMPTIONS",
                    "count": len(dry_exempt),
                    "limit": 2,
                    "message": (
                        f"dryLandBoardwalkExemptIds lists {len(dry_exempt)} roads (max 2 allowed). "
                        f"Never bulk-exempt boardwalks to bypass L-LAY-12; real water/road ribbons ('W' or 'D') pass automatically."
                    ),
                })
            max_dry_ratio = float((constraints_doc or {}).get("maxBoardwalkDryLandRatio", 0.65))
            for idx_r, rd in enumerate(catalog.get("roads", []) or []):
                rid = str(rd.get("id", f"road_{idx_r}"))
                surface = str(rd.get("surface", "")).strip().lower()
                pts = rd.get("points")
                if not pts and "ax" in rd and "bx" in rd:
                    pts = [[rd["ax"], rd["az"]], [rd["bx"], rd["bz"]]]
                if not pts or len(pts) < 2:
                    continue
                if surface not in valid_surfaces:
                    errors.append({
                        "code": "ROAD_MISSING_SURFACE_TYPE",
                        "id": rid,
                        "posXZ": [round(float(pts[0][0]), 2), round(float(pts[0][1]), 2)],
                        "message": (
                            f"Road '{rid}' on a water-bearing map is missing valid 'surface' field "
                            f"('boardwalk' | 'short_bridge' | 'land_trail') (L-LAY-12)."
                        ),
                    })
                    continue
                if surface == "boardwalk" and rid not in dry_exempt:
                    total_len = 0.0
                    samples = 0
                    dry_samples = 0
                    for pi in range(len(pts) - 1):
                        ax, az = float(pts[pi][0]), float(pts[pi][1])
                        bx, bz = float(pts[pi + 1][0]), float(pts[pi + 1][1])
                        seg_len = math.hypot(bx - ax, bz - az)
                        total_len += seg_len
                        steps = max(2, int(round(seg_len / 2.0)))
                        for si in range(steps + 1):
                            t = si / float(steps)
                            px = ax + (bx - ax) * t
                            pz = az + (bz - az) * t
                            if any(_pt_to_box_dist(px, pz, pbox) <= 2.5 for _, pbox in plaza_boxes):
                                continue
                            ch = _sample_terrain_mask_char(terrain_mask_doc, px, pz)
                            samples += 1
                            # Both 'W' (water) and 'D' (ref boardwalk/dirt road) are valid; only pure vegetation/void ('M','G','L','.') is dry non-road land!
                            if ch not in ("W", "D"):
                                dry_samples += 1
                    if total_len >= 18.0 and samples >= 4:
                        dry_ratio = dry_samples / float(samples)
                        if dry_ratio > max_dry_ratio:
                            errors.append({
                                "code": "FABRICATED_DRY_LAND_BOARDWALK",
                                "id": rid,
                                "lengthMeters": round(total_len, 1),
                                "dryLandRatio": round(dry_ratio, 3),
                                "limitRatio": max_dry_ratio,
                                "posXZ": [round(float(pts[len(pts) // 2][0]), 2), round(float(pts[len(pts) // 2][1]), 2)],
                                "message": (
                                    f"Boardwalk '{rid}' ({total_len:.1f}m) runs {dry_ratio * 100:.0f}% over pure dry non-road terrain "
                                    f"(neither 'W' nor 'D'; limit {max_dry_ratio * 100:.0f}%). Retype to 'land_trail' or trace the actual 'D' ribbon (L-LAY-12)."
                                ),
                            })

            # 11E-2. Uncovered Short Bridge Cluster Warning ('D' patches adjacent to 'W' with no road/plaza nearby)
            mask_rows = terrain_mask_doc.get("rowsBottomUp") or []
            gs = int(terrain_mask_doc.get("gridSize", len(mask_rows)))
            if mask_rows and gs >= 16:
                min_x = float(terrain_mask_doc.get("worldMinX", -180.0))
                max_x = float(terrain_mask_doc.get("worldMaxX", 180.0))
                min_z = float(terrain_mask_doc.get("worldMinZ", -180.0))
                max_z = float(terrain_mask_doc.get("worldMaxZ", 180.0))
                seen_d = set()
                for gy in range(len(mask_rows)):
                    row = mask_rows[gy]
                    for gx in range(min(gs, len(row))):
                        if row[gx] != "D" or (gx, gy) in seen_d:
                            continue
                        comp = []
                        q = [(gx, gy)]
                        seen_d.add((gx, gy))
                        touches_w = 0
                        while q:
                            cx_i, cy_i = q.pop()
                            comp.append((cx_i, cy_i))
                            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                                nx, ny = cx_i + dx, cy_i + dy
                                if 0 <= ny < len(mask_rows) and 0 <= nx < len(mask_rows[ny]):
                                    nc = mask_rows[ny][nx]
                                    if nc == "W":
                                        touches_w += 1
                                    elif nc == "D" and (nx, ny) not in seen_d:
                                        seen_d.add((nx, ny))
                                        q.append((nx, ny))
                        if 6 <= len(comp) <= 90 and touches_w >= 4:
                            avg_gx = sum(p[0] for p in comp) / float(len(comp))
                            avg_gy = sum(p[1] for p in comp) / float(len(comp))
                            wx = min_x + (avg_gx / max(1, gs - 1)) * (max_x - min_x)
                            wz = min_z + (avg_gy / max(1, len(mask_rows) - 1)) * (max_z - min_z)
                            near_any = any(_pt_to_box_dist(wx, wz, pbox) <= 8.0 for _, pbox in plaza_boxes)
                            if not near_any:
                                near_any = any(_pt_to_seg_dist(wx, wz, ax, az, bx, bz) <= 8.0 + rw * 0.5 for _, ax, az, bx, bz, rw in road_segs)
                            if not near_any:
                                warnings.append({
                                    "code": "UNCOVERED_BRIDGE_CLUSTER",
                                    "posXZ": [round(wx, 1), round(wz, 1)],
                                    "cellCount": len(comp),
                                    "message": (
                                        f"Water-adjacent 'D' bridge cluster at ({wx:.1f}, {wz:.1f}) ({len(comp)} cells) "
                                        f"has no road/short_bridge within 8.0m. Verify in ref/ and add short_bridge if visible (L-LAY-12)."
                                    ),
                                })

        # 11F. Ceremonial Primary-Axis Spine Dogleg Check (prevents unintended lateral jogs on main axis roads)
        for ax_def in (constraints_doc or {}).get("primaryAxes", []) or []:
            if ax_def.get("intentionalAxisShiftReason"):
                continue
            ax_name = str(ax_def.get("axis", "x")).lower()
            ax_val = float(ax_def.get("value", 0.0))
            for idx_r, rd in enumerate(catalog.get("roads", []) or []):
                rid = str(rd.get("id", f"road_{idx_r}"))
                if "spine" not in rid.lower() and "main" not in rid.lower():
                    continue
                pts = rd.get("points") or []
                if len(pts) < 2:
                    continue
                coords = [float(p[0] if ax_name == "x" else p[1]) for p in pts]
                if min(abs(c - ax_val) for c in coords) <= 1.5:
                    max_dev = max(abs(c - ax_val) for c in coords)
                    if 2.5 < max_dev <= 14.0:
                        warnings.append({
                            "code": "SPINE_ROAD_AXIS_JOG",
                            "id": rid,
                            "axis": ax_name,
                            "axisValue": ax_val,
                            "maxDeviationMeters": round(max_dev, 2),
                            "posXZ": [round(float(pts[0][0]), 2), round(float(pts[0][1]), 2)],
                            "message": (
                                f"Spine road '{rid}' jogs {max_dev:.1f}m off primary axis {ax_name}={ax_val:.1f}. "
                                f"Verify whether the main axis road and connected plazas should align straight along {ax_name}={ax_val:.1f}."
                            ),
                        })

    # 12. Pillar 5: Orphan Walkway / Floating Bridge, Stair & Isolated Prop Connectivity Audit
    allowed_isolated = set((constraints_doc or {}).get("allowedIsolatedIds", []) or [])
    plaza_boxes_all = [(pl["id"], entity_bounds(pl)) for pl in (catalog.get("plazas", []) or [])]
    bldg_boxes_all = [(b["id"], entity_bounds(b)) for b in buildings]
    bridge_list = catalog.get("bridges", []) or []
    stair_list = catalog.get("stairs", []) or []
    walkway_list = (catalog.get("walkways", []) or []) + (catalog.get("boardwalks", []) or []) + (catalog.get("docks", []) or [])
    prop_list = catalog.get("props", []) or []
    max_anchor_gap = float((constraints_doc or {}).get("maxWalkwayAnchorGapMeters", 3.5))
    max_prop_gap = float((constraints_doc or {}).get("maxOrphanPropDistanceMeters", 18.0))

    def _dist_to_primary_anchors(px: float, pz: float, ignore_id: Optional[str] = None) -> float:
        bd = 1e9
        for pid, pbox in plaza_boxes_all:
            if pid != ignore_id:
                bd = min(bd, _pt_to_box_dist(px, pz, pbox))
        for bid, bbox in bldg_boxes_all:
            if bid != ignore_id:
                bd = min(bd, _pt_to_box_dist(px, pz, bbox))
        for rid, ax, az, bx, bz, rw in road_segs:
            if rid != ignore_id:
                bd = min(bd, max(0.0, _pt_to_seg_dist(px, pz, ax, az, bx, bz) - rw * 0.5))
        for w in walls:
            if w.get("id") != ignore_id:
                bd = min(bd, _pt_to_seg_dist(px, pz, float(w["ax"]), float(w["az"]), float(w["bx"]), float(w["bz"])))
        return bd

    def _box_dist(b1: Tuple[float, float, float, float], b2: Tuple[float, float, float, float]) -> float:
        gx = max(0.0, max(b1[0] - b2[1], b2[0] - b1[1]))
        gz = max(0.0, max(b1[2] - b2[3], b2[2] - b1[3]))
        return math.hypot(gx, gz)

    def _box_dist_to_anchors(box: Tuple[float, float, float, float], ignore_id: Optional[str] = None) -> float:
        bd = 1e9
        for pid, pbox in plaza_boxes_all:
            if pid != ignore_id:
                bd = min(bd, _box_dist(box, pbox))
        for bid, bbox in bldg_boxes_all:
            if bid != ignore_id:
                bd = min(bd, _box_dist(box, bbox))
        for rid, ax, az, bx, bz, rw in road_segs:
            if rid != ignore_id:
                bd = min(bd, max(0.0, seg_dist_to_box(ax, az, bx, bz, box) - rw * 0.5))
        for w in walls:
            if w.get("id") != ignore_id:
                bd = min(bd, seg_dist_to_box(float(w["ax"]), float(w["az"]), float(w["bx"]), float(w["bz"]), box))
        return bd

    # Build walkway/bridge/stair/dock connectivity graph so chained pieces anchored to a plaza/road/building pass,
    # while disconnected floating boardwalk/bridge/dock clusters fail hard!
    walk_nodes: List[Tuple[str, str, Tuple[float, float, float, float], float, float]] = []
    for kind, lst in (("bridge", bridge_list), ("stair", stair_list), ("walkway", walkway_list)):
        for it in lst:
            eid = str(it.get("id", f"{kind}_anon"))
            if eid in allowed_isolated or it.get("allowIsolated") is True:
                continue
            if "x" in it and "z" in it:
                walk_nodes.append((eid, kind, entity_bounds(it), float(it["x"]), float(it["z"])))
            elif all(k in it for k in ("ax", "az", "bx", "bz")):
                ax, az, bx, bz = float(it["ax"]), float(it["az"]), float(it["bx"]), float(it["bz"])
                half_w = float(it.get("width", 2.0)) * 0.5
                box = (min(ax, bx) - half_w, max(ax, bx) + half_w, min(az, bz) - half_w, max(az, bz) + half_w)
                walk_nodes.append((eid, kind, box, 0.5 * (ax + bx), 0.5 * (az + bz)))

    if walk_nodes:
        wn = len(walk_nodes)
        w_adj: List[List[int]] = [[] for _ in range(wn)]
        anchored = [False] * wn
        has_any_anchor = bool(plaza_boxes_all or bldg_boxes_all or road_segs or walls)
        for i in range(wn):
            eid, _, box, _, _ = walk_nodes[i]
            if not has_any_anchor or _box_dist_to_anchors(box, ignore_id=eid) <= max_anchor_gap:
                anchored[i] = True
            for j in range(i + 1, wn):
                if _box_dist(box, walk_nodes[j][2]) <= max_anchor_gap:
                    w_adj[i].append(j)
                    w_adj[j].append(i)
        # BFS from anchored walkway nodes
        q_w = [i for i in range(wn) if anchored[i]]
        while q_w:
            cur = q_w.pop()
            for nb in w_adj[cur]:
                if not anchored[nb]:
                    anchored[nb] = True
                    q_w.append(nb)
        for i in range(wn):
            if not anchored[i]:
                eid, kind, _, wx, wz = walk_nodes[i]
                d_near = _box_dist_to_anchors(walk_nodes[i][2], ignore_id=eid)
                errors.append({
                    "code": "ORPHAN_WALKWAY_SEGMENT",
                    "id": eid,
                    "kind": kind,
                    "distanceMeters": round(d_near, 2),
                    "limitMeters": max_anchor_gap,
                    "posXZ": [round(wx, 2), round(wz, 2)],
                    "message": (
                        f"Orphan {kind} '{eid}' at ({wx:.1f}, {wz:.1f}) is disconnected from all plazas, buildings, walls, and roads "
                        f"(nearest anchor {d_near:.1f}m > {max_anchor_gap:.1f}m). Connect it to the walkway graph or delete the floating segment."
                    ),
                })

    # Also check single-boardwalk/short_bridge road entries floating detached from every plaza/building when roads has 1 component
    if road_segs and (plaza_boxes_all or bldg_boxes_all):
        road_by_id: Dict[str, List[Tuple[float, float, float, float, float]]] = {}
        for rid, ax, az, bx, bz, rw in road_segs:
            road_by_id.setdefault(rid, []).append((ax, az, bx, bz, rw))
        road_surface_map = {str(r.get("id", f"Road_{i}")): str(r.get("surface", "")).lower() for i, r in enumerate(catalog.get("roads", []) or [])}
        for rid, segs in road_by_id.items():
            if rid in allowed_isolated or road_surface_map.get(rid) not in ("boardwalk", "short_bridge"):
                continue
            d_anchor = 1e9
            for ax, az, bx, bz, rw in segs:
                for _, pbox in plaza_boxes_all:
                    d_anchor = min(d_anchor, max(0.0, seg_dist_to_box(ax, az, bx, bz, pbox) - rw * 0.5))
                for _, bbox in bldg_boxes_all:
                    d_anchor = min(d_anchor, max(0.0, seg_dist_to_box(ax, az, bx, bz, bbox) - rw * 0.5))
                for orid, oax, oaz, obx, obz, orw in road_segs:
                    if orid != rid:
                        d_anchor = min(d_anchor, max(0.0, _seg_to_seg_dist(ax, az, bx, bz, oax, oaz, obx, obz) - 0.5 * (rw + orw)))
            if d_anchor > max_anchor_gap + 2.5:
                s0 = segs[0]
                errors.append({
                    "code": "ORPHAN_WALKWAY_SEGMENT",
                    "id": rid,
                    "kind": road_surface_map.get(rid),
                    "distanceMeters": round(d_anchor, 2),
                    "posXZ": [round(0.5 * (s0[0] + s0[2]), 2), round(0.5 * (s0[1] + s0[3]), 2)],
                    "message": (
                        f"Boardwalk/bridge road '{rid}' is stranded {d_anchor:.1f}m away from all buildings, plazas, and connecting roads."
                    ),
                })

    # Isolated floating prop audit (optional props[] collection)
    if prop_list and (plaza_boxes_all or bldg_boxes_all or road_segs or walk_nodes):
        for pr in prop_list:
            pid = str(pr.get("id", "prop_anon"))
            if pid in allowed_isolated or pr.get("allowIsolated") is True or "x" not in pr or "z" not in pr:
                continue
            px, pz = float(pr["x"]), float(pr["z"])
            d_p = _dist_to_primary_anchors(px, pz, ignore_id=pid)
            for _, _, wbox, _, _ in walk_nodes:
                d_p = min(d_p, _pt_to_box_dist(px, pz, wbox))
            if d_p > max_prop_gap:
                errors.append({
                    "code": "ORPHAN_PROP_ISOLATED",
                    "id": pid,
                    "distanceMeters": round(d_p, 2),
                    "limitMeters": max_prop_gap,
                    "posXZ": [round(px, 2), round(pz, 2)],
                    "message": (
                        f"Prop '{pid}' at ({px:.1f}, {pz:.1f}) is stranded {d_p:.1f}m from any zone, building, road, or walkway (> {max_prop_gap:.0f}m)."
                    ),
                })

    return {
        "passed": len(errors) == 0,
        "errorCount": len(errors),
        "warningCount": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "_clearanceBoxes": clearance_boxes,
        "_splitAxisOverlays": split_axis_overlays,
    }


# ---------------------------------------------------------------------------
# 4. DIAGNOSTIC BLUEPRINT RENDERER (spatial-audit.png)
# ---------------------------------------------------------------------------

def _iter_road_segments(catalog: Dict[str, Any]) -> List[Tuple[str, float, float, float, float, float]]:
    """Yields (road_id, ax, az, bx, bz, width) for both 2-pt segments and multi-point polylines."""
    segs: List[Tuple[str, float, float, float, float, float]] = []
    for idx_r, rd in enumerate(catalog.get("roads", []) or []):
        rid = str(rd.get("id", f"Road_{idx_r}"))
        w = float(rd.get("width", 4.0))
        pts = rd.get("points")
        if isinstance(pts, list) and len(pts) >= 2:
            for k in range(len(pts) - 1):
                segs.append((rid, float(pts[k][0]), float(pts[k][1]), float(pts[k + 1][0]), float(pts[k + 1][1]), w))
        elif all(k in rd for k in ("ax", "az", "bx", "bz")):
            segs.append((rid, float(rd["ax"]), float(rd["az"]), float(rd["bx"]), float(rd["bz"]), w))
    return segs


def _pt_to_seg_dist(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    dx, dz = bx - ax, bz - az
    l2 = dx * dx + dz * dz
    if l2 < 1e-9:
        return math.hypot(px - ax, pz - az)
    t = max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / l2))
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))


def _seg_to_seg_dist(a1x: float, a1z: float, a2x: float, a2z: float, b1x: float, b1z: float, b2x: float, b2z: float) -> float:
    # Check segment intersection first
    def ccw(p1, p2, p3):
        return (p3[1] - p1[1]) * (p2[0] - p1[0]) > (p2[1] - p1[1]) * (p3[0] - p1[0])
    p1, p2, p3, p4 = (a1x, a1z), (a2x, a2z), (b1x, b1z), (b2x, b2z)
    if (ccw(p1, p3, p4) != ccw(p2, p3, p4)) and (ccw(p1, p2, p3) != ccw(p1, p2, p4)):
        return 0.0
    return min(
        _pt_to_seg_dist(a1x, a1z, b1x, b1z, b2x, b2z),
        _pt_to_seg_dist(a2x, a2z, b1x, b1z, b2x, b2z),
        _pt_to_seg_dist(b1x, b1z, a1x, a1z, a2x, a2z),
        _pt_to_seg_dist(b2x, b2z, a1x, a1z, a2x, a2z),
    )


def _pt_to_box_dist(px: float, pz: float, box: Tuple[float, float, float, float]) -> float:
    dx = max(0.0, box[0] - px, px - box[1])
    dz = max(0.0, box[2] - pz, pz - box[3])
    return math.hypot(dx, dz)


def render_audit_png(
    catalog: Dict[str, Any],
    audit: Dict[str, Any],
    constraints_doc: Optional[Dict[str, Any]],
    out_png: Path,
    size: int = 1100,
) -> None:
    if Image is None:
        return
    # Compute tight bounding box across all catalog elements
    xs, zs = [], []
    for col in RECT_COLLECTIONS:
        for it in catalog.get(col, []) or []:
            b = entity_bounds(it)
            xs.extend([b[0], b[1]])
            zs.extend([b[2], b[3]])
    for w in catalog.get("walls", []) or []:
        xs.extend([float(w["ax"]), float(w["bx"])])
        zs.extend([float(w["az"]), float(w["bz"])])
    road_segs = _iter_road_segments(catalog)
    for _, ax, az, bx, bz, _ in road_segs:
        xs.extend([ax, bx])
        zs.extend([az, bz])
    if not xs:
        return

    pad = 14.0
    minx, maxx = min(xs) - pad, max(xs) + pad
    minz, maxz = min(zs) - pad, max(zs) + pad
    span = max(maxx - minx, maxz - minz, 20.0)
    cx, cz = (minx + maxx) * 0.5, (minz + maxz) * 0.5

    def to_px(wx: float, wz: float) -> Tuple[int, int]:
        u = int(((wx - (cx - span * 0.5)) / span) * (size - 40) + 20)
        v = int((1.0 - (wz - (cz - span * 0.5)) / span) * (size - 40) + 20)
        return u, v

    img = Image.new("RGB", (size, size), (22, 26, 32))
    dr = ImageDraw.Draw(img)

    # Background 10m metric grid
    g0x = int(math.floor((cx - span * 0.5) / 10.0) * 10)
    g1x = int(math.ceil((cx + span * 0.5) / 10.0) * 10)
    g0z = int(math.floor((cz - span * 0.5) / 10.0) * 10)
    g1z = int(math.ceil((cz + span * 0.5) / 10.0) * 10)
    for gx in range(g0x, g1x + 1, 10):
        p0, p1 = to_px(gx, g0z), to_px(gx, g1z)
        dr.line([p0, p1], fill=(34, 40, 48), width=1)
    for gz in range(g0z, g1z + 1, 10):
        p0, p1 = to_px(g0x, gz), to_px(g1x, gz)
        dr.line([p0, p1], fill=(34, 40, 48), width=1)

    def draw_box(box: Tuple[float, float, float, float], fill, outline, width=1):
        p0 = to_px(box[0], box[3])
        p1 = to_px(box[1], box[2])
        dr.rectangle([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])], fill=fill, outline=outline, width=width)

    # 0. Vector Road Network (warm ochre dirt corridors + centerlines, L-LAY-06)
    px_per_m = (size - 40) / max(1e-5, span)
    for _, ax, az, bx, bz, rw in road_segs:
        p0, p1 = to_px(ax, az), to_px(bx, bz)
        w_px = max(3, int(round(rw * px_per_m)))
        dr.line([p0, p1], fill=(116, 98, 66), width=w_px)
        r_cap = max(1, w_px // 2)
        dr.ellipse([p0[0] - r_cap, p0[1] - r_cap, p0[0] + r_cap, p0[1] + r_cap], fill=(116, 98, 66))
        dr.ellipse([p1[0] - r_cap, p1[1] - r_cap, p1[0] + r_cap, p1[1] + r_cap], fill=(116, 98, 66))
    for _, ax, az, bx, bz, _ in road_segs:
        dr.line([to_px(ax, az), to_px(bx, bz)], fill=(186, 158, 104), width=1)

    # 1. Plazas, Ponds, Stairs, Bridges
    for pl in catalog.get("plazas", []) or []:
        draw_box(entity_bounds(pl), (78, 84, 92), (120, 128, 138), 1)
    for p in catalog.get("ponds", []) or []:
        draw_box(entity_bounds(p), (34, 108, 96), (72, 185, 165), 2)
    for s in catalog.get("stairs", []) or []:
        draw_box(entity_bounds(s), (168, 120, 62), (240, 186, 98), 1)
    for br in catalog.get("bridges", []) or []:
        draw_box(entity_bounds(br), (128, 84, 46), (220, 160, 96), 2)

    # 2. Entry clearance zones (green = clear, red = blocked)
    for cb in audit.get("_clearanceBoxes", []):
        col = (190, 40, 40) if cb["blocked"] else (36, 124, 68)
        draw_box(cb["box"], None, col, 1)

    # 3. Walls
    for w in catalog.get("walls", []) or []:
        p0 = to_px(float(w["ax"]), float(w["az"]))
        p1 = to_px(float(w["bx"]), float(w["bz"]))
        col = (210, 198, 154) if w.get("kind") == "quay" else (218, 224, 232)
        dr.line([p0, p1], fill=col, width=3)

    # 4. Buildings + Cyan Front Bars
    canonical_front = (constraints_doc or {}).get("canonicalFrontAxis", catalog.get("canonicalFrontAxis", "-Z"))
    for b in catalog.get("buildings", []) or []:
        bb = entity_bounds(b)
        draw_box(bb, (28, 122, 98), (110, 230, 195), 2)
        fx, fz = entity_front_dir(b, canonical_front)
        hx, hz = world_half_extents(b)
        fcx = float(b["x"]) + fx * (hx * abs(fx) + hz * abs(fz))
        fcz = float(b["z"]) + fz * (hx * abs(fx) + hz * abs(fz))
        perp_x, perp_z = -fz * min(hx, hz) * 0.7, fx * min(hx, hz) * 0.7
        dr.line([to_px(fcx - perp_x, fcz - perp_z), to_px(fcx + perp_x, fcz + perp_z)], fill=(20, 245, 255), width=3)
        lp = to_px(float(b["x"]), float(b["z"]))
        dr.text((lp[0] - 24, lp[1] - 6), b["id"][:14], fill=(245, 248, 250))

    # 5. Primary Symmetry Axes (gold) & Mirror Pair connectors (magenta)
    idx = build_index(catalog)
    for pa in (constraints_doc or {}).get("primaryAxes", []) or []:
        ax, val = pa["axis"], float(pa["value"])
        if ax == "x":
            dr.line([to_px(val, minz), to_px(val, maxz)], fill=(255, 212, 64), width=2)
        else:
            dr.line([to_px(minx, val), to_px(maxx, val)], fill=(255, 212, 64), width=2)
    for rule in (constraints_doc or {}).get("constraints", []) or []:
        if rule.get("type", "").upper() == "MIRROR_PAIR":
            lid, rid = rule.get("leftId"), rule.get("rightId")
            if lid in idx and rid in idx:
                la, rb = idx[lid][1], idx[rid][1]
                dr.line([to_px(float(la["x"]), float(la["z"])), to_px(float(rb["x"]), float(rb["z"]))], fill=(242, 88, 215), width=2)

    # 6. Audit Errors (bright RED circles) & Warnings (AMBER circles) + Split Axis Callout
    for sp in audit.get("_splitAxisOverlays", []):
        if sp["axis"] == "x":
            p1, p2 = to_px(sp["v1"], cz), to_px(sp["v2"], cz)
        else:
            p1, p2 = to_px(cx, sp["v1"]), to_px(cx, sp["v2"])
        dr.line([p1, p2], fill=(255, 48, 48), width=4)
        dy_tag = f" dY~{sp['impliedDeltaY']:+.1f}m?" if sp.get("impliedDeltaY") is not None else ""
        dr.text(((p1[0] + p2[0]) // 2 + 12, (p1[1] + p2[1]) // 2 - 18), f"SPLIT {sp['offset']}m{dy_tag}", fill=(255, 96, 96))

    for err in audit.get("errors", []):
        if "posXZ" in err:
            px, py = to_px(err["posXZ"][0], err["posXZ"][1])
            dr.ellipse([px - 14, py - 14, px + 14, py + 14], outline=(255, 48, 48), width=3)
            dr.text((px + 16, py - 6), err["code"], fill=(255, 96, 96))
    for warn in audit.get("warnings", []):
        if "posXZ" in warn:
            px, py = to_px(warn["posXZ"][0], warn["posXZ"][1])
            dr.ellipse([px - 10, py - 10, px + 10, py + 10], outline=(255, 190, 48), width=2)

    # Header banner
    status = "PASS (0 ERRORS)" if audit["passed"] else f"FAIL ({audit['errorCount']} ERRORS)"
    dr.rectangle([0, 0, size, 28], fill=(14, 18, 22))
    dr.text((12, 8), f"SPATIAL ARCHITECTURE AUDIT | {status} | WARNINGS: {audit['warningCount']} | TAN=ROAD  GOLD=AXIS  MAGENTA=MIRROR  CYAN=FRONT  GREEN=CLEAR", fill=(100, 240, 175) if audit["passed"] else (255, 110, 110))

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)


# ---------------------------------------------------------------------------
# 5. BUILT-IN SELF-TEST
# ---------------------------------------------------------------------------

def self_test() -> None:
    raw = {
        "canonicalFrontAxis": "-Z",
        "plazas": [{"id": "MainPlaza", "x": 10.0, "z": 10.0, "width": 16.0, "depth": 16.0}],
        "ponds": [{"id": "Pool", "x": 10.2, "z": 10.0, "width": 6.0, "depth": 6.0}],
        "buildings": [
            {"id": "HeroHall", "x": 9.3, "z": 26.0, "width": 14.0, "depth": 8.0, "height": 9.0, "yawDeg": 0.0},
            {"id": "WingL", "x": -4.2, "z": 15.8, "width": 8.0, "depth": 5.0, "height": 6.0, "yawDeg": 0.0},
            {"id": "WingR", "x": 23.1, "z": 16.9, "width": 8.2, "depth": 5.0, "height": 6.0, "yawDeg": 0.0},
            {"id": "Gate", "x": 10.4, "z": -10.0, "width": 8.0, "depth": 4.0, "height": 6.5, "yawDeg": 0.0},
        ],
        "walls": [
            {"id": "WallL", "ax": -10.0, "az": -10.4, "bx": 5.5, "bz": -10.2},
            {"id": "WallR", "ax": 14.8, "az": -9.7, "bx": 30.0, "bz": -9.9},
            {"id": "WallW", "ax": -10.4, "az": -9.2, "bx": -10.2, "bz": 20.0},
        ],
        "stairs": [
            {"id": "StairMain", "x": 9.5, "z": 1.1, "width": 6.0, "length": 2.4, "rise": 0.8, "yawDeg": 0.0},
        ],
    }
    rules = {
        "maxDriftMeters": 2.0,
        "primaryAxes": [{"id": "Main", "axis": "x", "value": 10.0}],
        "constraints": [
            {"type": "AXIS_ALIGN", "axisId": "Main", "targets": ["MainPlaza", "Pool", "HeroHall", "Gate"]},
            {"type": "MIRROR_PAIR", "axisId": "Main", "leftId": "WingL", "rightId": "WingR", "syncSize": True},
            {"type": "FLUSH_STAIR", "stairId": "StairMain", "anchorId": "MainPlaza", "anchorEdge": "minZ"},
            {"type": "WALL_OPENING_SYMMETRY", "lineAxis": "z", "gateId": "Gate", "leftWallId": "WallL", "rightWallId": "WallR"},
            {"type": "WALL_CLOSE_CORNER", "wallA": "WallL", "endA": "a", "wallB": "WallW", "endB": "a"},
        ],
        "hierarchyTiers": [
            {"label": "Hero", "ids": ["HeroHall"]},
            {"label": "Wings", "ids": ["WingL", "WingR"]},
        ],
    }
    analysis = analyze_catalog(raw)
    assert analysis["summary"]["mirrorPairsFound"] >= 1, f"Expected mirror candidate: {analysis}"

    solved, meta = solve_constraints(raw, rules)
    assert meta["constraintsApplied"] == 5
    assert len(meta["driftViolations"]) == 0, f"Unexpected drift: {meta['driftViolations']}"
    sidx = build_index(solved)
    assert sidx["HeroHall"][1]["x"] == 10.0
    assert abs((sidx["WingL"][1]["x"] + sidx["WingR"][1]["x"]) * 0.5 - 10.0) < 1e-4
    assert sidx["WingL"][1]["z"] == sidx["WingR"][1]["z"]
    assert sidx["WallL"][1]["ax"] == sidx["WallW"][1]["ax"]
    assert sidx["WallL"][1]["az"] == sidx["WallW"][1]["az"]

    audit = audit_catalog(solved, rules)
    assert audit["passed"], f"Expected audit PASS: {audit}"

    # Plausibility Audit Regression Tests (Parallax split axis, Wall step jog, Enclosure asymmetry, Steep stair)
    bad_calib = {"azimuthDeg": 45.0, "elevationDeg": 30.6508}
    bad_cat = copy.deepcopy(solved)
    bad_cat["walls"].append({"id": "WallW_High", "ax": -7.4, "az": 20.0, "bx": -7.4, "bz": 40.0, "yOffset": 2.2})
    bad_cat["walls"][0]["ax"] = -2.0  # shorten WallL so gate is strongly asymmetric vs WallR
    bad_cat["stairs"].append({"id": "StairSteep", "x": 10.0, "z": -5.0, "width": 4.0, "length": 2.5, "rise": 3.0, "yawDeg": 0.0})
    bad_rules = copy.deepcopy(rules)
    bad_rules["primaryAxes"].append({"id": "LowerSplit", "axis": "x", "value": 13.9})
    bad_audit = audit_catalog(bad_cat, bad_rules, bad_calib)
    err_codes = {e["code"] for e in bad_audit["errors"]}
    warn_codes = {w["code"] for w in bad_audit["warnings"]}
    assert not bad_audit["passed"], "Expected plausibility audit FAIL on split axis & wall step jog"
    assert "SUSPECT_SPLIT_AXIS" in err_codes, err_codes
    assert "WALL_STEP_JOG" in err_codes, err_codes
    assert "ENCLOSURE_ASYMMETRY" in warn_codes, warn_codes
    assert "STAIR_SLOPE_IMPLAUSIBLE" in warn_codes, warn_codes
    split_err = [e for e in bad_audit["errors"] if e["code"] == "SUSPECT_SPLIT_AXIS"][0]
    assert abs(split_err["impliedDeltaY"] - (-3.27)) < 0.05, split_err

    # Opt-out justification clears SUSPECT_SPLIT_AXIS when architectural dog-leg is genuinely intentional
    bad_rules["primaryAxes"][-1]["intentionalAxisShiftReason"] = "Verified Zhaobi screen wall dog-leg"
    ok_split = audit_catalog(solved, bad_rules, bad_calib)
    assert "SUSPECT_SPLIT_AXIS" not in {e["code"] for e in ok_split["errors"]}

    # L-LAY-05 Regression Tests: HERO_GATE_AVENUE_CHOKED & BUILDING_TOO_CLOSE
    pinch_cat = copy.deepcopy(solved)
    pinch_cat["buildings"].append({"id": "ChokingShop", "x": 10.0, "z": -16.5, "width": 6.0, "depth": 4.0, "height": 4.2, "yawDeg": 0.0})
    pinch_cat["buildings"].append({"id": "PinchedInn", "x": 2.6, "z": -16.5, "width": 8.0, "depth": 4.0, "height": 5.5, "yawDeg": 0.0})
    pinch_audit = audit_catalog(pinch_cat, rules)
    assert "HERO_GATE_AVENUE_CHOKED" in {e["code"] for e in pinch_audit["errors"]}, pinch_audit["errors"]
    assert "BUILDING_TOO_CLOSE" in {w["code"] for w in pinch_audit["warnings"]}, pinch_audit["warnings"]

    # L-LAY-06 Regression Tests: ROAD_NETWORK_DISCONNECTED, DOOR_DISCONNECTED_FROM_ROAD & BUILDING_ON_ROAD
    road_cat = copy.deepcopy(solved)
    road_cat["roads"] = [
        {"id": "MainSpine", "width": 5.0, "points": [[10.0, 2.0], [10.0, -25.0]]},
        {"id": "OrphanTrail", "width": 3.0, "points": [[-40.0, -40.0], [-55.0, -40.0]]},
    ]
    road_cat["buildings"].append({"id": "StrandedHut", "x": 40.0, "z": -15.0, "width": 4.0, "depth": 4.0, "height": 3.5, "yawDeg": 0.0})
    road_cat["buildings"].append({"id": "RoadBlocker", "x": 10.0, "z": -22.0, "width": 4.0, "depth": 4.0, "height": 3.5, "yawDeg": 0.0})
    road_audit = audit_catalog(road_cat, rules)
    r_codes = {e["code"] for e in road_audit["errors"]}
    assert "ROAD_NETWORK_DISCONNECTED" in r_codes, r_codes
    assert "DOOR_DISCONNECTED_FROM_ROAD" in r_codes, r_codes
    assert "BUILDING_ON_ROAD" in r_codes, r_codes

    # L-LAY-10 Regression Test: DOOR_FACING_PERIMETER_WALL & BUILDING_BACK_TO_MAIN_ROAD
    front_cat = copy.deepcopy(solved)
    front_cat["roads"] = [
        {"id": "MainStreet", "width": 5.0, "points": [[-10.0, -15.0], [30.0, -15.0]]},
        {"id": "FakeBackAlley", "width": 3.8, "points": [[-5.0, -25.0], [5.0, -25.0]]},
    ]
    front_cat["walls"].append({"id": "SouthPerimeter", "ax": -10.0, "az": -27.5, "bx": 30.0, "bz": -27.5})
    front_cat["buildings"].append({"id": "BackwardsShop", "x": 0.0, "z": -21.0, "width": 6.0, "depth": 4.0, "height": 4.0, "yawDeg": 0.0})
    front_audit = audit_catalog(front_cat, rules)
    assert "DOOR_FACING_PERIMETER_WALL" in {e["code"] for e in front_audit["errors"]}, front_audit["errors"]
    # Rotating BackwardsShop 180 deg to face MainStreet clears the frontage error!
    front_cat["buildings"][-1]["yawDeg"] = 180.0
    front_cat["roads"].pop()  # remove fake back-alley
    front_ok = audit_catalog(front_cat, rules)
    assert "DOOR_FACING_PERIMETER_WALL" not in {e["code"] for e in front_ok["errors"]}, front_ok["errors"]

    # L-LAY-05 Regression Test: BUILDING_WALL_INTERSECTION (watchtower accidentally placed ON front wall centerline)
    tower_cat = copy.deepcopy(solved)
    tower_cat["buildings"].append({"id": "WatchTower_L", "x": -2.0, "z": -9.8, "width": 2.6, "depth": 2.6, "height": 6.0, "yawDeg": 180.0})
    tower_audit = audit_catalog(tower_cat, rules)
    assert "BUILDING_WALL_INTERSECTION" in {e["code"] for e in tower_audit["errors"]}, tower_audit["errors"]
    tower_cat["buildings"][-1]["z"] = -7.2  # move cleanly inside behind WallL
    tower_ok = audit_catalog(tower_cat, rules)
    assert "BUILDING_WALL_INTERSECTION" not in {e["code"] for e in tower_ok["errors"]}, tower_ok["errors"]

    # L-LAY-12 self-test: water-bearing terrain mask catches untagged roads & fabricated dry-land boardwalks
    water_mask = {
        "gridSize": 10,
        "worldMinX": -50.0, "worldMaxX": 50.0,
        "worldMinZ": -50.0, "worldMaxZ": 50.0,
        "rowsBottomUp": ["WWWWWWWWWW" if r < 3 else "LLLLLLLLLL" for r in range(10)],
    }
    cat_dry_bw = {
        "plazas": [], "buildings": [], "walls": [], "ponds": [],
        "roads": [
            {"id": "Untagged_Road", "width": 4.0, "points": [[-20, -35], [20, -35]]},
            {"id": "Fake_Dry_Boardwalk", "surface": "boardwalk", "width": 4.5, "points": [[-30, 20], [30, 20]]},
            {"id": "Real_Water_Boardwalk", "surface": "boardwalk", "width": 4.5, "points": [[-20, -35], [20, -35]]},
        ],
    }
    dry_audit = audit_catalog(cat_dry_bw, terrain_mask_doc=water_mask)
    dry_codes = {e["code"] for e in dry_audit["errors"]}
    assert "ROAD_MISSING_SURFACE_TYPE" in dry_codes, dry_audit["errors"]
    assert "FABRICATED_DRY_LAND_BOARDWALK" in dry_codes, dry_audit["errors"]
    # Retyping dry path to land_trail passes cleanly
    cat_dry_bw["roads"][0]["surface"] = "boardwalk"
    cat_dry_bw["roads"][1]["surface"] = "land_trail"
    clean_water_audit = audit_catalog(cat_dry_bw, terrain_mask_doc=water_mask)
    clean_codes = {e["code"] for e in clean_water_audit["errors"]}
    assert "ROAD_MISSING_SURFACE_TYPE" not in clean_codes and "FABRICATED_DRY_LAND_BOARDWALK" not in clean_codes, clean_water_audit["errors"]

    # Pillar 5 self-test: Orphan floating boardwalk/bridge segments & stranded isolated props MUST fail hard!
    orphan_cat = copy.deepcopy(solved)
    orphan_cat["bridges"] = [
        {"id": "Anchored_Bridge", "x": 10.0, "z": -12.5, "width": 4.0, "depth": 3.0, "yawDeg": 0.0},
        {"id": "Floating_NW_Boardwalk", "x": -75.0, "z": 68.0, "width": 4.0, "depth": 8.0, "yawDeg": 0.0},
    ]
    orphan_cat["props"] = [
        {"id": "Dock_Lantern_Ok", "x": 10.5, "z": -12.0},
        {"id": "Stranded_Floating_Prop", "x": -95.0, "z": 90.0},
    ]
    orphan_audit = audit_catalog(orphan_cat, rules)
    orph_codes = {e["code"] for e in orphan_audit["errors"]}
    assert "ORPHAN_WALKWAY_SEGMENT" in orph_codes, orphan_audit["errors"]
    assert "ORPHAN_PROP_ISOLATED" in orph_codes, orphan_audit["errors"]
    # Removing floating segments restores PASS
    orphan_cat["bridges"].pop()
    orphan_cat["props"].pop()
    orphan_ok = audit_catalog(orphan_cat, rules)
    assert orphan_ok["passed"], orphan_ok

    with tempfile.TemporaryDirectory(prefix="u3d-spatial-test-") as tmp:
        out_png = Path(tmp) / "audit.png"
        render_audit_png(solved, audit, rules, out_png, size=512)
        if Image is not None:
            assert out_png.is_file() and out_png.stat().st_size > 200
    print("PASS spatial_layout_solver self-test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, help="Input placement-catalog.json")
    parser.add_argument("--constraints", type=Path, default=None, help="Input spatial-constraints.json")
    parser.add_argument("--calib", type=Path, default=None, help="Optional camera-calibration.json for isometric occlusion check")
    parser.add_argument("--terrain-mask", type=Path, default=None, help="Optional terrain-mask.json for L-LAY-12 dry-land boardwalk audit")
    parser.add_argument("--analyze", action="store_true", help="Auto-detect candidate symmetry axes and mirror pairs")
    parser.add_argument("--out-catalog", type=Path, default=None, help="Output regularized placement-catalog.json")
    parser.add_argument("--out-report", type=Path, default=None, help="Output JSON report (analysis + solve + audit)")
    parser.add_argument("--out-audit-png", type=Path, default=None, help="Output diagnostic architectural blueprint PNG")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    if not args.catalog or not args.catalog.is_file():
        parser.error("Provide a valid --catalog path or --self-test")

    raw = json.loads(args.catalog.read_text(encoding="utf-8"))
    constraints = json.loads(args.constraints.read_text(encoding="utf-8")) if args.constraints and args.constraints.is_file() else None
    calib = json.loads(args.calib.read_text(encoding="utf-8")) if args.calib and args.calib.is_file() else None
    terrain_mask = json.loads(args.terrain_mask.read_text(encoding="utf-8")) if args.terrain_mask and args.terrain_mask.is_file() else None

    report: Dict[str, Any] = {"sourceCatalog": args.catalog.as_posix()}
    if args.analyze or constraints is None:
        report["analysis"] = analyze_catalog(raw, calib_doc=calib)

    active = raw
    if constraints is not None:
        active, solve_meta = solve_constraints(raw, constraints)
        report["solve"] = solve_meta
        if args.out_catalog:
            args.out_catalog.parent.mkdir(parents=True, exist_ok=True)
            args.out_catalog.write_text(json.dumps(active, indent=2), encoding="utf-8")

    audit = audit_catalog(active, constraints, calib, terrain_mask_doc=terrain_mask)
    if constraints is not None and report["solve"]["driftViolations"]:
        audit["errors"].extend(report["solve"]["driftViolations"])
        audit["errorCount"] = len(audit["errors"])
        audit["passed"] = False

    if args.out_audit_png:
        render_audit_png(active, audit, constraints, args.out_audit_png)

    clean_audit = {k: v for k, v in audit.items() if not k.startswith("_")}
    report["audit"] = clean_audit

    if args.out_report:
        args.out_report.parent.mkdir(parents=True, exist_ok=True)
        args.out_report.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
