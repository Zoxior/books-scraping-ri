import importlib


def test_modulos_importan():
    for nombre in ("crawler", "downloader", "classical_scraper", "llm_scraper",
                   "validation", "corpus", "retrieval", "evaluation"):
        importlib.import_module(f"src.{nombre}")
