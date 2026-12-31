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
- Issue: #___ · PR: #___ · Commit integrado: ___
- Uso de IA: Claude generó una primera versión del código y las pruebas en base a la especificación.
- Sugerencias aceptadas o rechazadas: ___
- Errores detectados: ___
- Evidencia de verificación (pytest, ejecución real): ___
