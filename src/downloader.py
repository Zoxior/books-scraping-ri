"""M2: descarga las fichas de urls.csv, guarda el HTML original y registra cada resultado."""
import argparse
import csv
import hashlib
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests

from src.crawler import MAX_REDIRECTS, MAX_RETRY_AFTER, USER_AGENT, normalize_url, retry_after_seconds

HOST = "books.toscrape.com"
LOG_FIELDS = ["doc_id", "source_url", "final_url", "status", "http_status", "fetched_at",
              "elapsed_ms", "bytes", "html_path", "sha256", "error"]


def in_scope(url):
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and parts.netloc == HOST


class Downloader:
    def __init__(self, delay_s=1.0, timeout_s=10, max_retries=2, session=None,
                 sleep=time.sleep, clock=time.monotonic):
        if delay_s < 1.0 or timeout_s <= 0 or max_retries < 0:
            raise ValueError("requiere delay_s >= 1, timeout_s > 0 y max_retries >= 0")
        self.delay_s, self.timeout_s, self.max_retries = delay_s, timeout_s, max_retries
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.sleep, self.clock = sleep, clock
        self._last = None

    def _get(self, url):
        if self._last is not None:
            wait = self.delay_s - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        try:
            return self.session.get(url, timeout=self.timeout_s, allow_redirects=False)
        finally:
            self._last = self.clock()

    def _with_retries(self, url):
        """Devuelve (respuesta o None, estado de fallo, mensaje, detener)."""
        for attempt in range(self.max_retries + 1):
            last = attempt == self.max_retries
            backoff = 2 ** (attempt + 1)
            try:
                response = self._get(url)
            except requests.Timeout as exc:
                failure = ("timeout", str(exc))
            except requests.RequestException as exc:
                failure = ("network_error", str(exc))
            else:
                code = response.status_code
                if code == 429:
                    wait = retry_after_seconds(response.headers.get("Retry-After"), backoff)
                    if last or wait > MAX_RETRY_AFTER:
                        return response, "http_error", "429 persistente: descarga detenida", True
                    self.sleep(wait)
                    continue
                if code < 500 or last:
                    return response, None, "", False
                self.sleep(backoff)
                continue
            if last:
                return None, failure[0], failure[1], False
            self.sleep(backoff)

    def fetch(self, url):
        """Devuelve (resultado, contenido o None, detener)."""
        result = {"final_url": url, "status": "ok", "http_status": "", "elapsed_ms": "",
                  "bytes": "", "error": ""}
        if not in_scope(url):
            result.update(status="out_of_scope", error="URL fuera del sitio")
            return result, None, False
        start = self.clock()

        def done(status, error="", content=None, stop=False):
            result.update(status=status, error=error,
                          elapsed_ms=int((self.clock() - start) * 1000))
            return result, content, stop

        current = url
        for _ in range(MAX_REDIRECTS + 1):
            response, failure, message, stop = self._with_retries(current)
            result["final_url"] = current
            if response is None:
                return done(failure, message)
            code = response.status_code
            result["http_status"] = code
            if failure:
                return done(failure, message, stop=stop)
            if 300 <= code < 400:
                current = normalize_url(response.headers.get("Location", ""), current)
                if not in_scope(current):
                    result["final_url"] = current
                    return done("out_of_scope", "redirección fuera del sitio")
                continue
            if code != 200:
                return done("http_error", f"respuesta HTTP {code}", stop=code == 403)
            content_type = response.headers.get("Content-Type", "")
            result["bytes"] = len(response.content)
            if "html" not in content_type.lower() or not response.content:
                return done("not_html", f"contenido vacío o no HTML: {content_type}")
            return done("ok", content=response.content)
        return done("http_error", "demasiadas redirecciones")


def read_urls(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not {"doc_id", "source_url"} <= set(reader.fieldnames or []):
            raise ValueError(f"{path}: faltan las columnas doc_id y source_url")
        urls = {}
        for row in reader:
            if not re.fullmatch(r"[0-9a-f]{16}", row["doc_id"] or ""):
                raise ValueError(f"doc_id inválido: {row['doc_id']!r}")
            urls.setdefault(row["doc_id"], row["source_url"])
    return urls


def last_records(log_path):
    if not log_path.exists():
        return {}
    with log_path.open(encoding="utf-8", newline="") as f:
        return {row["doc_id"]: row for row in csv.DictReader(f)}


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def is_valid(record, path):
    return bool(record and record["status"] == "ok" and path.is_file()
                and sha256(path.read_bytes()) == record["sha256"])


def download(urls_csv, out_dir, downloader, limit=None):
    urls = read_urls(urls_csv)
    books = Path(out_dir) / "raw" / "books"
    log_path = Path(out_dir) / "processed" / "crawl_log.csv"
    books.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    previous = last_records(log_path)
    new_log = not log_path.exists() or log_path.stat().st_size == 0
    summary = {"unique": len(urls), "valid": 0, "skipped": 0, "failed": 0, "stopped": False}
    attempted = 0

    with log_path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new_log:
            writer.writeheader()
        for doc_id, url in urls.items():
            path = books / f"{doc_id}.html"
            if is_valid(previous.get(doc_id), path):
                summary["valid"] += 1
                summary["skipped"] += 1
                continue
            if limit is not None and attempted >= limit:
                continue
            attempted += 1
            result, content, stop = downloader.fetch(url)
            row = {"doc_id": doc_id, "source_url": url, "html_path": "", "sha256": "",
                   "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   **result}
            if content is not None:
                try:
                    tmp = path.with_suffix(".tmp")
                    tmp.write_bytes(content)
                    tmp.replace(path)
                    row.update(html_path=path.as_posix(), sha256=sha256(content))
                except OSError as exc:
                    row.update(status="write_error", error=str(exc))
            writer.writerow(row)
            f.flush()
            summary["valid" if row["status"] == "ok" else "failed"] += 1
            if stop:
                summary["stopped"] = True
                break

    summary["coverage"] = summary["valid"] / len(urls) if urls else 0.0
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="M2: descarga de fichas")
    parser.add_argument("--urls", default="data/processed/urls.csv")
    parser.add_argument("--out", default="data/")
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--timeout", type=float, default=10)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--limit", type=int, help="máximo de fichas nuevas, para probar")
    args = parser.parse_args(argv)
    try:
        downloader = Downloader(args.delay, args.timeout, args.max_retries)
        s = download(args.urls, args.out, downloader, args.limit)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(f"URLs únicas: {s['unique']} | Válidas: {s['valid']} (ya descargadas: {s['skipped']}) | "
          f"Fallidas: {s['failed']} | Cobertura: {s['coverage']:.2%}"
          + (" | DETENIDO por el sitio" if s["stopped"] else ""))
    return 1 if s["failed"] or s["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
