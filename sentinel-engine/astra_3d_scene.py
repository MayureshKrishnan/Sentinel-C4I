"""
Sentinel 3D Tactical Scene Compiler & ChatGPT Astra (GPT-6.3) Integration.
Compiles OpenCV floorplan occupancy grids, A* escape routes, PuLP MILP volunteer
assignments, geospatial transit nodes, and system architecture into:
  1. Real-time Three.js 3D scene JSON (scaled in meters)
  2. Ready-to-run Blender Python (bpy) 3D construction & animation script
  3. Live OpenAI GPT-6.3 Astra API call when OPENAI_API_KEY is configured
"""

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional


DEFAULT_ASTRA_MODEL = os.environ.get("ASTRA_MODEL", "gpt-6.3-astra")


def _extract_wall_boxes(grid: List[List[int]], width_m: float, height_m: float) -> List[Dict[str, float]]:
    """Merge horizontal runs of wall cells (1) into clean 3D wall box primitives in meters."""
    if not grid:
        return []
    rows = len(grid)
    cols = len(grid[0])
    cw = width_m / max(1, cols)
    ch = height_m / max(1, rows)
    boxes: List[Dict[str, float]] = []

    for r in range(rows):
        c = 0
        while c < cols:
            if grid[r][c] == 1:
                start_c = c
                while c < cols and grid[r][c] == 1:
                    c += 1
                run_len = c - start_c
                w = run_len * cw
                cx = (start_c + run_len / 2.0) * cw - width_m / 2.0
                cz = (r + 0.5) * ch - height_m / 2.0
                boxes.append({
                    "x": round(cx, 3),
                    "z": round(cz, 3),
                    "w": round(w, 3),
                    "d": round(ch, 3),
                })
            else:
                c += 1
    return boxes


def build_astra_prompt(
    case: Dict[str, Any],
    blueprint: Dict[str, Any],
    guidance: Optional[Dict[str, Any]],
    custom_instruction: Optional[str] = None,
) -> str:
    target_lbl = (guidance or {}).get("target_label") or f"{blueprint.get('building_name')} Floor {blueprint.get('floor_number')}"
    exits = [r.get("exit_name") for r in (blueprint.get("exit_routes") or [])]
    extra = f"\nAdditional user request: {custom_instruction}" if custom_instruction else ""
    return (
        f"You are GPT-6.3 Astra acting as a tactical 3D architectural & GIS scene engineer for SENTINEL C4I.\n"
        f"Generate a scaled 3D scene specification (meters) and animated objects for:\n"
        f"- Missing Subject: {case.get('name')} ({case.get('age')} yrs), Attire: {case.get('cloth')}, LKP: {case.get('lkp')}\n"
        f"- Target Indoor Location: {target_lbl}\n"
        f"- Footprint: {blueprint.get('width_m', 40)}m x {blueprint.get('height_m', 24)}m, Target Floor: {blueprint.get('floor_number', 4)}\n"
        f"- Primary Exits: {', '.join(exits) if exits else 'West Stairwell, Main Lift/Lobby, Fire Exit B'}\n"
        f"Return strict JSON with keys: `objects` (array of {{name, type, x, y, z, w, h, d, color}}), "
        f"`animations` (array of {{target_name, motion, speed, path}}), and `notes`.{extra}"
    )


def generate_blender_bpy_script(scene: Dict[str, Any]) -> str:
    """Generates a complete, runnable Blender Python (bpy) script at true 1m scale."""
    bldg = scene["building"]
    walls = bldg["wall_boxes"]
    target_floor = int(bldg.get("target_floor", 4))
    floor_h = float(bldg.get("floor_height_m", 3.2))
    width_m = float(bldg.get("width_m", 40.0))
    height_m = float(bldg.get("height_m", 24.0))
    routes = bldg.get("escape_paths", [])
    primary_pts = routes[0]["points_3d"] if routes else []

    return f'''"""
SENTINEL C4I - Auto-Generated Blender 3D Blueprint & Animation Script (bpy)
Generated for: {scene["case"]["name"]} ({scene["case"]["id"]})
Building: {bldg["name"]} | Floor {target_floor} | Footprint: {width_m}m x {height_m}m
Run inside Blender: blender --background --python sentinel_3d_blueprint.py
"""
import bpy
import math

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

col = bpy.data.collections.new("SENTINEL_3D_BLUEPRINT")
bpy.context.scene.collection.children.link(col)

WIDTH_M = {width_m}
HEIGHT_M = {height_m}
FLOOR_H = {floor_h}
TARGET_FLOOR = {target_floor}
WALL_BOXES = {json.dumps(walls[:120])}
PRIMARY_ESCAPE_PATH = {json.dumps(primary_pts)}

def add_box(name, x, y, z, sx, sy, sz, rgba):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, y, z))
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (sx, sy, sz)
    mat = bpy.data.materials.new(name + "_Mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
    obj.data.materials.append(mat)
    return obj

# Build ground through target floor slabs and target-floor walls
for f in range(0, TARGET_FLOOR + 1):
    z_slab = f * FLOOR_H
    alpha = 0.9 if f == TARGET_FLOOR else 0.35
    add_box(f"Slab_Floor_{{f}}", 0.0, 0.0, z_slab, WIDTH_M, HEIGHT_M, 0.15, (0.08, 0.09, 0.11, alpha))

z_wall = TARGET_FLOOR * FLOOR_H + (FLOOR_H * 0.45)
for idx, wb in enumerate(WALL_BOXES):
    add_box(f"Wall_{{idx}}", wb["x"], -wb["z"], z_wall, wb["w"], wb["d"], FLOOR_H * 0.85, (0.28, 0.31, 0.36, 1.0))

# Animate Escape Trajectory Curve
if len(PRIMARY_ESCAPE_PATH) >= 2:
    curve_data = bpy.data.curves.new("Escape_Route", type='CURVE')
    curve_data.dimensions = '3D'
    spline = curve_data.splines.new('POLY')
    spline.points.add(len(PRIMARY_ESCAPE_PATH) - 1)
    for i, pt in enumerate(PRIMARY_ESCAPE_PATH):
        spline.points[i].co = (pt[0], -pt[2], pt[1], 1.0)
    curve_obj = bpy.data.objects.new("Escape_Route_Curve", curve_data)
    col.objects.link(curve_obj)
    curve_data.bevel_depth = 0.18

    # Animated subject marker along route
    marker = add_box("Target_Subject_Beacon", PRIMARY_ESCAPE_PATH[0][0], -PRIMARY_ESCAPE_PATH[0][2], PRIMARY_ESCAPE_PATH[0][1] + 0.5, 0.7, 0.7, 1.6, (0.94, 0.27, 0.27, 1.0))
    for frame_i, pt in enumerate(PRIMARY_ESCAPE_PATH):
        marker.location = (pt[0], -pt[2], pt[1] + 0.8)
        marker.keyframe_insert(data_path="location", frame=1 + frame_i * 4)

print("SENTINEL 3D Blueprint generated cleanly.")
'''


class Astra3DSceneCompiler:
    def compile_scene(
        self,
        case: Dict[str, Any],
        blueprint: Dict[str, Any],
        guidance: Optional[Dict[str, Any]],
        tips: List[Dict[str, Any]],
        volunteers: List[Dict[str, Any]],
        transit: Optional[Dict[str, Any]] = None,
        custom_objects: Optional[List[Dict[str, Any]]] = None,
        source_engine: str = "SENTINEL_OPENCV_3D_COMPILER",
    ) -> Dict[str, Any]:
        width_m = float(blueprint.get("width_m") or 40.0)
        height_m = float(blueprint.get("height_m") or 24.0)
        floor_height_m = 3.2
        target_floor = int(blueprint.get("floor_number") if blueprint.get("floor_number") is not None else 4)
        total_floors = max(target_floor + 1, 5)

        grid = blueprint.get("walkable_grid") or []
        wall_boxes = _extract_wall_boxes(grid, width_m, height_m)

        def norm_to_xz(nx: float, ny: float) -> List[float]:
            return [round((nx - 0.5) * width_m, 3), round((ny - 0.5) * height_m, 3)]

        t_info = blueprint.get("target") or {"label": "Room 405", "x": 0.76, "y": 0.18}
        tx, tz = norm_to_xz(float(t_info.get("x", 0.76)), float(t_info.get("y", 0.18)))
        target_y = target_floor * floor_height_m + 0.9

        # Escape paths in 3D: corridor path on target_floor + stairwell descent to ground floor (y=0.3)
        escape_paths = []
        for idx, rt in enumerate(blueprint.get("exit_routes") or []):
            pts_3d = []
            for pt in (rt.get("path_norm") or []):
                px, pz = norm_to_xz(float(pt[0]), float(pt[1]))
                pts_3d.append([px, round(target_floor * floor_height_m + 0.35, 2), pz])
            ex_x, ex_z = norm_to_xz(float(rt.get("x", 0.5)), float(rt.get("y", 0.95)))
            # Vertical stairwell descent from target floor down to ground exit
            if target_floor > 0:
                pts_3d.append([ex_x, 0.35, ex_z])
            escape_paths.append({
                "exit_name": rt.get("exit_name", f"Exit {idx+1}"),
                "distance_m": rt.get("distance_m", 0),
                "x": ex_x,
                "z": ex_z,
                "is_primary": idx == 0,
                "points_3d": pts_3d,
            })

        rooms_3d = []
        for rm in (blueprint.get("rooms") or []):
            rx, rz = norm_to_xz(float(rm["x"]), float(rm["y"]))
            rooms_3d.append({"label": rm["label"], "x": rx, "y": target_floor * floor_height_m + 0.5, "z": rz})

        # Animated volunteer responder 3D nodes mapped to target/exit positions
        vol_nodes = []
        assignments = (guidance or {}).get("assignments") or []
        for idx, v in enumerate(volunteers[:6]):
            assigned = assignments[idx] if idx < len(assignments) else None
            dest = [tx, target_y, tz]
            if assigned and assigned.get("exit_chokepoint") and escape_paths:
                match_ep = next((e for e in escape_paths if e["exit_name"].lower() in assigned["exit_chokepoint"].lower()), escape_paths[0])
                dest = [match_ep["x"], 0.8, match_ep["z"]]
            elif assigned and assigned.get("role_type") == "EXIT_CONTAINMENT" and escape_paths:
                dest = [escape_paths[0]["x"], 0.8, escape_paths[0]["z"]]
            start_x = round(-width_m * 0.55 + idx * 5.0, 2)
            start_z = round(height_m * 0.68, 2)
            vol_nodes.append({
                "id": v["id"],
                "name": v["name"],
                "specialty": v.get("specialty", "Responder"),
                "role_type": (assigned or {}).get("role_type", "STANDBY"),
                "eta_sec": (assigned or {}).get("eta_sec"),
                "start_3d": [start_x, 0.8, start_z],
                "dest_3d": dest,
            })

        # Geospatial sector nodes (LKP + Tips + Railway + FASTag mapped around 3D perimeter)
        lkp_lat = float(case.get("lkp_lat") or 19.0178)
        lkp_lng = float(case.get("lkp_lng") or 72.8478)
        sector_tips = []
        for t in tips[:20]:
            dx_m = (float(t["lng"]) - lkp_lng) * 111320.0 * 0.945
            dz_m = -(float(t["lat"]) - lkp_lat) * 110574.0
            # Scale down to 3D sector ring (1 unit = 25m outdoor)
            sector_tips.append({
                "id": t["id"],
                "triage_status": t.get("triage_status") or t.get("tier"),
                "credibility": t.get("credibility_score") or t.get("final_score") or 0,
                "fp_risk": t.get("fp_risk_score") or 0,
                "x": round(max(-90.0, min(90.0, dx_m / 25.0)), 2),
                "z": round(max(-90.0, min(90.0, dz_m / 25.0)), 2),
                "source": t.get("source"),
            })

        transit_nodes = []
        for st in ((transit or {}).get("railway_nodes") or [])[:6]:
            dx_m = (float(st["lng"]) - lkp_lng) * 111320.0 * 0.945
            dz_m = -(float(st["lat"]) - lkp_lat) * 110574.0
            transit_nodes.append({
                "kind": "RAILWAY",
                "name": st["name"],
                "status": st.get("status"),
                "x": round(max(-95.0, min(95.0, dx_m / 40.0)), 2),
                "z": round(max(-95.0, min(95.0, dz_m / 40.0)), 2),
            })
        for toll in ((transit or {}).get("fastag_chokepoints") or [])[:5]:
            dx_m = (float(toll["lng"]) - lkp_lng) * 111320.0 * 0.945
            dz_m = -(float(toll["lat"]) - lkp_lat) * 110574.0
            transit_nodes.append({
                "kind": "FASTAG_TOLL",
                "name": toll["name"],
                "state": toll.get("state"),
                "x": round(max(-95.0, min(95.0, dx_m / 65.0)), 2),
                "z": round(max(-95.0, min(95.0, dz_m / 65.0)), 2),
            })

        scene = {
            "source_engine": source_engine,
            "astra_model": DEFAULT_ASTRA_MODEL,
            "case": {
                "id": case.get("id"),
                "name": case.get("name"),
                "lkp": case.get("lkp"),
                "cloth": case.get("cloth"),
            },
            "building": {
                "name": blueprint.get("building_name") or "Target Structure",
                "width_m": width_m,
                "height_m": height_m,
                "floor_height_m": floor_height_m,
                "total_floors": total_floors,
                "target_floor": target_floor,
                "target_3d": {"label": t_info.get("label", "Target"), "x": tx, "y": target_y, "z": tz},
                "wall_boxes": wall_boxes,
                "rooms": rooms_3d,
                "escape_paths": escape_paths,
            },
            "volunteers_3d": vol_nodes,
            "sector_tips_3d": sector_tips,
            "transit_nodes_3d": transit_nodes,
            "custom_astra_objects": custom_objects or [],
            "system_nodes_3d": [
                {"id": "INGRESS", "label": "Tip Portal + CV Photo", "tier": 1, "x": -18, "y": 14, "z": -10, "color": "#38bdf8"},
                {"id": "NLP", "label": "Indic/English NLP + Dossier", "tier": 1, "x": 18, "y": 14, "z": -10, "color": "#38bdf8"},
                {"id": "YUNET", "label": "YuNet + SFace 128-D ONNX", "tier": 2, "x": -22, "y": 8, "z": 0, "color": "#a78bfa"},
                {"id": "DBSCAN", "label": "Spatio-Temporal DBSCAN", "tier": 2, "x": -7, "y": 8, "z": 0, "color": "#34d399"},
                {"id": "TRIAGE", "label": "7-Signal FP Triage Engine", "tier": 2, "x": 8, "y": 8, "z": 0, "color": "#fbbf24"},
                {"id": "ASTAR", "label": "OpenCV Blueprint A* Solver", "tier": 2, "x": 22, "y": 8, "z": 0, "color": "#34d399"},
                {"id": "PULP", "label": "PuLP CBC MILP Optimizer", "tier": 3, "x": -15, "y": 2, "z": 10, "color": "#f87171"},
                {"id": "MATRIX", "label": "Confusion Matrix + LogReg", "tier": 3, "x": 0, "y": 2, "z": 10, "color": "#34d399"},
                {"id": "BSA63", "label": "SQLite/PostGIS + BSA-63 Ledger", "tier": 3, "x": 15, "y": 2, "z": 10, "color": "#e4e4e7"},
            ],
        }
        scene["astra_prompt"] = build_astra_prompt(case, blueprint, guidance)
        scene["blender_bpy_script"] = generate_blender_bpy_script(scene)
        return scene

    def generate_with_astra(
        self,
        case: Dict[str, Any],
        blueprint: Dict[str, Any],
        guidance: Optional[Dict[str, Any]],
        tips: List[Dict[str, Any]],
        volunteers: List[Dict[str, Any]],
        transit: Optional[Dict[str, Any]] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        custom_instruction: Optional[str] = None,
    ) -> Dict[str, Any]:
        key = (api_key or os.environ.get("OPENAI_API_KEY") or "").strip()
        target_model = (model or DEFAULT_ASTRA_MODEL).strip()
        prompt = build_astra_prompt(case, blueprint, guidance, custom_instruction=custom_instruction)

        if not key:
            scene = self.compile_scene(
                case, blueprint, guidance, tips, volunteers, transit,
                source_engine="SENTINEL_OPENCV_3D_COMPILER (ASTRA_KEY_UNCONFIGURED)",
            )
            scene["astra_status"] = "READY_FOR_KEY"
            scene["astra_message"] = (
                "No OPENAI_API_KEY provided. Generated full 3D WebGL scene from live OpenCV A* + "
                "PuLP MILP data, plus the exact GPT-6.3 Astra prompt and Blender bpy script."
            )
            return scene

        # Call OpenAI API with GPT-6.3 Astra
        req_body = {
            "model": target_model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Output valid JSON only with keys `objects`, `animations`, and `notes`."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(req_body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            content = raw["choices"][0]["message"]["content"]
            astra_json = json.loads(content)
            custom_objs = astra_json.get("objects") or []
            scene = self.compile_scene(
                case, blueprint, guidance, tips, volunteers, transit,
                custom_objects=custom_objs,
                source_engine=f"OPENAI_{target_model.upper().replace('.', '_').replace('-', '_')}",
            )
            scene["astra_status"] = "GENERATED_BY_ASTRA"
            scene["astra_animations"] = astra_json.get("animations") or []
            scene["astra_notes"] = astra_json.get("notes", "")
            return scene
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")[:300]
            scene = self.compile_scene(
                case, blueprint, guidance, tips, volunteers, transit,
                source_engine="SENTINEL_OPENCV_3D_COMPILER (ASTRA_FALLBACK)",
            )
            scene["astra_status"] = "API_ERROR_FALLBACK"
            scene["astra_message"] = f"OpenAI API returned HTTP {e.code}: {err_body}"
            return scene
        except Exception as e:
            scene = self.compile_scene(
                case, blueprint, guidance, tips, volunteers, transit,
                source_engine="SENTINEL_OPENCV_3D_COMPILER (ASTRA_FALLBACK)",
            )
            scene["astra_status"] = "API_ERROR_FALLBACK"
            scene["astra_message"] = f"Astra API unreachable: {e}"
            return scene
