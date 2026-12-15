# Caso 1. ¿Cuánto vendimos en noviembre?

**Responsable:** Finanzas · **Problema:** un mismo nombre, varias definiciones · **Veredicto:** ✅ la ontología aporta, si está curada

## Contexto

El comité de dirección pide "las ventas de noviembre". Comercial suma pedidos y tickets; Tiendas mira la caja; Finanzas cierra con facturas contabilizadas. Todos tienen datos, todos escriben SQL válido y todos dan cifras distintas. Nadie miente: cada uno usa una definición razonable para su trabajo.

En NovaRetail los pedidos y tickets incluyen IVA, las facturas no. Hay borradores, cancelaciones, devoluciones y abonos que se contabilizan en otra fecha.

## Evidencia sin ontología

`make case-evidence CASE=1` calcula cada interpretación con SQL determinista (sin LLM):

| Interpretación | Valor | Desviación |
|---|---:|---:|
| **Finanzas: facturas contabilizadas − abonos, sin IVA, por fecha contable** | **1.286.158** | referencia |
| Tiendas: suma de tickets (con IVA) | 1.323.419,35 | +2,9 % |
| Facturas emitidas, incluidos borradores, sin restar abonos | 1.424.573 | +10,8 % |
| Comercial: pedidos + tickets − devoluciones (con IVA) | 1.785.819,64 | +38,8 % |
| Comercial: pedidos + tickets (con IVA) | 1.816.876,71 | +41,3 % |

Escala por defecto (`DATA_SCALE=1`), verificado sobre el seed determinista.

En una ejecución previa contra NVIDIA v1.3.0 con la ontología **automática** (sin curar) y el modelo Lightning, el agente devolvió 1.323.419,35: la cifra de Tiendas. SQL correcto, definición equivocada. El modelo no tiene forma de saber que "ingresos netos" en esta empresa es una definición contable de Finanzas.

## Qué aporta la ontología

- Un **concepto** "Invoice" que dice que solo cuentan las contabilizadas, por `posted_at` y sin IVA.
- Una **métrica certificada** `NovaRetail: Net Revenue` con el SQL de Finanzas, que el agente recupera en lugar de inventarlo.
- **Linaje**: cada respuesta trae su SQL, y `case.py` dice qué interpretación ha usado el agente, no solo si acierta.
- **Reutilización**: la segunda pregunta ("solo canal tienda") obliga a componer la definición de Finanzas con un filtro nuevo. Sin métrica reutilizable, el agente vuelve a sumar tickets.

## Qué no resuelve

- No decide cuál es la definición correcta: eso lo hace Finanzas. La ontología la hace explícita y reutilizable.
- No garantiza que el agente la use. Hay que medirlo (`make case-ask CASE=1`) antes y después de curar.
- Para el dashboard mensual de Finanzas, una vista SQL certificada es más barata y más rápida (ver caso 5).

## Cómo reproducirlo

```sh
make case-evidence CASE=1            # solo SQL, sin NVIDIA
make case-ask CASE=1                 # borrador automático
make knowledge-apply VERSION=1.0.0   # curación
make case-ask CASE=1                 # mismo agente, con conocimiento curado
```

Arquitectura ejercitada: concepto, métrica y linaje en la [vista lógica](../../docs/architecture.md#1-vista-lógica); flujo de respuesta en la [vista dinámica](../../docs/architecture.md#32-cómo-se-responde-una-pregunta).
