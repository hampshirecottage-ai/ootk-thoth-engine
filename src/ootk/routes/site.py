"""Site files: robots.txt, the sitemap, the search-console check file, the favicon and the
health check. None of them shows a reading or needs a visitor's input."""
import html

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, PlainTextResponse, Response

from ootk import web

router = APIRouter()

# Google Search Console's ownership check: it fetches this file and expects exactly this line.
GOOGLE_SITE_VERIFICATION = "google2b71e1d47428ebc8"


@router.get("/robots.txt", response_class=PlainTextResponse)
def robots_txt(request: Request):
    """Search engines may list the guide pages and the card pages, never saved or shared
    readings."""
    return ("User-agent: *\n"
            "Disallow: /report/\n"
            "Disallow: /generate_report\n"
            "Disallow: /reading\n"
            "Disallow: /journal\n"
            f"\nSitemap: {web.site_url(request)}/sitemap.xml\n")


@router.get("/sitemap.xml")
def sitemap_xml(request: Request):
    base = web.site_url(request)
    pages = web.PUBLIC_PAGES + ["/cards"]
    try:
        pages += [f"/card/{c['slug']}" for c in web.card_pages()]
    except psycopg.OperationalError as e:      # the sitemap still lists the other pages
        web.log.warning("sitemap without card pages: %s", e)
    urls = "".join(f"<url><loc>{html.escape(base + path)}</loc></url>" for path in pages)
    return Response('<?xml version="1.0" encoding="UTF-8"?>'
                    f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
                    media_type="application/xml")


@router.get(f"/{GOOGLE_SITE_VERIFICATION}.html", response_class=PlainTextResponse, include_in_schema=False)
def google_site_verification():
    return f"google-site-verification: {GOOGLE_SITE_VERIFICATION}.html"


@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    """Browsers and crawlers ask for /favicon.ico whatever the page links to."""
    return FileResponse(web.static_dir / "site" / "favicon.ico", media_type="image/x-icon",
                        headers={"Cache-Control": "public, max-age=86400"})


@router.get(web.HEALTH_PATH, response_class=PlainTextResponse, include_in_schema=False)
async def healthz():
    """Render's health check: see web.HEALTH_PATH."""
    return PlainTextResponse("ok", headers={"Cache-Control": "no-store"})
