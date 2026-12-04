"""Commande principale : explore la grille, récupère les lieux, classe les sites, exporte."""

import asyncio
import logging
import math
from collections import Counter
from pathlib import Path
from typing import Annotated

import httpx
import typer
from rich.console import Console
from rich.logging import RichHandler
from rich.progress import Progress
from rich.table import Table

from restaurants_sans_site import config
from restaurants_sans_site.cache import Cache
from restaurants_sans_site.classify import check_alive, classify
from restaurants_sans_site.export_excel import default_path, export_excel
from restaurants_sans_site.grid import find_leaves, make_grid, should_split
from restaurants_sans_site.models import Cell, Place, SiteStatus
from restaurants_sans_site.places_client import BudgetExceeded, PlacesClient

log = logging.getLogger("restaurants_sans_site")
console = Console()
app = typer.Typer(add_completion=False)

# ponytail: heuristique (requêtes facturées par cellule de 500 m, subdivisions comprises) utilisée
# par --dry-run tant que la passe 1 n'a pas tourné ; --explore-only donne le chiffre exact.
EST_BILLED_PER_CELL = 3.5
SITE_CHECK_CONCURRENCY = 20
PARIS_CODES = set().union(*(config.postal_codes(a) for a in range(1, 21)))

type Classified = list[tuple[Place, SiteStatus]]


def pages_for(count: int) -> int:
    return math.ceil(count / config.PAGE_SIZE)


def cost_usd(requests: int) -> tuple[float, float]:
    """Coût brut, puis coût après le quota gratuit mensuel (s'il n'est pas déjà entamé)."""
    price = config.ENTERPRISE_PRICE_PER_1000 / 1000
    return requests * price, max(0, requests - config.ENTERPRISE_FREE_PER_MONTH) * price


def show_cost(label: str, requests: int) -> None:
    gross, net = cost_usd(requests)
    console.print(
        f"[bold]{label}[/] : {requests} requêtes Text Search Enterprise, "
        f"{gross:.2f} $ brut, {net:.2f} $ après les {config.ENTERPRISE_FREE_PER_MONTH} gratuites"
    )


def pending(leaves: dict[Cell, int], cache: Cache) -> dict[Cell, int]:
    """Cellules finales non vides dont la passe 2 n'est pas encore en cache."""
    return {c: n for c, n in leaves.items() if n > 0 and cache.get_count(c, "full") is None}


def pending_requests(leaves: dict[Cell, int], cache: Cache) -> int:
    return sum(pages_for(n) for n in pending(leaves, cache).values())


def estimate(cells: list[Cell], cache: Cache) -> tuple[int, int]:
    """(requêtes facturées restantes estimées, cellules encore inconnues), sans appel API."""
    unknown = 0

    async def cached_count(cell: Cell) -> int:
        nonlocal unknown
        n = cache.get_count(cell, "ids")
        if n is None:
            unknown += 1
            return 0
        return n

    leaves = asyncio.run(find_leaves(cells, cached_count))
    return pending_requests(leaves, cache) + math.ceil(unknown * EST_BILLED_PER_CELL), unknown


async def explore(
    cells: list[Cell], cache: Cache, client: PlacesClient, progress: Progress
) -> dict[Cell, int]:
    """Passe 1 gratuite (SKU IDs Only) : résultats par cellule, subdivision si saturée."""
    task = progress.add_task("Passe 1 gratuite : cellules", total=len(cells))

    async def count(cell: Cell) -> int:
        n = cache.get_count(cell, "ids")
        if n is None:
            n = len(await client.search_cell(cell, config.IDS_FIELD_MASK))
            cache.set_count(cell, "ids", n)
        if should_split(cell, n):
            progress.update(task, total=(progress.tasks[task].total or 0) + 4)
        progress.advance(task)
        return n

    return await find_leaves(cells, count)


async def fetch(
    leaves: dict[Cell, int],
    cache: Cache,
    client: PlacesClient,
    progress: Progress,
    max_requests: int | None,
) -> int:
    """Passe 2 payante : cellules non vides pas encore en cache. Renvoie le nombre sauté."""
    todo = pending(leaves, cache)
    show_cost("Passe 2", pending_requests(leaves, cache))
    task = progress.add_task("Passe 2 payante : cellules", total=len(todo))
    planned = 0
    skipped = 0

    async def one(cell: Cell, n: int) -> None:
        nonlocal planned, skipped
        pages = pages_for(n)
        # Budget réservé par cellule entière, sans await avant : pas de cellule payée à moitié.
        if max_requests is not None and planned + pages > max_requests:
            skipped += 1
        else:
            planned += pages
            try:
                raw = await client.search_cell(cell, config.FULL_FIELD_MASK)
                cache.save_cell_places(cell, [Place.from_api(r) for r in raw])
            except BudgetExceeded:
                skipped += 1
        progress.update(
            task, advance=1, description=f"Passe 2 : {cache.count_places()} lieux uniques"
        )

    await asyncio.gather(*(one(c, n) for c, n in todo.items()))
    return skipped


async def classify_all(places: list[Place], check_sites: bool, progress: Progress) -> Classified:
    result: Classified = [(p, classify(p.website)) for p in places]
    if not check_sites:
        return result
    to_check = [i for i, (_, s) in enumerate(result) if s is SiteStatus.SITE_OK]
    task = progress.add_task("Vérification des sites", total=len(to_check))
    sem = asyncio.Semaphore(SITE_CHECK_CONCURRENCY)

    # On teste si le site répond, pas sa sécurité : sans ça, une chaîne de certificats
    # incomplète (que les navigateurs complètent) donnerait un faux SITE_MORT.
    async with httpx.AsyncClient(verify=False) as http:

        async def check(i: int) -> None:
            place = result[i][0]
            async with sem:
                if not await check_alive(http, place.website):
                    result[i] = (place, SiteStatus.SITE_MORT)
            progress.advance(task)

        await asyncio.gather(*(check(i) for i in to_check))
    return result


def in_scope(place: Place, arrondissement: int | None) -> bool:
    codes = config.postal_codes(arrondissement) if arrondissement else PARIS_CODES
    return place.business_status == "OPERATIONAL" and place.postal_code in codes


def show_stats(classified: Classified) -> None:
    table = Table(title="Statuts")
    table.add_column("statut")
    table.add_column("nb", justify="right")
    by_status = Counter(s for _, s in classified)
    for status in SiteStatus:
        table.add_row(status.value, str(by_status[status]))
    table.add_row("[bold]total", f"[bold]{len(classified)}")
    console.print(table)


async def run(
    cells: list[Cell],
    cache: Cache,
    arrondissement: int | None,
    max_requests: int | None,
    check_sites: bool,
    explore_only: bool,
    output: Path,
) -> None:
    with Progress(console=console) as progress:
        async with PlacesClient(config.api_key(), max_requests) as client:
            leaves = await explore(cells, cache, client, progress)
            log.info("%d cellules finales après subdivision", len(leaves))
            if explore_only:
                show_cost("Estimation exacte de la passe 2", pending_requests(leaves, cache))
                return
            skipped = await fetch(leaves, cache, client, progress, max_requests)
            log.info("Requêtes facturées pendant ce run : %d", client.billed_requests)
            if skipped:
                log.warning("%d cellules sautées (plafond --max-requests atteint)", skipped)

        places = [p for p in cache.all_places() if in_scope(p, arrondissement)]
        classified = await classify_all(places, check_sites, progress)

    path = export_excel(classified, output)
    show_stats(classified)
    console.print(f"Fichier écrit : [bold]{path}[/]")


@app.command()
def main(
    arrondissement: Annotated[
        int | None, typer.Option(min=1, max=20, help="Limiter à un arrondissement (1 à 20).")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Estimer requêtes et coût sans appeler l'API.")
    ] = False,
    explore_only: Annotated[
        bool,
        typer.Option("--explore-only", help="Passe 1 gratuite seulement, puis coût exact."),
    ] = False,
    max_requests: Annotated[
        int | None, typer.Option(min=0, help="Plafond de requêtes facturées pour ce run.")
    ] = None,
    check_sites: Annotated[
        bool, typer.Option("--check-sites", help="Tester les sites (HEAD/GET, 5 s): SITE_MORT.")
    ] = False,
    cache_path: Annotated[Path, typer.Option("--cache", help="Base SQLite.")] = Path(
        "data/cache.db"
    ),
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Fichier .xlsx.")] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Liste les restaurants parisiens sans vrai site web et les exporte en Excel."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(message)s",
        handlers=[RichHandler(console=console, show_path=False)],
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    bbox = config.ARRONDISSEMENT_BBOX[arrondissement] if arrondissement else config.PARIS_BBOX
    cells = make_grid(bbox)
    zone = f"{arrondissement}e arrondissement" if arrondissement else "Paris"
    log.info("%s : %d cellules de %d m", zone, len(cells), config.CELL_SIZE_M)

    with Cache(cache_path) as cache:
        if dry_run:
            remaining, unknown = estimate(cells, cache)
            show_cost("Estimation", remaining)
            if unknown:
                console.print(
                    f"{unknown} cellules jamais explorées : heuristique de "
                    f"{EST_BILLED_PER_CELL} req/cellule. "
                    "--explore-only (gratuit) donne le chiffre exact."
                )
            if max_requests is not None and remaining > max_requests:
                console.print(f"Le plafond --max-requests {max_requests} arrêtera le run avant.")
            return
        asyncio.run(
            run(
                cells,
                cache,
                arrondissement,
                max_requests,
                check_sites,
                explore_only,
                output or default_path(),
            )
        )
