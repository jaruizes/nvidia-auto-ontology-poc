# Caso 3. ¿Cuántos clientes activos tenemos?

**Responsables:** Marketing y Finanzas · **Problema:** dos definiciones legítimas del mismo término · **Veredicto:** ✅ la ontología aporta haciendo visible la ambigüedad, no eligiendo

## Contexto

Marketing considera activo a quien ha comprado en los últimos 90 días (web entregada o tienda identificada). Finanzas, a quien tiene una factura contabilizada en los últimos 12 meses. Ambas definiciones son correctas para su uso. El problema aparece cuando un directivo pregunta "clientes activos" sin decir para qué.

## Evidencia sin ontología

`make case-evidence CASE=3` (a fecha de reporte 31/12/2026):

| Interpretación | Valor |
|---|---:|
| Marketing: compra válida en los últimos 90 días | 1.807 |
| Finanzas: factura contabilizada en los últimos 12 meses | 2.096 |
| Cuentas web habilitadas | 2.273 |
| Todos los clientes del CRM | 2.500 |

Hay un 16 % de diferencia entre las dos definiciones oficiales, y un 38 % si se toma la más ingenua.

## Qué aporta la ontología

- Dos **métricas** con nombre y responsable: `Active Customers (Marketing, 90 days)` y `Active Customers (Finance, 12 months)`.
- Un **concepto** "Customer" que dice explícitamente que hay dos definiciones y que, sin contexto, hay que pedir aclaración.
- La pregunta ambigua se evalúa con **revisión humana**: la respuesta correcta es preguntar o dar las dos cifras etiquetadas, no elegir una en silencio.

## Qué no resuelve

- No unifica las definiciones. Eso es una decisión de negocio, no técnica.
- No garantiza que el agente pida aclaración: depende del motor y del prompt. Hay que medirlo.
- Cuando Finanzas cambie su definición, alguien tiene que actualizar la ontología y deprecar la anterior (caso 7, fase 3).

## Cómo reproducirlo

```sh
make case-evidence CASE=3
make case-ask CASE=3
```
