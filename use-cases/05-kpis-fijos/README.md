# Caso 5 (contraejemplo). KPIs fijos y operaciones

**Responsable:** Operaciones · **Problema:** ninguno que necesite una ontología · **Veredicto:** ❌ no aporta; usa SQL, vistas o una API

## Contexto

El dashboard diario de Operaciones muestra siempre lo mismo: productos activos, pedidos pendientes, stock disponible. La aplicación operacional (el Workspace de este repo) da de alta clientes, pedidos y casos de soporte.

## Evidencia

`make case-evidence CASE=5` calcula los KPIs con SQL directo:

| KPI | Valor | Tiempo |
|---|---:|---:|
| Productos registrados | 2.500 | ~1 ms |
| Pedidos online pendientes | 815 | ~1 ms |
| Stock disponible a 31/12/2026 | 2.920.750 | ~2 ms |

`make case-ask CASE=5` hace las mismas preguntas al agente tres veces cada una (`repeat: 3`). Lo que se mide:

- **Latencia:** el agente encadena varias llamadas a modelos; la documentación de NVIDIA habla de decenas de segundos por respuesta, frente a milisegundos del SQL.
- **Consistencia:** la misma pregunta puede producir SQL distinto entre intentos. Un dashboard necesita el mismo número cada vez.
- **Coste:** cada respuesta consume tokens de varios modelos. El SQL no.

## Por qué la ontología no aporta aquí

- La pregunta es conocida de antemano y la fórmula también. No hay nada que interpretar.
- La aplicación operacional escribe datos: eso es transaccional y no debe pasar por un LLM. En la [arquitectura](../../docs/architecture.md#1-vista-lógica) la aplicación va directa a la base de datos.
- Si el KPI tiene una definición delicada (stock *disponible* = existencias − reservas a una fecha), lo correcto es una vista o métrica certificada que el dashboard consume directamente. La ontología puede **documentar** esa misma métrica para los agentes, pero el dashboard no debería depender de ella.

## Cómo reproducirlo

```sh
make case-evidence CASE=5
make case-ask CASE=5            # 3 intentos por pregunta
make workspace-start            # http://localhost:14200
```
