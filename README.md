# Airbnb Explorer

Proyecto académico de Modelado Avanzado de la Información (UAX). Analizará anuncios históricos de alojamiento con MongoDB Atlas y una aplicación web local en Python. En MAI-01-A están disponibles el arranque de Flask, la comprobación de salud, la auditoría y la inicialización de recursos propios.

## Instalación y configuración

Usa Python 3.12 y un clúster Atlas con el dataset oficial y un usuario de alcance limitado.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
export AIRBNB_MONGO_HOST='tu-cluster.ejemplo.mongodb.net'
```

Sustituye el host de ejemplo por el host SRV real de Atlas. En macOS, el usuario predeterminado `airbnb-explorer` usa la entrada `Airbnb Explorer MongoDB Atlas` del Llavero. En otros equipos, entrega `AIRBNB_MONGO_PASSWORD` al proceso mediante un gestor de secretos o una entrada privada del terminal. Consulta [.env.example](.env.example) y el [contrato de configuración](docs/ARCHITECTURE.md). Los archivos `.env` no se cargan automáticamente.

## Arranque y verificación

```sh
.venv/bin/python -m scripts.init_db
.venv/bin/python -m flask --app app:create_app run --host 127.0.0.1
curl --fail http://127.0.0.1:5000/health
```

La carga administrativa de `sample_airbnb` se hace desde [Atlas](docs/DATABASE.md). El comando de inicialización valida el dataset y prepara solo `favorites`. El punto de salud devuelve un estado genérico. El servidor de desarrollo se utiliza en localhost.

```sh
.venv/bin/python -m pytest -m 'not atlas'
AIRBNB_TEST_ATLAS=1 .venv/bin/python -m pytest -m atlas
.venv/bin/python -m scripts.audit_db > /tmp/airbnb-audit.json
```

Las pruebas Atlas realizan escrituras acotadas con limpieza en `favorites`. Ejecuta el grupo de integración con un usuario de proyecto y una IP autorizada. Las pruebas unitarias y la CI pueden ejecutarse sin Atlas.

Los anuncios, precios, reseñas y valores de disponibilidad son históricos. El motor de consultas y la interfaz funcional corresponden a los lotes siguientes. Consulta los [requisitos](docs/REQUIREMENTS.md), la [arquitectura](docs/ARCHITECTURE.md), el [modelo](docs/DATABASE.md), las [consultas técnicas](docs/QUERIES.md) y el [roadmap](docs/ROADMAP.md).
