# Consultas y operaciones comprobables

MAI-01 implementa consultas técnicas de auditoría, inicialización y evaluación de índices. Las consultas de la interfaz se incorporarán conforme se implementen.

| ID | Funcionalidad y objetivo | Colección y parámetros | Operación y resultado | Índices y evidencia |
|---|---|---|---|---|
| AUD-01 | Inventario y cobertura de campos | `listingsAndReviews`, rutas de `FIELDS` | `count_documents`, `$type`, `$objectToArray`, `$unwind`, `$group`. Devuelve recuentos por tipo y señales de vacío o cero. | Auditoría completa. El escaneo es deliberado y no requiere índices nuevos. |
| AUD-02 | Compatibilidad del modelo y calidad | Misma colección, umbrales de tamaño y listas de tipos | `$bsonSize`, `$bucket`, `$min`, `$max`, `$regexMatch`, `$isArray`, `$isNumber`. Devuelve distribución, rangos, esquemas URL y validez geográfica. | [Evidencia agregada](evidence/atlas-audit.json). |
| AUD-03 | Comparabilidad de precios y temporalidad | Misma colección, país y mercado | `$group` por país y mercado con rangos numéricos originales y cobertura. Los extremos de fecha se calculan sobre BSON date. | Resultados técnicos para decidir comparabilidad. |
| INIT-01 | Preparar recursos propios | `favorites`, `listing_id` | `listCollections`, creación con validador si procede, `listIndexes` y `createIndex` único. | `listing_id_unique`, prueba de idempotencia de integración. |
| INIT-02 | Verificar procedencia mínima y estado | `listingsAndReviews`, proyección del identificador | `find_one`, proyección `_id`, e inventario de índices. | Índice `_id_`. Validación reproducible del tipo en la auditoría. |

Al incorporar consultas funcionales, registra ID, interacción, objetivo, colección, parámetros con validación, consulta o pipeline exacto, operadores, forma del resultado, justificación, índices, evidencia con pruebas y limitaciones. Vincula cada fila al código y a la interacción que la ejecuta.

## Evaluación de índices en MAI-01-B

Las consultas de `scripts.explain_db` son experimentos de diseño, con tres repeticiones de `executionStats`, sin `hint`, antes y después del índice. Las referencias concretas quedan omitidas en la evidencia. Se usaron parámetros derivados de un alojamiento real y de un mercado efectivamente presente. El experimento de favoritos que devuelve un documento utilizó un favorito propio y temporal. [Planes previos](evidence/explain-before.json) · [Planes posteriores](evidence/explain-after.json)

| ID | Consulta representativa | Índice o etapa antes → después | Documentos antes → después | Claves antes → después | Resultados | Mediana de servidor en ms antes → después |
|---|---|---|---:|---:|---:|---:|
| EXP-01 | Detalle por `_id` | `_id_` | 1 → 1 | 1 → 1 | 1 | 0 → 0 |
| EXP-02 | Tipo de propiedad, habitación y camas | `property_type_1_room_type_1_beds_1` | 25 → 25 | 25 → 25 | 25 | 0 → 0 |
| EXP-03 | ES, Barcelona, capacidad mínima y rango Decimal128, orden por precio e ID | `COLLSCAN + SORT` → `country_market_price_listing_id` | 5.555 → 28 | 0 → 28 | 25 | 13 → 0 |
| EXP-04 | Servicios Wifi y Kitchen | `COLLSCAN` acotado | 28 → 28 | 0 → 0 | 25 | 0 → 0 |
| EXP-05 | ES, Barcelona, orden por precio e ID | `COLLSCAN + SORT` → `country_market_price_listing_id` cubierto | 5.555 → 0 | 0 → 25 | 25 | 13 → 0 |
| EXP-06 | Proximidad en radio de 15.000 m | `address.location_2dsphere` | 214 → 214 | 260 → 260 | 25 | 2 → 2 |
| EXP-07 | Análisis de capacidad por mercado en ES | `COLLSCAN` → prefijo del índice nuevo | 5.555 → 633 | 0 → 633 | 2 grupos | 12 → 3 |
| EXP-08 | Favorito por referencia | `listing_id_unique` | 1 → 1 | 1 → 1 | 1 | 0 → 0 |

El índice nuevo usa `address.country_code: 1, address.market: 1, price: 1, _id: 1`. País y mercado son igualdades, y precio e ID dan orden estable. La capacidad permanece como filtro residual, por lo que EXP-03 necesita `FETCH`. EXP-05 queda cubierta para su proyección de ID y precio. La ganancia en EXP-07 procede de filtrar por el prefijo de país antes de agrupar. El coste físico observado del índice es de **151.552 bytes**.

EXP-04 justifica conservar el escaneo con el límite actual. El beneficio de un índice multikey dependerá de la consulta real, los servicios seleccionados, otras restricciones, la necesidad de contar todos los resultados y el orden. EXP-06 usa el índice geoespacial existente. El ratio de documentos examinados sobre resultados puede ser mayor por la búsqueda de candidatos vecinos. En las agregaciones, los documentos y claves proceden del cursor y los resultados de la etapa final. La evidencia distingue `executionTimeMillis` y las estimaciones del pipeline. Un valor de 0 ms representa la resolución de la métrica. Los tiempos son de Atlas y no miden latencia de red ni garantizan el mismo rendimiento para otras proyecciones.
