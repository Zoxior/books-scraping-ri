import csv

from src.classical_scraper import extract, main, run

HTML = """<html><body><ul class="breadcrumb"><li>Home</li><li>Books</li><li>Travel</li><li>X</li></ul>
<article class="product_page">
<div id="product_gallery"><img src="../../media/b.jpg"></div>
<div class="product_main"><h1>Libro &amp; viaje</h1><p class="star-rating One"></p></div>
<table><tr><th>UPC</th><td>000123</td></tr><tr><th>Price (incl. tax)</th><td>£7</td></tr>
<tr><th>Availability</th><td>In stock (19 available)</td></tr>
<tr><th>Number of reviews</th><td>2</td></tr></table>
</article></body></html>"""
BASE = "https://books.toscrape.com/catalogue/x_1/index.html"


def write(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return path


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_upc_con_ceros_entidad_y_precio_sin_decimales():
    data, errors = extract(HTML.encode("utf-8"), BASE)
    assert (data["book_id"], data["title"], data["price"]) == ("000123", "Libro & viaje", "7.00")
    assert errors == []


def test_valores_invalidos_son_nulos_y_se_registran():
    html = HTML.replace("star-rating One", "star-rating Six").replace("<td>2</td>", "<td>-2</td>")
    data, errors = extract(html.encode("utf-8"), BASE)
    assert data["rating"] is None and data["number_of_reviews"] is None
    assert sorted(field for field, _ in errors) == ["number_of_reviews", "rating"]


def test_manifiesto_repetido_ultimo_estado_y_url_final(tmp_path):
    for doc_id in ("a", "b"):
        (tmp_path / f"{doc_id}.html").write_text(HTML, encoding="utf-8")
    urls = write(tmp_path / "urls.csv", ["doc_id", "source_url"],
                 [("a", BASE), ("a", BASE), ("b", BASE)])
    final = "https://books.toscrape.com/otra/y/index.html"
    log = write(tmp_path / "log.csv", ["doc_id", "status", "final_url"],
                [("a", "timeout", BASE), ("a", "ok", final),
                 ("b", "ok", BASE), ("b", "http_error", BASE)])
    run(urls, log, tmp_path, tmp_path / "out")
    rows = read(tmp_path / "out" / "books_classical.csv")
    assert [r["doc_id"] for r in rows] == ["a"]
    assert rows[0]["image_url"] == "https://books.toscrape.com/media/b.jpg"
    assert rows[0]["source_url"] == BASE
    assert read(tmp_path / "out" / "m3_errors.csv")[0]["field"] == "doc_id"


def test_falta_un_archivo_de_entrada(tmp_path):
    assert main(["--urls", str(tmp_path / "no.csv"), "--out-dir", str(tmp_path)]) == 2
