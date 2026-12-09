# Roadmap

| Lote | Estado y dependencia |
|---|---|
| MAI-00 | Completado. El usuario confirmó Compass y se verificó la conexión Python a Atlas. |
| MAI-01-A | Implementada y revisada en `codex/mai-01`. |
| MAI-01-R1 | Dos P2 y un P3. Coincidencia completa del ID, credenciales dedicadas de pruebas y colisión de reservas concurrentes. |
| MAI-01-B | Correcciones R1, integridad, contratos y evaluación de índices completadas. Implementada y revisada en MAI-01-R2. |
| MAI-01-FIX | Correcciones de R2 y R3 integradas tras la aceptación de MAI-01-R4. Las limitaciones aceptadas se registran en [DATABASE.md](DATABASE.md). |
| MAI-02 | Motor de consultas y CRUD de favoritos implementados en MAI-02-A. Pendiente de MAI-02-R1. |
| MAI-03 | Pendiente del motor de consultas de MAI-02. |
| MAI-04 | Pendiente de la aplicación integrada y de la validación final. |

Cada lote usa la misma rama y worktree para las iteraciones A y B. A se somete a revisión independiente y a evaluación de Project Architect. B se somete a una segunda revisión. La aprobación del usuario precede a la integración.
