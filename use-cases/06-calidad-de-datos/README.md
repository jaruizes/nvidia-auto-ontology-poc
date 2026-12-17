# Caso 6 (contraejemplo). Datos incompletos

**Responsables:** Tiendas y Finanzas · **Problema:** faltan datos, no significado · **Veredicto:** ❌ la ontología no lo arregla; como mucho, lo hace explícito

## Contexto

Marketing quiere el gasto en tienda por segmento de cliente. Pero uno de cada siete tickets no lleva tarjeta de fidelización: es una venta anónima que no se puede asignar a ningún cliente ni segmento. Además, hay facturas en borrador que aún no cuentan como ingreso.

## Evidencia

`make case-evidence CASE=6`:

| Medida | Valor |
|---|---:|
| Ventas en tienda 2026 (con IVA) | 5.710.081,96 |
| Ventas atribuibles a un cliente | 4.973.265,77 (−12,9 %) |
| % de ventas en tienda sin cliente | 12,9 % |
| Facturas en borrador emitidas en noviembre | 347 |

## Por qué la ontología no lo resuelve

- Ninguna definición recupera el 12,9 % de ventas anónimas. El dato no existe.
- Lo que sí puede hacer una ontología curada es **decirlo**: el concepto "Store Ticket" declara que `card_ref` nulo es anónimo, y la respuesta correcta a "gasto por segmento" advierte del hueco en lugar de repartirlo u ocultarlo.
- La solución real está aguas arriba: capturar la identidad en caja, reglas de calidad en origen, o aceptar el hueco y medirlo.

Una ontología sobre datos malos da respuestas malas con más confianza. Antes de invertir en semántica conviene medir la calidad de la fuente.

## Cómo reproducirlo

```sh
make case-evidence CASE=6
make case-ask CASE=6
```
