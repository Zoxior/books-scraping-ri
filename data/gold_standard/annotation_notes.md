# Notas de anotación

## Muestra
- `sample_50.csv` se genera con `src/make_sample.py`: 50 fichas sobre el listado ordenado por `doc_id`, con semilla 42.
- Selección estratificada: se incluyen las 2 fichas del catálogo sin descripción (campo ausente) y las otras 48 se eligen al azar entre las demás.

## Reparto
| Filas de datos de `gold_extraction.csv` | Anotó | Verificó |
|---|---|---|
| 1 a 25 | Kevin Gómez | Francisco Morales |
| 26 a 50 | Francisco Morales | Kevin Gómez |

## Convenciones de anotación
- `currency`: código `GBP` en lugar del símbolo de la libra.
- `title`: título completo del libro.
- `description`: texto completo; en el CSV va entre comillas.
- Dato ausente: campo vacío (filas 6 y 49, sin descripción).

## Desacuerdos y resolución
- Sin desacuerdos
- Cada uno revisó las fichas del otro, Kevin Gómez de la 26 a 50, Francisco Morales de la 1 a la 25.

Las reglas de comparación entre métodos se definen en la especificación de M5.
