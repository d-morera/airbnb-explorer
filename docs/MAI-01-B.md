# MAI-01-B — Informe de ejecución

## A. Resumen ejecutivo

**READY FOR REVIEW.** Se cerraron los dos P2 y el P3 de MAI-01-R1. Las comprobaciones de integridad, el índice orientado a consultas de mercado y las evidencias actualizadas dejan MAI-01 preparado para su revisión acumulada. MAI-02 permanece pendiente de aprobación.

## B. Resolución de MAI-01-R1

| ID | Causa | Corrección y evidencia |
|---|---|---|
| R1-01 · P2 | En MongoDB, `$` podía coincidir antes del salto final. Se reprodujo en Atlas. Python ya rechazaba ese carácter. | `app/favorites.py` usa coincidencia completa en Python y PCRE2 Unicode con anclaje absoluto en MongoDB. El validador real conserva Strict/Error. Regresiones en `tests/test_favorites.py` y `tests/test_atlas.py` con saltos, retorno, espacios, NBSP, cadenas vacías, tipos inválidos y cadenas válidas. Las pruebas Atlas rechazaron los tres sufijos inválidos solicitados. |
| R1-02 · P2 | La fixture aceptaba valores arbitrarios de host, base y usuario y no comprobaba la sesión inicial. Una configuración sintética administrativa lo reprodujo localmente. | `tests/atlas_support.py` y `tests/test_atlas.py` fijan host, base y usuario. `connectionStatus` verifica identidad SCRAM, rol y acciones exactas antes de toda escritura. Las unitarias rechazan configuraciones alternativas, errores de sesión y privilegios extra. La integración autenticó con el rol dedicado. |
| R1-03 · P3 | Dos lectores del mismo estado elegían la misma referencia antes de insertar. | El test reintenta solo una duplicidad sobre `listing_id`, con un máximo de 20 candidatos. La limpieza exige simultáneamente ID preparado y marca única de la ejecución. El test unitario simula el conflicto y el test Atlas sincroniza dos trabajadores sobre los mismos candidatos. Ambos obtuvieron favoritos distintos y la limpieza dejó cero residuos. |

La prueba determinista también verifica agotamiento y propagación de otros errores. No es una prueba de carga del clúster Free.

## C. Perfeccionamiento técnico

- `require_listing` valida el identificador, proyecta solo `_id` y distingue `ListingNotFound` de `DatabaseUnavailable`. La aplicación debe comprobar la referencia antes de guardar. MongoDB conserva unicidad y validación de forma, sin clave foránea.
- El guardado futuro será idempotente por `listing_id`. La capa de servicio conservará las notas y fechas existentes al detectar duplicidad, incluida una carrera de altas. El rol de aplicación protege los documentos originales frente a escrituras. Un actor externo con permisos sí podría dejar una referencia huérfana.
- El Llavero conserva los bytes de la credencial hasta decodificación UTF-8 y retira solo el salto añadido por el comando. La precedencia, TLS y el pool de PyMongo siguen vigentes. La inicialización valida metadatos e índice y detecta incompatibilidad, falta de permiso o red antes de intentar reparaciones.
- El precio se conserva como decimal y se serializa con `decimal_text`. El análisis monetario y el orden por precio se restringen por defecto a un país y mercado, con unidad sin verificar. Se consolidaron denominadores de puntuaciones, distinción de reseñas declaradas frente a disponibles, GeoJSON en metros, fechas UTC e imagen alternativa local.

## D. Rendimiento e índices

Tres repeticiones por consulta y estado, con `executionStats`, sin `hint`. Los tiempos son medianas de ejecución en servidor y 0 ms representa la resolución de la métrica.

| ID | Consulta | Índice o plan antes → después | Docs antes → después | Claves antes → después | Resultados | ms antes → después | Decisión |
|---|---|---|---:|---:|---:|---:|---|
| EXP-01 | Detalle por ID | `_id_` | 1 → 1 | 1 → 1 | 1 | 0 → 0 | Conservar. |
| EXP-02 | Propiedad, habitación y camas | `property_type_1_room_type_1_beds_1` | 25 → 25 | 25 → 25 | 25 | 0 → 0 | Conservar. |
| EXP-03 | País, mercado, capacidad y rango de precio | `COLLSCAN + SORT` → `country_market_price_listing_id` | 5.555 → 28 | 0 → 28 | 25 | 13 → 0 | Añadir índice compuesto. |
| EXP-04 | Dos servicios | `COLLSCAN` acotado | 28 → 28 | 0 → 0 | 25 | 0 → 0 | Diferir multikey hasta tener la consulta definitiva. |
| EXP-05 | País, mercado y orden por precio e ID | `COLLSCAN + SORT` → índice nuevo, consulta cubierta | 5.555 → 0 | 0 → 25 | 25 | 13 → 0 | Reutilizar el mismo índice. |
| EXP-06 | Proximidad en radio de 15.000 m | `address.location_2dsphere` | 214 → 214 | 260 → 260 | 25 | 2 → 2 | Conservar. |
| EXP-07 | Capacidad media por mercado en ES | `COLLSCAN` → prefijo del índice nuevo | 5.555 → 633 | 0 → 633 | 2 grupos | 12 → 3 | Reutilizar el prefijo. |
| EXP-08 | Favorito por referencia | `listing_id_unique` | 1 → 1 | 1 → 1 | 1 | 0 → 0 | Conservar. |

El índice nuevo usa `address.country_code: 1, address.market: 1, price: 1, _id: 1` y ocupa **151.552 bytes**. Las igualdades por país y mercado preceden al orden por precio e ID. EXP-03 conserva capacidad como filtro residual. El rendimiento medido corresponde a estos parámetros, las proyecciones observadas y el clúster compartido. [Planes previos](evidence/explain-before.json) · [Planes posteriores](evidence/explain-after.json) · [Reproducción](QUERIES.md)

## E. Documentación

Se actualizaron `README.md`, `DATABASE.md`, `ARCHITECTURE.md`, `QUERIES.md` y `ROADMAP.md`. El modelo de base de datos mantiene diagrama y ejemplos sintéticos. Se incorporaron los contratos y la justificación de los índices. Se conserva la auditoría histórica de A y se añade [la de B](evidence/atlas-audit-b.json) junto con ambos resultados de `explain`.

## F. Pruebas y verificaciones

- Instalación limpia con Python 3.12 y dependencias versionadas. `pip check` sin conflictos y **60 unitarias aprobadas**, con 8 de Atlas deseleccionadas.
- Suite real con opt-in: **68 aprobadas**, incluidas **8 de integración**, 0 fallidas, 0 omitidas. Duración observada 5,04 s.
- Inicialización repetida dos veces, validador e índices verificados, concurrencia real probada y cero favoritos al comienzo y al final.
- Flask arrancó en localhost y `GET /health` devolvió **HTTP 200**. La auditoría y los ocho experimentos se reprodujeron.
- La huella agregada de los 5.555 anuncios fue idéntica antes y después: `8728f7f68b611cd68696e23b884c3658f64eac0e4b8167b24713fe2a5eaffaca`. Se calculó SHA-256 sobre hashes BSON de 64 bits producidos por el servidor, ordenados por `_id`. Complementa la restricción de permisos y la revisión de las operaciones ejecutadas.
- `git diff --check` incremental y acumulado, exclusiones y escaneo de patrones de secretos sin incidencias. La [CI de la PR](https://github.com/d-morera/airbnb-explorer/pull/1/checks) ejecuta unitarias sin acceso a Atlas.

## G. Criterios de aceptación

| ID | Estado | Evidencia |
|---|---|---|
| B-01 | PASS | Rama, SHA de entrada, base y ruta verificados. |
| B-02 | PASS | Regresión Python y rechazo por el validador real. |
| B-03 | PASS | Configuración y privilegios dedicados verificados antes de escribir. |
| B-04 | PASS | Colisión determinista y concurrencia real, con reintento acotado y limpieza. |
| B-05 | PASS | Referencia existente, ausente, inválida y error de red comprobados. |
| B-06 | PASS | Contrato de forma y límites coherente con Strict/Error. |
| B-07 | PASS | Duplicado idempotente documentado para el futuro servicio. |
| B-08 | PASS | Repetición real y casos de permisos, red y metadatos incompatibles cubiertos. |
| B-09 | PASS | Inventario real de cinco índices originales y nuevos de anuncios en conjunto, y dos de favoritos. |
| B-10 | PASS | Ocho experimentos con `executionStats`, antes y después. |
| B-11 | PASS | Un solo índice nuevo, seleccionado naturalmente y cuantificado. |
| B-12 | PASS | Unidad sin verificar, alcance monetario intramercado y decimal exacto. |
| B-13 | PASS | Puntuaciones, denominadores y métricas de reseñas definidos. |
| B-14 | PASS | GeoJSON, metros, UTC y alternativa visual documentados. |
| B-15 | PASS | Llavero y precedencia preservados, pool, TLS y salud verificados. |
| B-16 | PASS | Cinco documentos académicos y técnicos actualizados. |
| B-17 | PASS | Auditorías A y B conservadas y reproducibles. |
| B-18 | PASS | 60 unitarias aprobadas, incluidas las tres regresiones. |
| B-19 | PASS | 8 integraciones reales aprobadas. |
| B-20 | PASS | Cero favoritos residuales, anuncios protegidos y huella estable. |
| B-21 | PASS | Archivos rastreados y patrones sensibles comprobados. |
| B-22 | PASS | CI de pruebas unitarias, verificable para la cabecera en la PR. |
| B-23 | PASS | Diffs limpios y cambios publicados en la PR existente. |
| B-24 | PASS | Referencias, pruebas, evidencias y cambios externos documentados. |

## H. Git y cambios externos

- Worktree `/Users/danimorera/.codex/worktrees/mai-01/airbnb-explorer`. Rama `codex/mai-01`.
- SHA inicial de B `ded95e403ca50e5dc2b146e18f5841fb8e00b332`. SHA base acumulado `19659fbcde1be480439df1a4be08075295219563`.
- Commit técnico `9527347bcb3837ce53ba1910c573f30046fedf8c`. El commit que contiene este informe cierra la cabecera de B, disponible en la [PR privada #1](https://github.com/d-morera/airbnb-explorer/pull/1).
- Atlas Free. Se añadió una regla temporal /32 de un día, con autorización específica por cambio de IP. Se aplicó la corrección del validador mediante la sesión web con autorización específica y se creó el índice compuesto con el usuario dedicado.
- La auditoría B midió **94.362.191 B** de datos, **954.368 B** de índices y **109.297.664 B** de almacenamiento en `sample_airbnb`. El dato de cuota del clúster de referencia era **~233 MB ocupados y ~279 MB libres**; el índice añadió alrededor de **0,15 MB** de espacio físico. El margen del clúster se maneja como aproximación, separado de `dbStats`.

## I. Riesgos pendientes

La regla IP caduca y el acceso depende de la red. El espacio local medido al cierre fue de 2,9 GiB. Las consultas futuras deberán verificar planes con sus proyecciones y selectividades reales. La moneda y la vigencia de imágenes siguen sin confirmación. El contraste de datos originales es una garantía agregada y de permisos, no una comparación byte a byte descargada.

## J. Handoff para MAI-01-R2

Revisar el diff incremental desde `ded95e4` y el acumulado desde `19659fb` hasta la cabecera de `codex/mai-01`. Para R1, priorizar `app/favorites.py`, `tests/atlas_support.py` y `tests/test_atlas.py`. Contrastar el validador y el índice reales con las evidencias. Verificar el guard de escritura, el filtro de limpieza, el soporte Unicode, las métricas de los planes y la consistencia de la política monetaria.

## K. Preparación para MAI-02

Usar `require_listing` antes de guardar, mantener las notas del favorito existente al resolver duplicidad, serializar precios con `decimal_text` y respetar país y mercado para filtros y orden monetario. Proyectar campos según la operación y utilizar los contratos de puntuaciones, reseñas, imágenes, geografía y fechas. La implementación del motor y la revisión independiente quedan pendientes de sus respectivos encargos.
