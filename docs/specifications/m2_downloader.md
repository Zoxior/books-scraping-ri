\# M2. Descargador

Responsable: B        Revisor: A        Issue: #



\## Propósito

Descargar las fichas listadas en urls.csv, separado de la extracción.



\## Entradas, salidas y tipos

\- Entrada: data/processed/urls.csv (doc\_id, source\_url, catalogue\_url, discovered\_at)

\- Salida: data/raw/books/{doc\_id}.html (bytes originales)

\- Salida: data/processed/crawl\_log.csv (doc\_id, source\_url, final\_url, status, http\_status, fetched\_at UTC, elapsed\_ms, bytes, html\_path, sha256, error)



\## Restricciones

\- Solicitudes secuenciales, mínimo 1 s entre ellas. Sin imágenes.

\- Timeout 10 s. Máximo 3 reintentos con espera creciente en errores transitorios.

\- Respetar Retry-After. Reducir o detener ante señales de limitación, sin eludir bloqueos.



\## Errores

404, 429, 5xx, timeout, contenido no HTML y fallo de escritura se registran en el log. No se guardan como libros válidos.



\## Reanudación

No descargar de nuevo un HTML ya registrado cuyo sha256 coincida.



\## Criterios de aceptación

\- Cada URL tiene su resultado en el log.

\- Cobertura = fichas válidas / URLs únicas.



\## Casos de prueba (mocks, sin internet)

Respuesta válida, timeout, 404, 429, no HTML, reanudación, fallo de escritura.

