# Especificación M2: Descarga de fichas (downloader)

**Estado:** borrador, por acordar entre A y B
**Responsable:** Integrante B (Kevin Gómez)
**Revisor:** Integrante A (Francisco Morales)
**Issue:** #3

## 1. Propósito
Descargar las fichas individuales listadas en `urls.csv`, guardar su HTML original y registrar cada resultado. No descubre URLs (M1) ni extrae atributos (M3).

## 2. Entradas
| Parámetro | Tipo | Valor por defecto |
|---|---|---|
| `urls_csv` | ruta | `data/processed/urls.csv` |
| `out_dir` | ruta | `data/` |
| `delay_s` | float, mínimo 1.0 | 1.0 |
| `timeout_s` | float | 10 |
| `max_retries` | int | 2 |
| `limit` | int, opcional | todas (máximo de fichas nuevas, para probar) |

De `urls.csv` se usan `doc_id` y `source_url`.

## 3. Salidas
**`data/raw/books/{doc_id}.html`**: bytes originales de cada ficha válida.

**`data/processed/crawl_log.csv`** (UTF-8, con cabecera, una fila por resultado; se agrega, no se sobrescribe)

| Columna | Tipo | Significado |
|---|---|---|
| `doc_id` | str | El mismo de `urls.csv` |
| `source_url` | str | URL solicitada |
| `final_url` | str | URL tras redirecciones |
| `status` | str | `ok`, `http_error`, `not_html`, `timeout`, `network_error`, `out_of_scope`, `write_error` |
| `http_status` | int o vacío | Código HTTP |
| `fetched_at` | str | Fecha y hora UTC en ISO 8601 |
| `elapsed_ms` | int o vacío | Duración de la solicitud |
| `bytes` | int o vacío | Tamaño de la respuesta |
| `html_path` | str o vacío | Ruta del HTML guardado |
| `sha256` | str o vacío | Hash del HTML guardado |
| `error` | str o vacío | Mensaje |

## 4. Precondiciones y restricciones
- Existe `urls.csv` con las columnas acordadas.
- Solicitudes secuenciales, con al menos `delay_s` entre ellas.
- Solo el host `books.toscrape.com`. No descargar imágenes.

## 5. Comportamiento
1. Leer `urls.csv` y eliminar `doc_id` repetidos.
2. Omitir los `doc_id` cuyo último registro sea `ok` y cuyo archivo conserve el mismo `sha256`.
3. Descargar, validar que la respuesta sea HTML del mismo host y guardar.
4. Registrar el resultado inmediatamente, para poder reanudar.
5. Al terminar, reportar cobertura = fichas válidas / URLs únicas.

## 6. Errores
| Caso | Comportamiento |
|---|---|
| Timeout, error de conexión o 5xx | Reintentar hasta `max_retries` con espera creciente; luego registrar |
| 429 | Respetar `Retry-After`; si persiste o supera 300 s, detener |
| 403 | Registrar y detener |
| Otros 4xx | Registrar sin reintentar |
| No es HTML o redirige fuera del sitio | Registrar y no guardar |
| Fallo de escritura de un HTML | Registrar y continuar |

## 7. Interfaces y ejemplos
| Conexión | Archivo | Datos usados |
|---|---|---|
| M1 → M2 | `data/processed/urls.csv` | `doc_id`, `source_url` |
| M2 → M3 y M4 | `data/raw/books/{doc_id}.html` | HTML original |
| M2 → M5 | `data/processed/crawl_log.csv` | Estados y cobertura |

Ejemplo: la fila `8496bf8dba16cd78,<URL>` produce `data/raw/books/8496bf8dba16cd78.html` y una fila con `status=ok`.

## 8. Criterios de aceptación
- [ ] Cada URL intentada queda registrada con su resultado.
- [ ] Ninguna respuesta errónea se guarda como ficha válida.
- [ ] Al reanudar no se descarga de nuevo una ficha válida.
- [ ] El HTML guardado coincide byte a byte con la respuesta.
- [ ] Se respeta la pausa mínima entre solicitudes.
- [ ] Se reporta la cobertura.

## 9. Casos de prueba previstos (con mocks)
| Caso | Resultado esperado |
|---|---|
| Respuesta válida | HTML guardado y `status=ok` |
| Timeout | Reintentos y `timeout` |
| 404 | Un intento y `http_error` |
| 429 con `Retry-After` | Espera lo indicado |
| 429 persistente o 403 | La descarga se detiene |
| Contenido no HTML | No se guarda |
| Reanudación | Cero solicitudes para fichas ya válidas |
| Fallo de escritura | `write_error` |

A añade sus pruebas independientes durante la revisión.
