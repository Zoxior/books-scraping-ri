# Registro de revisión y uso de IA

## M1: crawler
- Responsable: Francisco Morales. Revisor: Kevin Gómez.
- Issue: #2 · PR: #1 · Commit integrado: 4244154
- Uso de IA: Claude generó una primera versión del código y las pruebas en base a las especificaciones.
- Prompt principal: "Actúa como desarrollador Python senior en un flujo Spec-Driven Development y GitHub Flow. Empieza a codificar el Módulo 1 (Crawler) siguiendo el notebook, la especificación y el Issue adjuntados.".
- Sugerencias aceptadas o rechazadas: Se aceptó un delay de 1 s, timeout de 10 s y máximo 2 reintentos. Se desarrolló con Python 3.10; GitHub Actions usa 3.12 y la revisión se ejecutó con 3.13 - 3.10.
- Errores detectados: versión de Python y número de Issue inconsistentes en la documentación.
- Evidencia de verificación (pytest, ejecución real, inspección del HTML): pytest 19 aprobadas; 5 pruebas añadidas; verificado urls.csv; observaciones en el PR. IA: Claude ayudó a revisar y generó las pruebas del revisor.

## M2: descargador
- Responsable: Kevin Gómez. Revisor: Francisco Morales.
- Issue: #3 · PR: #4 · Commit integrado: d9bbc98
- Uso de IA: Claude generó una primera versión del código y las pruebas en base a la especificación.
- Instrucción principal (resumen): desarrollar el módulo M2 (descargador), proporcionando como contexto las especificaciones e Issues de M1 a M8 y la guía de muestra y gold standard.
- Sugerencias aceptadas o rechazadas: se aceptaron una pausa de 1 s, un timeout de 10 s, máximo 2 reintentos y la opción --limit para pruebas.
- Errores detectados: la especificación inicial de la rama permitía 3 reintentos; se reemplazó por la versión con 2.
- Evidencia de verificación del responsable: pytest, 32 aprobadas; descarga real de 1000 fichas válidas y 0 fallidas.
- Revisión (Francisco Morales): pytest, 39 aprobadas, con 7 pruebas añadidas; verificación de crawl_log.csv y sha256 mediante reanudación (1000 omitidas); descarga con --limit (3 y 6 válidas); observaciones en el PR. IA: Claude ayudó a revisar y generó las pruebas del revisor.
