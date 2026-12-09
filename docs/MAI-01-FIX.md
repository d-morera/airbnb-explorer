# MAI-01-FIX — Cierre de los hallazgos de R2

**READY FOR REVIEW.** Se corrigieron los dos P2 de MAI-01-R2. La revisión independiente de cierre y la aprobación quedan pendientes.

| ID | Reproducción y corrección |
|---|---|
| FIX-01 | Una entrada sintética con retorno de carro devolvía texto hexadecimal con `security -w`. `app/keychain.py` consulta `SecItemCopyMatching` y copia el `CFData` por longitud. `app/config.py` decodifica UTF-8 estricto, sin recortes ni sustituciones. La variable de entorno conserva la precedencia y la contraseña se pasa al driver fuera de la URI. |
| FIX-02 | `AutoReconnect` exponía marcadores ficticios al seleccionar candidatos y al limpiar favoritos. `tests/atlas_support.py` y `tests/test_atlas.py` informan la operación y la categoría, sin adjuntar la excepción original. Pytest registra la limpieza en teardown, de modo que un fallo simultáneo aparece como fallo de prueba y error de limpieza. Se conservan las comprobaciones del usuario, permisos, destino, propiedad y reintentos por duplicidad. |

Cambios adicionales acotados a `tests/test_app.py`, `tests/test_atlas_support.py`, `README.md`, `docs/ARCHITECTURE.md` y `docs/ROADMAP.md`.

## Verificación

- **Llavero real:** siete entradas sintéticas cubrieron lectura convencional, retorno, espacios, caracteres especiales y salto final, texto hexadecimal literal, bytes no UTF-8 y un NUL interior. La API devolvió los bytes exactos y se comprobó la ausencia de cada entrada después de retirarla. La configuración rechaza datos no UTF-8 y se probó con mocks la ausencia y el error de acceso.
- **Regresiones de Atlas:** `AutoReconnect` en lectura, borrado y verificación de limpieza. También `NetworkTimeout`, `OperationFailure` y un subprocess de pytest que terminó con un fallo y un error de teardown. Su salida contenía ambos diagnósticos sanitizados y ningún marcador ficticio.
- **Unitarias:** 73 aprobadas, 0 fallidas, 8 integraciones deseleccionadas. `pip check` sin conflictos.
- **Atlas:** lectura nativa de la credencial real, autenticación, permisos dedicados y ping comprobados. Integración final: 8 aprobadas, 0 fallidas, 73 deseleccionadas. Favoritos antes y después: 0. Residuos: 0.
- **Flask:** servidor real en localhost con la credencial leída por la API nativa. `GET /health` devolvió HTTP 200 y `{"status":"ok"}`.
- **Publicación:** `git diff --check` incremental y acumulado, escaneo de secretos y verificación de CI en [PR #1](https://github.com/d-morera/airbnb-explorer/pull/1/checks).

## Criterios de aceptación

| ID | Estado | Evidencia |
|---|---|---|
| FIX-AC-01 | PASS | Reproducción nativa del hexadecimal y simulación de los dos fallos de PyMongo. |
| FIX-AC-02 | PASS | Siete lecturas nativas exactas y pruebas de UTF-8, ausencia y fallo de acceso. |
| FIX-AC-03 | PASS | Autenticación real a partir del Llavero mediante la API nativa. |
| FIX-AC-04 | PASS | Lectura, borrado y comprobación de limpieza sanitizados. |
| FIX-AC-05 | PASS | Pytest terminó con código 1 ante fallo y error simultáneos. |
| FIX-AC-06 | PASS | Regresiones y comportamiento de duplicidad cubiertos. |
| FIX-AC-07 | PASS | 73 unitarias y 8 integraciones reales superadas. |
| FIX-AC-08 | PASS | Cero residuos de prueba, entradas sintéticas retiradas y escaneo limpio. |
| FIX-AC-09 | PASS | Documentación acotada al mecanismo nativo, las pruebas y R2. |
| FIX-AC-10 | PASS | Diff limpio, rama publicada y CI verificable en la cabecera de la PR. |

## Git, cambios externos y handoff

- Worktree `/Users/danimorera/.codex/worktrees/mai-01/airbnb-explorer`, rama `codex/mai-01`.
- SHA inicial `4f681761598a1383cd9217173ba551dfb38b70d8`. Base acumulada `19659fbcde1be480439df1a4be08075295219563`.
- Commit técnico `83e8d1af67871ddbd2166f687ba90226f7d7e164`. El commit de este informe cierra la cabecera publicada en la PR privada #1.
- Se añadió una regla temporal /32 de seis horas, autorizada expresamente tras el cambio de IP. Se utilizaron entradas y favoritos sintéticos propios, retirados tras las pruebas. Se conservan la credencial real, el dataset, los índices y el rol dedicado.
- macOS puede pedir permiso de lectura para el proceso Python. La integración requiere una IP de salida autorizada durante la ejecución. Se conservaron las auditorías y los experimentos de índices de MAI-01-B.
- Para la revisión de cierre, comparar `4f68176...HEAD` para el correctivo y `19659fb...HEAD` para el acumulado. Priorizar `app/keychain.py`, `app/config.py`, `tests/atlas_support.py` y `tests/test_atlas.py`.

## MAI-01-FIX2 — Cierre de R3

- **FIX2-01 · P2.** Un logger hijo con DEBUG explícito enviaba el marcador sintético al manejador raíz pese al nivel elevado del padre. La sesión de integración silencia los loggers PyMongo y corta su propagación, incluidos los hijos existentes con manejadores propios. Las pruebas verifican la restauración normal y ante excepción, y conservan los logs de otras bibliotecas.
- **FIX2-02 · P3.** El filtro de consulta `$type` admitía un array con una cadena y Atlas devolvía el error 51104 en `$regexMatch`. La auditoría usa ahora el tipo BSON de agregación en un filtro previo. Se probaron ocho casos mediante una proyección literal de solo lectura. Solo las cadenas HTTPS y HTTP no vacías se contabilizaron.
- **Verificación.** 75 unitarias y 9 integraciones reales aprobadas, `pip check` sin conflictos, cero favoritos residuales. La auditoría mantuvo 5.555 anuncios y 5.555 URL principales HTTPS. Las secciones analíticas y las definiciones de índices coinciden con la evidencia B. Variaron la fecha de captura, el espacio físico y algunas métricas de tamaño de índices.
- **Revisión incremental.** Desde `47e7b8903097364aae9637deabe9c801a7b93728` hasta la cabecera de la [PR #1](https://github.com/d-morera/airbnb-explorer/pull/1). Los [checks de CI](https://github.com/d-morera/airbnb-explorer/pull/1/checks) corresponden a la cabecera publicada.
