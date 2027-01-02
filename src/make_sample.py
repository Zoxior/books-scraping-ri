import csv
import random
from pathlib import Path

salida = Path("data/gold_standard/sample_50.csv")
if salida.exists():
    raise SystemExit("La muestra ya existe")

with open("data/processed/urls.csv", encoding="utf-8", newline="") as f:
    ids = sorted({r["doc_id"] for r in csv.DictReader(f)})

sin_desc = [i for i in ids if b'id="product_description"'
            not in Path(f"data/raw/books/{i}.html").read_bytes()]
resto = [i for i in ids if i not in sin_desc]
muestra = sorted(sin_desc + random.Random(42).sample(resto, 50 - len(sin_desc)))

salida.parent.mkdir(parents=True, exist_ok=True)
salida.write_text("\n".join(["doc_id", *muestra]) + "\n", encoding="utf-8")