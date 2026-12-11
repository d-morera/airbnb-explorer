# Consultas y operaciones comprobables

Las consultas de negocio de MAI-02 alimentan las cuatro secciones previstas. Se ejecutan sobre `sample_airbnb` desde servicios Python sin dependencias de HTML. Los ejemplos se verificaron en Atlas sobre la muestra histórica de 2019. El precio conserva su valor Decimal128 y su unidad histórica sigue sin verificar. La interfaz identifica la muestra histórica y el ámbito de los importes.

## Q-01 · Búsqueda multicampo y paginación

**Interacción.** El usuario combina criterios para localizar alojamientos y abre las páginas de resultados. La colección es `listingsAndReviews`. `ListingFilters` admite texto literal, país ISO de la fuente, mercado, tipo de propiedad y habitación, mínimos de capacidad, dormitorios, camas y baños, rango de precio, puntuación mínima, servicios y fecha mínima de una reseña embebida.

```python
query = {
    "address.country_code": "ES",
    "address.market": "Barcelona",
    "accommodates": {"$gte": 2},
    "price": {"$gte": Decimal128("50"), "$lte": Decimal128("150")},
    "amenities": {"$all": ["Wifi", "Kitchen"]},
}
total = collection.count_documents(query)
cards = collection.find(query, CARD_FIELDS).sort(
    [("price", 1), ("_id", 1)]
).skip(0).limit(12)
```

El AND implícito exige todos los predicados. `$all` requiere todos los servicios. El texto se escapa como literal y se busca con `$or` sobre nombre y descripción, sin distinguir mayúsculas. `$elemMatch` sobre `reviews` prueba si existe una reseña almacenada con fecha mayor o igual al umbral UTC. BSON guarda milisegundos. Por ejemplo, el límite UTC `12:00:00.001001` se convierte en `12:00:00.002` para excluir la reseña de `12:00:00.001`. Un límite exacto como `12:00:00.001` se conserva. `$gte` sobre la puntuación numérica excluye las ausencias. Los recuentos se calculan antes de paginar. Las opciones de orden son ID, precio ascendente o descendente, puntuación y recuento declarado de reseñas. `_id` desempata todos los órdenes. El orden por importe histórico admite una búsqueda global, un país o un mercado seleccionado. MongoDB ordena por `price` y `_id` en la misma dirección antes de paginar. El índice compuesto puede proporcionar ese orden cuando el país y el mercado forman el prefijo de igualdad. Fuera de ese ámbito, la interfaz advierte que los importes pueden corresponder a distintas unidades monetarias. Los rangos monetarios siguen requiriendo país y mercado. Las tarjetas proyectan solo identidad, foto principal, ubicación, características básicas, precio y métricas de reseñas. La paginación empieza en 1. Flask usa 12 filas por página y el motor admite tamaños de hasta 100.

**Resultado e índice.** El ejemplo devolvió **275** coincidencias y 12 tarjetas en la primera página de Flask. Sin filtros hay **5.555** alojamientos. El rango ordenado reutiliza `country_market_price_listing_id`. El filtro por servicios se verifica al leer el documento. La ordenación por puntuación descendente deja las ausencias al final en la muestra.

El explorador oculta por defecto las tarjetas cuya fotografía no carga, agotadas las alternativas disponibles. La foto ayuda a evaluar el espacio y el estado del alojamiento antes de elegirlo. El control **Mostrar alojamientos sin foto** vuelve a mostrar esas tarjetas con un marcador neutral. La preferencia se conserva en la pestaña. La comprobación ocurre en el navegador al cargar cada foto y afecta a la página abierta, por lo que puede haber menos tarjetas visibles que el tamaño de página. El total sigue siendo el de coincidencias de MongoDB. Los registros, las fichas, los favoritos y los agregados se conservan.

## Q-02 · Opciones disponibles

**Interacción.** El usuario abre los filtros. `distinct` en `listingsAndReviews` recupera los códigos de país, mercados de `address.market`, tipos de propiedad y habitación y servicios. Para el selector dependiente se llama a `distinct("address.market", {"address.country_code": "ES"})`. `distinct` expande los servicios del array. Se omiten entradas vacías y se ordenan las etiquetas.

**Resultado e índice.** Atlas devolvió 9 países, 36 tipos de propiedad, 3 tipos de habitación y 185 servicios. Para ES devolvió Barcelona como mercado seleccionable. Hay anuncios con mercado vacío y siguen incluidos en el análisis de cobertura. El prefijo de país del índice compuesto está disponible para acotar mercados. Las listas generales se derivan de la colección, sin añadir índices exclusivos.

## Q-03 · Proximidad geográfica

**Interacción.** El usuario indica un centro desde un lugar o un alojamiento de referencia. Se pasan longitud, latitud, radio en km, límite opcional hasta 100 y los filtros de Q-01. La colección es `listingsAndReviews`.

```javascript
[
  { $geoNear: {
      near: { type: "Point", coordinates: [2.17, 41.39] },
      key: "address.location", spherical: true, maxDistance: 3000,
      distanceField: "distance_m",
      query: { "address.country_code": "ES", "address.market": "Barcelona" }
  }},
  { $sort: { distance_m: 1, _id: 1 } },
  { $limit: 5 },
  { $project: { _id: 1, name: 1, "address.location": 1, distance_m: 1 } }
]
```

`$geoNear` usa `address.location_2dsphere` y calcula la distancia sobre el GeoJSON existente. Convierte el radio de kilómetros a metros. Ordenar por distancia e ID estabiliza los empates. Con el centro de Barcelona y radio de 3 km, las cinco distancias redondeadas fueron **78, 88, 112, 259 y 262 m**. La consulta limita su respuesta al máximo de tarjetas solicitado. [Referencia de `$geoNear`](https://www.mongodb.com/docs/manual/reference/operator/aggregation/geonear/)

## Q-04 · Detalle del alojamiento

**Interacción.** Al abrir una tarjeta, `get_listing` toma el ID string exacto y una página de reseñas con un máximo de 50 entradas. La agregación empieza con `{$match: {_id: listing_id}}`. `$project` conserva la descripción, los campos relevantes del anfitrión, el GeoJSON, los servicios y las puntuaciones. `$isArray` y `$size` calculan el recuento embebido, y `$slice` seguido de `$map` devuelve solo las fechas y comentarios de la página en el orden de almacenamiento. `number_of_reviews` permanece como recuento declarado. El servicio valida las fotos HTTPS y consulta `favorites.find_one({"listing_id": listing_id}, {"_id": 1})` para devolver `is_favorite`.

**Resultado e índice.** La prueba recuperó una reseña de la segunda página de un alojamiento con al menos dos reseñas almacenadas. La página fuera de rango quedó vacía y un ID ausente devolvió `None`. El detalle examinó un documento por `_id_` y el estado de favorito usa `listing_id_unique`.

## Q-05 · Indicadores, distribuciones y comparativas

**Interacción.** El panel consulta `listingsAndReviews` mediante `analyze_market`. Reutiliza los filtros de Q-01. El pipeline ejecuta `$match` y `$project` antes de `$facet` para que todas las métricas partan de la misma selección.

| Rama | Consulta representativa | Objetivo y resultado observado |
|---|---|---|
| Indicadores | `$group` con `$sum: 1`, `$avg` de capacidad y media de puntuación numérica | 5.555 anuncios, capacidad media 3,51 y puntuación media 93,10/100 sobre 4.081 valorados. La media usa el recuento de alojamientos valorados como denominador. |
| Países, mercados y tipos | `$group` sobre el campo o sobre el par país–mercado, seguido de `$sort` | 22 pares de país y mercado, incluidas las etiquetas vacías de origen. Se conserva el país en la clave para distinguir mercados homónimos. |
| Servicios | `$unwind`, `$group` por alojamiento y servicio y segundo `$group` por servicio, con `$sort` y `$limit: 15` | Wifi aparece en 5.303 anuncios, Essentials en 5.048 y Kitchen en 4.951. El primer grupo evita contar un servicio duplicado dentro de un mismo alojamiento. |
| Puntuación | `$bucket` tras seleccionar valores numéricos | Intervalos `[0,60)`, `[60,80)`, `[80,90)` y `[90,101)`. Los 4.081 valores quedaron distribuidos. Las ausencias se deducen del total y el recuento valorado. |
| Comparación por mercado | `$group` por país y mercado con las mismas medias y recuentos | Barcelona registró capacidad media 3,47 y puntuación 90,91/100 entre 474 de sus 632 anuncios. |
| Precio histórico | `$avg`, `$min` y `$max`, `$bucket` por tramos y `$group` por tipo de propiedad | En ES y Barcelona, media aproximada 100,95, mínimo 10,00, máximo 3.000,00 y 18 grupos de propiedad. No se asigna moneda. |

Para reproducir el grupo de indicadores, la rama de `$facet` contiene esta forma:

```javascript
{ $group: {
  _id: null,
  count: { $sum: 1 },
  average_capacity: { $avg: "$accommodates" },
  average_rating: { $avg: { $cond: [
    { $isNumber: "$review_scores.review_scores_rating" },
    "$review_scores.review_scores_rating", null
  ] }},
  rated_count: { $sum: { $cond: [
    { $isNumber: "$review_scores.review_scores_rating" }, 1, 0
  ] }}
}}
```

Los tramos de precio utilizan los límites Decimal128 0, 50, 100, 200 y 500. Los valores fuera de esos intervalos van a `outside`, que en Barcelona contiene 17 anuncios a partir de 500. Los buckets solo incluyen tramos con resultados. Las ramas monetarias se habilitan con una igualdad de país y de mercado. MongoDB realiza el cálculo y Python recibe solo agregados. El índice compuesto puede acotar el `$match` por país y mercado. Sin filtros se necesita recorrer la muestra. [Referencia de `$facet`](https://www.mongodb.com/docs/manual/reference/operator/aggregation/facet/)

## Q-06 · Mis alojamientos

**Interacción.** El usuario guarda un anuncio, consulta sus favoritos, edita anotaciones y elimina referencias. Las operaciones de escritura se ejecutan en `favorites`. El identificador de entrada es el `listing_id` string.

| Operación | Consulta representativa y justificación |
|---|---|
| Guardar | `find_one({"_id": listing_id}, {"_id": 1})` comprueba la referencia. `insert_one` crea la anotación y fechas iniciales. Ante colisión del índice único de `listing_id` se devuelve el documento existente con sus notas y fechas originales. |
| Consultar uno | `find_one({"listing_id": listing_id})` permite recuperar la anotación desde el detalle. |
| Listar | Se ordenan los favoritos por fecha de alta e ID y se pagina antes de `$lookup` por `listing_id → _id`. El join proyecta las mismas tarjetas que Q-01 y evita una consulta por favorito. Una referencia huérfana conserva la anotación con `listing: None`. |
| Editar | `find_one_and_update({"listing_id": listing_id}, {"$set": {"notes": ...}, "$max": {"updated_at": ...}})` devuelve la fila actualizada en una operación atómica. Se valida y recorta el texto conforme al máximo de 1.000 caracteres. |
| Eliminar | `delete_one({"listing_id": listing_id})` devuelve si se eliminó una referencia. |

**Resultado e índices.** La integración creó un favorito temporal, comprobó que el segundo guardado devolvía el mismo registro, leyó la tarjeta unida, editó las notas y eliminó el favorito. El índice `listing_id_unique` resolvió la consulta puntual. `_id_` resuelve la referencia del anuncio en el join. [Referencia de `$lookup`](https://www.mongodb.com/docs/manual/reference/operator/aggregation/lookup/)

Los pipelines y proyecciones completos están en [listings.py](../app/listings.py), [market.py](../app/market.py) y [saved_listings.py](../app/saved_listings.py).

## Planes de las consultas funcionales

Ejecuta `.venv/bin/python -m scripts.explain_queries` con las credenciales privadas ya configuradas. El script usa `executionStats` sin `hint` y solo emite estadísticas y nombres de índices. Las cifras son una ejecución de Atlas. El plan de filas tiene límite 25 y `search_listings` hace aparte el recuento total. El favorito se midió tanto sobre una colección vacía como sobre el registro temporal de la integración.

| Consulta | Plan observado | Documentos / claves / resultados | Tiempo del cursor |
|---|---|---:|---:|
| Q-01 multicampo, ES, Barcelona, capacidad y dos servicios | `_id_`, `FETCH`, proyección | 324 / 324 / 25 | 3 ms |
| Q-01 capacidad y rango de precio, mismos parámetros de EXP-03 | `country_market_price_listing_id`, `FETCH`, proyección | 28 / 28 / 25 | 2 ms |
| Q-03 centro y radio de 15 km de EXP-06 | `GEO_NEAR_2DSPHERE`, `$sort`, `$project` | 633 / 744 / 25 | 8 ms |
| Q-04 detalle | `IDHACK` por `_id` y `PROJECTION_DEFAULT` | 1 / 1 / 1 | 0 ms |
| Q-06 favorito por referencia | `listing_id_unique` | 0 / 0 / 0 en vacío y 1 documento leído con el favorito temporal | 0 ms en vacío |

La proyección completa de la tarjeta implica `FETCH` incluso en una consulta de precios que antes podía quedar cubierta con ID e importe (EXP-05). En EXP-03 ya era necesario por capacidad y el volumen examinado se conservó. En proximidad se sigue usando `2dsphere` y se examinan más candidatos que los 214 documentos de EXP-06 al aplicar el desempate estable por distancia e ID. El plan multicampo usa el orden de ID y verifica los filtros sobre los documentos. Las cifras y el tamaño de la muestra justifican reutilizar los índices existentes.

## Trazabilidad de la interfaz

| Acción en la interfaz | Función Python | MongoDB y resultado mostrado |
|---|---|---|
| Explorador → Buscar alojamientos y Siguiente | `search_listings` | Q-01 combina predicados, proyecta las tarjetas y devuelve total y página. El enlace conserva todos los valores de servicios y el orden. |
| Explorador o Análisis de mercado → Cambiar país | `filter_options` | Q-02 usa `distinct` para rellenar mercados a través de `GET /opciones/mercados`. |
| Explorador → Buscar cerca, o ficha → Explorar cerca | `nearby_listings` | Q-03 usa `$geoNear`. Las tarjetas muestran metros al punto elegido, hasta 24 resultados. |
| Explorador → Abrir ficha y avanzar reseñas | `get_listing` | Q-04 accede por ID y pagina las reseñas embebidas con `$slice`. La interfaz muestra por separado los recuentos declarado y almacenado. |
| Análisis de mercado → Aplicar filtros | `analyze_market` | Q-05 usa `$facet`. Los agregados se muestran como indicadores, gráficos y tablas. |
| Explorador o ficha → Guardar; Mis alojamientos → Ver, editar o retirar | `save_favorite`, `list_favorites`, `update_favorite`, `delete_favorite` | Q-06 verifica la referencia, usa el índice único para altas y hace `$lookup` antes de mostrar la tarjeta. Los formularios de escritura requieren POST y token de sesión. |

Los filtros activos del explorador conservan las etiquetas de origen. Se pueden retirar de uno en uno. Los importes visibles se formatean con hasta dos decimales en español, con € como símbolo de presentación y una aclaración sobre la moneda de origen. Las tablas permiten desplegar la cadena Decimal128 exacta. Los gráficos usan valores numéricos aproximados y sus tablas mantienen los denominadores de las puntuaciones por mercado.

Para la defensa, los escenarios 1 a 6 se pueden mostrar en estas pantallas. Usa los parámetros de las filas de demostración. En el escenario 3, abre una ficha que indique reseñas almacenadas. En el escenario 6, guarda un alojamiento, anota, recarga y elimina el registro de demostración. Tras el borrado, una página de favoritos que haya dejado de existir redirige a la última válida. Si la lista queda vacía, se muestra la página 1. El escenario 7 usa `scripts.explain_queries` para emplear la misma proyección que la aplicación y mostrar documentos y claves examinados.

### Orden por importe sin un mercado único

MAI-UX-02 midió la primera página de 12 tarjetas con la proyección de la interfaz y sin forzar índices. Los tiempos de una ejecución son del servidor y no incluyen la red.

| Consulta | Plan | Documentos / claves / resultados | Tiempo |
|---|---|---:|---:|
| Global ascendente | `COLLSCAN → SORT` | 5.555 / 0 / 12 | 11 ms |
| España, descendente | `IXSCAN → SORT → FETCH` · `country_market_price_listing_id` | 12 / 633 / 12 | 2 ms |

El país permite acotar el prefijo del índice, pero los valores quedan agrupados por mercado dentro de él. Por eso MongoDB todavía ejecuta `SORT` para ordenar varios mercados. Las mediciones no justificaron crear otro índice para esta muestra.

## Demostración sobre Atlas

Configura el entorno según el [README](../README.md). En los ejemplos, `db` es `mongo.database` dentro de `with Mongo(MongoSettings.from_env()) as mongo`. Importa `ListingFilters` y los servicios desde sus módulos. Los resultados corresponden a la muestra histórica de 2019.

| Escenario | Cómo reproducirlo | Qué demuestra y qué observar |
|---|---|---|
| 1 · Explorador multicampo | `search_listings(db, ListingFilters(country="ES", market="Barcelona", min_capacity=2, min_price="50", max_price="150", amenities=("Wifi", "Kitchen")), sort="price_asc", page_size=10)`. Repite con `page=2`. | `$all` exige ambos servicios y los comparadores combinan capacidad e importes Decimal128. Total de 275. Las páginas mantienen el orden por importe e ID. |
| 2 · Proximidad | `nearby_listings(db, 2.17, 41.39, 3, ListingFilters(country="ES", market="Barcelona"), limit=5)`. | `$geoNear` usa el índice 2dsphere con longitud primero y radio de 3.000 m. Las cinco distancias redondeadas son 78, 88, 112, 259 y 262 m. |
| 3 · Documento y reseñas embebidas | Obtén un ID con `db["listingsAndReviews"].find_one({"reviews.1": {"$exists": True}}, {"_id": 1})`. Llama a `get_listing(db, listing_id, review_page=2, review_page_size=1)`. | El acceso por ID proyecta la ficha. `$size` cuenta las reseñas almacenadas y `$slice` trae una para la segunda página. Compara el recuento almacenado con el declarado. |
| 4 · Indicadores de mercado | Ejecuta `analyze_market(db)` y luego `analyze_market(db, ListingFilters(country="ES", market="Barcelona"))`. | `$facet` y `$group` producen los indicadores en el servidor. Total global de 5.555 y 4.081 valorados. En Barcelona son 632 y 474, con media histórica de precio 100,95 en unidad sin verificar. |
| 5 · Popularidad de servicios | Inspecciona `analyze_market(db)["amenities"][:3]`. | `$unwind` expande los arrays, `$group` cuenta una vez por alojamiento y `$sort` ordena por frecuencia. Wifi 5.303, Essentials 5.048 y Kitchen 4.951. |
| 6 · Favoritos | Ejecuta `AIRBNB_TEST_ATLAS=1 .venv/bin/python -m pytest -m atlas -k test_saved_listings_service`. | El servicio inserta, recupera, actualiza y elimina un favorito temporal. La segunda alta conserva los datos y `$lookup` adjunta la tarjeta. La prueba acota edición y borrado a su propio documento y limpia sus registros. |
| 7 · Índice de precio | Ejecuta `.venv/bin/python -m scripts.explain_queries` y compara `price_cards` con `multi_field`. | En `price_cards`, las dos igualdades acotan el prefijo del índice compuesto y el rango recorre el resto en orden. Se observaron 28 documentos examinados para 25 tarjetas. `multi_field` usa otro filtro y orden. Sirve para contrastar planes, sin presentarlo como una comparación controlada de tiempos. |

## Consultas técnicas de MAI-01

| ID | Funcionalidad y objetivo | Colección y parámetros | Operación y resultado | Índices y evidencia |
|---|---|---|---|---|
| AUD-01 | Inventario y cobertura de campos | `listingsAndReviews`, rutas de `FIELDS` | `count_documents`, `$type`, `$objectToArray`, `$unwind`, `$group`. Devuelve recuentos por tipo y señales de vacío o cero. | Auditoría completa. El escaneo es deliberado y no requiere índices nuevos. |
| AUD-02 | Compatibilidad del modelo y calidad | Misma colección, umbrales de tamaño y listas de tipos | `$bsonSize`, `$bucket`, `$min`, `$max`, `$regexMatch`, `$isArray`, `$isNumber`. Devuelve distribución, rangos, esquemas URL y validez geográfica. | [Evidencia agregada](evidence/atlas-audit.json). |
| AUD-03 | Comparabilidad de precios y temporalidad | Misma colección, país y mercado | `$group` por país y mercado con rangos numéricos originales y cobertura. Los extremos de fecha se calculan sobre BSON date. | Resultados técnicos para decidir comparabilidad. |
| INIT-01 | Preparar recursos propios | `favorites`, `listing_id` | `listCollections`, creación con validador si procede, `listIndexes` y `createIndex` único. | `listing_id_unique`, prueba de idempotencia de integración. |
| INIT-02 | Verificar procedencia mínima y estado | `listingsAndReviews`, proyección del identificador | `find_one`, proyección `_id`, e inventario de índices. | Índice `_id_`. Validación reproducible del tipo en la auditoría. |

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
