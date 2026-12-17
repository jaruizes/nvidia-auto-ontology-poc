# Cuándo usar una ontología (y cuándo no)

Este documento razona la tesis de la PoC. La evidencia está en los [casos de uso](../use-cases/README.md) y la arquitectura en [architecture.md](architecture.md).
## 1. Respuesta corta
Si sabemos qué pregunta resolver y conocemos la fórmula, SQL determinista es suficiente. Para un dashboard financiero recurrente usaríamos SQL parametrizado, una vista o una API certificada. No introduciríamos un LLM para repetir una operación conocida. El objetivo de una ontología es representar conceptos, relaciones y significado reutilizable; no sustituir el cálculo.
```mermaid
flowchart LR
 U[Experto de negocio] --> S[SQL validado]
 S --> D[(PostgreSQL)]
 D --> R[Resultado reproducible]
```
## 2. Un ejemplo real: ingresos netos
En NovaRetail significa facturas contabilizadas menos abonos contabilizados, sin IVA, por fecha contable. Los pedidos y tickets representan hechos comerciales distintos. Una consulta correcta usa finance.invoices y finance.credit_notes, filtra POSTED y posted_at.
```sql
SELECT
 (SELECT COALESCE(SUM(amount),0) FROM finance.invoices
  WHERE status='POSTED' AND posted_at >= DATE '2026-11-01'
  AND posted_at < DATE '2026-12-01')
 -
 (SELECT COALESCE(SUM(amount),0) FROM finance.credit_notes
  WHERE status='POSTED' AND posted_at >= DATE '2026-11-01'
  AND posted_at < DATE '2026-12-01');
```
En una ejecución real el resultado maestro fue 1.286.158,00. Lightning usó tickets y devolvió 1.323.419,35; Super combinó ventas y devoluciones y devolvió 1.470.493,93. El problema no era poder escribir SQL, sino conocer la definición adecuada. La ontología automática de aquella ejecución tampoco resolvió el problema.
## 3. Cuatro responsabilidades
| Responsabilidad | Pregunta |
|---|---|
| Datos | ¿Qué información existe? |
| Conocimiento | ¿Qué significa y cómo se relaciona? |
| Inteligencia | ¿Qué necesita el usuario y cómo componer una solución? |
| Ejecución | ¿Cómo obtener un resultado correcto y reproducible? |
```mermaid
flowchart TD
 A[Aplicaciones y agentes] --> I[Interpretación de intención]
 I --> K[Conocimiento gobernado]
 K --> E[SQL / API / motor determinista]
 E --> D[(Datos)]
```
Un LLM no tiene que memorizar todo el negocio. Puede recuperar conocimiento externo. Una ontología no garantiza que el motor lo respete: se necesitan contratos, validación y permisos.
## 4. La composición dinámica
Supongamos que un ejecutivo pregunta por la rentabilidad de clientes omnicanal con casos de soporte. No hay una consulta predefinida para cada combinación imaginable. El motor necesita identificar cliente, compras válidas, soporte, periodo y métrica de margen.
```mermaid
flowchart TD
 C[Customer CRM] --> I[Identidades]
 I --> W[Online purchase]
 I --> P[Store purchase]
 C --> S[Support case]
 I --> F[Posted invoice]
 F --> N[Credit note]
 F --> M[Gross margin]
 N --> M
```
Este es un modelo deseado, no una afirmación de que todos los vínculos estén presentes en la exportación automática. Con relaciones y métricas validadas se puede reutilizar la definición de margen sin volver a inventarla para cada consulta. La composición exige controlar grano, cardinalidades, fechas, fanout y unidades. No basta con conectar nodos.
## 5. Alternativas maduras
| Capacidad | SQL / vistas / API | Capa semántica BI | Ontología + motor |
|---|---|---|---|
| Métrica fija | Excelente | Excelente | Puede delegar |
| Dimensiones dinámicas | SQL parametrizado o generador | Habitualmente sí | Depende del motor |
| Relaciones reutilizables | Vistas / joins documentados | Modelo dimensional | Relaciones explícitas |
| Taxonomía y contexto | Posible con metadatos | Variable | Representación explícita |
| Intenciones nuevas | Lógica adicional | Según producto | LLM y planificador |
| Garantía de cálculo | Tests y contratos | Tests y contratos | También requiere tests y contratos |
Las vistas SQL, dbt, métricas certificadas, APIs y catálogos pueden resolver gran parte del problema. No es honesto comparar una solución semántica sofisticada con SQL escrito ad hoc como única alternativa.
## 6. Arquitectura híbrida
```mermaid
flowchart TD
 Q[Petición de negocio] --> R{Intención y resolución}
 R -->|Métrica conocida| C[Resolver métrica certificada]
 R -->|Combinación nueva| A[Agente de planificación]
 R -->|Ambigua| U[Solicitar aclaración]
 R -->|Datos insuficientes| X[Explicar limitación]
 K[Catálogo semántico gobernado] --> C
 K --> A
 A --> V[Validar plan, grano y permisos]
 C --> E[Ejecutor determinista]
 V --> E
 E --> D[(Datos)]
```
El dashboard diario no necesita un LLM por cada KPI. El agente de análisis sí puede utilizarlo para identificar una combinación nueva, pero idealmente ejecuta métricas certificadas en lugar de recrear sus fórmulas. Este router es una propuesta arquitectónica, no funcionalidad implementada actualmente. Ver la [vista lógica](architecture.md#1-vista-lógica).
## 7. Casos que ilustran el valor
- [Caso 2](../use-cases/02-cliente-360/README.md), customer identity: CRM, web_ref, card_ref y billing_ref representan identidades relacionadas; el grafo puede hacer explícito el puente.
- [Caso 3](../use-cases/03-cliente-activo/README.md), active customer: Marketing usa 90 días y Finance 12 meses de facturas contabilizadas. Se requiere contexto o aclaración.
- [Caso 4](../use-cases/04-preguntas-sin-datos/README.md), ROAS: sin gasto publicitario no es calculable; descuentos comerciales no son sustituto. La ontología puede expresar esta limitación, pero el consumidor debe respetarla.
- [Caso 1](../use-cases/01-ingresos-netos/README.md), net revenue: propietario Finance, fecha contable y cálculo aprobado. Un nombre común no garantiza una definición común.
## 8. Desacoplamiento y gobierno
```mermaid
flowchart LR
 F[Finance dashboard] --> K[Knowledge service]
 A[Business agent] --> K
 P[Business API] --> K
 K --> M[Metric registry]
 K --> G[Concept and relationship graph]
 M --> S[Validated SQL]
 S --> D[(Enterprise data)]
```
La autoridad no tiene por qué ser un equipo central único; los dominios pueden ser propietarios de sus definiciones. Una certificación es metadato hasta que el runtime impone su uso. El versionado y la trazabilidad permiten revisar cambios sin replicar conocimiento por consumidor.
## 9. Criterio de adopción
Para CRUD, reporting fijo y métricas conocidas, preferir mecanismos deterministas. Para agentes generalistas, análisis entre dominios y necesidades nuevas, investigar si el conocimiento componible aporta valor. El caso real depende de calidad, gobierno, latencia, coste y complejidad. La ontología representa significado, SQL ejecuta cálculos, y el modelo razona sobre la intención. Son capacidades complementarias.

## 10. Lista de comprobación antes de adoptar

Una ontología merece la inversión cuando se cumplen varias de estas condiciones. Son las mismas que plantea la documentación de NVIDIA, contrastadas con los casos de la PoC:

| Condición | Caso que lo muestra |
|---|---|
| Las preguntas son variadas, abiertas o ambiguas | 1, 3 |
| Los datos están repartidos en sistemas con definiciones solapadas o en conflicto | 1, 2 |
| Las definiciones deben reutilizarse y gobernarse entre equipos y agentes | 1, 7 |
| El modelo no puede llevar toda la documentación en su contexto | 2 |
| Hay que saber decir "no se puede" | 4 |
| La misma definición tiene que servir en varias plataformas (agentes, Snowflake, BI) | 8 |

Y no la merece, o no todavía, cuando:

| Condición | Caso |
|---|---|
| Las preguntas y fórmulas son conocidas de antemano | 5 |
| Se necesita escribir datos o latencia de milisegundos | 5 |
| El problema es de calidad o ausencia de datos | 6 |
| No hay responsables de dominio dispuestos a curar y certificar | 7 |
| Se espera que el formato de intercambio (Ossie) lleve el gobierno o viaje sin pérdidas | 8 |

## 11. Cómo se mide el valor

En lugar de un benchmark genérico, cada caso compara las interpretaciones posibles de una pregunta de negocio (SQL determinista) con lo que responde el agente, antes y después de curar la ontología. El resultado no es solo acierto o fallo: es **qué definición ha usado**. Ver [use-cases/README.md](../use-cases/README.md).
