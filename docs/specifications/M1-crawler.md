# Especificación M1: Descubrimiento de URLs (crawler)

**Estado:** acordada entre A y B
**Responsable:** Francisco Morales
**Revisor:** Kevin Gómez
**Issue:** #2

## 1. Propósito
A partir de la URL principal `https://books.toscrape.com/`, recorrer la paginación del catálogo, descubrir las URLs de las fichas individuales y registrarlas en `urls.csv`.

## 2. Entradas
| Parámetro | Tipo | Valor por defecto |
|---|---|---|
| `start_url` | str | `https://books.toscrape.com/` |
| `out_dir` | ruta | `data/` |
| `delay_s` | float, mínimo 1.0 | 1.0 |
| `timeout_s` | float | 10 |
| `max_retries` | int | 2 |

## 3. Salidas
**`data/processed/urls.csv`** (UTF-8, con cabecera, una fila por ficha, en orden de descubrimiento)

| Columna | Tipo | Significado |
|---|---|---|
| `doc_id` | str | Primeros 16 caracteres hex del SHA-256 de `source_url` normalizada |
| `source_url` | str | URL absoluta y normalizada de la ficha |
| `catalogue_url` | str | Página de catálogo donde se descubrió por primera vez |
| `discovered_at` | str | Fecha y hora UTC en ISO 8601 |

**`data/raw/catalogue/`**: HTML original (bytes) de cada página de catálogo visitada.

**`data/processed/crawl_m1_report.json`**: `pages_visited`, `urls_found`, `duplicates_discarded`, `errors` (lista con `url`, `http_status`, `message`).

## 4. Precondiciones y restricciones
- El contenido necesario debe estar en el HTML recibido por HTTP.
- Revisar `robots.txt`, si existe, antes de recorrer.
- Solicitudes secuenciales, con al menos `delay_s` entre ellas.
- Solo el mismo host. No seguir imágenes, enlaces externos ni categorías.
- Prohibido generar URLs a partir de números consecutivos: todas salen de enlaces del HTML.
- Los selectores los identifica el equipo y se documentan en `docs/architecture.md`.

## 5. Comportamiento
1. Inicializar una cola de páginas pendientes con `start_url` y un conjunto de visitadas.
2. Tomar una página, omitirla si ya fue visitada, descargarla y guardarla.
3. Extraer enlaces a fichas y el enlace a la página siguiente, resolviéndolos contra la URL de la página actual.
4. Normalizar: esquema y host en minúsculas, sin puerto por defecto, sin fragmento, conservando la ruta y los parámetros.
5. Registrar las fichas nuevas y contar las repetidas como duplicados.
6. Terminar cuando la cola quede vacía.

## 6. Errores
| Caso | Comportamiento |
|---|---|
| Timeout, error de conexión o 5xx | Reintentar hasta `max_retries` con espera creciente; luego registrar |
| 429 | Respetar `Retry-After`; si persiste, detener el recorrido |
| Otros 4xx | Registrar sin reintentar |
| Respuesta que no es HTML | Registrar y no procesar |
| Página de catálogo sin fichas | Registrar (posible fallo de selectores) |
| Redirección | Seguir hasta 3 dentro del sitio; fuera del sitio, registrar |
| Fallo de escritura | Detener con un mensaje claro |

## 7. Interfaces con otros módulos y ejemplos

### Conexiones
| Conexión | Archivo | Datos usados |
|---|---|---|
| Sitio web → M1 | HTML del catálogo | Enlaces a fichas y a la página siguiente |
| M1 → M2 | `data/processed/urls.csv` | `doc_id`, `source_url` |

### Ejemplo de entrada
```
start_url = https://books.toscrape.com/
```

### Ejemplo de salida (`urls.csv`)

```csv
doc_id,source_url,catalogue_url,discovered_at
8496bf8dba16cd78,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html,https://books.toscrape.com/,2027-01-05T15:00:00Z
```

### Ejemplo de resolución de un enlace relativo
| Página actual | Enlace | Resultado |
|---|---|---|
| `https://example.test/a/page.html` | `../b.html` | `https://example.test/b.html` |

## 8. Criterios de aceptación
- [ ] El catálogo se recorre hasta la última página.
- [ ] `source_url` y `doc_id` no se repiten.
- [ ] Todas las URLs son absolutas y del sitio.
- [ ] El recorrido termina aunque existan ciclos.
- [ ] La misma entrada produce los mismos `doc_id`.
- [ ] Se reportan páginas, URLs, duplicados y errores.
- [ ] Se justifica cualquier diferencia frente a las 1.000 fichas anunciadas.

## 9. Casos de prueba previstos (con fixtures o mocks)
| Caso | Resultado esperado |
|---|---|
| Paginación con enlaces relativos | URLs resueltas correctamente |
| Última página sin enlace siguiente | El recorrido termina |
| Enlace de ficha duplicado | Una sola fila y un duplicado contado |
| Ciclo entre páginas | Cada página se visita una vez |
| Enlace externo | No se solicita ni se registra |
| Respuesta HTTP fallida | Queda en `errors` y se respetan los reintentos |
