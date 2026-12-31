"""Pruebas independientes del revisor (B) para M1."""
import pytest

from src.crawler import (FetchError, HttpFetcher, Page, StopCrawl, crawl)

ROOT = "https://example.test/"


def page(book=None, next_href=None):
    body = f'<article class="product_pod"><h3><a href="{book}">x</a></h3></article>' if book else ""
    if next_href:
        body += f'<ul><li class="next"><a href="{next_href}">next</a></li></ul>'
    return f"<html><body>{body}</body></html>".encode()


class Response:
    def __init__(self, status, headers=None):
        self.status_code, self.content = status, b"<html></html>"
        self.headers = {"Content-Type": "text/html", **(headers or {})}


class Session:
    def __init__(self, *responses):
        self.responses, self.headers, self.calls = list(responses), {}, 0

    def get(self, url, **kwargs):
        self.calls += 1
        return self.responses.pop(0)


def fetcher(*responses):
    session = Session(*responses)
    return HttpFetcher(session=session, sleep=lambda s: None, clock=lambda: 0), session


def test_5xx_se_reintenta_y_se_recupera():
    fetch, session = fetcher(Response(503), Response(200))
    assert fetch(ROOT).url == ROOT and session.calls == 2


def test_redirecciones_infinitas_terminan():
    fetch, session = fetcher(*[Response(302, {"Location": "/otra"})] * 4)
    with pytest.raises(FetchError):
        fetch(ROOT)
    assert session.calls == 4


def test_respuesta_no_html_se_reporta(tmp_path):
    report = crawl(ROOT, lambda url: Page(url, b"{}", "application/json"), tmp_path)
    assert report["urls_found"] == 0 and "no es HTML" in report["errors"][0]["message"]


def test_pagina_sin_fichas_se_reporta(tmp_path):
    report = crawl(ROOT, lambda url: Page(url, page(), "text/html"), tmp_path)
    assert len(report["errors"]) == 1


def test_detencion_por_429_conserva_lo_descubierto(tmp_path):
    def fetch(url):
        if url != ROOT:
            raise StopCrawl("429", 429)
        return Page(url, page("a.html", "p2.html"), "text/html")

    report = crawl(ROOT, fetch, tmp_path)
    assert report["urls_found"] == 1 and report["errors"][0]["http_status"] == 429
    assert (tmp_path / "processed" / "urls.csv").exists()
