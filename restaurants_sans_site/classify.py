"""Classement du site web d'un lieu : absent, réseau social, plateforme, mort ou OK."""

from urllib.parse import urlsplit

import httpx

from restaurants_sans_site import config
from restaurants_sans_site.models import SiteStatus

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 Safari/605.1.15"


def host_of(url: str) -> str:
    if "://" not in url:
        url = "https://" + url
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    return host.removeprefix("www.")


def _matches(host: str, domains: frozenset[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def classify(website: str) -> SiteStatus:
    """Classement hors réseau : SITE_MORT n'est décidé que par check_alive()."""
    website = website.strip()
    if not website:
        return SiteStatus.AUCUN
    host = host_of(website)
    if not host:
        return SiteStatus.AUCUN
    if _matches(host, config.SOCIAL_DOMAINS):
        return SiteStatus.RESEAU_SOCIAL
    if _matches(host, config.PLATFORM_DOMAINS):
        return SiteStatus.PLATEFORME
    return SiteStatus.SITE_OK


async def check_alive(client: httpx.AsyncClient, url: str) -> bool:
    """HEAD puis GET en repli ; vivant si l'un des deux répond avant 5 s sans 4xx/5xx."""
    if "://" not in url:
        url = "https://" + url
    for method in ("HEAD", "GET"):
        try:
            resp = await client.request(
                method,
                url,
                timeout=config.SITE_CHECK_TIMEOUT_S,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            )
        except httpx.HTTPError:
            continue
        # ponytail: 403/429 = anti-bot (Cloudflare...), le site existe ; on ne le déclare pas mort.
        if resp.status_code < 400 or resp.status_code in (403, 429):
            return True
    return False
