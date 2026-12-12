"""Verify that the face contour stays inside narrow and concave polygons."""

import sys
from pathlib import Path

from mathutils import Vector


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from power_select.code.outline_geometry import inset_contour, inside

    cases = (
        ([(0, 0), (40, 0), (40, 24), (0, 24)], 4),
        ([(0, 0), (40, 0), (40, 6), (0, 6)], 1.35),
        (
            [
                (0, 0),
                (20, 0),
                (20, 8),
                (34, 8),
                (34, 0),
                (54, 0),
                (54, 20),
                (34, 20),
                (34, 12),
                (20, 12),
                (20, 20),
                (0, 20),
            ],
            1,
        ),
    )
    for coordinates, expected in cases:
        for winding in (coordinates, coordinates[::-1]):
            face = [Vector(point) for point in winding]
            inner, distance = inset_contour(face, 4)
            assert abs(distance - expected) < 1e-4, (winding, distance, expected)
            assert len(inner) == len(face)
            for i, point in enumerate(inner):
                for step in (0, 0.25, 0.5, 0.75):
                    assert inside(point.lerp(inner[i - 1], step), face)
    assert (
        inset_contour([Vector(p) for p in ((0, 0), (15, 0), (15, 1), (0, 1))], 4)
        is None
    )
    print("Power Select inner face contours passed", flush=True)


if __name__ == "__main__":
    main()
