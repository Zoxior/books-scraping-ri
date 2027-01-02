import csv
import json

from src.llm_scraper import OpenAICompatibleClient, run, validate_extraction

HTML = """<html><body><ul class="breadcrumb"><li>Home</li><li>Books</li><li>Travel</li><li>X</li></ul>
<article class="product_page">
<div id="product_gallery"><img src="../../media/b.jpg"></div>
<div class="product_main"><h1>Libro &amp; viaje</h1><p class="star-rating One"></p></div>
<p>Una &quot;guía&quot; breve &amp; clara.</p>
<table><tr><th>UPC</th><td>000123</td></tr><tr><th>Price (incl. tax)</th><td>£12.50</td></tr>
<tr><th>Availability</th><td>Out of stock</td></tr>
<tr><th>Number of reviews</th><td>2</td></tr></table>
</article></body></html>"""
SOURCE = "https://books.toscrape.com/catalogue/x_1/index.html"
FINAL = "https://books.toscrape.com/otra/ruta/index.html"


def _payload():
    return {
        "book_id": {"value": "000123", "evidence": "<td>000123</td>"},
        "title": {"value": "Libro & viaje", "evidence": "<h1>Libro &amp; viaje</h1>"},
        "category": {"value": "Travel", "evidence": "<li>Travel</li>"},
        "description": {"value": 'Una "guía" breve & clara.', "evidence": 'Una "guía" breve & clara.'},
        "price": {"value": "12.50", "evidence": "<td>£12.50</td>"},
        "currency": {"value": "GBP", "evidence": "<td>£12.50</td>"},
        "rating": {"value": 1, "evidence": '<p class="star-rating One"></p>'},
        "available_stock": {"value": 0, "evidence": "<td>Out of stock</td>"},
        "number_of_reviews": {"value": 2, "evidence": "<td>2</td>"},
        "image_url": {"value": "../../media/b.jpg", "evidence": 'src="../../media/b.jpg"'},
    }


def _enrich():
    return {
        "main_topic": {"value": "Travel guide", "evidence": "Libro & viaje"},
        "secondary_topics": {"value": ["Guides"], "evidence": "guía"},
        "keywords": {"value": ["viaje", "guía"], "evidence": 'Una "guía" breve & clara.'},
        "target_audience": {"value": "Travelers", "evidence": "Libro & viaje"},
    }


class _FakeResponse:
    def __init__(self, body):
        self.status_code = 200
        self.text = ""
        self.headers = {}
        self._body = body

    def json(self):
        return self._body


class _FakeSession:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = 0

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls += 1
        data = self.payloads.pop(0)
        return _FakeResponse({
            "model": "fake-rev",
            "choices": [{"message": {"content": __import__("json").dumps(data, ensure_ascii=False)},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
        })


def _write_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return path


def _setup(tmp_path, doc_ids=("a",), statuses=None, missing=()):
    statuses = statuses or {}
    html_dir = tmp_path / "html"
    html_dir.mkdir(exist_ok=True)
    for d in doc_ids:
        if d not in missing:
            (html_dir / f"{d}.html").write_text(HTML, encoding="utf-8")
    urls = _write_csv(tmp_path / "urls.csv", ["doc_id", "source_url"], [(d, SOURCE) for d in doc_ids])
    log = _write_csv(
        tmp_path / "log.csv",
        ["doc_id", "status", "final_url"],
        [(d, statuses.get(d, "ok"), FINAL) for d in doc_ids],
    )
    ids = _write_csv(tmp_path / "ids.csv", ["doc_id"], [(d,) for d in doc_ids])
    return urls, log, html_dir, ids, tmp_path / "out"


def test_entidades_html_out_of_stock_y_precio_incongruente():
    payload = _payload()
    payload["price"] = {"value": "99.99", "evidence": "<td>£12.50</td>"}
    row_data, fields_out, _ = validate_extraction(payload, HTML, FINAL)

    assert row_data["book_id"] == "000123"
    assert row_data["title"] == "Libro & viaje"
    assert row_data["description"] == 'Una "guía" breve & clara.'
    assert row_data["available_stock"] == 0
    assert fields_out["description"]["status"] == "ok"
    assert fields_out["available_stock"]["status"] == "ok"
    assert fields_out["price"]["status"] == "unsupported"
    assert row_data["price"] == "99.99"


def test_image_url_se_resuelve_contra_final_url(tmp_path):
    urls, log, html_dir, ids, out_dir = _setup(tmp_path)
    session = _FakeSession([_payload(), _enrich()])
    client = OpenAICompatibleClient(model="fake-rev", session=session, sleep=lambda _: None)

    run(urls, log, html_dir, out_dir, client, ids_file=ids)

    with (out_dir / "books_llm.csv").open(encoding="utf-8", newline="") as f:
        row = list(csv.DictReader(f))[0]
    assert row["image_url"] == "https://books.toscrape.com/media/b.jpg"
    assert row["source_url"] == SOURCE


def test_reanudacion_reprocesa_cuando_cambia_html(tmp_path):
    urls, log, html_dir, ids, out_dir = _setup(tmp_path)
    s1 = _FakeSession([_payload(), _enrich()])
    c1 = OpenAICompatibleClient(model="fake-rev", session=s1, sleep=lambda _: None)
    run(urls, log, html_dir, out_dir, c1, ids_file=ids)
    assert s1.calls == 2

    (html_dir / "a.html").write_text(HTML.replace("Travel", "Poetry"), encoding="utf-8")
    p2 = _payload()
    p2["category"] = {"value": "Poetry", "evidence": "<li>Poetry</li>"}
    s2 = _FakeSession([p2, _enrich()])
    c2 = OpenAICompatibleClient(model="fake-rev", session=s2, sleep=lambda _: None)
    summary = run(urls, log, html_dir, out_dir, c2, ids_file=ids)

    assert s2.calls == 2
    assert summary["reused"] == 0


def test_ficha_no_ok_o_faltante_conserva_fila_sin_llamar_llm(tmp_path):
    urls, log, html_dir, ids, out_dir = _setup(
        tmp_path,
        doc_ids=("err", "falta"),
        statuses={"err": "http_error"},
        missing=("falta",),
    )
    session = _FakeSession([])
    client = OpenAICompatibleClient(model="fake-rev", session=session, sleep=lambda _: None)

    summary = run(urls, log, html_dir, out_dir, client, ids_file=ids)

    assert session.calls == 0
    assert summary["processed"] == 2 and summary["failed"] == 2
    with (out_dir / "books_llm.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["doc_id"] for r in rows] == ["err", "falta"]
    assert all(r["title"] == "" for r in rows)
    evs = [json.loads(line) for line in (out_dir / "llm_evidence.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all(e["errors"] for e in evs)


def test_rating_incongruente_es_unsupported():
    payload = _payload()
    payload["rating"] = {"value": 4, "evidence": '<p class="star-rating One"></p>'}
    row_data, fields_out, _ = validate_extraction(payload, HTML, FINAL)
    assert row_data["rating"] == 4
    assert fields_out["rating"]["status"] == "unsupported"
