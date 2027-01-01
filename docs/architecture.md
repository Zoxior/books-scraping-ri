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
