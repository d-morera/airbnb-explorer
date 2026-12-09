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

## Contratos para los próximos lotes

- Identificadores originales como cadenas exactas. Los documentos propios conservan `ObjectId`. En JSON se serializa `ObjectId` como cadena.
- Precios con `Decimal128` o `Decimal`. `decimal_text` conserva la precisión y representa el importe como cadena JSON, con exponente cuando proceda. El contrato de unidad histórica, alcance intramercado y valores extremos está en [DATABASE.md](DATABASE.md).
- Fechas UTC, BSON date y representación ISO 8601 con zona horaria. Distingue campo ausente, nulo y vacío.
- GeoJSON usa longitud y latitud en ese orden y distancias en metros. Las integraciones de mapa pueden requerir el orden inverso para su API. Conserva arrays de servicios y reseñas y proyecta solo los campos requeridos.
- Exploración con filtros escalares y servicios, orden determinista con `_id` de desempate y paginación acotada. Detalle por `_id`, proximidad sobre GeoJSON, agregaciones agrupadas por mercado y CRUD sobre `favorites`. Cada consulta definitiva se documentará y probará en los lotes correspondientes.

### Contrato de escritura de favoritos

Antes de construir una alta, la capa de servicio utiliza `require_listing(database, listing_id)`. Esta primitiva valida la cadena completa y proyecta únicamente `_id`. Una referencia ausente produce `ListingNotFound`; un fallo de MongoDB se expone como `DatabaseUnavailable` sanitizado. `favorite_document` construye los campos propios con notas recortadas y UTC. La colección impone unicidad de la referencia y el validador comprueba esquema y formato.

El guardado futuro será idempotente por `listing_id`. La inserción inicial fijará notas y fechas. Si ya existe un favorito, devolverá el existente y conservará sus notas y fechas. Si dos altas compiten, el índice único arbitra y la capa de servicio recuperará el registro ganador solo ante la colisión del índice de referencia. Los cambios de notas corresponden a una operación explícita.

Una comprobación previa no equivale a una clave foránea. Si un actor externo puede eliminar un anuncio entre la lectura y la inserción, o después del guardado, puede quedar una referencia huérfana. El rol de la aplicación carece de escrituras sobre la colección original. Las lecturas futuras conservarán las notas del huérfano hasta que el usuario decida eliminar su favorito.
