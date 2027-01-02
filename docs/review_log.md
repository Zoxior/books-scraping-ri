# Registro de revisión y uso de IA

## M1: crawler
- Responsable: Francisco Morales. Revisor: Kevin Gómez.
- Issue: #2 · PR: #1 · Commit integrado: 4244154
- Uso de IA: Claude generó una primera versión del código y las pruebas en base a las especificaciones.
- Prompt principal: "Actúa como desarrollador Python senior en un flujo Spec-Driven Development y GitHub Flow. Empieza a codificar el Módulo 1 (Crawler) siguiendo el notebook, la especificación y el Issue adjuntados.".
- Sugerencias aceptadas o rechazadas: Se aceptó un delay de 1 s, timeout de 10 s y máximo 2 reintentos. Se desarrolló con Python 3.10; GitHub Actions usa 3.12 y la revisión se ejecutó con 3.13 - 3.10.
- Errores detectados: versión de Python y número de Issue inconsistentes en la documentación.
- Evidencia de verificación (pytest, ejecución real, inspección del HTML): pytest 19 aprobadas; 5 pruebas añadidas; verificado urls.csv; observaciones en el PR.

## M2: descargador
- Responsable: Kevin Gómez. Revisor: Francisco Morales.
- Issue: #3 · PR: #4 · Commit integrado: d9bbc98
- Uso de IA: Claude generó una primera versión del código y las pruebas en base a la especificación.
- Prompt principal: desarrollar el módulo M2 (descargador), proporcionando como contexto las especificaciones e Issues de M1 a M8 y la guía de muestra y gold standard.
- Sugerencias aceptadas o rechazadas: se aceptaron una pausa de 1 s, un timeout de 10 s, máximo 2 reintentos y la opción --limit para pruebas.
- Errores detectados: la especificación inicial de la rama permitía 3 reintentos; se reemplazó por la versión con 2.
- Evidencia de verificación: pytest 39 aprobadas; 7 pruebas añadidas; verificado crawl_log.csv y sha256 mediante la reanudación (1000 omitidas); descarga con --limit (3 y 6 válidas); observaciones en el PR.

## M3: extractor clásico
- Responsable: Francisco Morales. Revisor: Kevin Gómez.
- Issue: #6 · PR: #7 · Commit integrado: (se completa tras el merge)
- Uso de IA: Claude generó una primera versión del código, las pruebas y la documentación en base a la especificación.
- Prompt principal: "Continuando con la parte de programacion del módulo 3. Continua con la codificación de esta fase a partir de el issue, especificaciones y notebook adjuntados. Verifica que no haya problemas de compatibilidad con la parte del modulo anterior desarrollada por mi compañero y realiza las pruebas indicadas en las especificaciones. Devuelveme los archivos codificados y instrucciones para su ejecucion".
- Sugerencias aceptadas o rechazadas: se aceptó limitar los selectores a la ficha principal, buscar las filas de la tabla por su encabezado `th` y usar `tests/fixtures/ficha.html` como archivo aparte (se evaluó integrarlo en el archivo de pruebas). Se rechazó seleccionar las filas por posición (`tr:nth-of-type`).
- Errores detectados: una moneda no reconocida se registraba como "campo obligatorio no encontrado"; se corrigió y se añadió su prueba. `architecture.md` describía selectores por posición distintos a los del código y no tenía sección del M3; se actualizaron los selectores, la sección M3 y el diccionario de datos (`m3_log.csv`, `m3_errors.csv`).
- Evidencia de verificación (pytest, ejecución real, inspección del HTML): pytest 49 aprobadas; ejecución sobre 1000 fichas (998 completas, 2 sin descripción, 0 errores, 0 UPC duplicados); comparadas 4 fichas en el navegador, sin diferencias.

## M4: extractor LLM
- Responsable: Kevin Gómez. Revisor: Francisco Morales.
- Issue: #___ · PR: #___ · Commit integrado: ___
- Uso de IA: Claude generó una primera versión del código, los prompts, las pruebas y la documentación en base a la especificación.
- Prompt principal: desarrollar el módulo M4 (extractor LLM), con las especificaciones, Issues y el repositorio como contexto.
- Sugerencias aceptadas o rechazadas: ___
- Errores detectados: ___
- Evidencia de verificación (pytest, piloto, ejecución real, revisión manual de evidencias): ___
