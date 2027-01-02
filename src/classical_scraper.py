"""M3: extrae los atributos de las fichas HTML locales mediante selectores CSS."""
import argparse
import csv
import json
import re
import sys
import time
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

FIELDS = ["doc_id", "book_id", "title", "category", "description", "price", "currency",
          "rating", "available_stock", "number_of_reviews", "image_url", "source_url",
          "scraped_at"]
REQUIRED = ["book_id", "title", "category", "price", "currency", "number_of_reviews", "image_url"]
RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
CURRENCIES = {"£": "GBP", "€": "EUR"}
# Selectores documentados en docs/architecture.md. Se limitan a la ficha principal para no
# leer precios ni valoraciones de "Products you recently viewed".
MAIN = "article.product_page div.product_main"


def clean(text):
    """Unicode NFC y espacios colapsados; None si queda vacío."""
    if text is None:
        return None
    return " ".join(unicodedata.normalize("NFC", text).split()) or None


def text_of(soup, selector):
    node = soup.select_one(selector)
    return clean(node.get_text()) if node else None


def table_value(soup, header):
    for row in soup.select("article.product_page > table tr"):
        th, td = row.find("th"), row.find("td")
        if th and td and clean(th.get_text()) == header:
            return clean(td.get_text())
    return None


def parse_price(text):
    """Devuelve (importe con dos decimales, código ISO o None)."""
    match = re.fullmatch(r"([^\d\-]*?)\s*(\d+(?:\.\d+)?)", text)
    if not match:
        raise ValueError(f"precio inválido: {text!r}")
    return f"{Decimal(match[2]):.2f}", CURRENCIES.get(match[1].strip())


def parse_rating(soup):
    node = soup.select_one(f"{MAIN} p.star-rating")
    if node is None:
        return None
    words = [c for c in node.get("class", []) if c != "star-rating"]
    if not words:
        return None
    if words[0] not in RATINGS:
        raise ValueError(f"valoración inválida: {words[0]!r}")
    return RATINGS[words[0]]


def parse_stock(text):
    if text is None:
        return None
    match = re.search(r"\((\d+) available\)", text)
    if match:
        return int(match[1])
    if text.lower() == "out of stock":
        return 0
    if text.lower() == "in stock":
        return None
    raise ValueError(f"disponibilidad no reconocida: {text!r}")


def parse_count(text):
    if text is None:
        return None
    if not re.fullmatch(r"\d+", text):
        raise ValueError(f"número de reseñas inválido: {text!r}")
    return int(text)


def extract(content, base_url):
    """Devuelve (atributos, errores como pares (campo, mensaje))."""
    soup = BeautifulSoup(content.decode("utf-8-sig"), "lxml")
    errors = []

    def field(name, getter):
        try:
            return getter()
        except ValueError as exc:
            errors.append((name, str(exc)))
            return None

    def category():
        items = soup.select("ul.breadcrumb > li")
        return clean(items[2].get_text()) if len(items) >= 4 else None

    def image():
        node = soup.select_one("#product_gallery img[src]")
        return urljoin(base_url, node["src"]) if node else None

    price_text = table_value(soup, "Price (incl. tax)")
    price = field("price", lambda: parse_price(price_text)) if price_text else None
    if price and price[1] is None:
        errors.append(("currency", f"moneda no reconocida: {price_text!r}"))
    data = {
        "book_id": table_value(soup, "UPC"),
        "title": text_of(soup, f"{MAIN} h1"),
        "category": category(),
        "description": text_of(soup, "#product_description + p"),
        "price": price[0] if price else None,
        "currency": price[1] if price else None,
        "rating": field("rating", lambda: parse_rating(soup)),
        "available_stock": field("available_stock",
                                 lambda: parse_stock(table_value(soup, "Availability"))),
        "number_of_reviews": field("number_of_reviews",
                                   lambda: parse_count(table_value(soup, "Number of reviews"))),
        "image_url": image(),
    }
    failed = {name for name, _ in errors}
    for name in REQUIRED:
        if data[name] is None and name not in failed:
            errors.append((name, "campo obligatorio no encontrado"))
    return data, errors


def read_csv(path, columns):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = set(columns) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: faltan columnas {sorted(missing)}")
        return list(reader)


def write_csv(path, fields, rows):
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def run(urls_csv, log_csv, html_dir, out_dir, ids_file=None):
    manifest = read_csv(urls_csv, ["doc_id", "source_url"])
    last = {r["doc_id"]: r for r in read_csv(log_csv, ["doc_id", "status", "final_url"])}
    wanted = {r["doc_id"] for r in read_csv(ids_file, ["doc_id"])} if ids_file else None

    rows, latencies, errors, seen = [], [], [], set()

    def add_error(doc_id, field, message):
        errors.append({"doc_id": doc_id, "field": field, "error": message})

    for item in manifest:
        doc_id = item["doc_id"]
        if wanted is not None and doc_id not in wanted:
            continue
        if doc_id in seen:
            add_error(doc_id, "doc_id", "repetido en el manifiesto")
            continue
        seen.add(doc_id)
        record = last.get(doc_id)
        if not record or record["status"] != "ok":
            continue

        start = time.perf_counter()
        data = {}
        try:
            content = (Path(html_dir) / f"{doc_id}.html").read_bytes()
            data, found = extract(content, record["final_url"] or item["source_url"])
            for field, message in found:
                add_error(doc_id, field, message)
        except (OSError, UnicodeDecodeError) as exc:
            add_error(doc_id, "html", f"archivo faltante o ilegible: {exc}")
        latencies.append({"doc_id": doc_id,
                          "latency_ms": f"{(time.perf_counter() - start) * 1000:.3f}"})
        rows.append({**dict.fromkeys(FIELDS), **data, "doc_id": doc_id,
                     "source_url": item["source_url"],
                     "scraped_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})

    for doc_id in sorted((wanted or set()) - seen):
        add_error(doc_id, "doc_id", "no está en el manifiesto")

    upcs = defaultdict(list)
    for row in rows:
        if row["book_id"]:
            upcs[row["book_id"]].append(row["doc_id"])
    nulls = {name: sum(row[name] is None for row in rows) for name in FIELDS}
    complete = sum(all(value is not None for value in row.values()) for row in rows)
    report = {"processed": len(rows), "complete_rows": complete,
              "partial_rows": len(rows) - complete, "null_counts": nulls,
              "errors": len(errors),
              "duplicate_upcs": {k: v for k, v in upcs.items() if len(v) > 1}}

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "books_classical.csv", FIELDS, rows)
    write_csv(out / "m3_log.csv", ["doc_id", "latency_ms"], latencies)
    write_csv(out / "m3_errors.csv", ["doc_id", "field", "error"], errors)
    (out / "m3_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                        encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="M3: extracción clásica")
    parser.add_argument("--urls", default="data/processed/urls.csv")
    parser.add_argument("--log", default="data/processed/crawl_log.csv")
    parser.add_argument("--html-dir", default="data/raw/books/")
    parser.add_argument("--out-dir", default="data/processed/")
    parser.add_argument("--ids-file")
    args = parser.parse_args(argv)
    try:
        report = run(args.urls, args.log, args.html_dir, args.out_dir, args.ids_file)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(f"Fichas: {report['processed']} | Completas: {report['complete_rows']} | "
          f"Parciales: {report['partial_rows']} | Errores: {report['errors']} | "
          f"UPC duplicados: {len(report['duplicate_upcs'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
