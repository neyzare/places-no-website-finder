from pathlib import Path

from openpyxl import load_workbook

from restaurants_sans_site.export_excel import HEADERS, export_excel
from restaurants_sans_site.models import Place
from restaurants_sans_site.models import SiteStatus as S


def place(pid: str, cp: str, reviews: int) -> Place:
    return Place(
        id=pid,
        name=pid,
        postal_code=cp,
        user_rating_count=reviews,
        maps_uri="https://maps.google.com/?cid=" + pid,
    )


def test_export_filters_sorts_and_writes_stats(tmp_path: Path) -> None:
    classified = [
        (place("ok", "75011", 999), S.SITE_OK),
        (place("b", "75011", 10), S.AUCUN),
        (place("a", "75011", 500), S.RESEAU_SOCIAL),
        (place("c", "75003", 1), S.PLATEFORME),
    ]
    path = export_excel(classified, tmp_path / "out" / "x.xlsx")

    wb = load_workbook(path)
    ws = wb["Restaurants"]
    assert [c.value for c in ws[1]] == HEADERS
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref
    ids = [row[-1] for row in ws.iter_rows(min_row=2, values_only=True)]
    assert ids == ["c", "a", "b"]  # arrondissement puis nb_avis décroissant, sans SITE_OK
    assert ws.cell(row=2, column=HEADERS.index("lien Google Maps") + 1).hyperlink is not None

    stats = {r[0]: r[1] for r in wb["Stats"].iter_rows(min_row=2, values_only=True) if r[0]}
    assert stats["total récupéré"] == 4
    assert stats["prospects exportés"] == 3
    assert stats["SITE_OK"] == 1 and stats["AUCUN"] == 1
    assert stats["75011"] == 2 and stats["75003"] == 1
