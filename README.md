# Airbnb Explorer

Proyecto académico de Modelado Avanzado de la Información (UAX). Analiza anuncios históricos de alojamiento con MongoDB Atlas y una aplicación web local en Python. Incluye el motor de búsqueda, proximidad, detalle, análisis de mercado y favoritos. La interfaz local permite explorar la muestra, abrir fichas, comparar mercados y gestionar favoritos.

## Instalación y configuración

Usa Python 3.12, conexión a Internet y un clúster MongoDB Atlas con un usuario de alcance limitado a `sample_airbnb`. En Atlas, autoriza la IP pública actual mediante una regla temporal /32 y carga el dataset oficial `sample_airbnb` si falta. Consulta [preparación, permisos e índices](docs/DATABASE.md).

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
export AIRBNB_MONGO_HOST='tu-cluster.ejemplo.mongodb.net'
```

Sustituye el host de ejemplo por el host SRV real de Atlas. En macOS, el usuario predeterminado `airbnb-explorer` usa la entrada `Airbnb Explorer MongoDB Atlas` del Llavero mediante la API nativa. Si macOS pide permiso de lectura, puedes conceder acceso para esa ejecución. En otros equipos, entrega `AIRBNB_MONGO_PASSWORD` al proceso mediante un gestor de secretos o una entrada privada del terminal. Consulta [.env.example](.env.example) y el [contrato de configuración](docs/ARCHITECTURE.md). Los archivos `.env` no se cargan automáticamente.

## Arranque y uso

```sh
.venv/bin/python -m scripts.init_db
.venv/bin/python -m flask --app app:create_app run --host 127.0.0.1 --port 5093
```

En otra terminal, comprueba el estado con `curl --fail http://127.0.0.1:5093/health` y abre [Airbnb Explorer en localhost](http://127.0.0.1:5093/).

- **Explorador.** Combina filtros y navega por páginas. El orden numérico por importe histórico funciona globalmente, por país y por mercado. Fuera de un único mercado se muestra una advertencia de unidades potencialmente distintas. Los rangos de precio requieren un país y un mercado. El control **Mostrar alojamientos sin foto** vuelve a mostrar en la página las tarjetas cuyas fotos no cargan. Para buscar cerca, marca un punto o indica longitud, latitud y radio. También puedes iniciar la búsqueda desde una ficha.
- **Detalle del alojamiento.** Abre una tarjeta para consultar características, ubicación histórica y reseñas almacenadas.
- **Análisis de mercado.** Compara los indicadores y abre la tabla de cualquier gráfico. Selecciona país y mercado para habilitar las estadísticas monetarias históricas. Los importes se muestran en formato español con hasta dos decimales. El símbolo € es una convención de presentación, la moneda original sigue sin comprobarse y los importes conservan su valor de origen. Abre «Valor exacto» en las tablas para consultar el Decimal128 completo.
- **Mis alojamientos.** Guarda desde una tarjeta o ficha. Edita anotaciones y confirma la eliminación desde la colección.

Bootstrap 5.3.8, Chart.js 4.5.1 y Leaflet 1.9.4 se sirven localmente, con sus licencias en `app/static/vendor`. Los mapas usan teselas de OpenStreetMap si hay conexión. Las fotos proceden de la muestra y el navegador muestra una alternativa local cuando fallan. La imagen editorial generada de portada es ilustrativa.

La carga administrativa de `sample_airbnb` se hace desde [Atlas](docs/DATABASE.md). El comando de inicialización valida el dataset y prepara solo `favorites`. El punto de salud devuelve un estado genérico. El servidor de desarrollo se utiliza en localhost.

```sh
.venv/bin/python -m pytest -m 'not atlas'
AIRBNB_TEST_ATLAS=1 .venv/bin/python -m pytest -m atlas
.venv/bin/python -m scripts.audit_db > /tmp/airbnb-audit.json
.venv/bin/python -m scripts.explain_queries > /tmp/airbnb-explain.json
```

Las pruebas Atlas realizan escrituras acotadas con limpieza en `favorites`. Exigen la IP autorizada, el host y la base del proyecto, el usuario dedicado y su rol efectivo. Antes de escribir, verifican la sesión y dejan de ejecutarse si detectan permisos distintos. Las pruebas unitarias y la CI se ejecutan sin Atlas. Los experimentos de consulta son de solo lectura. En una base sin favoritos, el experimento de índice único devuelve cero coincidencias. Las evidencias de la iteración se tomaron con un favorito de prueba y se limpiaron al terminar.

## Resolución de problemas

| Síntoma | Comprobación |
|---|---|
| El navegador no abre la aplicación. | Confirma que Flask sigue activo y abre el puerto que indica la terminal. Si 5093 está ocupado, usa otro puerto local y cambia la URL. |
| Salud HTTP 503 o error TLS. | Verifica que el clúster esté activo, el host SRV sea correcto y la regla de la IP actual siga vigente. Si la red bloquea las conexiones, prueba otra con una regla temporal para su IP. Mantén la validación TLS. |
| Fallo de autenticación o inicialización. | Verifica usuario, credencial privada y permisos en `sample_airbnb`. Si `init_db` detecta metadatos incompatibles, consulta el contrato de `favorites` antes de modificar la colección. |
| Mapa o fotos incompletos. | Las teselas y las fotos dependen de Internet y de recursos externos históricos. La ficha y los filtros siguen disponibles. |

Limitación aceptada en MAI-03. El error HTTP 405 estándar de Flask aparece en inglés cuando se abre una acción con un método HTTP incompatible.

Los anuncios, precios, reseñas y valores de disponibilidad son históricos. Las rutas Flask invocan el motor de consultas de MAI-02. Consulta los [requisitos](docs/REQUIREMENTS.md), la [arquitectura](docs/ARCHITECTURE.md), el [modelo](docs/DATABASE.md), las [consultas y resultados de Atlas](docs/QUERIES.md) y el [roadmap](docs/ROADMAP.md).
