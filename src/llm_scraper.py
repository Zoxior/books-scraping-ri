"""M4: extrae atributos con un LLM, comprueba evidencias y genera el enriquecimiento."""
import argparse
import csv
import hashlib
import json
import os
import platform
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from src.classical_scraper import FIELDS, read_csv, write_csv
from src.crawler import MAX_RETRY_AFTER, retry_after_seconds

ATTRS = FIELDS[1:11]
TOPICS = ["main_topic", "secondary_topics", "keywords", "target_audience"]
LISTS = {"secondary_topics", "keywords"}
PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
PROMPT_VERSION = "v1"
MAX_RETRIES = 2
MAX_OUTPUT_TOKENS = 4096


class Stop(Exception):
    """El servicio pide detenerse (429 persistente o error de configuración)."""


def norm(text):
    return " ".join(unicodedata.normalize("NFC", str(text)).split())


def reduce_html(content):
    """Cuerpo sin script/style/header/footer. No depende de clases del sitio."""
    body = BeautifulSoup(content.decode("utf-8-sig"), "lxml").body
    for tag in body(["script", "style", "noscript", "template", "header", "footer", "aside"]):
        tag.decompose()
    return norm(body)


def clean_value(name, value):
    """Valor tipado como texto para el CSV; ValueError si el tipo o rango no vale."""
    if name in ("rating", "available_stock", "number_of_reviews"):
        if isinstance(value, bool) or not re.fullmatch(r"\d+", str(value).strip()):
            raise ValueError("se esperaba un entero")
        number = int(value)
        if name == "rating" and not 1 <= number <= 5:
            raise ValueError("rating fuera de 1 a 5")
        return number
    if name == "price":
        try:
            number = Decimal(str(value).strip())
        except InvalidOperation:
            raise ValueError("precio no numérico") from None
        if isinstance(value, bool) or not number.is_finite() or number < 0:
            raise ValueError("precio inválido")
        return f"{number:.2f}"
    if not isinstance(value, str) or not value.strip():
        raise ValueError("se esperaba texto")
    if name == "currency" and not re.fullmatch(r"[A-Z]{3}", value.strip()):
        raise ValueError("se esperaba un código ISO")
    return norm(value)


def supports(name, value, evidence, html, text):
    """La evidencia existe en el HTML y corresponde al valor."""
    if not isinstance(evidence, str) or not evidence.strip():
        return False
    ev = norm(evidence)
    if ev not in html and ev not in text:
        return False
    plain = norm(unescape(re.sub(r"<[^>]*>", " ", ev)))
    if name == "description":
        return value in text and plain in value
    if name in ("book_id", "title", "category"):
        return value in plain or value in norm(unescape(ev))
    if name == "price":
        return any(Decimal(n) == Decimal(value) for n in re.findall(r"\d+(?:\.\d+)?", plain))
    if name == "image_url":
        return re.search(rf"""src=["']{re.escape(value)}["']""", ev) is not None
    if name == "currency":
        symbols = {"GBP": "£", "EUR": "€", "USD": "$"}
        return value in ev or symbols.get(value, value) in unescape(ev)
    if name == "rating":
        word = ["One", "Two", "Three", "Four", "Five"][value - 1]
        return "star-rating" in ev and re.search(rf"\b{word}\b", ev) is not None
    if name == "available_stock":
        return re.search(rf"(?<!\d){value} available", ev) is not None or (
            value == 0 and "out of stock" in ev.lower())
    if name == "number_of_reviews":
        return "reviews" in ev.lower() and re.search(rf"(?<![\d.]){value}(?![\d.])", plain) is not None
    return False


def validate_extraction(answer, html, base_url):
    text = norm(BeautifulSoup(html, "lxml").get_text(" "))
    text_plain = norm(BeautifulSoup(html, "lxml").get_text())
    text = text + " \n " + text_plain
    values, states, evidences, errors = {}, {}, {}, []
    for name in ATTRS:
        item = answer.get(name)
        item = item if isinstance(item, dict) else {"value": item}
        raw, evidence = item.get("value"), item.get("evidence")
        values[name], evidences[name] = None, evidence
        if raw is None or raw == "":
            states[name] = "null"
            continue
        try:
            value = clean_value(name, raw)
        except ValueError as exc:
            states[name] = "invalid"
            errors.append({"field": name, "error": str(exc)})
            continue
        states[name] = "ok" if supports(name, value, evidence, html, text) else "unsupported"
        values[name] = urljoin(base_url, value) if name == "image_url" else value
    return values, states, evidences, errors


def validate_enrichment(answer, source):
    values, states, evidences = {}, {}, {}
    for name in TOPICS:
        item = answer.get(name)
        item = item if isinstance(item, dict) else {"value": item}
        value, evidence = item.get("value"), item.get("evidence")
        values[name], evidences[name] = None, evidence
        if value in (None, "", []):
            states[name] = "null"
            continue
        valid = (isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)
                 if name in LISTS else isinstance(value, str))
        if not valid:
            states[name] = "invalid"
            continue
        values[name] = value
        found = isinstance(evidence, str) and evidence.strip() and norm(evidence) in source
        states[name] = "ok" if found else "unsupported"
    return values, states, evidences


class Client:
    """API compatible con OpenAI (/chat/completions): sirve para Ollama y servicios remotos."""

    def __init__(self, model, base_url, api_key="", timeout=600, session=None, sleep=time.sleep):
        self.model, self.api_key, self.timeout = model, api_key, timeout
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.session, self.sleep = session or requests.Session(), sleep

    def ask(self, system, user, log):
        """Devuelve el objeto JSON de la respuesta o None tras agotar los reintentos."""
        body = {"model": self.model, "temperature": 0, "max_tokens": MAX_OUTPUT_TOKENS,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}]}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        for attempt in range(MAX_RETRIES + 1):
            log["retries"] = attempt
            wait = 2 ** (attempt + 1)
            try:
                response = self.session.post(self.url, json=body, headers=headers,
                                             timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError) as exc:
                log["error"] = f"{type(exc).__name__}: {exc}"
            else:
                code = response.status_code
                if code == 429:
                    wait = retry_after_seconds(response.headers.get("Retry-After"), wait)
                    if attempt == MAX_RETRIES or wait > MAX_RETRY_AFTER:
                        raise Stop("429 persistente")
                    log["error"] = "429"
                elif 400 <= code < 500:
                    raise Stop(f"HTTP {code}: {response.text[:300]}")
                elif code >= 500:
                    log["error"] = f"HTTP {code}"
                else:
                    try:
                        data = response.json()
                        usage = data.get("usage") or {}
                        for key in ("prompt_tokens", "completion_tokens"):
                            log[key] = (log.get(key) or 0) + usage.get(key, 0)
                        log["model_version"] = data.get("model", self.model)
                        content = data["choices"][0]["message"]["content"].strip()
                        content = re.sub(r"^```(?:json)?|```$", "", content).strip()
                        answer = json.loads(content)
                        if not isinstance(answer, dict):
                            raise ValueError("la respuesta no es un objeto")
                        log.pop("error", None)
                        return answer
                    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                        log["error"] = f"JSON inválido: {exc}"
            if attempt < MAX_RETRIES:
                self.sleep(wait)
        return None


def load_jsonl(path):
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["doc_id"]: r for r in map(json.loads, filter(str.strip, f))}


def write_jsonl(path, records):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records),
                   encoding="utf-8")
    tmp.replace(path)


def run(ids_file, urls_csv, log_csv, html_dir, out_dir, client, context=16384):
    ids = [r["doc_id"] for r in read_csv(ids_file, ["doc_id"])]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{ids_file}: doc_id repetido")
    urls = {r["doc_id"]: r["source_url"] for r in read_csv(urls_csv, ["doc_id", "source_url"])}
    crawl = {r["doc_id"]: r for r in read_csv(log_csv, ["doc_id", "status", "final_url"])}
    extraction = (PROMPTS / f"m4_extraction_{PROMPT_VERSION}.txt").read_text(encoding="utf-8")
    enrichment = (PROMPTS / f"m4_enrichment_{PROMPT_VERSION}.txt").read_text(encoding="utf-8")
    prompt_hash = hashlib.sha256((extraction + enrichment).encode()).hexdigest()[:12]

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    evidence = load_jsonl(out / "llm_evidence.jsonl")
    enriched = load_jsonl(out / "books_enriched.jsonl")
    rows = {}
    if (out / "books_llm.csv").exists():
        rows = {r["doc_id"]: r for r in read_csv(out / "books_llm.csv", FIELDS)}
    summary = {"total": len(ids), "reused": 0, "failed": 0, "stopped": ""}

    for doc_id in ids:
        record = crawl.get(doc_id, {})
        path = Path(html_dir) / f"{doc_id}.html"
        content = path.read_bytes() if record.get("status") == "ok" and path.is_file() else None
        key = [hashlib.sha256(content or b"").hexdigest(), client.model, prompt_hash]
        if evidence.get(doc_id, {}).get("key") == key and evidence[doc_id]["complete"] \
                and doc_id in rows and doc_id in enriched:
            summary["reused"] += 1
            continue
        row = {**dict.fromkeys(FIELDS), "doc_id": doc_id, "source_url": urls.get(doc_id, "")}
        ev = {"doc_id": doc_id, "key": key, "complete": False, "evidence": {}, "states": {},
              "errors": []}
        en = {"doc_id": doc_id, **dict.fromkeys(TOPICS), "evidence": {},
              "states": dict.fromkeys(TOPICS, "null")}
        logs = []

        def new_log(task):
            log = {"doc_id": doc_id, "task": task, "model": client.model,
                   "prompt_version": PROMPT_VERSION, "prompt_hash": prompt_hash,
                   "temperature": 0, "max_tokens": MAX_OUTPUT_TOKENS, "context": context,
                   "prompt_tokens": None, "completion_tokens": None, "retries": 0}
            logs.append(log)
            return log

        start = time.perf_counter()
        log = new_log("extraction")
        try:
            if content is None:
                ev["errors"].append({"field": "html", "error": "sin HTML válido"})
            else:
                html = reduce_html(content)
                if (len(extraction) + len(html)) / 3 + 3000 > context:
                    ev["errors"].append({"field": "html", "error": "excede el contexto"})
                    answer = None
                else:
                    answer = client.ask(extraction, f"<html_data>{html}</html_data>", log)
                if answer is not None:
                    values, states, found, errors = validate_extraction(
                        answer, html, record.get("final_url") or row["source_url"])
                    row.update(values)
                    ev.update(states=states, evidence=found, complete=True)
                    ev["errors"] += errors
                elif log.get("error"):
                    ev["errors"].append({"field": "llm", "error": log["error"]})
            log["latency_ms"] = round((time.perf_counter() - start) * 1000, 3)

            if row["title"] or row["description"]:
                start = time.perf_counter()
                log = new_log("enrichment")
                source = norm(f"{row['title'] or ''}\n{row['description'] or ''}")
                answer = client.ask(enrichment, f"<book_data>{source}</book_data>", log)
                if answer is not None:
                    values, states, found = validate_enrichment(answer, source)
                    en.update(values, states=states, evidence=found)
                else:
                    ev["complete"] = False
                log["latency_ms"] = round((time.perf_counter() - start) * 1000, 3)
        except Stop as exc:
            summary["stopped"] = str(exc)
            break

        row["scraped_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows[doc_id], evidence[doc_id], enriched[doc_id] = row, ev, en
        summary["failed"] += not ev["complete"]
        # Se guarda tras cada ficha para reanudar sin repetir llamadas.
        write_csv(out / "books_llm.csv", FIELDS, [rows[i] for i in ids if i in rows])
        write_jsonl(out / "llm_evidence.jsonl", [evidence[i] for i in ids if i in evidence])
        write_jsonl(out / "books_enriched.jsonl", [enriched[i] for i in ids if i in enriched])
        with (out / "llm_log.jsonl").open("a", encoding="utf-8") as f:
            for entry in logs:
                entry.update(cost=cost(entry), hardware=hardware())
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        print(f"{ids.index(doc_id) + 1}/{len(ids)} {doc_id} {'ok' if ev['complete'] else 'FALLO'}",
              flush=True)
    return summary


def cost(log):
    """Costo en la moneda de las tarifas de .env; None si no se configuraron."""
    try:
        return (log["prompt_tokens"] * float(os.environ["LLM_PRICE_INPUT"])
                + log["completion_tokens"] * float(os.environ["LLM_PRICE_OUTPUT"])) / 1e6
    except (KeyError, TypeError, ValueError):
        return None


def hardware():
    return os.environ.get("LLM_HARDWARE") or f"{platform.system()} {platform.machine()}"


def load_env(path=".env"):
    if Path(path).is_file():
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            if sep and not name.strip().startswith("#"):
                os.environ.setdefault(name.strip(), value.strip())


def main(argv=None):
    parser = argparse.ArgumentParser(description="M4: extracción con LLM")
    parser.add_argument("--ids-file", default="data/gold_standard/sample_50.csv")
    parser.add_argument("--urls", default="data/processed/urls.csv")
    parser.add_argument("--log", default="data/processed/crawl_log.csv")
    parser.add_argument("--html-dir", default="data/raw/books/")
    parser.add_argument("--out-dir", default="data/processed/")
    args = parser.parse_args(argv)
    load_env()
    model = os.environ.get("LLM_MODEL")
    if not model:
        print("Error: defina LLM_MODEL en .env", file=sys.stderr)
        return 2
    client = Client(model, os.environ.get("LLM_BASE_URL") or "http://localhost:11434/v1",
                    os.environ.get("LLM_API_KEY", ""))
    try:
        s = run(args.ids_file, args.urls, args.log, args.html_dir, args.out_dir, client,
                int(os.environ.get("LLM_CONTEXT") or 16384))
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(f"Fichas: {s['total']} | Reutilizadas: {s['reused']} | Fallidas: {s['failed']}"
          + (f" | DETENIDO: {s['stopped']}" if s["stopped"] else ""))
    return 1 if s["failed"] or s["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
