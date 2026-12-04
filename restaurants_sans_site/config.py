"""Constantes du projet : API, grille, tarification, zones géographiques."""

import os

from dotenv import load_dotenv

load_dotenv()

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"


def api_key() -> str:
    key = os.environ.get("GOOGLE_PLACES_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GOOGLE_PLACES_API_KEY manquante (voir .env.example)")
    return key


# Passe 1 : SKU "Essentials IDs Only", gratuit et sans plafond. Sert à détecter la saturation.
IDS_FIELD_MASK = "places.id,nextPageToken"

# Passe 2 : websiteUri/nationalPhoneNumber/rating/userRatingCount => SKU Text Search Enterprise.
FULL_FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.addressComponents",
        "places.nationalPhoneNumber",
        "places.websiteUri",
        "places.rating",
        "places.userRatingCount",
        "places.primaryType",
        "places.googleMapsUri",
        "places.businessStatus",
        "nextPageToken",
    ]
)

PAGE_SIZE = 20
MAX_PAGES = 3  # l'API plafonne à 60 résultats par requête
SATURATION = PAGE_SIZE * MAX_PAGES

# Text Search Enterprise (doc Google, décembre 2026) : 1 000 req/mois offertes, puis 35 $ / 1 000.
ENTERPRISE_FREE_PER_MONTH = 1000
ENTERPRISE_PRICE_PER_1000 = 35.0

MAX_CONCURRENCY = 5
HTTP_TIMEOUT_S = 30.0
SITE_CHECK_TIMEOUT_S = 5.0

CELL_SIZE_M = 500
MIN_CELL_SIZE_M = 60  # en dessous, on arrête de subdiviser même si saturé

# (lat_min, lng_min, lat_max, lng_max)
type BBox = tuple[float, float, float, float]

PARIS_BBOX: BBox = (48.8155, 2.2241, 48.9022, 2.4699)

# Boîtes approximatives et volontairement un peu larges : le code postal fait le tri final.
ARRONDISSEMENT_BBOX: dict[int, BBox] = {
    1: (48.8530, 2.3180, 48.8710, 2.3530),
    2: (48.8620, 2.3300, 48.8730, 2.3570),
    3: (48.8540, 2.3480, 48.8690, 2.3700),
    4: (48.8440, 2.3420, 48.8640, 2.3710),
    5: (48.8350, 2.3340, 48.8550, 2.3690),
    6: (48.8380, 2.3140, 48.8600, 2.3470),
    7: (48.8440, 2.2870, 48.8650, 2.3320),
    8: (48.8620, 2.2930, 48.8850, 2.3290),
    9: (48.8690, 2.3280, 48.8850, 2.3520),
    10: (48.8660, 2.3440, 48.8860, 2.3800),
    11: (48.8490, 2.3610, 48.8730, 2.4010),
    12: (48.8155, 2.3620, 48.8520, 2.4699),
    13: (48.8155, 2.3390, 48.8440, 2.3930),
    14: (48.8155, 2.2990, 48.8450, 2.3470),
    15: (48.8230, 2.2620, 48.8600, 2.3270),
    16: (48.8155, 2.2241, 48.8820, 2.2970),
    17: (48.8720, 2.2650, 48.9022, 2.3330),
    18: (48.8810, 2.3270, 48.9022, 2.3730),
    19: (48.8700, 2.3620, 48.9022, 2.4120),
    20: (48.8450, 2.3750, 48.8800, 2.4180),
}


def postal_codes(arrondissement: int) -> set[str]:
    codes = {f"750{arrondissement:02d}"}
    if arrondissement == 16:
        codes.add("75116")
    return codes


# Domaines comparés au nom d'hôte, sous-domaines inclus (m.facebook.com => facebook.com).
SOCIAL_DOMAINS: frozenset[str] = frozenset(
    {
        "facebook.com",
        "fb.com",
        "fb.me",
        "instagram.com",
        "instagr.am",
        "tiktok.com",
        "linktr.ee",
        "linktree.com",
        "link-ultra.com",
        "x.com",
        "twitter.com",
        "snapchat.com",
    }
)

PLATFORM_DOMAINS: frozenset[str] = frozenset(
    {
        # Réservation
        "thefork.fr",
        "thefork.com",
        "lafourchette.com",
        "lafourchette.rest",
        "zenchef.com",
        "sevenrooms.com",
        "resy.com",
        "opentable.fr",
        "opentable.com",
        "guestonline.io",
        "guestonline.fr",
        # Livraison et commande
        "ubereats.com",
        "deliveroo.fr",
        "deliveroo.com",
        "just-eat.fr",
        "justeat.com",
        "just-eat.com",
        "sumupstore.com",
        "order.online",
        # Annuaires et avis
        "tripadvisor.fr",
        "tripadvisor.com",
        "yelp.fr",
        "yelp.com",
        "pagesjaunes.fr",
        # Pages Google
        "business.site",
        "sites.google.com",
        "g.page",
        "goo.gl",
        "google.com",
    }
)
