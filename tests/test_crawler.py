import csv

import pytest
import requests

from src.crawler import (FetchError, HttpFetcher, Page, StopCrawl, crawl,
                         make_doc_id, normalize_url)

ROOT = "https://example.test/"


def html(books=(), next_href=None):
    body = "".join(f'<article class="product_pod"><h3><a href="{b}">x</a></h3></article>'
                   for b in books)
    if next_href:
        body += f'<ul><li class="next"><a href="{next_href}">next</a></li></ul>'
    return f"<html><body>{body}</body></html>".encode()


def fake_site(pages):
    calls = []

    def fetch(url):
        calls.append(url)
        if url not in pages:
            raise FetchError("respuesta HTTP 404", 404)
        return Page(url, pages[url], "text/html")

    fetch.calls = calls
    return fetch


def rows(out):
    with (out / "processed" / "urls.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_normalize_url():
    assert normalize_url("../b.html", ROOT + "a/page.html") == ROOT + "b.html"
    assert normalize_url("HTTPS://Example.TEST:443/x?p=2#top", ROOT) == ROOT + "x?p=2"


def test_doc_id_is_stable():
    url = "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"
    assert make_doc_id(url) == "8496bf8dba16cd78"


def test_pagination_with_relative_links_ends_on_last_page(tmp_path):
    fetch = fake_site({
        ROOT: html(["catalogue/a.html"], "catalogue/page-2.html"),
        ROOT + "catalogue/page-2.html": html(["b.html"]),
    })
    report = crawl(ROOT, fetch, tmp_path)
    assert [r["source_url"] for r in rows(tmp_path)] == [
        ROOT + "catalogue/a.html", ROOT + "catalogue/b.html"]
    assert report["pages_visited"] == 2 and report["errors"] == []
    assert (tmp_path / "raw" / "catalogue" / "page_0002.html").exists()


def test_duplicates_and_cycle(tmp_path):
    fetch = fake_site({
        ROOT: html(["a.html", "a.html"], "p2.html"),
        ROOT + "p2.html": html(["a.html#x"], "/"),
    })
    report = crawl(ROOT, fetch, tmp_path)
    assert len(rows(tmp_path)) == 1
    assert report["duplicates_discarded"] == 2
    assert fetch.calls == [ROOT, ROOT + "p2.html"]


def test_external_links_are_ignored(tmp_path):
    fetch = fake_site({ROOT: html(["https://other.test/a.html", "b.html"],
                                  "https://other.test/p2.html")})
    crawl(ROOT, fetch, tmp_path)
    assert [r["source_url"] for r in rows(tmp_path)] == [ROOT + "b.html"]
    assert fetch.calls == [ROOT]


def test_failed_page_is_reported(tmp_path):
    fetch = fake_site({ROOT: html(["a.html"], "missing.html")})
    report = crawl(ROOT, fetch, tmp_path)
    assert report["errors"][0]["http_status"] == 404
    assert len(rows(tmp_path)) == 1


class Response:
    def __init__(self, status, headers=None):
        self.status_code = status
        self.headers = {"Content-Type": "text/html", **(headers or {})}
        self.content = b"<html></html>"


class Session:
    def __init__(self, *results):
        self.results, self.headers, self.calls = list(results), {}, 0

    def get(self, url, **kwargs):
        self.calls += 1
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def fetcher(*results):
    waits = []
    session = Session(*results)
    return HttpFetcher(session=session, sleep=waits.append, clock=lambda: 0), session, waits


def test_timeout_is_retried():
    fetch, session, _ = fetcher(*[requests.Timeout()] * 3)
    with pytest.raises(FetchError):
        fetch(ROOT)
    assert session.calls == 3


def test_404_is_not_retried():
    fetch, session, _ = fetcher(Response(404))
    with pytest.raises(FetchError):
        fetch(ROOT)
    assert session.calls == 1


def test_429_respects_retry_after():
    fetch, _, waits = fetcher(Response(429, {"Retry-After": "7"}), Response(200))
    assert fetch(ROOT).url == ROOT
    assert 7 in waits


def test_persistent_429_stops():
    fetch, _, _ = fetcher(*[Response(429)] * 3)
    with pytest.raises(StopCrawl):
        fetch(ROOT)


def test_external_redirect_is_not_followed():
    fetch, session, _ = fetcher(Response(302, {"Location": "https://other.test/"}))
    with pytest.raises(FetchError):
        fetch(ROOT)
    assert session.calls == 1


def test_delay_between_requests():
    fetch, _, waits = fetcher(Response(200), Response(200))
    fetch(ROOT)
    fetch(ROOT + "b")
    assert waits == [1.0]


def test_delay_below_minimum_is_rejected():
    with pytest.raises(ValueError):
        HttpFetcher(delay_s=0.5)
