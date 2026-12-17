"""
Sentinel Full OpenCV Blueprint / Floorplan Analyzer & Distance-Transform A* Solver.
Uses OpenCV adaptive thresholding, morphological closing, connected-component room
segmentation, and Euclidean distance-transform clearance-weighted A* pathing.
"""

import base64
import heapq
import math
from typing import Any, Dict, List, Optional, Tuple
import cv2
import numpy as np


def build_default_apartment_blueprint(
    building_name: str = "Shanti Niketan Apartments",
    floor_number: int = 4,
    width_m: float = 40.0,
    height_m: float = 24.0,
) -> Dict[str, Any]:
    """
    Generates a high-resolution 80x48 (0.5m/cell) architectural occupancy grid
    with rooms 401-406, central corridor, West Stairwell, Main Lift/Lobby, and Fire Exit B.
    """
    cols, rows = 80, 48
    grid = np.zeros((rows, cols), dtype=np.uint8)
    # Outer structural walls (thickness 2 cells = 1m)
    grid[0:2, :] = 1
    grid[-2:, :] = 1
    grid[:, 0:2] = 1
    grid[:, -2:] = 1

    # Top row rooms (401, 403, 405)
    grid[16:18, 6:74] = 1
    for door_x in (17, 38, 60):
        grid[16:18, door_x:door_x + 4] = 0
    for wall_x in (27, 49):
        grid[2:16, wall_x:wall_x + 2] = 1

    # Bottom row rooms (402, 404, 406)
    grid[30:32, 6:74] = 1
    for door_x in (17, 38, 60):
        grid[30:32, door_x:door_x + 4] = 0
    for wall_x in (27, 49):
        grid[32:46, wall_x:wall_x + 2] = 1

    # Exits
    grid[20:28, 0:2] = 0     # West Stairwell
    grid[20:28, -2:] = 0     # Fire Exit B (East)
    grid[-2:, 36:44] = 0     # Main Lift / Lobby

    return {
        "building_name": building_name,
        "floor_number": floor_number,
        "width_m": width_m,
        "height_m": height_m,
        "cols": cols,
        "rows": rows,
        "grid": grid,
        "rooms": [
            {"label": "Room 401", "x": 0.20, "y": 0.18},
            {"label": "Room 403", "x": 0.48, "y": 0.18},
            {"label": "Room 405", "x": 0.76, "y": 0.18},
            {"label": "Room 402", "x": 0.20, "y": 0.80},
            {"label": "Room 404", "x": 0.48, "y": 0.80},
            {"label": "Room 406", "x": 0.76, "y": 0.80},
        ],
        "exits": [
            {"name": "West Stairwell", "x": 0.02, "y": 0.49},
            {"name": "Main Lift / Lobby", "x": 0.50, "y": 0.96},
            {"name": "Fire Exit B (East)", "x": 0.98, "y": 0.49},
        ],
    }


def parse_blueprint_image_cv(image_b64: str, cols: int = 96, rows: int = 60) -> Tuple[np.ndarray, int]:
    """
    Full OpenCV morphological wall extraction:
    1. Decode image & bilateral denoise while keeping wall edges crisp
    2. Adaptive Gaussian threshold to extract structural strokes
    3. Morphological close + median filter to seal small wall gaps & remove text speckle
    4. Connected-components labeling to count distinct enclosed rooms/zones
    """
    payload = image_b64.split(",", 1)[-1].strip()
    raw = base64.b64decode(payload, validate=True)
    arr_buf = np.frombuffer(raw, dtype=np.uint8)
    gray = cv2.imdecode(arr_buf, cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise ValueError("Could not decode blueprint image.")

    resized = cv2.resize(gray, (cols * 3, rows * 3), interpolation=cv2.INTER_AREA)
    denoised = cv2.bilateralFilter(resized, 5, 50, 50)
    walls_hi = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 15, 8
    )
    # Remove tiny text noise and bridge 1-2px door/wall gaps cleanly
    kernel_open = np.ones((2, 2), np.uint8)
    kernel_close = np.ones((3, 3), np.uint8)
    cleaned = cv2.morphologyEx(walls_hi, cv2.MORPH_OPEN, kernel_open)
    closed = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, kernel_close)

    # Downsample to planning grid (max pooling via INTER_AREA > 64)
    down = cv2.resize(closed, (cols, rows), interpolation=cv2.INTER_AREA)
    grid = (down > 60).astype(np.uint8)

    # Count distinct walkable components (rooms/corridors)
    walkable = (1 - grid).astype(np.uint8)
    num_labels, _, stats, _ = cv2.connectedComponentsWithStats(walkable, connectivity=4)
    significant_zones = sum(1 for i in range(1, num_labels) if stats[i, cv2.CC_STAT_AREA] >= 6)
    return grid, significant_zones


def _nearest_walkable(grid: np.ndarray, r: int, c: int) -> Tuple[int, int]:
    rows, cols = grid.shape
    r = max(0, min(rows - 1, r))
    c = max(0, min(cols - 1, c))
    if grid[r, c] == 0:
        return (r, c)
    best = None
    best_d = 10**9
    for dr in range(-6, 7):
        for dc in range(-6, 7):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc] == 0:
                d = dr * dr + dc * dc
                if d < best_d:
                    best_d = d
                    best = (nr, nc)
    return best if best is not None else (r, c)


def astar_clearance_path(
    grid: np.ndarray,
    start_rc: Tuple[int, int],
    goal_rc: Tuple[int, int],
    cell_w_m: float,
    cell_h_m: float,
) -> Optional[Tuple[float, List[Tuple[int, int]]]]:
    """
    8-connected A* with OpenCV Euclidean Distance Transform clearance cost so paths
    follow corridor centers rather than hugging walls. Reports true physical meters.
    """
    rows, cols = grid.shape
    sr, sc = _nearest_walkable(grid, start_rc[0], start_rc[1])
    gr, gc = _nearest_walkable(grid, goal_rc[0], goal_rc[1])
    work_grid = grid.copy()
    work_grid[sr, sc] = 0
    work_grid[gr, gc] = 0

    # OpenCV Euclidean distance transform: distance in cells from each walkable cell to nearest wall
    walk_u8 = (1 - work_grid).astype(np.uint8)
    dist_tf = cv2.distanceTransform(walk_u8, cv2.DIST_L2, 3)

    def h(r: int, c: int) -> float:
        return math.hypot((r - gr) * cell_h_m, (c - gc) * cell_w_m)

    pq: List[Tuple[float, float, float, Tuple[int, int]]] = [(h(sr, sc), 0.0, 0.0, (sr, sc))]
    best_cost: Dict[Tuple[int, int], float] = {(sr, sc): 0.0}
    came_from: Dict[Tuple[int, int], Tuple[int, int]] = {}
    neighbors = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]

    while pq:
        _, g_penalized, g_meters, cur = heapq.heappop(pq)
        if cur == (gr, gc):
            path = [cur]
            while cur in came_from:
                cur = came_from[cur]
                path.append(cur)
            path.reverse()
            return (round(g_meters, 2), path)

        if g_penalized > best_cost.get(cur, float("inf")):
            continue

        cr, cc = cur
        for dr, dc in neighbors:
            nr, nc = cr + dr, cc + dc
            if not (0 <= nr < rows and 0 <= nc < cols):
                continue
            if work_grid[nr, nc] == 1:
                continue
            if dr != 0 and dc != 0 and (work_grid[cr + dr, cc] == 1 or work_grid[cr, cc + dc] == 1):
                continue

            step_m = math.hypot(dr * cell_h_m, dc * cell_w_m)
            # Small clearance penalty for hugging walls (< 1.5 cells)
            clearance = float(dist_tf[nr, nc])
            wall_penalty = 0.12 * step_m if clearance < 1.5 else 0.0
            new_penalized = g_penalized + step_m + wall_penalty
            new_meters = g_meters + step_m

            if new_penalized < best_cost.get((nr, nc), float("inf")):
                best_cost[(nr, nc)] = new_penalized
                came_from[(nr, nc)] = cur
                heapq.heappush(pq, (new_penalized + h(nr, nc), new_penalized, new_meters, (nr, nc)))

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
            grid, zones = parse_blueprint_image_cv(image_b64, cols=96, rows=60)
            rows, cols = grid.shape
            rooms = preset["rooms"]
        else:
            grid = preset["grid"]
            rows, cols = grid.shape
            rooms = preset["rooms"]
            walkable = (1 - grid).astype(np.uint8)
            num_labels, _, stats, _ = cv2.connectedComponentsWithStats(walkable, connectivity=4)
            zones = sum(1 for i in range(1, num_labels) if stats[i, cv2.CC_STAT_AREA] >= 6)

        exit_list = exits if exits else preset["exits"]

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
            solved = astar_clearance_path(grid, start_rc, goal_rc, cell_w_m, cell_h_m)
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
            "detected_zones": zones,
            "source_mode": "OPENCV_BLUEPRINT" if image_b64 else "ARCHITECTURAL_PRESET",
            "target": {"label": target_unit or "Target", "x": round(tx, 3), "y": round(ty, 3)},
            "rooms": rooms,
            "exit_routes": routes,
            "nearest_exit_m": nearest_m,
            "walkable_grid": grid.tolist(),
        }
