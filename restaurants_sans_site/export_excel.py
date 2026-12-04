"""Export Excel des prospects (tout sauf SITE_OK) avec un onglet de statistiques."""

from collections import Counter
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from restaurants_sans_site.models import Place, SiteStatus

HEADERS = [
    "nom",
    "adresse",
    "arrondissement",
    "téléphone",
    "statut_site",
    "url_trouvée",
    "note",
    "nb_avis",
    "type principal",
    "lien Google Maps",
    "place_id",
]
MAPS_COL = HEADERS.index("lien Google Maps") + 1
MAX_COL_WIDTH = 60

type Classified = list[tuple[Place, SiteStatus]]


def default_path(output_dir: Path = Path("output")) -> Path:
    return output_dir / f"restaurants-sans-site-{date.today().isoformat()}.xlsx"


def _header(ws: Worksheet, headers: list[str]) -> None:
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    ws.freeze_panes = "A2"


def _autosize(ws: Worksheet) -> None:
    for i, col in enumerate(ws.iter_cols(values_only=True), start=1):
        width = max(len(str(v)) for v in col if v is not None)
        ws.column_dimensions[get_column_letter(i)].width = min(width + 2, MAX_COL_WIDTH)


def export_excel(classified: Classified, path: Path) -> Path:
    """classified : tous les lieux récupérés et leur statut ; seuls les non SITE_OK sont listés."""
    prospects = sorted(
        ((p, s) for p, s in classified if s is not SiteStatus.SITE_OK),
        key=lambda ps: (ps[0].postal_code or "99999", -ps[0].user_rating_count),
    )

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Restaurants"
    _header(ws, HEADERS)
    for p, status in prospects:
        ws.append(
            [
                p.name,
                p.address,
                p.postal_code,
                p.phone,
                status.value,
                p.website,
                p.rating,
                p.user_rating_count,
                p.primary_type,
                p.maps_uri,
                p.id,
            ]
        )
        link = ws.cell(row=ws.max_row, column=MAPS_COL)
        if p.maps_uri:
            link.hyperlink = p.maps_uri
            link.style = "Hyperlink"
    ws.auto_filter.ref = ws.dimensions
    _autosize(ws)

    stats = wb.create_sheet("Stats")
    _header(stats, ["indicateur", "valeur"])
    stats.append(["total récupéré", len(classified)])
    stats.append(["prospects exportés", len(prospects)])
    stats.append([])
    stats.append(["par statut (tous les lieux)", ""])
    by_status = Counter(s for _, s in classified)
    for status in SiteStatus:
        stats.append([status.value, by_status[status]])
    stats.append([])
    stats.append(["prospects par arrondissement", ""])
    for cp, n in sorted(Counter(p.postal_code or "inconnu" for p, _ in prospects).items()):
        stats.append([cp, n])
    _autosize(stats)

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
