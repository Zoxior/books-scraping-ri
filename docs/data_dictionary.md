# Diccionario de datos

## `data/processed/urls.csv` (M1)
| Campo | Tipo | Nulo permitido | Descripción |
|---|---|---|---|
| `doc_id` | texto | No | Primeros 16 caracteres hex del SHA-256 de `source_url` normalizada |
| `source_url` | texto | No | URL absoluta y normalizada de la ficha |
| `catalogue_url` | texto | No | Página del catálogo donde se descubrió |
| `discovered_at` | texto (ISO 8601, UTC) | No | Fecha y hora del descubrimiento |

## `data/processed/crawl_log.csv` (M2)
| Campo | Tipo | Nulo permitido | Descripción |
|---|---|---|---|
| `doc_id` | texto | No | El mismo de `urls.csv` |
| `source_url` | texto | No | URL solicitada |
| `final_url` | texto | No | Última URL, tras redirecciones |
| `status` | texto | No | `ok`, `http_error`, `not_html`, `timeout`, `network_error`, `out_of_scope` o `write_error` |
| `http_status` | entero | Sí | Código HTTP; vacío si no hubo respuesta |
| `fetched_at` | texto (ISO 8601, UTC) | No | Fecha y hora del resultado |
| `elapsed_ms` | entero | Sí | Duración en milisegundos; vacío si no se solicitó |
| `bytes` | entero | Sí | Tamaño de la respuesta HTML |
| `html_path` | texto | Sí | Ruta del HTML guardado |
| `sha256` | texto | Sí | Hash del HTML guardado |
| `error` | texto | Sí | Mensaje; vacío si `status` es `ok` |

## `data/processed/books_classical.csv` (M3; mismas columnas en `books_llm.csv` y `gold_extraction.csv` salvo `source_url` y `scraped_at`)
| Campo | Tipo | Nulo permitido | Descripción |
|---|---|---|---|
| `doc_id` | texto | No | Identificador del manifiesto |
| `book_id` | texto | Sí | UPC |
| `title` | texto | Sí | Título completo |
| `category` | texto | Sí | Categoría específica |
| `description` | texto | Sí | Descripción de la ficha |
| `price` | decimal (2 cifras) | Sí | Precio con impuestos |
| `currency` | texto ISO | Sí | Moneda |
| `rating` | entero 1 a 5 | Sí | Valoración |
| `available_stock` | entero ≥ 0 | Sí | Unidades disponibles |
| `number_of_reviews` | entero ≥ 0 | Sí | Número de reseñas |
| `image_url` | texto (URL) | Sí | URL absoluta de la portada |
| `source_url` | texto (URL) | No | URL del manifiesto |
| `scraped_at` | fecha UTC ISO 8601 | No | Momento de la extracción |

## `data/processed/m3_log.csv` y `m3_errors.csv` (M3)
| Campo | Tipo | Nulo permitido | Descripción |
|---|---|---|---|
| `doc_id` | texto | No | Ficha procesada |
| `latency_ms` (`m3_log.csv`) | decimal ≥ 0 | No | Lectura, extracción y validación |
| `field` (`m3_errors.csv`) | texto | No | Campo afectado |
| `error` (`m3_errors.csv`) | texto | No | Mensaje |

## `data/processed/llm_evidence.jsonl` (M4; un objeto por ficha)
| Campo | Tipo | Nulo permitido | Descripción |
|---|---|---|---|
| `doc_id` | texto | No | Ficha procesada |
| `html_sha256` | texto | No | Hash del HTML usado |
| `model`, `prompt_version` | texto | No | Modelo y versión del prompt |
| `fields` | objeto | No | Una entrada por cada uno de los diez atributos |
| `fields.*.value` | según el atributo | Sí | Valor extraído |
| `fields.*.evidence` | texto | Sí | Fragmento citado del HTML |
| `fields.*.status` | texto | No | `ok`, `null`, `unsupported` o `invalid` |
| `fields.*.error` | texto | Sí | Motivo del estado |
| `errors` | lista de objetos (`field`, `error`) | No | Errores de la ficha; puede estar vacía |

## `data/processed/books_enriched.jsonl` (M4; un objeto por ficha)
| Campo | Tipo | Nulo permitido | Descripción |
|---|---|---|---|
| `doc_id`, `html_sha256`, `model`, `prompt_version` | texto | No | Igual que en `llm_evidence.jsonl` |
| `attributes` | objeto | No | `main_topic`, `secondary_topics`, `keywords`, `target_audience` |
| `attributes.*.value` | texto (`main_topic`, `target_audience`) o lista de textos | Sí | Valor inferido |
| `attributes.*.evidence` | texto | Sí | Fragmento del título o la descripción |
| `attributes.*.status` | texto | No | `ok`, `null`, `unsupported` o `invalid` |
| `attributes.*.error` | texto | Sí | Motivo del estado |

## `data/processed/llm_log.jsonl` (M4; un objeto por ficha y tarea)
| Campo | Tipo | Nulo permitido | Descripción |
|---|---|---|---|
| `doc_id` | texto | No | Ficha procesada |
| `tarea` | texto | No | `extraccion` o `enriquecimiento` |
| `model`, `model_version` | texto | No | Modelo solicitado y devuelto |
| `config` | objeto | No | `base_url`, `temperature`, `context_limit`, `timeout_s`, `max_retries` |
| `prompt_version`, `html_sha256` | texto | No | Versión del prompt y hash del HTML |
| `prompt_tokens`, `completion_tokens`, `total_tokens` | entero ≥ 0 | Sí | Tokens usados |
| `latency_ms` | decimal ≥ 0 | No | Duración, con validación y reintentos |
| `retries` | entero ≥ 0 | No | Reintentos |
| `cost` | decimal ≥ 0 | Sí | Nulo si no hay tarifas (modelo local) |
| `hardware` | texto | Sí | Equipo usado |
| `truncated` | booleano | No | Si la respuesta o el contexto se truncaron |
| `status` | texto | No | `ok`, `error` o `skipped_no_text` |
| `error` | texto | Sí | Mensaje de error |
| `timestamp` | texto (ISO 8601, UTC) | No | Momento del registro |
