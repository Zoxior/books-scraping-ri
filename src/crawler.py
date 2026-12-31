"""M1: descubre las URLs de las fichas recorriendo la paginación del catálogo."""
import argparse
import csv
import hashlib
import json
import sys
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

START_URL = "https://books.toscrape.com/"
USER_AGENT = "books-scraping-ri/1.0 (proyecto academico)"
BOOK_SELECTOR = "article.product_pod h3 a[href]"
NEXT_SELECTOR = "li.next a[href]"
CSV_FIELDS = ["doc_id", "source_url", "catalogue_url", "discovered_at"]
MAX_RETRY_AFTER = 300
MAX_REDIRECTS = 3


@dataclass
class Page:
    url: str
    content: bytes
    content_type: str


class FetchError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class StopCrawl(FetchError):
    """El sitio pide detenerse (429 persistente)."""


def normalize_url(href, base_url):
    """URL absoluta, esquema y host en minúsculas, sin puerto por defecto ni fragmento."""
    parts = urlsplit(urljoin(base_url, href.strip()))
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    if parts.port and parts.port != {"http": 80, "https": 443}.get(scheme):
        host = f"{host}:{parts.port}"
    return urlunsplit((scheme, host, parts.path or "/", parts.query, ""))


def make_doc_id(normalized_url):
    return hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()[:16]


def in_scope(url, start_url):
    a, b = urlsplit(url), urlsplit(start_url)
    return (a.scheme, a.netloc) == (b.scheme, b.netloc)


def retry_after_seconds(value, default):
    if not value:
        return default
    if value.strip().isdigit():
        return int(value)
    try:
        when = parsedate_to_datetime(value)
        return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError):
        return default


class HttpFetcher:
    """Solicitudes secuenciales con pausa mínima, timeout y reintentos limitados."""

    def __init__(self, delay_s=1.0, timeout_s=10, max_retries=2, session=None,
                 sleep=time.sleep, clock=time.monotonic):
        if delay_s < 1.0:
            raise ValueError("delay_s debe ser al menos 1.0")
        self.delay_s, self.timeout_s, self.max_retries = delay_s, timeout_s, max_retries
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.sleep, self.clock = sleep, clock
        self._last = None

    def _request(self, url):
        if self._last is not None:
            wait = self.delay_s - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        try:
            return self.session.get(url, timeout=self.timeout_s, allow_redirects=False)
        finally:
            self._last = self.clock()

    def _with_retries(self, url):
        for attempt in range(self.max_retries + 1):
            last = attempt == self.max_retries
            backoff = 2 ** (attempt + 1)
            try:
                response = self._request(url)
            except (requests.Timeout, requests.ConnectionError) as exc:
                if last:
                    raise FetchError(f"error de red: {exc}") from exc
                self.sleep(backoff)
                continue
            except requests.RequestException as exc:
                raise FetchError(f"solicitud inválida: {exc}") from exc
            status = response.status_code
            if status == 429:
                wait = retry_after_seconds(response.headers.get("Retry-After"), backoff)
                if last or wait > MAX_RETRY_AFTER:
                    raise StopCrawl("429 persistente: recorrido detenido", status)
                self.sleep(wait)
            elif status >= 500:
                if last:
                    raise FetchError(f"error del servidor {status}", status)
                self.sleep(backoff)
            else:
                return response

    def __call__(self, url):
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            response = self._with_retries(current)
            status = response.status_code
            if 300 <= status < 400:
                target = normalize_url(response.headers.get("Location", ""), current)
                if not in_scope(target, url):
                    raise FetchError(f"redirección fuera del sitio: {target}", status)
                current = target
                continue
            if status != 200:
                raise FetchError(f"respuesta HTTP {status}", status)
            return Page(current, response.content, response.headers.get("Content-Type", ""))
        raise FetchError("demasiadas redirecciones")


def parse_catalogue(content):
    """Devuelve (enlaces a fichas, enlace siguiente o None) tal como aparecen."""
    soup = BeautifulSoup(content, "html.parser")
    books = [a["href"] for a in soup.select(BOOK_SELECTOR)]
    next_link = soup.select_one(NEXT_SELECTOR)
    return books, next_link["href"] if next_link else None


def write_outputs(out_dir, rows, report):
    processed = Path(out_dir) / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    tmp = processed / "urls.csv.tmp"
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(processed / "urls.csv")
    (processed / "crawl_m1_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


def crawl(start_url, fetch, out_dir):
    start_url = normalize_url(start_url, start_url)
    raw = Path(out_dir) / "raw" / "catalogue"
    raw.mkdir(parents=True, exist_ok=True)

    pending, queued = deque([start_url]), {start_url}
    books, errors = {}, []
    pages_visited = duplicates = 0

    def add_error(url, status, message):
        errors.append({"url": url, "http_status": status, "message": message})

    while pending:
        url = pending.popleft()
        try:
            page = fetch(url)
        except StopCrawl as exc:
            add_error(url, exc.status, str(exc))
            break
        except FetchError as exc:
            add_error(url, exc.status, str(exc))
            continue
        queued.add(page.url)
        if "html" not in page.content_type.lower():
            add_error(url, 200, f"la respuesta no es HTML: {page.content_type}")
            continue

        pages_visited += 1
        (raw / f"page_{pages_visited:04d}.html").write_bytes(page.content)
        links, next_href = parse_catalogue(page.content)
        if not links:
            add_error(url, 200, "página sin fichas: revisar selectores")

        for href in links:
            book_url = normalize_url(href, page.url)
            if not in_scope(book_url, start_url):
                continue
            if book_url in books:
                duplicates += 1
                continue
            books[book_url] = {
                "doc_id": make_doc_id(book_url),
                "source_url": book_url,
                "catalogue_url": page.url,
                "discovered_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }

        if next_href:
            next_url = normalize_url(next_href, page.url)
            if in_scope(next_url, start_url) and next_url not in queued:
                queued.add(next_url)
                pending.append(next_url)

    report = {"pages_visited": pages_visited, "urls_found": len(books),
              "duplicates_discarded": duplicates, "errors": errors}
    write_outputs(out_dir, list(books.values()), report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="M1: crawler del catálogo")
    parser.add_argument("--start-url", default=START_URL)
    parser.add_argument("--out", default="data/")
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--timeout", type=float, default=10)
    parser.add_argument("--max-retries", type=int, default=2)
    args = parser.parse_args(argv)
    if args.delay < 1.0 or args.timeout <= 0 or args.max_retries < 0:
        parser.error("requiere delay >= 1, timeout > 0 y max-retries >= 0")

    fetch = HttpFetcher(args.delay, args.timeout, args.max_retries)
    try:
        report = crawl(args.start_url, fetch, args.out)
    except OSError as exc:
        print(f"Error de escritura: {exc}", file=sys.stderr)
        return 2
    print(f"Páginas: {report['pages_visited']} | URLs: {report['urls_found']} | "
          f"Duplicados: {report['duplicates_discarded']} | Errores: {len(report['errors'])}")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
