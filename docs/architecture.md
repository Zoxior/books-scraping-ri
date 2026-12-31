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
