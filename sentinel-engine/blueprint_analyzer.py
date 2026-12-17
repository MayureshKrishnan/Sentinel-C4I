"""
Sentinel Blueprint / Floorplan Visual Analyzer & A* Corridor Solver.
Converts uploaded floorplan images (or structured building layouts) into a 2D
walkability grid and runs A* shortest-path search from target rooms to every
stairwell/lift/exit chokepoint, calibrated to real meters.
"""

import base64
import heapq
import io
import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from PIL import Image


def build_default_apartment_blueprint(
    building_name: str = "Shanti Niketan Apartments",
    floor_number: int = 4,
    width_m: float = 40.0,
    height_m: float = 24.0,
) -> Dict[str, Any]:
    """
    Generates a realistic 40x24 architectural occupancy grid (1 cell = 1m x 1m)
    with rooms 401-406, central corridor, West Stairwell, Lift Lobby, and Fire Exit B.
    """
    cols, rows = 40, 24
    grid = np.zeros((rows, cols), dtype=np.uint8)
    # Outer perimeter walls
    grid[0, :] = 1
    grid[-1, :] = 1
    grid[:, 0] = 1
    grid[:, -1] = 1

    # Top row rooms (401, 403, 405) separated by walls with doorways into central corridor (rows 9..14)
    grid[8, 4:36] = 1
    for door_x in (9, 19, 30):
        grid[8, door_x:door_x + 2] = 0
    for wall_x in (14, 24):
        grid[1:8, wall_x] = 1

    # Bottom row rooms (402, 404, 406) with doorways into corridor
    grid[15, 4:36] = 1
    for door_x in (9, 19, 30):
        grid[15, door_x:door_x + 2] = 0
    for wall_x in (14, 24):
        grid[16:23, wall_x] = 1

    # Exit openings on perimeter
    grid[10:14, 0] = 0   # West Stairwell
    grid[10:14, -1] = 0  # Fire Exit B (East)
    grid[23, 18:22] = 0  # Main Lobby / Lift Shaft

    return {
        "building_name": building_name,
        "floor_number": floor_number,
        "width_m": width_m,
        "height_m": height_m,
        "cols": cols,
        "rows": rows,
        "grid": grid,
        "rooms": [
            {"label": "Room 401", "x": 0.22, "y": 0.18},
            {"label": "Room 403", "x": 0.48, "y": 0.18},
            {"label": "Room 405", "x": 0.76, "y": 0.18},
            {"label": "Room 402", "x": 0.22, "y": 0.80},
            {"label": "Room 404", "x": 0.48, "y": 0.80},
            {"label": "Room 406", "x": 0.76, "y": 0.80},
        ],
        "exits": [
            {"name": "West Stairwell", "x": 0.03, "y": 0.48},
            {"name": "Main Lift / Lobby", "x": 0.50, "y": 0.94},
            {"name": "Fire Exit B (East)", "x": 0.97, "y": 0.48},
        ],
    }


def parse_blueprint_image(image_b64: str, cols: int = 48, rows: int = 32) -> np.ndarray:
    """
    Converts an uploaded floorplan image into a binary occupancy grid:
    1 = wall (dark structural line), 0 = walkable corridor/room space.
    """
    payload = image_b64.split(",", 1)[-1].strip()
    raw = base64.b64decode(payload, validate=True)
    img = Image.open(io.BytesIO(raw)).convert("L").resize((cols, rows), Image.Resampling.BILINEAR)
    arr = np.asarray(img, dtype=np.float32)
    # Adaptive threshold: dark strokes (< mean - 0.65 * std) or absolute < 110 are walls
    thresh = min(145.0, max(75.0, float(np.mean(arr) - 0.65 * np.std(arr))))
    grid = (arr < thresh).astype(np.uint8)
    return grid


def _nearest_walkable(grid: np.ndarray, r: int, c: int) -> Tuple[int, int]:
    rows, cols = grid.shape
    r = max(0, min(rows - 1, r))
    c = max(0, min(cols - 1, c))
    if grid[r, c] == 0:
        return (r, c)
    best = None
    best_d = 10**9
    for dr in range(-5, 6):
        for dc in range(-5, 6):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc] == 0:
                d = dr * dr + dc * dc
                if d < best_d:
                    best_d = d
                    best = (nr, nc)
    return best if best is not None else (r, c)


def astar_shortest_path(
    grid: np.ndarray,
    start_rc: Tuple[int, int],
    goal_rc: Tuple[int, int],
    cell_w_m: float,
    cell_h_m: float,
) -> Optional[Tuple[float, List[Tuple[int, int]]]]:
    """8-connected A* shortest path returning (distance_meters, [(r, c), ...])."""
    rows, cols = grid.shape
    sr, sc = _nearest_walkable(grid, start_rc[0], start_rc[1])
    gr, gc = _nearest_walkable(grid, goal_rc[0], goal_rc[1])
    # Ensure start & goal cells are traversable even on dense blueprints
    work_grid = grid.copy()
    work_grid[sr, sc] = 0
    work_grid[gr, gc] = 0

    def h(r: int, c: int) -> float:
        return math.hypot((r - gr) * cell_h_m, (c - gc) * cell_w_m)

    pq: List[Tuple[float, float, Tuple[int, int]]] = [(h(sr, sc), 0.0, (sr, sc))]
    g_score: Dict[Tuple[int, int], float] = {(sr, sc): 0.0}
    came_from: Dict[Tuple[int, int], Tuple[int, int]] = {}
    neighbors = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]

    while pq:
        _, g_cur, cur = heapq.heappop(pq)
        if cur == (gr, gc):
            path = [cur]
            while cur in came_from:
                cur = came_from[cur]
                path.append(cur)
            path.reverse()
            return (round(g_cur, 2), path)

        if g_cur > g_score.get(cur, float("inf")):
            continue

        cr, cc = cur
        for dr, dc in neighbors:
            nr, nc = cr + dr, cc + dc
            if not (0 <= nr < rows and 0 <= nc < cols):
                continue
            if work_grid[nr, nc] == 1:
                continue
            # Prevent diagonal corner-cutting through walls
            if dr != 0 and dc != 0 and (work_grid[cr + dr, cc] == 1 or work_grid[cr, cc + dc] == 1):
                continue
            step_cost = math.hypot(dr * cell_h_m, dc * cell_w_m)
            tentative = g_cur + step_cost
            if tentative < g_score.get((nr, nc), float("inf")):
                g_score[(nr, nc)] = tentative
                came_from[(nr, nc)] = cur
                heapq.heappush(pq, (tentative + h(nr, nc), tentative, (nr, nc)))

    return None


class BlueprintAnalyzer:
    def analyze_floorplan(
        self,
        building_name: str,
        floor_number: int = 4,
        width_m: float = 40.0,
        height_m: float = 24.0,
        image_b64: Optional[str] = None,
        target_xy: Optional[Tuple[float, float]] = None,
        target_unit: Optional[str] = None,
        exits: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        preset = build_default_apartment_blueprint(building_name, floor_number, width_m, height_m)
        if image_b64:
            grid = parse_blueprint_image(image_b64, cols=48, rows=32)
            rows, cols = grid.shape
            rooms = preset["rooms"]
        else:
            grid = preset["grid"]
            rows, cols = grid.shape
            rooms = preset["rooms"]

        exit_list = exits if exits else preset["exits"]

        # Resolve target coordinates from explicit XY or matching room label
        tx, ty = target_xy if target_xy else (0.76, 0.18)
        if not target_xy and target_unit:
            u_low = target_unit.lower()
            for rm in rooms:
                if rm["label"].lower() in u_low or u_low in rm["label"].lower():
                    tx, ty = rm["x"], rm["y"]
                    break

        start_rc = (int(round(ty * (rows - 1))), int(round(tx * (cols - 1))))
        cell_w_m = width_m / max(1, cols)
        cell_h_m = height_m / max(1, rows)

        routes = []
        for ex in exit_list:
            ex_x = float(ex.get("x", 0.5))
            ex_y = float(ex.get("y", 0.9))
            goal_rc = (int(round(ex_y * (rows - 1))), int(round(ex_x * (cols - 1))))
            solved = astar_shortest_path(grid, start_rc, goal_rc, cell_w_m, cell_h_m)
            if solved is not None:
                dist_m, path_rc = solved
                path_norm = [[round(c / max(1, cols - 1), 3), round(r / max(1, rows - 1), 3)] for r, c in path_rc]
                reachable = True
            else:
                dist_m = round(math.hypot((ex_x - tx) * width_m, (ex_y - ty) * height_m) * 1.25, 2)
                path_norm = [[round(tx, 3), round(ty, 3)], [round(ex_x, 3), round(ex_y, 3)]]
                reachable = False

            routes.append({
                "exit_name": ex.get("name", "Exit"),
                "x": round(ex_x, 3),
                "y": round(ex_y, 3),
                "distance_m": dist_m,
                "reachable_astar": reachable,
                "path_norm": path_norm,
            })

        routes.sort(key=lambda r: r["distance_m"])
        nearest_m = routes[0]["distance_m"] if routes else 25.0

        return {
            "building_name": building_name,
            "floor_number": floor_number,
            "width_m": width_m,
            "height_m": height_m,
            "cols": cols,
            "rows": rows,
            "source_mode": "IMAGE_BLUEPRINT" if image_b64 else "ARCHITECTURAL_PRESET",
            "target": {"label": target_unit or "Target", "x": round(tx, 3), "y": round(ty, 3)},
            "rooms": rooms,
            "exit_routes": routes,
            "nearest_exit_m": nearest_m,
            "walkable_grid": grid.tolist(),
        }
