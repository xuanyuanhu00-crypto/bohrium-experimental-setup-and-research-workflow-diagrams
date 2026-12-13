"""Find a clear orthogonal route on a visibility graph of rectangle boundaries."""

from collections import defaultdict
from heapq import heappop, heappush


class NoRoute(ValueError):
    """The requested endpoints or bounds do not admit a route in this model."""


def polyline(points):
    """Drop redundant waypoints without reversing any segment."""
    compact = []
    for point in points:
        if compact and compact[-1] == point:
            continue
        if len(compact) > 1:
            a, b = compact[-2:]
            if any(a[axis] == b[axis] == point[axis] and
                   min(a[1-axis], point[1-axis]) <= b[1-axis] <= max(a[1-axis], point[1-axis])
                   for axis in range(2)):
                compact.pop()
        compact.append(point)
    return compact


def plan(start, end, canvas, boxes, earlier, gap, touches_box, segment_interaction):
    """Build a rectilinear graph, then find a path balancing bends and length.

    Obstacles are closed for segment tests. Candidate tracks run just outside
    their expanded edges. Interaction with prior paths discourages crossings
    and allows shared endpoints while disallowing positive-length overlaps.
    """
    x, y, w, h = canvas
    xmin, xmax = x + gap, x + w - gap
    ymin, ymax = y + gap, y + h - gap
    rectangles = [(x-gap, y-gap, w+2*gap, h+2*gap) for x, y, w, h in boxes]
    xs = {xmin, xmax, start[0], end[0]}
    ys = {ymin, ymax, start[1], end[1]}
    for x, y, w, h in rectangles:
        xs.update((x-1, x+w+1))
        ys.update((y-1, y+h+1))
    for _, a, b in earlier:
        for p in (a, b):
            xs.update((p[0]-gap, p[0]+gap))
            ys.update((p[1]-gap, p[1]+gap))
    xs = sorted(t for t in xs if xmin <= t <= xmax)
    ys = sorted(t for t in ys if ymin <= t <= ymax)
    if len(xs) * len(ys) > 7200:
        raise NoRoute('routing graph exceeds 7200 junctions; split the panel or place this path explicitly')
    rows, columns = defaultdict(list), defaultdict(list)
    for x in xs:
        for y in ys:
            point = (x, y)
            if not any(touches_box(point, point, r) for r in rectangles):
                rows[y].append(point)
                columns[x].append(point)
    if start not in rows[start[1]] or end not in rows[end[1]]:
        raise NoRoute('at least one port cannot achieve the requested clearance')
    if start == end:
        return [start]
    graph = defaultdict(list)
    for axis, tracks in enumerate((rows, columns)):
        for track in tracks.values():
            for a, b in zip(track, track[1:]):
                if any(touches_box(a, b, r) for r in rectangles):
                    continue
                interactions = [segment_interaction(a, b, p, q) for _, p, q in earlier]
                if 'overlap' in interactions:
                    continue
                cost = abs(a[axis] - b[axis]) + 52 * interactions.count('crossing')
                graph[a].append((b, axis, cost))
                graph[b].append((a, axis, cost))
    initial = (start, -1)
    costs, parent, queue = {initial: 0}, {}, [(0, start, -1)]
    while queue:
        cost, point, direction = heappop(queue)
        current = (point, direction)
        if cost != costs[current]:
            continue
        if point == end:
            points = [point]
            while current != initial:
                current = parent[current]
                points.append(current[0])
            return polyline(reversed(points))
        for next_point, next_direction, extra in graph[point]:
            next_state = (next_point, next_direction)
            total = cost + extra + (14 if direction not in (-1, next_direction) else 0)
            if total < costs.get(next_state, float('inf')):
                costs[next_state] = total
                parent[next_state] = current
                heappush(queue, (total, next_point, next_direction))
    raise NoRoute('no clear route between the selected ports')
