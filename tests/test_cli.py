from pathlib import Path

import pytest
from typer.testing import CliRunner

from restaurants_sans_site import config
from restaurants_sans_site.cache import Cache
from restaurants_sans_site.cli import app, estimate
from restaurants_sans_site.grid import make_grid, subdivide


def test_dry_run_needs_no_api_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    result = CliRunner().invoke(
        app, ["--dry-run", "--arrondissement", "11", "--cache", str(tmp_path / "c.db")]
    )
    assert result.exit_code == 0, result.output
    assert "Estimation" in result.output


def test_estimate_is_exact_once_explored(tmp_path: Path) -> None:
    cells = make_grid(config.ARRONDISSEMENT_BBOX[11])[:2]
    a, b = cells
    with Cache(tmp_path / "c.db") as cache:
        cache.set_count(a, "ids", config.SATURATION)  # saturée : subdivisée
        for i, q in enumerate(subdivide(a)):
            cache.set_count(q, "ids", [0, 1, 20, 41][i])  # 0 + 1 + 1 + 3 pages
        cache.set_count(b, "ids", 25)  # 2 pages, mais déjà payée
        cache.save_cell_places(b, [])
        assert estimate(cells, cache) == (5, 0)
