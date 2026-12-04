import asyncio

import httpx
import pytest

from restaurants_sans_site.classify import check_alive, classify, host_of
from restaurants_sans_site.models import SiteStatus as S


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("", S.AUCUN),
        ("   ", S.AUCUN),
        ("https://www.facebook.com/chezpaul", S.RESEAU_SOCIAL),
        ("http://m.facebook.com/chezpaul", S.RESEAU_SOCIAL),
        ("https://instagram.com/chezpaul/", S.RESEAU_SOCIAL),
        ("https://www.tiktok.com/@chezpaul", S.RESEAU_SOCIAL),
        ("https://linktr.ee/chezpaul", S.RESEAU_SOCIAL),
        ("https://www.thefork.fr/restaurant/chez-paul-r1234", S.PLATEFORME),
        ("https://www.lafourchette.com/restaurant/x", S.PLATEFORME),
        ("https://www.ubereats.com/fr/store/chez-paul/abc", S.PLATEFORME),
        ("https://deliveroo.fr/fr/menu/paris/x", S.PLATEFORME),
        ("https://www.just-eat.fr/menu/x", S.PLATEFORME),
        ("https://bookings.zenchef.com/results?rid=1", S.PLATEFORME),
        ("https://chez-paul.business.site/", S.PLATEFORME),
        ("https://sites.google.com/view/chezpaul", S.PLATEFORME),
        ("http://le-temps-au-temps.lafourchette.rest/", S.PLATEFORME),
        ("https://www.link-ultra.com/chezpaul", S.RESEAU_SOCIAL),
        ("https://www.chezpaul.fr/", S.SITE_OK),
        ("chezpaul.fr", S.SITE_OK),
        ("HTTPS://WWW.CHEZPAUL.FR", S.SITE_OK),
    ],
)
def test_classify(url: str, expected: S) -> None:
    assert classify(url) is expected


def test_lookalike_domains_are_not_platforms() -> None:
    # Ne doit pas matcher par simple suffixe de chaîne.
    assert classify("https://notfacebook.com") is S.SITE_OK
    assert classify("https://mythefork.fr") is S.SITE_OK


def test_host_of_strips_www_and_port() -> None:
    assert host_of("https://www.Example.fr:8443/a?b=c") == "example.fr"


def run_check(handler: httpx.MockTransport) -> bool:
    async def go() -> bool:
        async with httpx.AsyncClient(transport=handler) as client:
            return await check_alive(client, "https://chezpaul.fr")

    return asyncio.run(go())


def test_check_alive_ok() -> None:
    assert run_check(httpx.MockTransport(lambda r: httpx.Response(200)))


def test_check_alive_falls_back_to_get_when_head_refused() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(405 if req.method == "HEAD" else 200)

    assert run_check(httpx.MockTransport(handler))


def test_check_alive_dead_on_404_and_errors() -> None:
    assert not run_check(httpx.MockTransport(lambda r: httpx.Response(404)))
    assert not run_check(httpx.MockTransport(lambda r: httpx.Response(503)))

    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("dns", request=req)

    assert not run_check(httpx.MockTransport(boom))


def test_check_alive_antibot_counts_as_alive() -> None:
    assert run_check(httpx.MockTransport(lambda r: httpx.Response(403)))
