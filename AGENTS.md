# Instrucciones de Airbnb Explorer

- Conserva la arquitectura monolítica modular. Usa Python 3.12, Flask, PyMongo y un entorno virtual con las versiones de `requirements.txt`. Código y contratos en inglés. Interfaz y documentación académica en español.
- El enunciado de UAX y las decisiones aprobadas por el usuario son la fuente de verdad. Consulta `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md` y `docs/DATABASE.md` antes de cambiar contratos.
- Trabaja en la rama y el worktree asignados, con una rama por lote. Conserva los cambios ajenos. No hagas merge, reescribas historial ni cambies otra rama o worktree sin autorización.
- Resuelve L0/L1 dentro del alcance. Escala L2 para arquitectura, esquema, contratos persistentes o workflow. Pide autorización explícita L3 para cambios de seguridad, permisos, gastos, datos originales u operaciones destructivas.
- Usa el Llavero del proyecto o variables de entorno privadas. Excluye secretos y volcados de Git y de las evidencias. No imprimas cadenas de conexión con credenciales, excepciones crudas de conexión ni datos personales de la muestra.
- Conserva los documentos originales de `listingsAndReviews`. Limita las escrituras funcionales a `favorites`. No elimines o reemplaces índices existentes sin autorización. Mantén reproducible y no destructiva la inicialización de recursos.
- Ejecuta pruebas unitarias independientes de Atlas. Las pruebas Atlas requieren opt-in, un usuario dedicado y limpieza exclusiva de los documentos creados por la ejecución. Comprueba el diff y `git diff --check` antes de entregar.
- Entrega Task ID, rama, worktree, SHAs, verificaciones observadas, criterios de aceptación y cambios externos a Git. Distingue hipótesis y limitaciones.
- Conserva la revisión de código independiente antes de la aprobación. Clasifica los hallazgos de corrección, seguridad, fiabilidad, contratos o regresiones por gravedad P0 (bloqueo crítico), P1 (alta), P2 (media) y P3 (baja), con evidencia y referencia a la línea afectada.
