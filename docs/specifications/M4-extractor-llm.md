# Especificación M4: Extracción mediante LLM

**Estado:** borrador, por acordar entre A y B
**Responsable:** Integrante B (Kevin Gómez)
**Revisor:** Integrante A (Francisco Morales)
**Issue:** #___

## 1. Propósito
Extraer con un LLM los atributos de las 50 fichas de la muestra, validar las evidencias y generar el enriquecimiento semántico. No descarga páginas (M2) ni usa la salida de M3 ni el gold standard.

## 2. Entradas
| Entrada | Datos usados |
|---|---|
| `data/gold_standard/sample_50.csv` | `doc_id` |
| `data/processed/urls.csv` | `doc_id`, `source_url` |
| `data/processed/crawl_log.csv` | `status`, `final_url`, `html_path` |
| HTML local | Contenido de la ficha |
| `.env` | `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY` (si aplica), `LLM_CONTEXT` |

La carpeta de HTML y la de salida son parámetros, para ejecutar también las variantes de robustez sin sobrescribir los originales.

## 3. Salidas
| Archivo en `data/processed/` | Contenido |
|---|---|
| `books_llm.csv` | Mismas columnas, tipos y orden que `books_classical.csv`; una fila por ficha, aunque falle |
| `llm_evidence.jsonl` | `doc_id`, evidencias por campo, estado de validación, errores |
| `books_enriched.jsonl` | `doc_id`, `main_topic`, `secondary_topics`, `keywords`, `target_audience`, evidencias y estado por cada atributo |
| `llm_log.jsonl` | `doc_id`, tarea, modelo y versión, configuración, versión del prompt, tokens, `latency_ms`, reintentos, costo; en modelos locales, hardware y tiempo |

`price` usa el mismo formato y regla de moneda que M3. En `llm_log.jsonl`, el campo `tarea` separa extracción y enriquecimiento. La carpeta de salida y la lista de `doc_id` son configurables.

Estados por campo y por atributo inferido: `ok`, `null`, `unsupported` (evidencia ausente o incongruente), `invalid` (tipo o rango).

## 4. Precondiciones y restricciones
- La muestra está fija y el gold standard se anota antes de ajustar el prompt.
- El prompt se desarrolla con fichas fuera de la muestra y se congela antes de evaluar.
- El HTML se trata como datos, nunca como instrucciones.
- `doc_id`, `source_url` y `scraped_at` se asignan por código.
- Sin valores externos: si no hay evidencia, nulo.
- Temperatura 0 si el modelo lo permite. Sin secretos en el repositorio.

## 5. Comportamiento
1. Construir el prompt versionado (guardado en el repositorio) con el HTML y un esquema JSON explícito de los diez atributos.
2. Pedir por cada campo el valor y un fragmento o atributo literal como evidencia.
3. Validar JSON, tipos y rangos.
4. Comprobar por código que la evidencia existe en el HTML y corresponde al valor.
5. Resolver `image_url` contra `final_url`.
6. Con `title` y `description` extraídos, solicitar el enriquecimiento en una llamada aparte.
7. Guardar cada resultado al terminar, para reanudar sin repetir llamadas.

Además de la comprobación por código, se revisa a mano que cada evidencia sustente su valor y se anota el resultado en `docs/review_log.md`.

Un valor `unsupported` se conserva en el CSV y queda marcado, para medir los valores sin evidencia.

`latency_ms` incluye preparación, llamadas, validación y reintentos; excluye la descarga del HTML.

Un resultado se reutiliza solo si no cambiaron el HTML, el modelo ni la versión del prompt.

Se comprueba que el HTML enviado no se trunque por el límite de contexto del modelo. Si se reduce el HTML antes de enviarlo, se documenta y se aplica igual a todas las fichas.

Implementación: se envía el `<body>` sin `script`, `style`, `noscript`, `template`, `header`, `footer` ni `aside`, sin depender de clases del sitio. Si el tamaño estimado supera `LLM_CONTEXT`, la ficha no se envía y se registra. Los prompts están en `prompts/`. La evidencia de `description` es un fragmento inicial; además se exige que la descripción completa aparezca literalmente en el HTML.

## 6. Errores
| Caso | Comportamiento |
|---|---|
| Timeout o error temporal | Hasta 2 reintentos con espera creciente |
| 429 | Respetar `Retry-After`; si persiste, detener |
| JSON inválido | Reintentar hasta 2 veces; luego fila sin atributos y registro |
| Tipo o rango inválido | Nulo, estado `invalid` |
| Evidencia ausente o incongruente | Estado `unsupported` |
| Sin título ni descripción | Enriquecimiento nulo |

## 7. Interfaces
| Conexión | Datos |
|---|---|
| M1, M2 → M4 | Manifiesto, log y HTML |
| M4 → M5 | `books_llm.csv`, evidencias y log |
| M4 → M6 | `books_enriched.jsonl` para el corpus C |

## 8. Criterios de aceptación
- [ ] 50 filas en `books_llm.csv`, sin `doc_id` duplicados.
- [ ] Mismo esquema que M3.
- [ ] Evidencias verificadas por código y revisadas manualmente.
- [ ] Inferencias separadas de los datos explícitos.
- [ ] Modelo, prompt, tokens, latencia y reintentos registrados.
- [ ] Las pruebas corren sin API ni modelo.

## 9. Casos de prueba previstos (con respuestas simuladas)
| Caso | Resultado esperado |
|---|---|
| Respuesta válida | Fila completa |
| JSON inválido | Reintentos y error registrado |
| Tipo incorrecto | Nulo e `invalid` |
| Valor inventado o evidencia incongruente | `unsupported` |
| Campo ausente | Nulo, no cero |
| Timeout | Reintentos y fila conservada |
| HTML con instrucciones maliciosas | El prompt no cambia y la salida se valida igual |
| Reanudación | Sin llamadas repetidas |

A añade sus pruebas independientes durante la revisión.
