#!/usr/bin/env python3
"""
Export one plot-sized patch of a **ULS (drone LiDAR) cloud** into the web formats of PLAN.md §5.

    python3 tools/prepare_plot_uls.py testdata/pnw_zenmusel3_cloud0 public/data/plots/pnw_l3_p01 \
        --cloud cloud0 --bbox 619485 5045682 619535 5045732 --name "Plot CG-01"

This is the Zenmuse L3 sibling of `prepare_plot.py` (which handles the TLS backpack pipeline).
Same output contract, different input pipeline — the two share only the low-level helpers imported
from `prepare_plot`.

Input (ForestFormer3D → WoodCls → ForestToolkit `drone` stage output dir):
    stems/<cloud>_ff3d_stem.laz            xyz + real RGB + semantic/instance/stem labels (preferred;
                                           needs `laspy[lazrs]`)
    tree_params_<cloud>/input/<cloud>_ff3d_stem.ply
                                           same points without colour (fallback; pure numpy)
    tree_params_<cloud>/drone/dtm.ply      1 m ground model                           (required)
    tree_params_<cloud>/trees.csv          per-tree measurements                      (required)
    tree_params_<cloud>/drone/stem_profiles.csv
                                           stem diameter every 0.5 m → DBH rings      (optional)
    tree_params_<cloud>/trees/<id>/stem_mesh.ply
                                           fitted stem mesh → QSM model               (optional)

Output (plot dir): plot.json, cloud.json + cloud.bin, trees.json, dtm.glb, media/qsm/.
No trajectory.json, camera.json or video: a drone capture has no walked path and no rig cameras,
so the viewer's replay layers stay hidden (they already no-op when `trajectory` is null).

### How this differs from the TLS export

| | TLS (`prepare_plot.py`) | ULS (this tool) |
|---|---|---|
| colour | synthesised from class + height | **real RGB** from the L3, when the .laz is readable |
| tSeen | distance to the walked trajectory | normalised per-point GPS time (inert without a trajectory) |
| trees.csv schema | `fp_*` / `qsm_*` columns | `valid` / `dbh_cm` / `ds_*` columns |
| "QSM" column | a real QSM run | the drone **stem fit** (`ds_*`), which is this pipeline's `primary_qsm` |
| biomass | from the pipeline | derived: stem volume × `--wood-density` (see `biomassSource` in plot.json) |
| spacing flags | from the pipeline | derived from nearest-neighbour distance vs `--target-sph` |
| extent | the whole capture | one plot-sized patch cut out of a multi-hectare cloud |

Every derived quantity is recorded under `plot.json → derived` so the UI's numbers stay traceable.

Dependencies: numpy, scipy; `laspy[lazrs]` for real colour (optional).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import Delaunay, cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_plot import (  # noqa: E402
    CLASS_NAMES,
    Ground,
    clean,
    export_cloud,
    fbm,
    lerp,
    log,
    num,
    read_ply,
    truthy,
    vertex_normals,
    write_glb,
    write_json,
)

T_SEEN_NEVER = 65535
# The ULS DTM is a 1 m grid, so its Delaunay diagonals are ~1.41 m; 1.0 m (the TLS value) would
# throw away every diagonal triangle.
DTM_MAX_EDGE_M = 1.8
# Keep DTM vertices only this close to an observed ground point, so the mesh stops at the data.
DTM_NEAR_GROUND_M = 1.5
# Rings drawn around the fitted stem at breast height, as offsets in metres from 1.3 m.
DBH_RING_OFFSETS_M = (-0.10, -0.05, 0.0, 0.05, 0.10)
RING_SEGMENTS = 48
# GPS week rollover-free epoch: LAS "adjusted standard GPS time" = GPS time − 1e9.
GPS_EPOCH_UNIX = 315964800  # 1980-01-06T00:00:00Z
GPS_LEAP_SECONDS = 18


# ════════════════════════════════ point input ════════════════════════════════

class Patch:
    """Points of one plot patch, in source (UTM) coordinates."""

    def __init__(self, xyz, sem, inst, stem, rgb, gps, source: str):
        self.xyz, self.sem, self.inst, self.stem = xyz, sem, inst, stem
        self.rgb, self.gps, self.source = rgb, gps, source

    def __len__(self) -> int:
        return len(self.xyz)


def _in_box(x, y, box) -> np.ndarray:
    x0, y0, x1, y1 = box
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def read_patch_laz(path: Path, box, keep_ids: set[int] | None) -> Patch:
    """Crop the stem .laz to the box (plus whole trees whose base is inside it) — keeps real RGB."""
    import laspy

    cols = defaultdict(list)
    kept = 0
    with laspy.open(str(path)) as f:
        total = f.header.point_count
        for chunk in f.chunk_iterator(4_000_000):
            x, y = np.asarray(chunk.x), np.asarray(chunk.y)
            m = _in_box(x, y, box)
            if keep_ids:
                inst_all = np.asarray(chunk.instance_pred).astype(np.int32)
                m |= np.isin(inst_all, list(keep_ids))
            if not m.any():
                continue
            kept += int(m.sum())
            cols["xyz"].append(np.column_stack([x[m], y[m], np.asarray(chunk.z)[m]]))
            cols["sem"].append(np.asarray(chunk.semantic_pred)[m].astype(np.int16))
            cols["inst"].append(np.asarray(chunk.instance_pred)[m].astype(np.int32))
            cols["stem"].append(np.asarray(chunk.stem_pred)[m].astype(np.int16))
            cols["rgb"].append(np.column_stack([np.asarray(chunk.red)[m], np.asarray(chunk.green)[m],
                                                np.asarray(chunk.blue)[m]]).astype(np.uint16))
            cols["gps"].append(np.asarray(chunk.gps_time)[m].astype(np.float64))
    log(f"points: {kept:,} of {total:,} from {path.name} (with RGB)")
    return Patch(np.concatenate(cols["xyz"]), np.concatenate(cols["sem"]), np.concatenate(cols["inst"]),
                 np.concatenate(cols["stem"]), np.concatenate(cols["rgb"]), np.concatenate(cols["gps"]),
                 path.name)


def read_patch_ply(path: Path, box, keep_ids: set[int] | None) -> Patch:
    """Fallback: the pipeline's PLY copy of the same cloud. No colour, no GPS time."""
    v, _ = read_ply(path)
    x, y = v["x"], v["y"]
    m = _in_box(x, y, box)
    inst_all = v["instance_pred"].astype(np.int32)
    if keep_ids:
        m |= np.isin(inst_all, list(keep_ids))
    log(f"points: {int(m.sum()):,} of {len(v):,} from {path.name} (no RGB — colour will be synthesised)")
    return Patch(np.column_stack([x[m], y[m], v["z"][m]]), v["semantic_pred"][m].astype(np.int16),
                 inst_all[m], v["stem_pred"][m].astype(np.int16), None, None, path.name)


# ════════════════════════════════ colour ════════════════════════════════

def colors_from_rgb(rgb16: np.ndarray, gamma: float) -> np.ndarray:
    """16-bit LAS colour → 8-bit sRGB, white-balanced on the bright end so the scan isn't muddy."""
    rgb = rgb16.astype(np.float64)
    hi = np.percentile(rgb.reshape(-1), 99.5)
    lo = np.percentile(rgb.reshape(-1), 1.0)
    span = max(hi - lo, 1.0)
    out = np.clip((rgb - lo) / span, 0, 1)
    if abs(gamma - 1.0) > 1e-6:
        out = out ** (1.0 / gamma)
    return np.clip(np.round(out * 255), 0, 255).astype(np.uint8)


# ════════════════════════════════ trees ════════════════════════════════

def read_trees_csv(path: Path) -> list[dict]:
    with open(path) as f:
        return list(csv.DictReader(f))


def load_stem_profiles(path: Path, ids: set[int]) -> dict[int, np.ndarray]:
    """instance_id → (n, 5) array of [height_m, diameter_cm, x, y, z], sorted by height."""
    if not path.exists():
        return {}
    rows: dict[int, list] = defaultdict(list)
    with open(path) as f:
        for r in csv.DictReader(f):
            tid = int(r["instance_id"])
            if tid not in ids:
                continue
            vals = [num(r["height_m"]), num(r["diameter_cm"]), num(r["x"]), num(r["y"]), num(r["z"])]
            if any(v is None for v in vals):
                continue
            rows[tid].append(vals)
    out = {}
    for tid, rs in rows.items():
        a = np.array(sorted(rs, key=lambda v: v[0]), float)
        if len(a) >= 2:
            out[tid] = a
    return out


def dbh_rings_from_profile(prof: np.ndarray, offset: np.ndarray) -> tuple[list[dict], int] | None:
    """Five circles 5 cm apart around the fitted stem centre at breast height (contract §5.4)."""
    h, d, cx, cy, cz = prof[:, 0], prof[:, 1], prof[:, 2], prof[:, 3], prof[:, 4]
    if h[0] > 1.3 or h[-1] < 1.3:
        return None
    # Stem axis near breast height, from the fitted centre line.
    near = (h >= 0.3) & (h <= 3.3)
    pts = np.column_stack([cx, cy, cz])[near if near.sum() >= 2 else slice(None)]
    axis = pts[-1] - pts[0]
    n = np.linalg.norm(axis)
    normal = (axis / n) if n > 1e-6 else np.array([0.0, 0.0, 1.0])
    if normal[2] < 0:
        normal = -normal

    rings = []
    for off in DBH_RING_OFFSETS_M:
        hh = 1.3 + off
        if hh < h[0] or hh > h[-1]:
            return None
        center = np.array([np.interp(hh, h, cx), np.interp(hh, h, cy), np.interp(hh, h, cz)]) - offset
        rings.append({
            "center": [round(float(v), 4) for v in center],
            "normal": [round(float(v), 5) for v in normal],
            "radiusM": round(float(np.interp(hh, h, d)) / 200.0, 4),  # cm diameter → m radius
        })
    rings.sort(key=lambda r: r["center"][2])
    return rings, DBH_RING_OFFSETS_M.index(0.0)


def spacing_flags(trees: list[dict], target_sph: float) -> tuple[int, int]:
    """
    The ULS pipeline reports no spacing decision, so derive one the way a cruiser would:
    the target stocking gives a nominal square spacing (√(10000 / sph)); a valid tree whose nearest
    valid neighbour is closer than that is 'crowded', and the smaller stem of a crowded pair is the
    one marked for thinning. Mutates `trees`; returns (n_crowded, n_thin).
    """
    min_spacing = math.sqrt(10_000.0 / target_sph)
    valid = [t for t in trees if t["valid"]]
    size = {t["id"]: (t["dbhCm"] or 0.0, t["heightM"] or 0.0) for t in valid}
    for t in trees:
        t["wellSpaced"] = True
        t["thinRemove"] = False
    for t in valid:
        nn, d = t["nnId"], t["nnDistM"]
        if d is None or d >= min_spacing:
            continue
        t["wellSpaced"] = False
        # Keep the bigger stem of the pair; ties break on id so the choice is stable. When the
        # neighbour sits outside the patch we can't compare the pair, so the tree is crowded but
        # never flagged for removal — guessing there would mark edge trees arbitrarily.
        other = size.get(nn)
        if other is None:
            continue
        if size[t["id"]] < other or (size[t["id"]] == other and t["id"] > nn):
            t["thinRemove"] = True
    return sum(not t["wellSpaced"] for t in trees), sum(t["thinRemove"] for t in trees)


def export_trees(out: Path, rows: list[dict], ids: set[int], offset: np.ndarray, ground: Ground,
                 centroids: dict, profiles: dict, src_trees: Path, species: str, density: float,
                 target_sph: float, with_qsm: bool) -> tuple[list[dict], int, int]:
    """ULS trees.csv → trees.json (contract §5.4). Columns are mapped in the docstring's table."""
    if with_qsm:
        (out / "media" / "qsm").mkdir(parents=True, exist_ok=True)
    trees, n_rings, n_mesh = [], 0, 0
    for r in rows:
        tid = int(r["instance_id"])
        if tid not in ids:
            continue
        valid = truthy(r["valid"])
        base = [num(r["base_x"]), num(r["base_y"]), num(r["base_z"])]
        top = [num(r["top_x"]), num(r["top_y"]), num(r["top_z"])]
        if base[0] is None:
            if tid not in centroids:
                continue
            cx, cy = centroids[tid]
            base = [cx, cy, float(ground(cx, cy)[0])]
        if top[0] is None:
            top = list(base)

        volume = num(r["volume_m3"])
        biomass = volume * density if volume is not None else None
        carbon = biomass * 0.5 if biomass is not None else None
        nn_id = num(r["nn_id"])
        grade = (r.get("ds_grade") or "").strip()
        # The drone stem fit is this pipeline's `primary_qsm`, so it fills the viewer's QSM column.
        tree = {
            "id": tid, "valid": valid, "species": species,
            "base": [round(base[i] - offset[i], 3) for i in range(3)],
            "top": [round(top[i] - offset[i], 3) for i in range(3)],
            "dbhCm": num(r["dbh_cm"]), "dbhCmQsm": num(r["ds_dbh_cm"]),
            # 'none' means no stem fit at all — show no confidence badge rather than "Confidence none".
            "dbhConfidence": grade if grade and grade != "none" else None,
            "heightM": num(r["height_m"]), "heightMQsm": num(r["ds_height_m"]),
            "basalAreaM2": num(r["basal_area_m2"]), "volumeM3": volume,
            "biomassKg": biomass, "carbonKg": carbon,
            "co2eKg": carbon * 3.667 if carbon is not None else None,
            "crownRadiusM": num(r["crown_radius_m"]), "stemTiltDeg": num(r["ds_stem_lean_deg"]),
            "nnDistM": num(r["nn_dist_m"]), "nnId": int(nn_id) if nn_id is not None else None,
            "wellSpaced": True, "thinRemove": False,
            # Grades A/B carry a reported diameter; C fitted a stem but withheld it; none had no fit.
            "qsmStatus": {"A": "ok", "B": "ok", "C": "partial"}.get(grade, "no_tree" if valid else "not_run"),
            "nPoints": int(float(r["n_points"] or 0)),
        }
        if not valid and r["reject_reason"]:
            tree["rejectReason"] = r["reject_reason"]
        if tid in profiles:
            got = dbh_rings_from_profile(profiles[tid], offset)
            if got:
                tree["dbhRings"], tree["dbhRingIndex"] = got
                n_rings += 1
        mesh = src_trees / str(tid) / "stem_mesh.ply"
        if with_qsm and mesh.exists():
            v, tri = read_ply(mesh)
            if tri is not None and len(tri):
                p = np.column_stack([v["x"], v["y"], v["z"]]).astype(float) - offset
                cols = np.column_stack([v["red"], v["green"], v["blue"]]) if "red" in v.dtype.names else None
                write_glb(out / "media" / "qsm" / f"{tid}.glb", p, tri, cols, vertex_normals(p, tri))
                tree["qsmMesh"] = f"media/qsm/{tid}.glb"
                n_mesh += 1
        trees.append(tree)

    n_crowded, n_thin = spacing_flags(trees, target_sph)
    write_json(out / "trees.json", [{k: clean(v) for k, v in t.items()} for t in trees])
    log(f"trees.json: {len(trees)} ({sum(t['valid'] for t in trees)} valid, {n_rings} DBH ring sets, "
        f"{n_mesh} stem meshes, {n_crowded} crowded, {n_thin} to thin)")
    return trees, n_crowded, n_thin


# ════════════════════════════════ ground mesh ════════════════════════════════

def export_dtm(out: Path, dtm_xyz: np.ndarray, offset: np.ndarray, ground_xy: np.ndarray, seed: int) -> None:
    near, _ = cKDTree(ground_xy[:: max(1, len(ground_xy) // 400_000)]).query(
        dtm_xyz[:, :2], distance_upper_bound=DTM_NEAR_GROUND_M)
    dtm_xyz = dtm_xyz[np.isfinite(near)]
    if len(dtm_xyz) < 4:
        log("dtm.glb: too few ground cells, skipped")
        return
    tri = Delaunay(dtm_xyz[:, :2]).simplices
    p = dtm_xyz[tri]
    edge = np.max([np.linalg.norm(p[:, i, :2] - p[:, (i + 1) % 3, :2], axis=1) for i in range(3)], axis=0)
    tri = tri[edge <= DTM_MAX_EDGE_M]
    pos = dtm_xyz - offset
    fine = fbm(pos[:, 0] / 0.8, pos[:, 1] / 0.8, seed + 9)
    cols = np.clip(lerp((70, 92, 46), (128, 140, 78), fine), 0, 255).astype(np.uint8)
    write_glb(out / "dtm.glb", pos, tri.astype(np.uint32), cols, vertex_normals(pos, tri))
    log(f"dtm.glb: {len(pos):,} verts, {len(tri):,} tris")


# ════════════════════════════════ summary ════════════════════════════════

def summarize(trees: list[dict], area_m2: float, n_crowded: int, n_thin: int, density: float) -> dict:
    """
    PlotSummary (§5.2) recomputed **for this patch** — the pipeline's plot_summary.json covers the
    whole multi-hectare cloud and would be wrong here. Formulas follow RESULTS_DOCUMENTATION §6.1:
    DBH statistics, basal area and volume count only trees with a reported DBH (grades A and B).
    """
    ha = area_m2 / 10_000.0
    valid = [t for t in trees if t["valid"]]
    dbh = np.array([t["dbhCm"] for t in valid if t["dbhCm"] is not None], float)
    hgt = np.array([t["heightM"] for t in valid if t["heightM"] is not None], float)
    ba = float(np.nansum([t["basalAreaM2"] or 0.0 for t in valid]))
    vol = float(np.nansum([t["volumeM3"] or 0.0 for t in valid]))
    biomass_t = vol * density / 1000.0
    carbon_t = biomass_t * 0.5

    def r(v, d=4):
        return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), d)

    return {
        "plotAreaM2": r(area_m2, 2), "nInstances": len(trees), "nValidTrees": len(valid),
        "nRejected": len(trees) - len(valid), "stemsPerHa": r(len(valid) / ha, 2),
        "dbhCmMean": r(dbh.mean() if len(dbh) else 0), "dbhCmMedian": r(np.median(dbh) if len(dbh) else 0),
        "dbhCmMin": r(dbh.min() if len(dbh) else 0), "dbhCmMax": r(dbh.max() if len(dbh) else 0),
        "quadraticMeanDbhCm": r(math.sqrt((dbh ** 2).mean()) if len(dbh) else 0),
        "heightMMean": r(hgt.mean() if len(hgt) else 0), "heightMMax": r(hgt.max() if len(hgt) else 0),
        "basalAreaM2": r(ba), "basalAreaM2PerHa": r(ba / ha),
        "woodVolumeM3": r(vol), "woodVolumeM3PerHa": r(vol / ha),
        "biomassT": r(biomass_t), "biomassTPerHa": r(biomass_t / ha),
        "carbonT": r(carbon_t), "co2eT": r(carbon_t * 3.667),
        "nSpacingConflictTrees": n_crowded, "nThinningRemove": n_thin,
    }


def utm_to_wgs84(x: np.ndarray, y: np.ndarray, epsg: int):
    """UTM easting/northing → (lon, lat). Uses pyproj when available, else a local tangent plane."""
    try:
        from pyproj import Transformer
        tr = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True)
        return tr.transform(x, y)
    except Exception:  # noqa: BLE001 — geo is cosmetic (map pin), never used for measurement
        return None


def gps_to_iso(gps_time: float, tz_offset_h: float) -> str:
    """LAS adjusted standard GPS time → local ISO 8601 (the L3 writes adjusted time)."""
    import datetime as dt
    unix = (gps_time + 1e9) + GPS_EPOCH_UNIX - GPS_LEAP_SECONDS
    tz = dt.timezone(dt.timedelta(hours=tz_offset_h))
    return dt.datetime.fromtimestamp(unix, tz).replace(microsecond=0).isoformat()


# ════════════════════════════════ main ════════════════════════════════

def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path, help="ULS results dir, e.g. testdata/pnw_zenmusel3_cloud0")
    ap.add_argument("out", type=Path, help="plot dir, e.g. public/data/plots/pnw_l3_p01")
    ap.add_argument("--cloud", default="cloud0", help="which cloud in the results dir")
    ap.add_argument("--bbox", type=float, nargs=4, metavar=("X0", "Y0", "X1", "Y1"), required=True,
                    help="patch bounds in source (UTM) metres")
    ap.add_argument("--name", default="Plot CG-01")
    ap.add_argument("--species", default="Unclassified", help="ULS gives no species attribution")
    ap.add_argument("--device", default="DJI Zenmuse L3 (ULS)")
    ap.add_argument("--operator", default="Drone crew")
    ap.add_argument("--wood-density", type=float, default=450.0,
                    help="basic density kg/m3 used to derive biomass from stem volume")
    ap.add_argument("--target-sph", type=float, default=600.0, help="target stocking, drives the spacing flags")
    ap.add_argument("--epsg", type=int, default=32610, help="source CRS (WGS84 / UTM 10N for the PNW cloud)")
    ap.add_argument("--tz", type=float, default=-8.0, help="local UTC offset for the capture date")
    ap.add_argument("--points", type=int, default=0, help="random subsample size (0 = all)")
    ap.add_argument("--rgb-gamma", type=float, default=1.3, help=">1 lifts the shadows of the real colour")
    ap.add_argument("--edge-trees", action="store_true", default=True,
                    help="also keep the full crowns of trees rooted inside the patch (default)")
    ap.add_argument("--no-edge-trees", dest="edge_trees", action="store_false")
    ap.add_argument("--no-qsm", action="store_true", help="skip per-tree stem meshes")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args(argv)
    src, out, box = args.src, args.out, tuple(args.bbox)
    t0 = time.time()
    params = src / f"tree_params_{args.cloud}"
    for p in (params / "trees.csv", params / "drone" / "dtm.ply"):
        if not p.exists():
            ap.error(f"missing required input: {p}")

    out.mkdir(parents=True, exist_ok=True)
    for p in out.iterdir():
        shutil.rmtree(p) if p.is_dir() else p.unlink()

    # ── which trees belong to the plot: stem base inside the patch (the usual stem-in rule) ──
    rows = read_trees_csv(params / "trees.csv")
    plot_ids = set()
    for r in rows:
        bx, by = num(r["base_x"]), num(r["base_y"])
        if bx is not None and by is not None and _in_box(np.array([bx]), np.array([by]), box)[0]:
            plot_ids.add(int(r["instance_id"]))
    log(f"patch {box[0]:.0f},{box[1]:.0f} → {box[2]:.0f},{box[3]:.0f} "
        f"({(box[2] - box[0]):.0f}×{(box[3] - box[1]):.0f} m): {len(plot_ids)} tree instances rooted inside")

    # ── points ──
    laz = src / "stems" / f"{args.cloud}_ff3d_stem.laz"
    ply = params / "input" / f"{args.cloud}_ff3d_stem.ply"
    keep = plot_ids if args.edge_trees else None
    patch = None
    if laz.exists():
        try:
            patch = read_patch_laz(laz, box, keep)
        except ImportError:
            log("laspy not installed — falling back to the PLY copy (no real colour)")
    if patch is None:
        if not ply.exists():
            ap.error(f"no point cloud: neither {laz} (with laspy) nor {ply}")
        patch = read_patch_ply(ply, box, keep)
    if not len(patch):
        ap.error("the patch contains no points — check --bbox")

    xyz, sem, inst = patch.xyz, patch.sem, patch.inst
    inst = np.where(inst < 0, 0, inst).astype(np.int32)

    # ── ground model, plot frame ──
    dv, _ = read_ply(params / "drone" / "dtm.ply")
    dtm_all = np.column_stack([dv["x"], dv["y"], dv["z"]])
    pad = 15.0
    dm = _in_box(dtm_all[:, 0], dtm_all[:, 1], (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad))
    dtm_xyz = dtm_all[dm]
    log(f"DTM: {len(dtm_xyz):,} ground cells around the patch")
    ground = Ground(dtm_xyz)

    gmask = sem == 0
    ground_z = xyz[gmask, 2] if gmask.sum() > 100 else dtm_xyz[:, 2]
    offset = np.array([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2, float(np.percentile(ground_z, 5))])
    hag = np.maximum(xyz[:, 2] - ground(xyz[:, 0], xyz[:, 1]), 0)

    centroids = {}
    order = np.argsort(inst, kind="stable")
    ids_u, starts = np.unique(inst[order], return_index=True)
    for tid, grp in zip(ids_u, np.split(order, starts[1:])):
        if tid > 0:
            centroids[int(tid)] = (float(xyz[grp, 0].mean()), float(xyz[grp, 1].mean()))

    if args.points and args.points < len(xyz):
        sel = np.sort(np.random.default_rng(args.seed).choice(len(xyz), args.points, replace=False))
        xyz, sem, inst, hag = xyz[sel], sem[sel], inst[sel], hag[sel]
        if patch.rgb is not None:
            patch.rgb, patch.gps = patch.rgb[sel], patch.gps[sel]
    pos = xyz - offset
    log(f"plot frame: offset {offset.round(3).tolist()}, {len(pos):,} points")

    # ── trees ──
    profiles = load_stem_profiles(params / "drone" / "stem_profiles.csv", plot_ids)
    trees, n_crowded, n_thin = export_trees(
        out, rows, plot_ids, offset, ground, centroids, profiles, params / "trees",
        args.species, args.wood_density, args.target_sph, with_qsm=not args.no_qsm)

    # ── colour ──
    if patch.rgb is not None:
        color = colors_from_rgb(patch.rgb, args.rgb_gamma)
        color_source = "lidar_rgb"
        log("colour: real RGB from the L3")
    else:
        from prepare_plot import synth_colors
        color = synth_colors(pos, sem, inst, hag, trees, args.seed)
        color_source = "synthetic"
        log("colour: synthesised from class and height")

    # tSeen: normalised acquisition time, in 0.1 s steps. Without a trajectory the viewer never
    # plays a reveal, so this is carried for completeness (and future drone-path replay).
    if patch.gps is not None:
        t_rel = patch.gps - patch.gps.min()
        t_seen = np.clip(np.round(t_rel * 10), 0, T_SEEN_NEVER - 1).astype("<u2")
        capture_span = float(t_rel.max())
    else:
        t_seen = np.zeros(len(pos), "<u2")
        capture_span = 0.0

    export_cloud(out, pos, color, sem, inst, hag, t_seen)
    log(f"cloud.bin: {(out / 'cloud.bin').stat().st_size / 1e6:.1f} MB")

    export_dtm(out, dtm_xyz, offset, xyz[gmask, :2] if gmask.any() else dtm_xyz[:, :2], args.seed)

    # ── manifest ──
    area_m2 = (box[2] - box[0]) * (box[3] - box[1])
    lonlat = utm_to_wgs84(np.array([offset[0]]), np.array([offset[1]]), args.epsg)
    lon, lat = (float(lonlat[0][0]), float(lonlat[1][0])) if lonlat else (0.0, 0.0)
    corners = np.array([[box[0], box[1]], [box[2], box[1]], [box[2], box[3]], [box[0], box[3]], [box[0], box[1]]])
    ring = utm_to_wgs84(corners[:, 0], corners[:, 1], args.epsg)
    boundary = [[round(float(a), 7), round(float(b), 7)] for a, b in zip(*ring)] if ring else None
    capture = gps_to_iso(float(patch.gps.min()), args.tz) if patch.gps is not None else "2026-12-11T10:00:00-08:00"

    files = {"cloud": "cloud.json", "trees": "trees.json", "dtm": "dtm.glb"}
    write_json(out / "plot.json", {
        "id": out.name,
        "name": args.name,
        "captureDate": capture,
        "device": args.device,
        "operator": args.operator,
        "species": [args.species],
        "geo": {"lat": round(lat, 7), "lon": round(lon, 7), **({"boundary": boundary} if boundary else {})},
        "offset": offset.round(4).tolist(),
        "files": files,
        "summary": summarize(trees, area_m2, n_crowded, n_thin, args.wood_density),
        # Provenance of everything this export had to derive, so the UI's numbers stay traceable.
        "derived": {
            "capture": "ULS (drone LiDAR); no walked trajectory, no rig cameras — replay layers stay hidden",
            "sourceCloud": patch.source,
            "patchBboxUtm": [round(v, 2) for v in box],
            "epsg": args.epsg,
            "colorSource": color_source,
            "captureSpanS": round(capture_span, 1),
            "species": "not attributed by the ULS pipeline",
            "biomass": f"stem volume x {args.wood_density:g} kg/m3 basic density (not measured)",
            "carbon": "0.5 x biomass; CO2e = 3.667 x carbon",
            "spacing": f"nearest-neighbour distance vs {math.sqrt(10_000.0 / args.target_sph):.2f} m "
                       f"nominal spacing at {args.target_sph:g} stems/ha",
            "qsm": "'QSM' columns are the pipeline's drone stem fit (ds_*), its primary_qsm",
            "summary": "recomputed for this patch; DBH, basal area and volume cover grade A/B trees only",
        },
    })

    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    log(f"wrote {out} ({size / 1e6:.1f} MB) in {time.time() - t0:.1f} s")
    print(json.dumps({"id": out.name, "summary": json.loads((out / "plot.json").read_text())["summary"]}, indent=1))


if __name__ == "__main__":
    main()
