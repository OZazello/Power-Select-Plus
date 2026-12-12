"""Screen-space inset contours for UV and 3D face highlights."""

from mathutils import Vector

EPSILON = 1e-6


def inside(point, polygon):
    contained = False
    for i, end in enumerate(polygon):
        start = polygon[i - 1]
        if (start.y > point.y) != (end.y > point.y):
            x = start.x + (end.x - start.x) * (point.y - start.y) / (end.y - start.y)
            if x > point.x:
                contained = not contained
    return contained


def crossing(outer, inner):
    segments = []
    for ring, polygon in enumerate((outer, inner)):
        for i, start in enumerate(polygon):
            end = polygon[(i + 1) % len(polygon)]
            segments.append(
                (
                    min(start.x, end.x),
                    max(start.x, end.x),
                    min(start.y, end.y),
                    max(start.y, end.y),
                    ring,
                    i,
                    start,
                    end,
                )
            )
    # Compare only segments with overlapping bounding boxes.
    segments.sort(key=lambda item: item[0])
    for i, (_, right, bottom, top, ring, index, a, b) in enumerate(segments):
        for j in range(i + 1, len(segments)):
            left, _, other_bottom, other_top, other_ring, other_index, c, d = segments[
                j
            ]
            if left > right:
                break
            if other_top < bottom or other_bottom > top or ring == other_ring == 0:
                continue
            if ring == other_ring and abs(index - other_index) in {1, len(inner) - 1}:
                continue
            first = b - a
            second = d - c
            if first.cross(c - a) * first.cross(d - a) <= 0 and (
                second.cross(a - c) * second.cross(b - c) <= 0
            ):
                return True
    return False


def inset_contour(projected, distance):
    """Return one inward mitered ring, or skip a face too small to draw it."""
    points = []
    for point in projected:
        if not points or (point - points[-1]).length_squared > EPSILON:
            points.append(point)
    if len(points) > 1 and (points[0] - points[-1]).length_squared <= EPSILON:
        points.pop()
    if len(points) < 3:
        return None

    anchor = points[0]
    area = sum((points[i - 1] - anchor).cross(p - anchor) for i, p in enumerate(points))
    if abs(area) <= EPSILON:
        return None
    orientation = 1 if area > 0 else -1
    edges = [points[(i + 1) % len(points)] - point for i, point in enumerate(points)]
    directions = [edge.normalized() for edge in edges]
    normals = [Vector((-v.y, v.x)) * orientation for v in directions]
    miters = []
    for i, normal in enumerate(normals):
        previous = normals[i - 1]
        denominator = 1 + normal.dot(previous)
        if denominator <= EPSILON:
            return None
        miters.append((normal + previous) / denominator)

    # Limit spikes at acute corners and stop before inset edges can reverse.
    inset = distance * min(1.0, 3 / max(miter.length for miter in miters))
    for i, direction in enumerate(directions):
        shortening = (miters[i] - miters[(i + 1) % len(points)]).dot(direction)
        if shortening > EPSILON:
            inset = min(inset, 0.45 * edges[i].length / shortening)

    concave = any(
        directions[i - 1].cross(direction) * orientation < -EPSILON
        for i, direction in enumerate(directions)
    )
    while inset >= 0.75:
        inner = [point + miter * inset for point, miter in zip(points, miters)]
        if not concave or (inside(inner[0], points) and not crossing(points, inner)):
            return inner, inset
        inset *= 0.5
    return None
