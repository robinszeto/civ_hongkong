"""Water-only routing for ferry polylines.

OpenStreetMap route=ferry ways are often two-point lines between piers. Drawn straight, many cut
across headlands and islands (79 of 106 routes did in the first hk build). This helper re-routes each
line over the map's water hexes:

* clip the source line to the map frame;
* snap both ends to nearby water cells (preferring the largest connected water body, usually the sea);
* A* over water cells with a small penalty for hugging land and for sharp turns;
* simplify the cell path while checking that every straight segment stays on water;
* quantise and check again, falling back to the denser path if rounding clips a land corner.

The route therefore reaches the water beside each pier without crossing land. If no connected water
path exists it returns None and the builder reports the route as skipped; it never falls back to a
land-crossing line.
"""

from __future__ import annotations

import heapq
import math
from collections import deque

from ..core.hexgrid import HexGrid


class WaterRouter:
    def __init__(self, grid: HexGrid, owner: list[int], water: list[int], *,
                 snap_km: float = 6.0, land_penalty: float = 0.28, turn_penalty: float = 0.35,
                 quantum: float = 0.05):
        self.grid = grid
        self.owner = owner
        self.water = water
        self.snap_km = snap_km
        self.land_penalty = land_penalty
        self.turn_penalty = turn_penalty
        self.quantum = quantum
        self.W = math.sqrt(3) * grid.radius
        self.H = 1.5 * grid.radius
        self.xmax = grid.cols * self.W
        self.ymax = grid.rows * self.H
        self.centers = [grid.center(*grid.col_row(i)) for i in range(grid.size)]
        self.cx = [p[0] for p in self.centers]
        self.cy = [p[1] for p in self.centers]
        self.land_nb = [0] * grid.size
        self.comp = [-1] * grid.size
        self.comp_cells: dict[int, list[int]] = {}
        self._build()

    def _is_water(self, i: int) -> bool:
        return 0 <= i < self.grid.size and self.water[i] != 0 and self.owner[i] < 0

    def _build(self) -> None:
        for i in range(self.grid.size):
            if self._is_water(i):
                self.land_nb[i] = sum(1 for n in self.grid.neighbours(i) if self.owner[n] >= 0)
        for i in range(self.grid.size):
            if self.comp[i] >= 0 or not self._is_water(i):
                continue
            cid = len(self.comp_cells)
            q = deque([i])
            self.comp[i] = cid
            cells = [i]
            while q:
                c = q.popleft()
                for n in self.grid.neighbours(c):
                    if self.comp[n] < 0 and self._is_water(n):
                        self.comp[n] = cid
                        q.append(n)
                        cells.append(n)
            self.comp_cells[cid] = cells

    # --- clipping ---------------------------------------------------------------------------------

    def _clip_segment(self, a: tuple[float, float], b: tuple[float, float]):
        x0, y0 = a
        x1, y1 = b
        dx, dy = x1 - x0, y1 - y0
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, x0), (dx, self.xmax - x0), (-dy, y0), (dy, self.ymax - y0)):
            if p == 0:
                if q < 0:
                    return None
                continue
            r = q / p
            if p < 0:
                if r > t1:
                    return None
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return None
                if r < t1:
                    t1 = r
        if t1 < t0:
            return None
        return ((x0 + dx * t0, y0 + dy * t0), (x0 + dx * t1, y0 + dy * t1))

    def _clip_runs(self, points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        """Clip a polyline to the grid rectangle and return its longest contiguous inside run."""
        runs: list[list[tuple[float, float]]] = []
        cur: list[tuple[float, float]] = []
        for a, b in zip(points, points[1:]):
            seg = self._clip_segment(a, b)
            if seg is None:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
                continue
            p, q = seg
            if not cur or math.dist(cur[-1], p) > 1e-6:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = [p]
            cur.append(q)
        if len(cur) >= 2:
            runs.append(cur)
        if not runs:
            return []
        return max(runs, key=lambda r: sum(math.dist(a, b) for a, b in zip(r, r[1:])))

    # --- snapping ---------------------------------------------------------------------------------

    def _candidates(self, p: tuple[float, float]) -> dict[int, list[tuple[float, int]]]:
        """Up to six nearest water cells per connected water component within snap_km."""
        px, py = p
        r = self.snap_km
        c0 = max(0, int((px - r) / self.W) - 1)
        c1 = min(self.grid.cols - 1, int((px + r) / self.W) + 1)
        r0 = max(0, int((py - r) / self.H) - 1)
        r1 = min(self.grid.rows - 1, int((py + r) / self.H) + 1)
        found: dict[int, list[tuple[float, int]]] = {}
        for row in range(r0, r1 + 1):
            for col in range(c0, c1 + 1):
                i = self.grid.index(col, row)
                if not self._is_water(i):
                    continue
                d = math.hypot(self.cx[i] - px, self.cy[i] - py)
                if d > r:
                    continue
                found.setdefault(self.comp[i], []).append((d, i))
        return {cid: sorted(v)[:6] for cid, v in found.items()}

    def _endpoints(self, p0, p1) -> tuple[int, int] | None:
        a = self._candidates(p0)
        b = self._candidates(p1)
        common = set(a) & set(b)
        if not common:
            return None
        best: tuple[tuple[float, int, int], int, int] | None = None
        for cid in common:
            for da, ia in a[cid]:
                for db, ib in b[cid]:
                    if ia == ib:
                        continue
                    # Prefer the closest pair of distinct water cells; break ties toward the larger sea.
                    score = (da + db, -len(self.comp_cells[cid]), cid)
                    if best is None or score < best[0]:
                        best = (score, ia, ib)
        return (best[1], best[2]) if best else None

    # --- A* ---------------------------------------------------------------------------------------

    def _h(self, cell: int, goal: int) -> float:
        # Admissible: adjacent hex centres are sqrt(3)·R apart, and every step costs at least 1.
        return math.hypot(self.cx[cell] - self.cx[goal], self.cy[cell] - self.cy[goal]) / (math.sqrt(3) * self.grid.radius)

    def _astar(self, start: int, goal: int) -> list[tuple[float, float]] | None:
        if start == goal:
            return [self.centers[start]]
        best: dict[tuple[int, int], float] = {(start, 6): 0.0}
        parent: dict[tuple[int, int], tuple[int, int]] = {}
        heap: list[tuple[float, float, int, int]] = [(self._h(start, goal), 0.0, start, 6)]
        while heap:
            _, g, cell, direction = heapq.heappop(heap)
            if g != best.get((cell, direction)):
                continue
            if cell == goal:
                cells = []
                state = (cell, direction)
                while state in parent:
                    cells.append(state[0])
                    state = parent[state]
                cells.append(state[0])
                cells.reverse()
                return [self.centers[i] for i in cells]
            for nd, n in enumerate(self.grid.neighbours(cell)):
                if not self._is_water(n):
                    continue
                cost = 1.0 + self.land_penalty * self.land_nb[n]
                if direction != 6 and nd != direction:
                    cost += self.turn_penalty
                ng = g + cost
                key = (n, nd)
                if ng < best.get(key, math.inf):
                    best[key] = ng
                    parent[key] = (cell, direction)
                    heapq.heappush(heap, (ng + self._h(n, goal), ng, n, nd))
        return None

    # --- geometry checks / simplification ---------------------------------------------------------

    def _segment_water(self, a: tuple[float, float], b: tuple[float, float]) -> bool:
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(math.ceil(d / 0.08)))
        for k in range(n + 1):
            t = k / n
            cell = self.grid.cell_at(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            if cell < 0 or not self._is_water(cell):
                return False
        return True

    def _polyline_water(self, points: list[tuple[float, float]]) -> bool:
        return len(points) >= 2 and all(self._segment_water(a, b) for a, b in zip(points, points[1:]))

    def _simplify(self, points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        """Greedy farthest-visible simplification: each kept segment is checked against the water mask."""
        out = [points[0]]
        i = 0
        while i < len(points) - 1:
            j = len(points) - 1
            while j > i + 1 and not self._segment_water(points[i], points[j]):
                j -= 1
            out.append(points[j])
            i = j
        return out

    def _quantize(self, points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        q = self.quantum
        out: list[tuple[float, float]] = []
        for x, y in points:
            p = (round(x / q) * q, round(y / q) * q)
            if not out or p != out[-1]:
                out.append(p)
        return out

    def _shore_point(self, cell: int, target: tuple[float, float]) -> tuple[float, float]:
        """Point on the water-cell boundary toward the pier, so the route reaches the shore rather than
        stopping at the cell centre. Returns the target itself if it already lies in the water cell."""
        tx, ty = target
        if self.grid.cell_at(tx, ty) == cell:
            return target
        cx, cy = self.centers[cell]
        lo, hi = 0.0, 1.0
        for _ in range(24):
            t = (lo + hi) / 2
            if self.grid.cell_at(cx + (tx - cx) * t, cy + (ty - cy) * t) == cell:
                lo = t
            else:
                hi = t
        return cx + (tx - cx) * lo, cy + (ty - cy) * lo

    # --- public -----------------------------------------------------------------------------------

    def route(self, points: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
        """Water-only polyline between the first and last points, or None if no water path exists."""
        clipped = self._clip_runs(points)
        if len(clipped) < 2:
            return None
        end = self._endpoints(clipped[0], clipped[-1])
        if end is None:
            return None
        start_cell, end_cell = end
        if start_cell == end_cell:
            # A crossing narrower than one hex: keep the original only if it is all water — and still water
            # after quantising, since rounding moves each vertex up to quantum/2 and can clip a land corner.
            q = self._quantize(clipped)
            return q if self._polyline_water(q) else None
        cells = self._astar(start_cell, end_cell)
        if cells is None:
            return None
        # Move the end points from the water-cell centres toward the piers, as far as the water cell allows.
        points = list(cells)
        shore0 = self._shore_point(start_cell, clipped[0])
        shore1 = self._shore_point(end_cell, clipped[-1])
        for idx, shore in ((0, shore0), (-1, shore1)):
            candidate = points[:]
            candidate[idx] = shore
            if self._polyline_water(candidate):
                points = candidate
        both = points[:]
        both[0], both[-1] = shore0, shore1
        if self._polyline_water(both):
            points = both
        simplified = self._simplify(points)
        for candidate in (self._quantize(simplified), self._quantize(points), self._quantize(cells)):
            if self._polyline_water(candidate):
                return candidate
        return None
