# MAI-01-A — Informe de ejecución

## A. Resumen ejecutivo

**READY FOR REVIEW.** Fundamentos de Flask, configuración segura, carga y auditoría de Atlas e inicialización de favoritos verificados. El motor de consultas y la interfaz funcional corresponden a los lotes posteriores. La revisión independiente y la aprobación siguen pendientes.

## B. Git

| Dato | Valor |
|---|---|
| Workspace | `/Users/danimorera/Documents/ChatGPT/Ejecución (MAI)` |
| Worktree | `/Users/danimorera/.codex/worktrees/mai-01/airbnb-explorer` |
| Remoto | [d-morera/airbnb-explorer](https://github.com/d-morera/airbnb-explorer), privado |
| Base | `main`, `19659fbcde1be480439df1a4be08075295219563`, commit raíz vacío |
| Rama del lote | `codex/mai-01` |
| Implementación verificada | `70f037440e69f5c917438fee79204245d15b2574` |
| Cierre documental | Commit que contiene este informe. El SHA de cabecera está disponible en la PR. |
| PR | [#1, borrador](https://github.com/d-morera/airbnb-explorer/pull/1) |
| Estado | Implementación y documentación en la rama del lote. La base conserva solo el commit raíz. |

## C. Implementación

```text
AGENTS.md                  reglas permanentes y revisión P0–P3
README.md                  reproducción local y estado del lote
.env.example               contrato de variables sin secretos
requirements.in/.txt       versiones directas y bloqueo reproducible
app/
  __init__.py              factoría Flask y GET /health
  config.py                configuración y credencial del Llavero o entorno
  db.py                    cliente PyMongo agrupado, TLS y cierre
  favorites.py             validador, contrato e inicialización idempotente
scripts/
  audit_db.py              auditoría completa agregada
  init_db.py               preparación de los recursos propios
tests/                     pruebas unitarias e integración opt-in
.github/workflows/tests.yml  CI sin credenciales de Atlas
docs/
  REQUIREMENTS.md          rúbrica y trazabilidad
  ARCHITECTURE.md          arquitectura y contratos
  DATABASE.md              importación, auditoría, modelo, índices y permisos
  QUERIES.md               consultas técnicas y formato académico
  ROADMAP.md               lotes, dependencias y estado
  evidence/atlas-audit.json  resultados sanitizados en Extended JSON
```

## D. Infraestructura y dataset

`ClusterTestAPWI` permanece en Atlas Free, MongoDB 8.0.40, AWS París. Se cargó exclusivamente `sample_airbnb` mediante el selector oficial tras comprobar que faltaba. El usuario dedicado autenticó desde código y Compass mostró `listingsAndReviews` y `favorites`. La carga produjo 5.555 anuncios. `dbStats` registró 94.362.191 bytes de datos, 737.280 bytes de índices y 57.626.624 bytes de almacenamiento para la base. El gráfico lógico del clúster pasó de unos 143 a 233 MB, con aproximadamente 279 MB de cuota restante. Los permisos efectivos permitieron inicializar `favorites` con su validador sin elevar el rol.

## E. Auditoría

Sobre el total se observaron 42 campos raíz, 5.555 identificadores string y 5.555 puntos GeoJSON válidos. El precio es Decimal128 en toda la colección, sin moneda explícita en las rutas comprobadas. Faltan 1.474 puntuaciones y en 244 casos difieren el recuento declarado de reseñas y el tamaño del array. Todas las URL principales son HTTPS por formato. Las otras tres variantes de imagen auditadas están vacías. Los anuncios son capturas de febrero y marzo de 2019. La auditoría agregada no guardó documentos ni identificadores personales. Véase [evidencia](evidence/atlas-audit.json).

## F. Modelo y contratos

Se conservó la colección original, sus estructuras embebidas y sus cuatro índices. `favorites` usa ObjectId, referencia string, notas limitadas a 1.000 caracteres y fechas BSON UTC. Tiene validador estricto y unicidad en `listing_id`. La comprobación de referencia al escribir se asigna a la futura capa de servicio. El modelo, los patrones de acceso, la política monetaria sin conversiones inferidas, las proyecciones y las propuestas de índices están en [DATABASE.md](DATABASE.md) y [ARCHITECTURE.md](ARCHITECTURE.md).

## G. Verificaciones

| Prueba | Resultado |
|---|---|
| Reinstalación de `requirements.txt` desde otro venv 3.12 y `pip check` | Instalación limpia y dependencias consistentes. El entorno de trabajo ocupa 41 MiB. |
| `pytest -m 'not atlas'` en el entorno limpio | 19 pasadas, 0 fallidas, 3 deseleccionadas, 1,14 s. |
| `AIRBNB_TEST_ATLAS=1 python -m pytest -q` | 22 pasadas, 0 fallidas, 0 omitidas. Incluye 3 de integración real. 2,20 s. |
| `python -m scripts.init_db` repetido | Validador e índice único verificados dos veces. |
| Flask en 127.0.0.1 y `GET /health` | HTTP 200 y `{"status":"ok"}`. |
| `python -m scripts.audit_db` | Auditoría completa repetida en aproximadamente 4,34 s. |
| Estado Atlas posterior | 5.555 alojamientos, cuatro índices originales, validador presente e índice único de favoritos. Cero favoritos persistentes tras la limpieza. |
| Git y secretos | `git diff --check main...HEAD`, archivos rastreados, exclusiones y patrones de secretos sin incidencias. |
| CI | Workflow de pruebas unitarias sin Atlas. Estado y ejecuciones en la [PR](https://github.com/d-morera/airbnb-explorer/pull/1/checks). |

## H. Criterios de aceptación

| ID | Estado | Evidencia |
|---|---|---|
| AC-01 | PASS | Ruta, Git, remotos, worktrees, instrucciones, espacio, Atlas y GitHub inspeccionados. |
| AC-02 | PASS | Base Git publicada y SHA raíz identificado. |
| AC-03 | PASS | Rama y worktree aprobados y vinculados al chat. |
| AC-04 | PASS | Remoto privado verificado en la UI. Remoto y ramas publicados por SSH. |
| AC-05 | PASS | Reglas permanentes y documentación versionadas. |
| AC-06 | PASS | Venv 3.12 y reinstalación desde lock comprobados. |
| AC-07 | PASS | Llavero real, variables de entorno probadas y contraseña separada de la URI. |
| AC-08 | PASS | Flask arrancó y respondió por HTTP en localhost. |
| AC-09 | PASS | El cliente del proyecto autenticó, ejecutó ping y leyó Atlas. |
| AC-10 | PASS | Carga selectiva oficial y recuento de 5.555. |
| AC-11 | PASS | Auditoría de datos real reproducida y evidencia sanitizada guardada. |
| AC-12 | PASS | Esquema original, embebidos, alternativas y justificación documentados. |
| AC-13 | PASS | Colección propia creada y documentada. |
| AC-14 | PASS | Validador rechazó documento inválido e índice rechazó duplicado. |
| AC-15 | PASS | Cuatro índices originales inventariados, unicidad propia y estrategia futura. |
| AC-16 | PASS | Inicialización repetida con opciones e índices estables. |
| AC-17 | PASS | Configuración, ciclo de vida, tipos y patrones futuros documentados. |
| AC-18 | PASS | 19 pruebas unitarias aprobadas también desde instalación limpia. |
| AC-19 | PASS | Tres pruebas Atlas aprobadas. Cero residuos de prueba. |
| AC-20 | PASS | README y cinco documentos académicos y técnicos del lote. |
| AC-21 | PASS | Escaneo de patrones y rutas sin incidencias. Solo metadatos agregados del dataset en Git. |
| AC-22 | PASS | Sin escrituras de aplicación sobre anuncios ni bases ajenas. Cuatro índices originales y recuento conservados. |
| AC-23 | PASS | Diff de alcance revisado y comprobación de espacios sin incidencias. |
| AC-24 | PASS | Informe, PR en borrador, evidencia JSON y reproducción disponibles. |

## I. Seguridad y cambios externos

En Atlas se cargó solo el dataset aprobado y se crearon el validador y el índice único de `favorites` con el usuario dedicado. Los registros de prueba se gestionaron dentro de `favorites` y se retiraron. El control de aprobación automático rechazó inicialmente la carga aplicando la exclusión de MAI-00. La confirmación explícita posterior del usuario permitió repetir la acción autorizada. No se modificaron reglas IP ni roles durante MAI-01-A. Se conserva la constancia de la regla sin caducidad creada brevemente y revertida en MAI-00-FIX.

En GitHub se creó el remoto privado y se publicaron el commit raíz y la rama del lote. El conector devolvió 404 para el remoto recién creado. La autenticación por SSH y la sesión web permitieron publicar y abrir el borrador sin cambiar la visibilidad.

## J. Riesgos y límites

- **Medio, operativo.** La regla de red es temporal y el acceso depende de la IP actual y de TCP 27017. El espacio local medido durante el lote fue de 4,0 GiB.
- **Medio, analítico.** Monedas no confirmadas, datos históricos y tamaños de documento heterogéneos. No se verificó la vigencia de las fotografías.
- **Bajo, validación posterior.** La integridad referencial y actualización de fechas pertenecen a la capa de servicio de favoritos. No se ha medido el rendimiento de las consultas funcionales.

## K. MAI-01-B

Revisar el contrato de referencias y errores, los límites del validador y el comportamiento ante recursos preexistentes incompatibles. Seleccionar consultas representativas para medir proyecciones, cardinalidad e índices con `explain`. Afinar la política monetaria, el tratamiento de vacíos y la documentación de accesos.

## L. Handoff

Revisa `main` desde `19659fbcde1be480439df1a4be08075295219563` hasta la cabecera de `codex/mai-01` en el worktree indicado. Los módulos de prioridad son `app/config.py`, `app/db.py`, `app/favorites.py`, `scripts/audit_db.py` y `tests/test_atlas.py`. Contrasta los permisos limitados, la conservación de anuncios, el validador y los índices reales con la evidencia Atlas. Verifica los contratos de tipos, el aislamiento de las escrituras y la coherencia de las cifras documentadas. La revisión independiente sigue pendiente.
