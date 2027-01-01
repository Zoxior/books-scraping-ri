"""Pruebas independientes del revisor (A) para M2."""
import pytest
import requests

from tests.test_downloader import HTML, ID, URL, Response, html_file, run


def test_503_se_reintenta_y_no_se_guarda(tmp_path):
    _, log, session = run(tmp_path, *[Response(503)] * 3)
    assert len(session.calls) == 3
    assert (log[0]["status"], log[0]["http_status"]) == ("http_error", "503")
    assert not html_file(tmp_path).exists()


def test_error_de_conexion_se_recupera(tmp_path):
    _, log, session = run(tmp_path, requests.ConnectionError("caido"), Response())
    assert len(session.calls) == 2 and log[0]["status"] == "ok"


def test_redireccion_interna_registra_url_final(tmp_path):
    final = "https://books.toscrape.com/catalogue/x_2/index.html"
    _, log, _ = run(tmp_path, Response(301, headers={"Location": final}), Response())
    assert (log[0]["source_url"], log[0]["final_url"], log[0]["status"]) == (URL, final, "ok")


@pytest.mark.parametrize("respuesta", [Response(content=b""), Response(206)])
def test_respuesta_vacia_o_parcial_no_es_ficha_valida(tmp_path, respuesta):
    summary, log, _ = run(tmp_path, respuesta)
    assert log[0]["status"] != "ok" and summary["coverage"] == 0
    assert not html_file(tmp_path).exists()


def test_un_fallo_previo_se_reintenta_al_reanudar(tmp_path):
    run(tmp_path, Response(404))
    summary, log, _ = run(tmp_path, Response())
    assert [r["status"] for r in log] == ["http_error", "ok"]
    assert summary["coverage"] == 1 and html_file(tmp_path).read_bytes() == HTML


def test_url_externa_no_se_solicita(tmp_path):
    _, log, session = run(tmp_path, rows=((ID, "https://example.com/a.html"),))
    assert session.calls == [] and log[0]["status"] == "out_of_scope"
