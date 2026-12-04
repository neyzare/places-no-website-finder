"""Cache SQLite : cellules déjà interrogées et lieux récupérés, pour reprendre sans repayer."""

import sqlite3
from pathlib import Path
from types import TracebackType
from typing import Literal, Self

from restaurants_sans_site.models import Cell, Place

type Pass = Literal["ids", "full"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS cells (
    key   TEXT NOT NULL,
    pass  TEXT NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (key, pass)
);
CREATE TABLE IF NOT EXISTS places (
    id   TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
"""


class Cache:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.executescript(SCHEMA)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._db.close()

    def get_count(self, cell: Cell, pass_: Pass) -> int | None:
        row = self._db.execute(
            "SELECT count FROM cells WHERE key = ? AND pass = ?", (cell.key, pass_)
        ).fetchone()
        return None if row is None else int(row[0])

    def set_count(self, cell: Cell, pass_: Pass, count: int) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO cells (key, pass, count) VALUES (?, ?, ?)",
                (cell.key, pass_, count),
            )

    def save_cell_places(self, cell: Cell, places: list[Place]) -> None:
        """Lieux et cellule marquée 'full' dans la même transaction : pas d'état à moitié écrit."""
        with self._db:
            self._db.executemany(
                "INSERT OR REPLACE INTO places (id, data) VALUES (?, ?)",
                [(p.id, p.model_dump_json()) for p in places],
            )
            self._db.execute(
                "INSERT OR REPLACE INTO cells (key, pass, count) VALUES (?, 'full', ?)",
                (cell.key, len(places)),
            )

    def count_places(self) -> int:
        return int(self._db.execute("SELECT COUNT(*) FROM places").fetchone()[0])

    def all_places(self) -> list[Place]:
        rows = self._db.execute("SELECT data FROM places").fetchall()
        return [Place.model_validate_json(r[0]) for r in rows]
