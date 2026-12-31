import csv
from pathlib import Path

import pytest
import requests

from src.downloader import Downloader, download

HTML = b"<html><body>libro \xc2\xa3</body></html>"
URL = "https://books.toscrape.com/catalogue/x_1/index.html"
ID = "0123456789abcdef"


class Response:
    def __init__(self, status=200, content=HTML, headers=None):
        self.status_code, self.content = status, content
        self.headers = {"Content-Type": "text/html", **(headers or {})}


class Session:
    def __init__(self, *answers):
        self.answers, self.calls, self.headers = list(answers), [], {}

    def get(self, url, **kwargs):
        self.calls.append(url)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def run(tmp_path, *answers, rows=((ID, URL),), waits=None, limit=None):
    urls = tmp_path / "urls.csv"
    urls.write_text("doc_id,source_url\n" + "".join(f"{i},{u}\n" for i, u in rows), encoding="utf-8")
    session = Session(*answers)
    waits = [] if waits is None else waits
    d = Downloader(session=session, sleep=waits.append, clock=lambda: 0.0)
    summary = download(urls, tmp_path, d, limit)
    with (tmp_path / "processed" / "crawl_log.csv").open(encoding="utf-8", newline="") as f:
        log = list(csv.DictReader(f))
    return summary, log, session


def html_file(tmp_path, doc_id=ID):
    return tmp_path / "raw" / "books" / f"{doc_id}.html"


def test_valid_response_saved_byte_by_byte(tmp_path):
    summary, log, _ = run(tmp_path, Response())
    assert html_file(tmp_path).read_bytes() == HTML
    assert log[0]["status"] == "ok" and log[0]["bytes"] == str(len(HTML))
    assert summary["coverage"] == 1


def test_timeout_retries(tmp_path):
    _, log, session = run(tmp_path, *[requests.Timeout("lento")] * 3)
    assert len(session.calls) == 3 and log[0]["status"] == "timeout"


def test_404_is_not_retried(tmp_path):
    _, log, session = run(tmp_path, Response(404))
    assert len(session.calls) == 1 and log[0]["status"] == "http_error"
    assert not html_file(tmp_path).exists()


def test_429_waits_retry_after(tmp_path):
    waits = []
    _, log, _ = run(tmp_path, Response(429, headers={"Retry-After": "7"}), Response(), waits=waits)
    assert 7 in waits and log[0]["status"] == "ok"


@pytest.mark.parametrize("answers", [
    [Response(429)] * 3,
    [Response(403)],
    [Response(429, headers={"Retry-After": "301"})],
])
def test_block_stops_download(tmp_path, answers):
    rows = ((ID, URL), ("f" * 16, URL.replace("x_1", "y_2")))
    summary, log, session = run(tmp_path, *answers, rows=rows)
    assert summary["stopped"] and len(log) == 1 and len(session.calls) == len(answers)


def test_not_html(tmp_path):
    _, log, _ = run(tmp_path, Response(headers={"Content-Type": "image/png"}))
    assert log[0]["status"] == "not_html" and not html_file(tmp_path).exists()


def test_redirect_outside_site(tmp_path):
    _, log, session = run(tmp_path, Response(302, headers={"Location": "https://example.com/"}))
    assert log[0]["status"] == "out_of_scope" and len(session.calls) == 1


def test_resume_without_requests_and_repair(tmp_path):
    run(tmp_path, Response())
    summary, log, session = run(tmp_path)
    assert session.calls == [] and summary["skipped"] == 1 and len(log) == 1
    html_file(tmp_path).write_bytes(b"alterado")
    _, log, session = run(tmp_path, Response())
    assert len(session.calls) == 1 and len(log) == 2
    assert html_file(tmp_path).read_bytes() == HTML


def test_write_error_continues(tmp_path, monkeypatch):
    def fail(self, content):
        raise OSError("disco lleno")

    monkeypatch.setattr(Path, "write_bytes", fail)
    _, log, _ = run(tmp_path, Response())
    assert log[0]["status"] == "write_error" and log[0]["sha256"] == ""


def test_minimum_delay_between_requests(tmp_path):
    waits = []
    rows = ((ID, URL), ("f" * 16, URL), (ID, URL))  # el último doc_id está repetido
    summary, log, _ = run(tmp_path, Response(), Response(), rows=rows, waits=waits)
    assert waits == [1.0] and summary["unique"] == 2 and len(log) == 2


def test_limit(tmp_path):
    rows = ((ID, URL), ("f" * 16, URL))
    summary, log, _ = run(tmp_path, Response(), rows=rows, limit=1)
    assert len(log) == 1 and summary["coverage"] == 0.5
