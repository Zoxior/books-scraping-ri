# Arquitectura

## M1: crawler
Cola de páginas y conjunto de URLs ya encoladas. Entrada: URL principal. Salida: `data/processed/urls.csv`.

### Selectores (verificar con las herramientas del navegador)
| Elemento | Selector CSS |
|---|---|
| Enlace a ficha | `article.product_pod h3 a[href]` |
| Página siguiente | `li.next a[href]` |

**Supuesto:** el contenido está en el HTML recibido por HTTP, sin ejecutar JavaScript.

**Fallo probable:** si cambian esas clases, la página se reporta como "sin fichas" o el recorrido se corta.

### Política de solicitudes
- `robots.txt`: No se encontro en la pagina.
- Secuenciales, al menos 1 s entre ellas, timeout de 10 s, máximo 2 reintentos.

## M2: descargador
Entrada: `data/processed/urls.csv`. Salidas: `data/raw/books/{doc_id}.html` (bytes originales) y `data/processed/crawl_log.csv` (se agrega una fila por resultado).

- Secuencial, al menos 1 s entre solicitudes, timeout de 10 s, máximo 2 reintentos.
- Límites del sitio: no se identificó `robots.txt` (ver M1) ni un límite de solicitudes publicado; se aplicó la política anterior como precaución.
- Alcance: solo `books.toscrape.com`; las redirecciones fuera del host no se guardan y no se descargan imágenes.
- Bloqueos: se detiene ante 403, 429 persistente o `Retry-After` mayor a 300 s. En la descarga completa no hubo ninguno (1000 de 1000 con estado `ok`).
- Coordinación: Kevin Gómez ejecutó la descarga completa desde un solo equipo (31/12/2026, de 23:13 a 23:34 UTC). Los HTML y `crawl_log.csv` se versionan para no repetir solicitudes; la revisión solo hizo descargas cortas con `--limit`.
- Reanudación: omite las fichas cuyo último registro es `ok` y conservan el mismo `sha256`.

## M3: extractor clásico
Entradas: `data/processed/urls.csv`, `data/processed/crawl_log.csv` y `data/raw/books/{doc_id}.html`. Salidas: `books_classical.csv`, `m3_log.csv`, `m3_errors.csv` y `m3_report.json` en `data/processed/`.
 
- Determinista y sin acceso a Internet: solo procesa las fichas cuyo último estado es `ok`, en el orden de `urls.csv`.
- Cada atributo se extrae por separado; los selectores se detallan en "Selectores de la ficha".
- Texto en Unicode NFC con espacios colapsados; la descripción se conserva completa.
- Dato ausente: campo vacío. Los obligatorios ausentes y los valores inválidos se registran en `m3_errors.csv`.
- `image_url` se resuelve contra `final_url` sin descargar la imagen.
- Los UPC duplicados se reportan sin eliminar filas.
- `html_dir`, `out_dir` e `ids_file` son configurables para las pruebas de robustez (M5).

## Exploración del sitio (A y B)
**Fecha:** 2027-01-01

**Método y uso de IA:** Claude analizó el HTML guardado y probó los selectores en las 1000 fichas. Kevin Gómez los comprobó en el navegador con la ficha `thinking-fast-and-slow_289`.

### Páginas inspeccionadas
Fichas fuera de la muestra de 50, de categorías distintas. Catálogo: `data/raw/catalogue/page_0001.html`.

| Ficha (bajo `https://books.toscrape.com/catalogue/`) | Categoría |
|---|---|
| `full-moon-over-noahs-ark-an-odyssey-to-mount-ararat-and-beyond_811/index.html` | Travel |
| `les-fleurs-du-mal_530/index.html` | Poetry |
| `the-silkworm-cormoran-strike-2_280/index.html` | Mystery |
| `sapiens-a-brief-history-of-humankind_996/index.html` | History |
| `the-origin-of-species_499/index.html` | Science |

### Selectores de la ficha
Implementados en `src/classical_scraper.py`. Las filas de `article.product_page > table` se buscan por el texto de su encabezado `th`, no por posición.

| Atributo | Selector CSS o regla | Supuesto |
|---|---|---|
| `title` | `article.product_page div.product_main h1` | Un solo encabezado principal |
| `category` | tercer `li` de `ul.breadcrumb` | Es el tercer nivel de la ruta de navegación |
| `description` | `#product_description + p` | El párrafo sigue al bloque del título; falta en 2 fichas |
| `price`, `currency` | fila `Price (incl. tax)` | Se separa el símbolo; `£` equivale a `GBP` |
| `rating` | `article.product_page div.product_main p.star-rating` | El valor está en la clase (`One` a `Five`) |
| `book_id` (UPC) | fila `UPC` | Se conserva como texto |
| `available_stock` | fila `Availability` | Formato `In stock (N available)` |
| `number_of_reviews` | fila `Number of reviews` | Número entero |
| `image_url` | `#product_gallery img[src]` | Relativa; se resuelve contra `final_url` |

Cada selector devuelve exactamente un elemento en las 1000 fichas, salvo `description` (998).

- **Paginación y enlaces relativos:** `li.next a` apunta a `catalogue/page-2.html` desde la portada; los enlaces se resuelven contra la página actual.
- **Diferencias entre catálogo y ficha:** el catálogo puede recortar el título visible (`A Light in the ...`; completo en el atributo `title`) y usa una miniatura. UPC, descripción, categoría, unidades disponibles y número de reseñas se toman de la ficha.
- **HTML recibido y JavaScript:** los diez atributos están en el HTML recibido y coinciden con el DOM del navegador en la ficha comprobada; no se necesita JavaScript.
- **Ejemplo de fallo probable:** si cambia el texto de un `th` o la clase `product_main`, esos campos quedan nulos y los obligatorios se registran en `m3_errors.csv`.
- **`robots.txt`:** `https://books.toscrape.com/robots.txt` responde 404 Not Found: el sitio no tiene este archivo.
- **Política de solicitudes:** secuenciales, al menos 1 s entre ellas, timeout de 10 s y máximo 2 reintentos.

## M4: extractor LLM
Entradas: `sample_50.csv`, `urls.csv`, `crawl_log.csv` y los HTML. Salidas: `books_llm.csv`, `llm_evidence.jsonl`, `books_enriched.jsonl` y `llm_log.jsonl`.

- API compatible con OpenAI (`/chat/completions`); por defecto Ollama local. Temperatura 0.
- Extracción y enriquecimiento en llamadas separadas; la evidencia se comprueba por código.
- Reanudación: se reutiliza una ficha si no cambian el HTML, el modelo ni los prompts.
- Limitación: el prompt `m4-v1.0` a `m4-v1.3` y el verificador se ajustaron con 3 fichas que pertenecen a la muestra de 50 (ver `review_log.md`).
- Limitación conocida para M5: el verificador (`_evidence_in_html`) busca en todo el HTML y acepta evidencias de `rating` de otros libros de la página (6 de los 10 falsos `ok`). No se corrige para no invalidar la corrida congelada de 50 fichas.
