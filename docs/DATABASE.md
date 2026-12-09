# Base de datos documental

## Origen, importación e infraestructura

MongoDB distribuye `sample_airbnb` como muestra de anuncios y reseñas procedentes de Inside Airbnb. El 9 de diciembre de 2026 se comprobó que esta base todavía no existía en `ClusterTestAPWI`. Desde **Load Sample Dataset** se eligió exclusivamente `sample_airbnb`. Se verificó la carga con PyMongo y, con el perfil dedicado, la visibilidad de `listingsAndReviews` y `favorites` en Compass. [Dataset oficial](https://www.mongodb.com/docs/manual/sample-data/sample-airbnb/) · [Carga selectiva en Atlas](https://www.mongodb.com/docs/atlas/import/load-sample-data/)

El clúster opera en Atlas Free (M0), MongoDB 8.0.40, en AWS París. El gráfico **Logical Size** pasó de aproximadamente 143 a 233 MB, con alrededor de 279 MB de margen sobre 512 MB. Son lecturas aproximadas del gráfico, que incorpora datos e índices. El tamaño lógico y el espacio en disco de una colección son métricas distintas. [Cuotas de Atlas Free](https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/) · [Métrica Logical Size](https://www.mongodb.com/docs/atlas/reference/alert-conditions/)

Las cifras exactas de `dbStats` para `sample_airbnb` son **94.362.191 bytes** de datos, **737.280 bytes** de índices y **57.626.624 bytes** de almacenamiento. Para `listingsAndReviews`, `collStats` registró 94.362.191 bytes de datos, 729.088 de índices y 57.622.528 de almacenamiento. La base contiene las dos colecciones del proyecto.

## Auditoría reproducible

Los resultados proceden de una auditoría de la **colección completa**, con 5.555 documentos y 42 campos raíz observados. Las agregaciones se ejecutan en Atlas. La salida contiene estadísticas y metadatos de índices, sin documentos ni valores identificativos de anfitriones o revisores. El recuento y las estadísticas se tomaron después de ejecutar y limpiar las pruebas de escritura en favoritos. [Evidencia JSON en Extended JSON](evidence/atlas-audit.json)

| Área | Observación | Consecuencia |
|---|---|---|
| Identidad | 5.555 `_id` BSON string sin espacios y únicos por el índice `_id_`. | Mantener el identificador original como cadena exacta. |
| Tamaño | 1.879–241.578 bytes por documento, media 16.987. Hay 1.170 por debajo de 4 KiB y 30 de 128 KiB o más. | Proyectar campos para listados. Leer los arrays grandes solo donde se necesiten. |
| Texto | 8 nombres, 258 resúmenes y 95 descripciones contienen cadena vacía. | Dar tratamiento explícito a los vacíos en la ficha. |
| Capacidad y habitaciones | Capacidad 1–16. Faltan 5 dormitorios, 13 camas y 10 baños. Hay 496 dormitorios con cero, 29 camas con cero y 14 baños con cero. Se observan 20 dormitorios y 25 camas como extremos. | Distinguir ausente y cero y revisar extremos en filtros o análisis. |
| Precio | Los 5.555 valores son BSON Decimal128, entre 9,00 y 48.842,00. No se halló un campo explícito de moneda en las rutas verificadas. | Conservar el decimal y la unidad sin confirmar. Evitar orden global por precio y agregaciones monetarias entre mercados sin unidad comparable. |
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

`favorites` es monousuario. El contrato exige `_id` ObjectId, `listing_id` string no vacía y sin espacios, `notes` string de hasta 1.000 caracteres y `created_at` y `updated_at` BSON date. El constructor entrega texto recortado, anotación vacía por defecto y fechas iniciales UTC iguales. El driver genera `_id` cuando se omite. Al actualizar, la capa de servicio conservará `created_at` y establecerá `updated_at` en UTC.

El validador MongoDB estricto rechaza tipos y campos incompatibles. El índice único establece un favorito por alojamiento. MongoDB no mantiene una clave foránea. La capa de servicio de escritura deberá comprobar que `listing_id` existe y rechazar la creación si el alojamiento falta. Al leer un favorito huérfano debe conservar sus notas y mostrar el alojamiento como no disponible para que el usuario decida si elimina su favorito.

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
| `favorites` | `_id_` automático y `listing_id_unique` creado | Identidad propia, referencias únicas y consulta por alojamiento. |

En iteraciones posteriores, medir con `explain` el uso de índices simples y compuestos orientados al filtro y orden real. Evaluar un multikey sobre `amenities` para el filtro por servicios y combinarlo solo si las consultas, cardinalidades y orden lo justifican. Conservar el índice geoespacial existente. MAI-01-A no añadió índices sobre la colección original.

La credencial dedicada usa `airbnbExplorer`, acotado a `sample_airbnb`. La lectura y la gestión autorizada de índices se aplican a `listingsAndReviews`. La escritura se limita a `favorites`. La importación administrativa se realizó desde la sesión web de Atlas y la inicialización, auditoría y pruebas con el usuario dedicado.

## Reproducción

Después de la carga oficial única, ejecuta `.venv/bin/python -m scripts.init_db` dos veces. El comando prepara solo `favorites`, verifica validador, nivel estricto e índice y detiene la ejecución ante metadatos incompatibles. No repara de forma implícita un recurso preexistente. Ejecuta `.venv/bin/python -m scripts.audit_db` para obtener los agregados sin descargar documentos. Las comprobaciones de escritura utilizan `AIRBNB_TEST_ATLAS=1 .venv/bin/python -m pytest -m atlas` y retiran solo sus propios registros.
