"""Modèles typés : cellule de grille, lieu, statut du site."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class SiteStatus(StrEnum):
    AUCUN = "AUCUN"
    RESEAU_SOCIAL = "RESEAU_SOCIAL"
    PLATEFORME = "PLATEFORME"
    SITE_MORT = "SITE_MORT"
    SITE_OK = "SITE_OK"


class Cell(BaseModel, frozen=True):
    lat_min: float
    lng_min: float
    lat_max: float
    lng_max: float

    @property
    def key(self) -> str:
        return f"{self.lat_min:.6f},{self.lng_min:.6f},{self.lat_max:.6f},{self.lng_max:.6f}"

    def rectangle(self) -> dict[str, Any]:
        return {
            "rectangle": {
                "low": {"latitude": self.lat_min, "longitude": self.lng_min},
                "high": {"latitude": self.lat_max, "longitude": self.lng_max},
            }
        }


class Place(BaseModel):
    id: str
    name: str = ""
    address: str = ""
    postal_code: str = ""
    phone: str = ""
    website: str = ""
    rating: float | None = None
    user_rating_count: int = 0
    primary_type: str = ""
    maps_uri: str = ""
    business_status: str = ""

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> "Place":
        postal = next(
            (
                c.get("longText", "")
                for c in raw.get("addressComponents", [])
                if "postal_code" in c.get("types", [])
            ),
            "",
        )
        return cls(
            id=raw["id"],
            name=raw.get("displayName", {}).get("text", ""),
            address=raw.get("formattedAddress", ""),
            postal_code=postal,
            phone=raw.get("nationalPhoneNumber", ""),
            website=raw.get("websiteUri", ""),
            rating=raw.get("rating"),
            user_rating_count=raw.get("userRatingCount", 0),
            primary_type=raw.get("primaryType", ""),
            maps_uri=raw.get("googleMapsUri", ""),
            business_status=raw.get("businessStatus", ""),
        )
