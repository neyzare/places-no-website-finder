import asyncio

import pytest

from restaurants_sans_site import config
from restaurants_sans_site.grid import find_leaves, make_grid, side_m, subdivide
from restaurants_sans_site.models import Cell

BBOX = config.ARRONDISSEMENT_BBOX[11]


def area(c: Cell) -> float:
    return (c.lat_max - c.lat_min) * (c.lng_max - c.lng_min)


def test_grid_covers_bbox_exactly() -> None:
    cells = make_grid(BBOX)
    lat_min, lng_min, lat_max, lng_max = BBOX
    assert all(
        lat_min <= c.lat_min < c.lat_max <= lat_max and lng_min <= c.lng_min < c.lng_max <= lng_max
        for c in cells
    )
    assert sum(area(c) for c in cells) == pytest.approx((lat_max - lat_min) * (lng_max - lng_min))


def test_grid_cells_are_about_500m() -> None:
    cells = make_grid(config.PARIS_BBOX)
    assert side_m(cells[0]) == pytest.approx(500, rel=0.01)
    assert all(side_m(c) <= 501 for c in cells)


def test_subdivide_gives_four_quarters() -> None:
    cell = make_grid(BBOX)[0]
    parts = subdivide(cell)
    assert len(set(parts)) == 4
    assert sum(area(p) for p in parts) == pytest.approx(area(cell))
    assert all(area(p) == pytest.approx(area(cell) / 4) for p in parts)


def test_find_leaves_subdivides_only_saturated_cells() -> None:
    root = make_grid(BBOX)[0]
    hot = subdivide(root)[0]  # seul ce quart reste saturé une fois

    async def count(cell: Cell) -> int:
        return config.SATURATION if cell in (root, hot) else 7

    leaves = asyncio.run(find_leaves([root], count))
    assert len(leaves) == 3 + 4
    assert root not in leaves and hot not in leaves
    assert set(leaves.values()) == {7}
    assert sum(area(c) for c in leaves) == pytest.approx(area(root))


def test_find_leaves_stops_at_min_size() -> None:
    async def always_full(cell: Cell) -> int:
        return config.SATURATION

    leaves = asyncio.run(find_leaves(make_grid(BBOX)[:1], always_full))
    assert all(side_m(c) >= config.MIN_CELL_SIZE_M for c in leaves)
    assert all(n == config.SATURATION for n in leaves.values())
