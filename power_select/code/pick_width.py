"""Screen-space edge pickup where an edge competes with a face."""

from math import hypot, inf

EDGE_FRACTION = 0.20


def within_face_margin(pixel, start, end, foot, distance, polygon):
    """Compare against the first boundary across the face from the edge."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    if distance < 1e-6 or not length:
        return True
    tx, ty = dx / length, dy / length
    nx, ny = -ty, tx
    if (pixel[0] - foot[0]) * nx + (pixel[1] - foot[1]) * ny < 0:
        nx, ny = -nx, -ny

    width = inf
    x, y = polygon[-1]
    previous_along = (x - foot[0]) * tx + (y - foot[1]) * ty
    previous_across = (x - foot[0]) * nx + (y - foot[1]) * ny
    for x, y in polygon:
        along = (x - foot[0]) * tx + (y - foot[1]) * ty
        across = (x - foot[0]) * nx + (y - foot[1]) * ny
        if (previous_along > 0) != (along > 0):
            fraction = previous_along / (previous_along - along)
            crossing = previous_across + fraction * (across - previous_across)
            if 1e-6 < crossing < width:
                width = crossing
        previous_along, previous_across = along, across
    return distance <= EDGE_FRACTION * width
