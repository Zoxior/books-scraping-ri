# Especificación M3: Extracción clásica mediante selectores

**Estado:** acordado entre A y B
**Responsable:** Integrante A (Francisco Morales)
**Revisor:** Integrante B (Kevin Gómez)
**Issue:** #6

## 1. Propósito
Extraer de forma determinista los atributos de las fichas HTML locales con Beautiful Soup o lxml y generar `books_classical.csv`.

## 2. Entradas
| Entrada | Datos usados |
|---|---|
| `data/processed/urls.csv` | `doc_id`, `source_url` |
| `data/processed/crawl_log.csv` | Último registro de cada `doc_id`: `status`, `final_url`, `html_path` |
| `data/raw/books/{doc_id}.html` | Bytes originales de la ficha |

**Parámetros configurables**

| Parámetro | Por defecto | Uso |
|---|---|---|
| `html_dir` | `data/raw/books/` | Se lee `{html_dir}/{doc_id}.html` (sustituye a `html_path`) |
| `out_dir` | `data/processed/` | Destino de todas las salidas |
| `ids_file` | todas las fichas `ok` | CSV con la columna `doc_id` para procesar un subconjunto |

Las rutas `data/processed/` de la sección 3 corresponden al `out_dir` por defecto.

## 3. Salidas
**`data/processed/books_classical.csv`** (UTF-8, con cabecera, una fila por ficha válida, en el orden de `urls.csv`). Este contrato de columnas se aplica también a M4.

| Columna | Tipo | Significado | ¿Admite nulo? |
|---|---|---|---|
| `doc_id` | str | Identificador del manifiesto | No |
| `book_id` | str | UPC de la ficha | Sí |
| `title` | str | Título completo | Sí |
| `category` | str | Categoría específica del libro | Sí |
| `description` | str | Descripción tal como aparece | Sí |
| `price` | decimal ≥ 0 | Precio con impuestos | Sí |
| `currency` | str ISO | `GBP` si la moneda observada es libra esterlina | Sí |
| `rating` | int, 1 a 5 | Valoración | Sí |
| `available_stock` | int ≥ 0 | Unidades disponibles cuando consten | Sí |
| `number_of_reviews` | int ≥ 0 | Número de reseñas | Sí |
| `image_url` | str | URL absoluta de la portada | Sí |
| `source_url` | str | URL del manifiesto | No |
| `scraped_at` | str | Fecha y hora UTC del procesamiento (ISO 8601) | No |

Un nulo se escribe como campo vacío.

**`data/processed/m3_log.csv`**: `doc_id`, `latency_ms`. Mide lectura, extracción y validación de cada ficha; excluye la descarga.

**`data/processed/m3_errors.csv`**: `doc_id`, `field`, `error`.

**`data/processed/m3_report.json`**: fichas procesadas, filas completas y parciales, nulos por campo, errores y UPC duplicados.

**Formato de `price`:** dos decimales con punto, sin símbolo ni separador de miles (`10.50`). Si la moneda no es GBP, se conserva el importe sin convertir y se escribe su código ISO; si no se reconoce, `currency` queda nulo y se registra.

**Campos obligatorios** (se esperan en toda ficha): `book_id`, `title`, `category`, `price`, `currency`, `number_of_reviews`, `image_url`. Si falta alguno, se registra como posible fallo del selector. **Opcionales:** `description`, `rating`, `available_stock`; su ausencia solo se cuenta en los nulos del reporte. Verificar esta clasificación en la exploración inicial.

## 4. Precondiciones y restricciones
- Python. Sin solicitudes a Internet ni descarga de imágenes.
- Solo se procesan las fichas cuyo último estado es `ok`.
- No completar datos ausentes con suposiciones. Cero y desconocido son distintos.
- Normalizar espacios y codificación sin eliminar contenido de la descripción. Sin HTML residual.
- `doc_id`, `source_url` y `scraped_at` se asignan por código.
- Los selectores los identifica el equipo y se documentan en `docs/architecture.md`.
- Desarrollar los selectores con fichas fuera de la muestra de 50 y congelarlos antes de la evaluación final.

## 5. Comportamiento
1. Cruzar `urls.csv` con `crawl_log.csv` por `doc_id`.
2. Leer cada HTML como bytes y detectar correctamente la codificación.
3. Extraer cada campo por separado, de modo que un fallo no impida extraer los demás.
4. Convertir y validar tipos y rangos.
5. Resolver `image_url` contra `final_url`.
6. Escribir el CSV con el módulo `csv` o equivalente (las descripciones pueden tener comas, comillas y saltos de línea).
7. Generar el reporte.

## 6. Errores
| Caso | Comportamiento |
|---|---|
| Campo ausente en la fuente | Nulo |
| Campo obligatorio no encontrado | Nulo y registro en `m3_errors.csv` |
| Valor con formato o rango inválido | Nulo y registro |
| HTML ilegible o archivo faltante de una ficha `ok` | Fila con `doc_id`, `source_url`, `scraped_at` y registro |
| `doc_id` repetido en el manifiesto | Procesar una vez y registrar |
| UPC repetido | Conservar ambas filas y reportarlo |
| Falta un archivo de entrada o falla la escritura | Detener con mensaje claro |

## 7. Interfaces con otros módulos y ejemplos

### Conexiones
| Conexión | Archivo | Datos usados |
|---|---|---|
| M1 → M3 | `urls.csv` | `doc_id`, `source_url` |
| M2 → M3 | `crawl_log.csv` y HTML | Fichas válidas |
| M3 → M5 | `books_classical.csv` | Comparación con el gold standard |
| M3 → M6 | `books_classical.csv` | `title`, `category`, `description` |

### Ejemplo de salida
Valores ilustrativos, sin descripción ni valoración disponibles.

```csv
doc_id,book_id,title,category,description,price,currency,rating,available_stock,number_of_reviews,image_url,source_url,scraped_at
0000000000000001,abc123,Libro de ejemplo,Poetry,,10.50,GBP,,3,0,https://example.test/media/a.jpg,https://example.test/catalogue/libro/index.html,2027-01-05T15:00:00Z
```

## 8. Criterios de aceptación
- [ ] Una fila por cada ficha válida, incluidas las parciales.
- [ ] Sin `doc_id` duplicados.
- [ ] Tipos y rangos correctos; UPC conservado como texto.
- [ ] La descripción ausente queda como nulo.
- [ ] `image_url` es absoluta.
- [ ] Errores registrados por campo.
- [ ] UPC duplicados reportados, no eliminados.
- [ ] La misma entrada produce los mismos datos, salvo `scraped_at`.

## 9. Casos de prueba previstos (con fixtures locales)
| Caso | Resultado esperado |
|---|---|
| Precio con símbolo monetario | Decimal y `GBP`, sin caracteres extraños |
| Título largo | Título completo, sin truncar |
| Descripción ausente | Campo vacío y fila conservada |
| Valoración o stock no disponible | Nulo, no cero |
| Stock igual a cero | `0` |
| URL relativa de imagen | URL absoluta |
| Texto Unicode | Caracteres conservados |
| Cambio local de etiquetas o clases | Sin valores inventados; fallos registrados |
| UPC duplicado | Dos filas y aviso en el reporte |