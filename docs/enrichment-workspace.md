# Enriquecimiento y Business Workspace

## Objetivo
Separar el conocimiento descubierto del aportado por expertos y demostrar su uso en una empresa que evoluciona. El Business Lab conserva sus datos; el benchmark utiliza proyectos aislados.

```mermaid
flowchart TD
 G[Git curated knowledge] --> A[Adaptador NVIDIA]
 A --> N[Semantic Store via API]
 N --> C[Copilot]
 U[Workspace] --> C
 U --> M[KPIs SQL]
 U --> O[Operaciones transaccionales]
 C --> D[(NovaRetail)]
 M --> D
 O --> D
```

## Enriquecimiento reproducible
knowledge/curated/novaretail.json contiene conceptos, reglas de identidad, relaciones físicas esperadas, corrección de costes y cuatro atributos SQL reutilizables. No contiene las preguntas reservadas ni respuestas Gold. El adaptador resuelve términos por tabla representada, no por nombres generados; falla ante ambigüedad. make knowledge-plan muestra las operaciones sin escribir. make knowledge-enrich exporta before.zip, desactiva compilación programada y aplica parches de términos/atributos y atributos SQL a través de la API v1.3.0. Guarda journal y after.zip en lab/knowledge. Los cambios son secuenciales, no atómicos; si falla, revisar journal y repetir plan. No certifica automáticamente. No modifica tablas internas NVIDIA.

Las relaciones se expresan mediante descripciones y consultas de puente. No se crean aristas nativas, porque la API pública inspeccionada no expone una operación de edición directa de esas relaciones. La exportación Ossie es una copia semántica, no un backup completo de autenticación y configuración. Antes de aplicar sobre un entorno importante realizar además backup PostgreSQL nativo. No reactivar compilación hasta revisar resultados. La reconciliación de cambios DDL y preservación automática de enriquecimiento es una fase posterior.

```mermaid
flowchart LR
 P[Plan] --> B[Export before]
 B --> F[Freeze scheduled compilation]
 F --> T[Patch terms and attributes]
 T --> S[Validate and upsert SQL attributes]
 S --> E[Export after and journal]
 E --> R[Regression and human review]
```

## Aplicación local
```sh
make lab-start
make knowledge-plan
make knowledge-enrich
make workspace-test
make workspace-start
```
Abrir http://localhost:14200. El servidor FastAPI se ejecuta en primer plano, Ctrl-C lo detiene sin borrar datos. La migración añade crm.support_cases si no existe, sin poblar ni borrar tablas. El catálogo semántico debe refrescarse explícitamente con make lab-refresh y make lab-compile para reconocer soporte; revisar el enriquecimiento después. Ejecutar workspace-start desde el checkout original. Las conexiones usan .env y el puerto operacional 5434.

Módulos: Executive (periodos configurables, ingresos/margen contables y stock a fecha), Customers (alta con identidad web/card/billing), Orders (alta pendiente con línea e IVA, cancelación de pendiente sin pagos), Support (alta y resolución), Knowledge (contrato propuesto en Git, no estado certificado), Copilot (respuesta real NVIDIA con SQL y filas). No se generan facturas ni cobros, no se reservan existencias al crear pedido: el modelo sintético no implementa todavía un ciclo completo order-to-cash. Las altas usan la fecha real del servidor; seleccionar periodo adecuado en dashboard. El alta de pedido no modifica ingresos contabilizados.

```mermaid
sequenceDiagram
 participant U as Workspace
 participant A as API
 participant D as PostgreSQL
 participant N as NVIDIA
 U->>A: Crear pedido pendiente
 A->>D: INSERT order + line (transacción)
 U->>A: Consultar dashboard
 A->>D: SQL determinista
 U->>A: Pregunta libre
 A->>N: Chat API
 N->>D: SQL de lectura
 N-->>U: Evidencia vía API
```

El workspace es una demo local sin autenticación de usuarios, restringida a loopback y comprobación de Origin para escrituras. Usa propietario operacional para transacciones parametrizadas; lectura con ontology_reader. No exponer a redes externas. Separación de servicios, permisos por dominio y observabilidad quedan pendientes.

## Benchmark antes/después
make benchmark-all ejecuta ahora seis estrategias, 300 preguntas en total. El escenario enriched aplica exactamente el mismo contrato después de evaluar la ontología automática, antes de instalar las vistas tradicionales. Conserva before/after y manifest. No altera Business Lab. make benchmark-enriched permite ejecutar solo enriquecida; para controlar el T0 preferir benchmark-all. Las 10 preguntas cualitativas por escenario siguen siendo manuales. Validar primero con BENCHMARK_ARGS="--limit 2". El estado de la certificación es propuesto; no afirmar mejoras hasta analizar resultados.

## Límites de validación
API y SQL revisados contra el esquema y OpenAPI fijados; no se ha ejecutado Docker, el endpoint remoto ni las pruebas en el entorno de autoría. Verificar especialmente aceptación de los SQL attributes UNION ALL, resolución de atributos y recuperación de compilación. No se ha implementado certificación efectiva, aristas nativas, rollback transaccional del enriquecimiento ni reconciliación automática.
