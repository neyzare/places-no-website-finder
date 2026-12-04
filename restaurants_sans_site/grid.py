"""Découpage de Paris en cellules et subdivision récursive des cellules saturées."""

import asyncio
import math
from collections.abc import Awaitable, Callable

from restaurants_sans_site import config
from restaurants_sans_site.models import Cell

M_PER_DEG_LAT = 111_320.0


def m_per_deg_lng(lat: float) -> float:
    return M_PER_DEG_LAT * math.cos(math.radians(lat))


def make_grid(bbox: config.BBox, size_m: float = config.CELL_SIZE_M) -> list[Cell]:
    """Cellules d'environ size_m de côté couvrant bbox sans trou ni chevauchement."""
    lat_min, lng_min, lat_max, lng_max = bbox
    dlat = size_m / M_PER_DEG_LAT
    dlng = size_m / m_per_deg_lng((lat_min + lat_max) / 2)
    n_lat = math.ceil((lat_max - lat_min) / dlat)
    n_lng = math.ceil((lng_max - lng_min) / dlng)
    return [
        Cell(
            lat_min=lat_min + i * dlat,
            lng_min=lng_min + j * dlng,
            lat_max=min(lat_min + (i + 1) * dlat, lat_max),
            lng_max=min(lng_min + (j + 1) * dlng, lng_max),
        )
        for i in range(n_lat)
        for j in range(n_lng)
    ]


def subdivide(cell: Cell) -> list[Cell]:
    lat_mid = (cell.lat_min + cell.lat_max) / 2
    lng_mid = (cell.lng_min + cell.lng_max) / 2
    return [
        Cell(lat_min=a, lng_min=b, lat_max=c, lng_max=d)
        for a, c in ((cell.lat_min, lat_mid), (lat_mid, cell.lat_max))
        for b, d in ((cell.lng_min, lng_mid), (lng_mid, cell.lng_max))
    ]


def side_m(cell: Cell) -> float:
    """Plus petit côté de la cellule, en mètres."""
    lat_mid = (cell.lat_min + cell.lat_max) / 2
    return min(
        (cell.lat_max - cell.lat_min) * M_PER_DEG_LAT,
        (cell.lng_max - cell.lng_min) * m_per_deg_lng(lat_mid),
    )


def is_saturated(count: int) -> bool:
    return count >= config.SATURATION


def should_split(cell: Cell, count: int) -> bool:
    return is_saturated(count) and side_m(cell) / 2 >= config.MIN_CELL_SIZE_M


async def find_leaves(
    cells: list[Cell], count: Callable[[Cell], Awaitable[int]]
) -> dict[Cell, int]:
    """Explore les cellules ; une cellule saturée est remplacée par ses 4 quarts.

    Renvoie les cellules finales et leur nombre de résultats. Une feuille encore saturée
    sous MIN_CELL_SIZE_M est gardée telle quelle (quelques lieux peuvent manquer).
    """
    leaves: dict[Cell, int] = {}

    async def visit(cell: Cell) -> None:
        n = await count(cell)
        if should_split(cell, n):
            await asyncio.gather(*(visit(c) for c in subdivide(cell)))
        else:
            leaves[cell] = n

    await asyncio.gather(*(visit(c) for c in cells))
    return leaves
