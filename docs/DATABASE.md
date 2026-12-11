# Base de datos documental

## Origen, importación e infraestructura

MongoDB distribuye `sample_airbnb` como muestra de anuncios y reseñas procedentes de Inside Airbnb. El 9 de diciembre de 2026 se comprobó que esta base todavía no existía en `ClusterTestAPWI`. Desde **Load Sample Dataset** se eligió exclusivamente `sample_airbnb`. Se verificó la carga con PyMongo y, con el perfil dedicado, la visibilidad de `listingsAndReviews` y `favorites` en Compass. [Dataset oficial](https://www.mongodb.com/docs/manual/sample-data/sample-airbnb/) · [Carga selectiva en Atlas](https://www.mongodb.com/docs/atlas/import/load-sample-data/)

El clúster opera en Atlas Free (M0), MongoDB 8.0.40, en AWS París. El gráfico **Logical Size** pasó de aproximadamente 143 a 233 MB, con alrededor de 279 MB de margen sobre 512 MB. Son lecturas aproximadas del gráfico, que incorpora datos e índices. El tamaño lógico y el espacio en disco de una colección son métricas distintas. [Cuotas de Atlas Free](https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/) · [Métrica Logical Size](https://www.mongodb.com/docs/atlas/reference/alert-conditions/)

En MAI-01-A, las cifras exactas de `dbStats` para `sample_airbnb` son **94.362.191 bytes** de datos, **737.280 bytes** de índices y **57.626.624 bytes** de almacenamiento. Para `listingsAndReviews`, `collStats` registró 94.362.191 bytes de datos, 729.088 de índices y 57.622.528 de almacenamiento. La base contiene las dos colecciones del proyecto.

## Auditoría reproducible

Los resultados proceden de una auditoría de la **colección completa**, con 5.555 documentos y 42 campos raíz observados. Las agregaciones se ejecutan en Atlas. La salida contiene estadísticas y metadatos de índices, sin documentos ni valores identificativos de anfitriones o revisores. El recuento y las estadísticas se tomaron después de ejecutar y limpiar las pruebas de escritura en favoritos. [Evidencia JSON en Extended JSON](evidence/atlas-audit.json)

| Área | Observación | Consecuencia |
|---|---|---|
| Identidad | 5.555 `_id` BSON string sin espacios y únicos por el índice `_id_`. | Mantener el identificador original como cadena exacta. |
| Tamaño | 1.879–241.578 bytes por documento, media 16.987. Hay 1.170 por debajo de 4 KiB y 30 de 128 KiB o más. | Proyectar campos para listados. Leer los arrays grandes solo donde se necesiten. |
| Texto | 8 nombres, 258 resúmenes y 95 descripciones contienen cadena vacía. | Dar tratamiento explícito a los vacíos en la ficha. |
| Capacidad y habitaciones | Capacidad 1–16. Faltan 5 dormitorios, 13 camas y 10 baños. Hay 496 dormitorios con cero, 29 camas con cero y 14 baños con cero. Se observan 20 dormitorios y 25 camas como extremos. | Distinguir ausente y cero y revisar extremos en filtros o análisis. |
| Precio | Los 5.555 valores son BSON Decimal128, entre 9,00 y 48.842,00. No se halló un campo explícito de moneda en las rutas verificadas. | Conservar el decimal y la unidad sin confirmar. El orden numérico global es exploratorio y advierte que puede mezclar unidades. Los filtros y agregados monetarios se limitan a un país y mercado. |
| Localización | Nueve etiquetas de país o territorio y 22 combinaciones país–mercado, con seis documentos de mercado vacío. | Conservar etiquetas y tratar explícitamente el mercado vacío. |
| GeoJSON | Los 5.555 documentos tienen un `Point` con dos coordenadas numéricas válidas. Longitud de −159,67869 a 151,33898 y latitud de −34,08829 a 45,66563. | Usar longitud seguida de latitud. El índice `2dsphere` existente sirve para la futura evaluación de proximidad. |
| Arrays | Los 5.555 arrays de servicios son no vacíos y contienen cadenas. Las reseñas son arrays de documentos, con 1.632 arrays vacíos. El tamaño del array difiere del recuento declarado en 244 casos. | Diferenciar el recuento declarado de los elementos que la ficha puede mostrar. |
| Anfitrión y disponibilidad | Los 5.555 documentos incluyen `host` y `availability` como objetos. La disponibilidad histórica de 365 días tiene 1.193 ceros. | Proyectar solo lo necesario sobre el anfitrión y etiquetar la disponibilidad como histórica. |
| Imágenes | 5.555 `picture_url` con prefijo HTTPS. Los otros tres campos de imagen comprobados son cadenas vacías en toda la colección. | Usar imagen alternativa si falta una URL válida o falla su carga. No se probó la vigencia de las URL en red. |
| Valoraciones y fechas | Faltan 1.474 puntuaciones y 1.388 pares de fechas de primera/última reseña. El campo de puntuación observado va de 20 a 100. Las capturas son de febrero a marzo de 2019 y las primeras reseñas observadas empiezan en octubre de 2009. | Mostrar la ausencia como tal y fijar el contexto temporal. |

Un campo con cobertura completa es obligatorio de facto en esta muestra. MongoDB conserva el esquema nativo flexible y los tipos observados. En las evidencias, `missing`, `null`, cadena vacía, array vacío y cero se cuentan de forma distinta. El precio extremo y la diferencia entre número de reseñas y array merecen revisión antes de interpretar indicadores. País o territorio no confirma la moneda. Para análisis preliminar, agrupa precios por mercado y muestra la unidad no confirmada. Conserva `Decimal128` o `Decimal` hasta la serialización.

## Modelo documental

```mermaid
erDiagram
  LISTINGS_AND_REVIEWS ||--o| FAVORITES : "referencia por listing_id"
  LISTINGS_AND_REVIEWS {
    string id PK
    decimal price
    object address
    object host
    object availability
    array amenities
    array reviews
  }
  FAVORITES {
    objectId id PK
    string listing_id UK
    string notes
    date created_at
    date updated_at
  }
```

`listingsAndReviews` es la fuente de verdad. Escalares como `room_type` y `accommodates` apoyan filtros. `address` reúne ubicación y punto GeoJSON. `host`, `images`, `review_scores` y `availability` son documentos embebidos. `amenities` contiene cadenas y `reviews` documentos de reseña. El modelo embebido favorece el detalle en una lectura y conserva el conjunto importado. El coste es la variación de cobertura y tamaño; las proyecciones y el acceso dirigido a arrays lo limitan.

Separar anfitriones y reseñas en colecciones implicaría definir identidades, duplicar o migrar datos y añadir joins o escrituras de mantenimiento. El alcance actual usa anuncios como agregado y aprovecha las estructuras de origen. Se conserva el modelo nativo sin copias completas.

Ejemplo de fragmento de anuncio con datos sintéticos:

```json
{
  "_id": "90000000",
  "room_type": "Private room",
  "price": { "$numberDecimal": "45.00" },
  "address": {
    "market": "Ciudad de ejemplo",
    "location": { "type": "Point", "coordinates": [-3.7, 40.4] }
  },
  "amenities": ["Wifi"],
  "reviews": [{"date": {"$date": "2019-02-01T10:00:00Z"}}]
}
```

`favorites` es monousuario. El contrato exige `_id` ObjectId, `listing_id` string no vacía y sin espacios, `notes` string de hasta 1.000 caracteres y `created_at` y `updated_at` BSON date. El constructor entrega texto recortado, anotación vacía por defecto y fechas iniciales UTC iguales. El driver genera `_id` cuando se omite. Al actualizar, la capa de servicio conserva `created_at` y actualiza `updated_at` en UTC.

El validador MongoDB estricto rechaza tipos y campos incompatibles. El índice único establece un favorito por alojamiento. MongoDB no mantiene una clave foránea. La primitiva `require_listing` comprueba la referencia consultando únicamente `_id`. Distingue referencia inexistente de fallo de MongoDB. La capa de servicio aplica esta comprobación antes de la inserción. Al leer un favorito huérfano debe conservar sus notas y mostrar el alojamiento como no disponible para que el usuario decida si elimina su favorito.

Ejemplo sintético de documento propio:

```json
{
  "_id": { "$oid": "659000000000000000000001" },
  "listing_id": "90000000",
  "notes": "Ejemplo sintético",
  "created_at": { "$date": "2026-12-09T10:00:00Z" },
  "updated_at": { "$date": "2026-12-09T10:00:00Z" }
}
```

## Índices y permisos

| Colección | Índice observado o creado | Uso |
|---|---|---|
| `listingsAndReviews` | `_id_` existente | Identidad única y detalle. |
| `listingsAndReviews` | `name_1` existente | Candidato para orden o rangos sobre nombre. Evaluar colación y patrón de búsqueda antes de usarlo. |
| `listingsAndReviews` | `property_type_1_room_type_1_beds_1` existente | Evaluar predicados de igualdad por prefijo y orden o rango posterior. |
| `listingsAndReviews` | `address.location_2dsphere` existente | Compatible con puntos GeoJSON y previsto para proximidad. |
| `listingsAndReviews` | `country_market_price_listing_id` creado en MAI-01-B | Igualdad por país y mercado, precio y desempate por `_id`. |
| `favorites` | `_id_` automático y `listing_id_unique` creado | Identidad propia, referencias únicas y consulta por alojamiento. |

En iteraciones posteriores, medir con `explain` el uso de índices simples y compuestos orientados al filtro y orden real. Evaluar un multikey sobre `amenities` para el filtro por servicios y combinarlo solo si las consultas, cardinalidades y orden lo justifican. Conservar el índice geoespacial existente. MAI-01-A conservó el inventario inicial. MAI-01-B añadió un solo índice compuesto, con un tamaño físico observado de 151.552 bytes. El planificador lo eligió sin `hint` para el filtro y el orden monetario por mercado. El filtro por servicios quedó en escaneo acotado y no justificó un multikey dedicado. [Experimentos y tablas](QUERIES.md)

La credencial dedicada usa `airbnbExplorer`, acotado a `sample_airbnb`. La lectura y la gestión autorizada de índices se aplican a `listingsAndReviews`. La escritura se limita a `favorites`. La importación administrativa se realizó desde la sesión web de Atlas y la inicialización, auditoría y pruebas con el usuario dedicado.

## Reproducción

Después de la carga oficial única, ejecuta `.venv/bin/python -m scripts.init_db` dos veces. El comando prepara solo `favorites`, verifica validador, nivel estricto e índice y detiene la ejecución ante metadatos incompatibles. No repara de forma implícita un recurso preexistente. Ejecuta `.venv/bin/python -m scripts.audit_db` para obtener los agregados sin descargar documentos. Las comprobaciones de escritura utilizan `AIRBNB_TEST_ATLAS=1 .venv/bin/python -m pytest -m atlas` y retiran solo sus propios registros.

## Contratos de datos para MAI-02 y MAI-03

| Área | Contrato |
|---|---|
| Precio | Conservar `Decimal128` o `Decimal` exactos y serializar como cadena con `decimal_text`. El valor histórico se muestra con unidad no verificada y hasta dos decimales en formato español. El símbolo € es de presentación. La moneda original sigue sin verificar y los importes conservan el valor de origen. Los importes de las tablas permiten desplegar el valor exacto. Las estadísticas monetarias y filtros de precio se restringen a un país y mercado. La ordenación numérica por importe admite todos los ámbitos, con advertencia de unidades potencialmente distintas fuera de un país y mercado concretos. Un mercado único tampoco prueba que todas las unidades sean comparables. Los cruces entre mercados pueden usar capacidad, tipo, cobertura, número de anuncios u otras medidas no monetarias. |
| Precio atípico | Se conserva el máximo de 48.842,00 y el resto de valores originales. Cualquier recorte o exclusión analítica futura deberá ser explícito y comunicar el umbral y cuántos anuncios se excluyen. |
| Puntuación | Usar `review_scores.review_scores_rating`, observado como entero entre 20 y 100. Hay 4.081 valores y 1.474 ausencias. Un campo ausente o nulo se muestra como sin valoración y queda fuera de media y percentiles. Un cero explícito es un dato distinto y se informa como valor o anomalía según el rango verificado. Las estadísticas muestran tanto el total filtrado como el número de valores válidos incluidos. |
| Reseñas | `number_of_reviews` mide el recuento declarado por la fuente. `size(reviews)` mide los documentos disponibles para ficha o análisis del material embebido. Difieren en 244 casos. La popularidad declarada usa la primera métrica y la cobertura del contenido la segunda. |
| GeoJSON | `address.location` es un `Point` con dos coordenadas numéricas en orden [longitud, latitud]. Rangos [−180, 180] y [−90, 90]. Atlas usa metros para el límite y la distancia de `$geoNear` con GeoJSON. Adaptar el orden si la librería de mapas usa [latitud, longitud]. Se conserva el índice `2dsphere`. |
| Imagen | Aceptar una URL absoluta HTTPS con host en `images.picture_url`. Si falta, está vacía, es inválida o el navegador informa error de carga, usar una imagen alternativa local de la interfaz. Los otros campos observados están vacíos. La muestra histórica no garantiza disponibilidad ni contenido de URL. |
| Fechas | Mantener BSON date con UTC y representar en ISO 8601 con zona horaria. `last_scraped` y `calendar_last_scraped` corresponden a febrero y marzo de 2019. `first_review` y `last_review` son opcionales. Los campos de disponibilidad representan la captura histórica. Las escrituras propias conservan `created_at` y actualizan `updated_at` en UTC. |

La actualización explícita del validador en MAI-01-B reemplazó el anclaje final permisivo de `listing_id` por una coincidencia completa con PCRE2 Unicode. Python rechaza cualquier espacio sin normalizar la referencia. Atlas conservó las opciones Strict/Error. El rol de aplicación se mantuvo limitado y el cambio web autorizado no necesitó modificar privilegios ni recrear la colección. El guardado idempotente y la limitación referencial ante cambios externos se detallan en [ARCHITECTURE.md](ARCHITECTURE.md).

La [auditoría de MAI-01-B](evidence/atlas-audit-b.json) conserva el inventario actualizado en un archivo separado de la evidencia de MAI-01-A. La verificación adicional comparó, antes y después, SHA-256 de la secuencia de hashes BSON de 64 bits calculados por MongoDB y ordenados por `_id`. Coincidieron los 5.555 resultados y la huella. Es una comprobación agregada de estabilidad. La protección principal es la ausencia de acciones de escritura de documentos en esa colección para el usuario dedicado.

## Limitaciones técnicas aceptadas de MAI-01-R4

Project Architect y el usuario aceptaron dos hallazgos P2 como limitaciones del ejercicio en `e70345c81c2ccbf6b81cbfeae8c1150e8227af2a`.

- El tratamiento de errores excepcionales de SASLprep del driver queda fuera de las garantías de sanitización verificadas para los errores habituales de Atlas.
- La inicialización comprueba el validador y la unicidad de `favorites`. Su detección de incompatibilidades no cubre todas las políticas TTL ni las colecciones limitadas. El entorno aprobado usa una colección ordinaria sin caducidad automática de favoritos.
