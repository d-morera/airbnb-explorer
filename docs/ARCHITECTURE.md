# Arquitectura y contratos

El monolito local usa Flask para HTTP y PyMongo para persistencia remota. La aplicación y los comandos comparten configuración y acceso a datos.

```mermaid
flowchart LR
    Browser[Navegador local] --> Flask[Flask en localhost]
    Flask --> Mongo[Cliente Mongo con pool]
    Scripts[Auditoría e inicialización] --> Mongo
    Config[Entorno o Llavero de macOS] --> Mongo
    Mongo --> Atlas[(MongoDB Atlas)]
```

| Componente | Responsabilidad |
|---|---|
| `app.config.MongoSettings` | Validar host y configuración. Resolver la credencial privada sin integrarla en la URI. |
| `app.db.Mongo` | Crear un cliente de forma perezosa, reutilizar el pool y cerrar conexiones. |
| `app.create_app` | Crear una instancia Flask, admitir una conexión inyectada y entregar `GET /health`. |
| `app.favorites` | Validar identificadores, comprobar la referencia, construir un favorito y verificar recursos propios. |
| `app.bson_types.decimal_text` | Serializar un Decimal128 o Decimal finito como cadena exacta. |
| `scripts.audit_db`, `scripts.explain_db` y `scripts.init_db` | Auditoría, evaluación de planes e inicialización explícitas, fuera del ciclo HTTP. |

## Configuración

| Variable | Contrato |
|---|---|
| `AIRBNB_MONGO_HOST` | Obligatoria. Host SRV de Atlas bajo `mongodb.net`, sin esquema, opciones ni credenciales. |
| `AIRBNB_MONGO_USERNAME` | Predeterminado `airbnb-explorer`. |
| `AIRBNB_MONGO_PASSWORD` | Se usa si está presente. Se pasa directamente a PyMongo para admitir caracteres reservados. |
| `AIRBNB_MONGO_DATABASE` | Predeterminada `sample_airbnb`. |
| `AIRBNB_MONGO_TIMEOUT_MS` | Predeterminado 8000, intervalo 1000–60000 ms. Cubre selección, conexión y operaciones del driver. |

Una contraseña proporcionada explícitamente prevalece. Un valor vacío se rechaza. Si la variable está ausente, el usuario dedicado en macOS puede resolver la contraseña con el Llavero. La lectura nativa usa `SecItemCopyMatching` y recupera datos binarios. La conversión a texto usa UTF-8 estricto y conserva todos los caracteres. macOS puede pedir permiso de lectura para el proceso Python. Los demás entornos requieren la variable de contraseña. El servicio es `Airbnb Explorer MongoDB Atlas`. El host MongoDB se alcanza vía SRV con TLS validado y autenticación en `admin`. El endpoint devuelve `200 {"status":"ok"}` o `503 {"status":"unavailable"}`. El puerto de desarrollo se liga a localhost.

## Acceso a datos

La aplicación obtiene su instancia de `app.extensions["mongo"]`. Se accede a las colecciones mediante `mongo.database` y las constantes `LISTINGS` y `FAVORITES`. El pool dura lo que la aplicación, incluso entre peticiones. El cierre se ejecuta al liberar la aplicación o terminar el proceso. Los scripts cierran el cliente mediante contexto. Los errores se sanitizan en los límites HTTP y CLI.

Las pruebas unitarias inyectan una conexión local doble y comprueban los límites del contrato. Las pruebas de integración requieren opt-in y verifican el host, la base, la identidad SCRAM, el rol y sus acciones efectivas antes de escribir. Los errores inesperados del driver muestran solo la operación y la categoría. La limpieza se ejecuta en el teardown, de modo que pytest puede informar tanto el fallo del test como el de limpieza. La inicialización se ejecuta de forma explícita antes de las pruebas de escritura y de usar recursos de favoritos.

## Contratos para MAI-03

- Identificadores originales como cadenas exactas. Los documentos propios conservan `ObjectId`. En JSON se serializa `ObjectId` como cadena.
- Precios con `Decimal128` o `Decimal`. `decimal_text` conserva la precisión y representa el importe como cadena JSON, con exponente cuando proceda. El contrato de unidad histórica, alcance intramercado y valores extremos está en [DATABASE.md](DATABASE.md).
- Fechas UTC, BSON date y representación ISO 8601 con zona horaria. Distingue campo ausente, nulo y vacío.
- GeoJSON usa longitud y latitud en ese orden y distancias en metros. Las integraciones de mapa pueden requerir el orden inverso para su API. Conserva arrays de servicios y reseñas y proyecta solo los campos requeridos.

### Contrato de escritura de favoritos

Antes de construir una alta, la capa de servicio utiliza `require_listing(database, listing_id)`. Esta primitiva valida la cadena completa y proyecta únicamente `_id`. Una referencia ausente produce `ListingNotFound`; un fallo de MongoDB se expone como `DatabaseUnavailable` sanitizado. `favorite_document` construye los campos propios con notas recortadas y UTC. La colección impone unicidad de la referencia y el validador comprueba esquema y formato.

El guardado es idempotente por `listing_id`. La inserción inicial fijará notas y fechas. Si ya existe un favorito, devolverá el existente y conservará sus notas y fechas. Si dos altas compiten, el índice único arbitra y la capa de servicio recuperará el registro ganador solo ante la colisión del índice de referencia. Los cambios de notas corresponden a una operación explícita.

Una comprobación previa no equivale a una clave foránea. Si un actor externo puede eliminar un anuncio entre la lectura y la inserción, o después del guardado, puede quedar una referencia huérfana. El rol de la aplicación carece de escrituras sobre la colección original. Las lecturas conservan las notas del huérfano hasta que el usuario decida eliminar su favorito.

## Servicios de negocio

Las rutas en `app.web` pasan `current_app.extensions["mongo"].database` a estos servicios. El blueprint sirve explorador, detalle, mercado y favoritos. La capa HTTP convierte los parámetros a los tipos de entrada, traduce los errores del driver a mensajes sanitizados y serializa los BSON según los contratos anteriores.

| Página | Firma del servicio | Resultado |
|---|---|---|
| Explorador | `search_listings(database, filters=ListingFilters(), *, sort="id", page=1, page_size=20)` | Página con `items`, `total`, `page`, `page_size`. Orden permitido `id`, `price_asc`, `price_desc`, `rating` o `reviews`. |
| Explorador | `filter_options(database, *, country=None)` | Cadenas en `countries`, `markets`, `property_types`, `room_types` y `amenities`. País acota los mercados. |
| Explorador, proximidad | `nearby_listings(database, longitude, latitude, radius_km, filters=ListingFilters(), *, limit=20)` | Lista de tarjetas con `distance_m`, de menor a mayor distancia. |
| Detalle | `get_listing(database, listing_id, *, review_page=1, review_page_size=10)` | Ficha con `photo_urls`, `stored_review_count`, `reviews` e `is_favorite`, o `None` si falta el anuncio. |
| Análisis de mercado | `analyze_market(database, filters=ListingFilters())` | `summary`, distribuciones, `market_comparisons` y `price_scope`. `prices` y `property_prices` solo se devuelven con país y mercado. |
| Mis alojamientos | `list_favorites(database, *, page=1, page_size=20)` | Página de favoritos con tarjeta adjunta en `listing`, o `listing: None` si falta el anuncio. |
| Mis alojamientos y detalle | `save_favorite(database, listing_id, notes="")`, `get_favorite(database, listing_id)`, `update_favorite(database, listing_id, notes)`, `delete_favorite(database, listing_id)` | El alta devuelve el favorito. Consulta y edición devuelven un favorito o `None`. El borrado devuelve un booleano. |

Explorador y detalle se importan de `app.listings`, el análisis de `app.market` y favoritos de `app.saved_listings`. Los tamaños de página admiten de 1 a 100 resultados, excepto reseñas, que admiten de 1 a 50. Una página fuera de rango tiene la lista vacía. La tarjeta conserva `_id`, nombre, tipo, capacidad, características, foto principal, ubicación, precio y métricas de reseñas según cobertura. La ficha añade descripción, servicios y datos del anfitrión. Usa acceso opcional en campos de origen como `price`, `review_scores` o datos del anfitrión. Presenta precio sin dato y puntuación sin valoración cuando falten, conservando el cero explícito. Las medias sin observaciones son `None`.

Los filtros textuales son cadenas literales. País, mercado y categorías conservan las etiquetas exactas de las opciones. Los mínimos de capacidad, dormitorios, camas y puntuación son enteros. Baños y precios aceptan texto decimal, enteros, `Decimal` o `Decimal128`. La fecha mínima de una reseña requiere zona horaria. El servicio convierte a UTC y eleva cualquier fracción de milisegundo al siguiente valor representable. Las entradas inválidas producen `ValueError`. Un alta con anuncio inexistente produce `ListingNotFound`. `DatabaseUnavailable` señala fallos sanitizados de conexión o verificación y otras operaciones pueden propagar `PyMongoError` al límite HTTP. Los importes permanecen como BSON en MongoDB y en los resultados del motor. El adaptador de presentación muestra hasta dos decimales en formato español. Las tablas de importes permiten desplegar la cadena BSON exacta. La conversión a número de punto flotante se limita a los datos que Chart.js necesita para dibujar. Muestra los datos como históricos de 2019 y los importes con unidad sin verificar. Incluso dentro de un mercado, esa unidad no queda confirmada. Las fotos y los comentarios de origen son datos externos. La interfaz trata los comentarios como texto. Las tarjetas proyectan la foto principal y las alternativas de origen en la misma consulta. El navegador intenta las URL HTTPS distintas disponibles y muestra un marcador local si ninguna carga.

Las [consultas y evidencias](QUERIES.md) detallan las proyecciones, los operadores y los resultados de Atlas.

MAI-02-R2 aceptó una limitación del guardado en la aplicación monousuario. Si otro cliente elimina el favorito entre la colisión del índice único y la lectura de recuperación, el guardado puede fallar. La interfaz ofrece un mensaje de error y permite repetir la acción.
