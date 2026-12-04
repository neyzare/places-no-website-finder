from pathlib import Path

from restaurants_sans_site.cache import Cache
from restaurants_sans_site.models import Cell, Place

CELL = Cell(lat_min=48.85, lng_min=2.36, lat_max=48.86, lng_max=2.37)


def test_cache_survives_reopen(tmp_path: Path) -> None:
    db = tmp_path / "data" / "cache.db"
    with Cache(db) as cache:
        assert cache.get_count(CELL, "ids") is None
        cache.set_count(CELL, "ids", 60)
        cache.save_cell_places(CELL, [Place(id="a", name="A"), Place(id="b")])
        cache.save_cell_places(CELL, [Place(id="a", name="A bis")])  # dédoublonné par id

    with Cache(db) as cache:  # « après un crash »
        assert cache.get_count(CELL, "ids") == 60
        assert cache.get_count(CELL, "full") == 1
        places = {p.id: p for p in cache.all_places()}
        assert set(places) == {"a", "b"}
        assert places["a"].name == "A bis"
