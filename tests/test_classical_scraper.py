import csv
from pathlib import Path

import pytest

from src.classical_scraper import extract, parse_price, run

HTML = (Path(__file__).parent / "fixtures" / "ficha.html").read_text(encoding="utf-8")
URL = "https://books.toscrape.com/catalogue/x_1/index.html"


def get(html=HTML):
    return extract(html.encode("utf-8"), URL)


def test_ficha_completa_ignora_productos_recientes():
    data, errors = get()
    assert errors == []
    assert data == {
        "book_id": "0012ab", "title": "Café: un título muy largo que no se corta",
        "category": "Poetry", "description": 'Texto con acentos, "comillas" y comas.',
        "price": "10.50", "currency": "GBP", "rating": 3, "available_stock": 3,
        "number_of_reviews": 0, "image_url": "https://books.toscrape.com/media/a.jpg"}


def test_descripcion_ausente_es_nulo_sin_error():
    data, errors = get(HTML.replace('id="product_description"', 'id="otro"'))
    assert data["description"] is None and errors == []


@pytest.mark.parametrize("texto, esperado", [
    ("In stock", None), ("Out of stock", 0), ("In stock (0 available)", 0)])
def test_stock_distingue_cero_de_desconocido(texto, esperado):
    assert get(HTML.replace("In stock (3 available)", texto))[0]["available_stock"] == esperado


def test_valoracion_ausente_es_nulo_y_no_toma_la_de_otro_libro():
    assert get(HTML.replace('<p class="star-rating Three"></p>', ""))[0]["rating"] is None


def test_cambio_de_clases_no_inventa_valores():
    data, errors = get(HTML.replace('class="product_main"', 'class="nuevo"'))
    assert data["title"] is None and data["rating"] is None
    assert ("title", "campo obligatorio no encontrado") in errors


def test_precio_y_moneda():
    assert parse_price("£5") == ("5.00", "GBP")
    assert parse_price("€7.5") == ("7.50", "EUR")
    assert parse_price("¤7.50") == ("7.50", None)
    with pytest.raises(ValueError):
        parse_price("-£3")


def test_moneda_desconocida_se_registra_una_sola_vez():
    data, errors = get(HTML.replace("<td>£10.50</td>", "<td>¤10.50</td>"))
    assert data["price"] == "10.50" and data["currency"] is None
    assert [field for field, _ in errors] == ["currency"]


def write(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def test_run_filas_parciales_upc_duplicado_y_subconjunto(tmp_path):
    ids = ["a", "b", "falta", "error"]
    for doc_id in ("a", "b"):
        (tmp_path / f"{doc_id}.html").write_text(HTML, encoding="utf-8")
    urls = write(tmp_path / "urls.csv", ["doc_id", "source_url"], [(i, URL) for i in ids])
    log = write(tmp_path / "log.csv", ["doc_id", "status", "final_url"],
                [(i, "http_error" if i == "error" else "ok", URL) for i in ids])
    report = run(urls, log, tmp_path, tmp_path / "out")
    with (tmp_path / "out" / "books_classical.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["doc_id"] for r in rows] == ["a", "b", "falta"]
    assert rows[2]["title"] == "" and rows[2]["source_url"] == URL
    assert report["duplicate_upcs"] == {"0012ab": ["a", "b"]}

    only = write(tmp_path / "ids.csv", ["doc_id"], [("b",)])
    assert run(urls, log, tmp_path, tmp_path / "sub", only)["processed"] == 1
