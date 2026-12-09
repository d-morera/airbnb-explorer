# Consultas y operaciones comprobables

MAI-01-A implementa consultas técnicas de inspección y preparación. Las consultas de la interfaz se incorporarán conforme se implementen.

| ID | Funcionalidad y objetivo | Colección y parámetros | Operación y resultado | Índices y evidencia |
|---|---|---|---|---|
| AUD-01 | Inventario y cobertura de campos | `listingsAndReviews`, rutas de `FIELDS` | `count_documents`, `$type`, `$objectToArray`, `$unwind`, `$group`. Devuelve recuentos por tipo y señales de vacío o cero. | Auditoría completa. El escaneo es deliberado y no requiere índices nuevos. |
| AUD-02 | Compatibilidad del modelo y calidad | Misma colección, umbrales de tamaño y listas de tipos | `$bsonSize`, `$bucket`, `$min`, `$max`, `$regexMatch`, `$isArray`, `$isNumber`. Devuelve distribución, rangos, esquemas URL y validez geográfica. | [Evidencia agregada](evidence/atlas-audit.json). |
| AUD-03 | Comparabilidad de precios y temporalidad | Misma colección, país y mercado | `$group` por país y mercado con rangos numéricos originales y cobertura. Los extremos de fecha se calculan sobre BSON date. | Resultados técnicos para decidir comparabilidad. |
| INIT-01 | Preparar recursos propios | `favorites`, `listing_id` | `listCollections`, creación con validador si procede, `listIndexes` y `createIndex` único. | `listing_id_unique`, prueba de idempotencia de integración. |
| INIT-02 | Verificar procedencia mínima y estado | `listingsAndReviews`, proyección del identificador | `find_one`, proyección `_id`, e inventario de índices. | Índice `_id_`. Validación reproducible del tipo en la auditoría. |

Al incorporar consultas funcionales, registra ID, interacción, objetivo, colección, parámetros con validación, consulta o pipeline exacto, operadores, forma del resultado, justificación, índices, evidencia con pruebas y limitaciones. Vincula cada fila al código y a la interacción que la ejecuta.
