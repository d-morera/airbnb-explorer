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
| `app.favorites` | Contrato BSON de favoritos y verificación de recursos propios. |
| `scripts.audit_db` y `scripts.init_db` | Operaciones de mantenimiento explícitas, separadas del ciclo de HTTP. |

## Configuración

| Variable | Contrato |
|---|---|
| `AIRBNB_MONGO_HOST` | Obligatoria. Host SRV de Atlas bajo `mongodb.net`, sin esquema, opciones ni credenciales. |
| `AIRBNB_MONGO_USERNAME` | Predeterminado `airbnb-explorer`. |
| `AIRBNB_MONGO_PASSWORD` | Se usa si está presente. Se pasa directamente a PyMongo para admitir caracteres reservados. |
| `AIRBNB_MONGO_DATABASE` | Predeterminada `sample_airbnb`. |
| `AIRBNB_MONGO_TIMEOUT_MS` | Predeterminado 8000, intervalo 1000–60000 ms. Cubre selección, conexión y operaciones del driver. |

El usuario predeterminado puede resolver la contraseña con el Llavero de macOS. El servicio es `Airbnb Explorer MongoDB Atlas`. El host MongoDB se alcanza vía SRV con TLS validado y autenticación en `admin`. El endpoint devuelve `200 {"status":"ok"}` o `503 {"status":"unavailable"}`. El puerto de desarrollo se liga a localhost.

## Acceso a datos

La aplicación obtiene su instancia de `app.extensions["mongo"]`. Se accede a las colecciones mediante `mongo.database` y las constantes `LISTINGS` y `FAVORITES`. El pool dura lo que la aplicación, incluso entre peticiones. El cierre se ejecuta al liberar la aplicación o terminar el proceso. Los scripts cierran el cliente mediante contexto. Los errores se sanitizan en los límites HTTP y CLI.

Las pruebas unitarias inyectan una conexión local doble y comprueban los límites del contrato. Las pruebas de integración abren conexiones reales con opt-in. La inicialización se ejecuta de forma explícita antes de las pruebas de escritura y de usar recursos de favoritos.

## Contratos para los próximos lotes

- Identificadores originales como cadenas exactas. Los documentos propios conservan `ObjectId`. En JSON se serializa `ObjectId` como cadena.
- Precios con `Decimal128` o `Decimal`. La representación JSON prevista es cadena decimal. Conserva la unidad no confirmada.
- Fechas UTC, BSON date y representación ISO 8601 con zona horaria. Distingue campo ausente, nulo y vacío.
- GeoJSON usa longitud y latitud en ese orden. Conserva arrays para servicios y reseñas y proyecta solo los datos requeridos por cada operación.
- Exploración con filtros escalares y servicios, orden determinista con `_id` de desempate y paginación acotada. Detalle por `_id`, proximidad sobre GeoJSON, agregaciones agrupadas por mercado y CRUD sobre `favorites`. Cada consulta definitiva se documentará y probará en los lotes correspondientes.
