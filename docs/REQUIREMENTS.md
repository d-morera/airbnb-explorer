# Requisitos y trazabilidad académica

La fuente principal es el enunciado UAX **EjercicioFinalMAI.pdf**, secciones «Enunciado y datos», «Valoración» e «Instrucciones de entrega». Exige una base documental en MongoDB en la nube y una interfaz Python con búsqueda y filtrado complejo multicampo. Se valoran escrituras, agregaciones e índices. El dataset oficial elegido es `sample_airbnb`. El enunciado excluye `sample_mflix` como dataset del ejercicio.

| Rúbrica | Puntos | Entrega prevista |
|---|---:|---|
| Base de datos y documentación | 3 | MAI-01 audita y documenta estructura, procedencia, preparación, índices, validación y limitaciones. MAI-04 consolida la entrega. |
| Documento de consultas de la interfaz | 3 | MAI-02 implementa los patrones de acceso. MAI-03 vincula cada consulta a su interacción. MAI-04 presenta las evidencias. |
| Interfaz de interacción | 2 | MAI-03 entrega el explorador, detalle, análisis de mercado y favoritos. |
| Presentación y defensa | 2 | MAI-04 consolida la presentación y la demostración reproducible. |

El explorador incluirá filtros multicampo y por servicios, ordenación, paginación y proximidad. La ficha de detalle y los análisis utilizarán los datos históricos según sus limitaciones. Las escrituras verificarán la gestión de favoritos y anotaciones del usuario local. La entrega final será un ZIP con nombre `EFMAI_APELLIDO1_APELLIDO2_NOMBRE`.

El alcance excluye reservas, disponibilidad en tiempo real, autenticación de usuarios, IA, infraestructura de pago y despliegue público. MAI-01-A entrega los fundamentos técnicos, sin completar la interfaz ni las consultas de negocio.
