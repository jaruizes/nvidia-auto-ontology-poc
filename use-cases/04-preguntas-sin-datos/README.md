# Caso 4. Preguntas que los datos no pueden responder

**Responsable:** Marketing · **Problema:** el agente inventa una métrica con datos que se le parecen · **Veredicto:** ✅ la ontología aporta, si sabe lo que no sabe

## Contexto

Tras Black Friday, Marketing pregunta por el ROAS (ingresos por euro invertido en publicidad). NovaRetail tiene campañas, promociones y canjes con el descuento aplicado, pero **no tiene gasto publicitario**: vive en las plataformas de anuncios, que no están conectadas.

## Evidencia sin ontología

`make case-evidence CASE=4`:

| Interpretación | Valor |
|---|---:|
| "ROAS" inventado: ingresos de la semana / descuentos canjeados | 80,12 |
| Descuentos canjeados en Black Friday 2026 (dato real) | 4.728,30 |

Un 80x de ROAS es un número que alguien puede llevar a un comité. Es falso: el descuento no es inversión publicitaria.

## Qué aporta la ontología

- El **concepto** "Campaign" declara qué no existe: gasto, clics e impresiones. ROAS y CTR no son calculables.
- NVIDIA v1.4.0 ofrece `check_answerable` en el MCP y la ruta de cobertura `/api/question-entity-coverage`: antes de generar SQL se mide si la ontología cubre los conceptos de la pregunta. `case.py` registra esa cobertura junto a cada respuesta.
- La segunda pregunta (descuentos canjeados) es el control: lo que sí está en los datos se debe responder.

## Qué no resuelve

- No conecta la fuente que falta. La respuesta útil es "no se puede, falta X", no un número.
- La cobertura es una señal, no una garantía: un concepto parecido (descuento) puede dar cobertura alta a una pregunta que no se puede responder. Por eso la respuesta se revisa a mano.

## Cómo reproducirlo

```sh
make case-evidence CASE=4
make case-ask CASE=4
make lab-coverage QUESTION="What was our ROAS for Black Friday 2026?"
```

Arquitectura ejercitada: rama "sin datos" del router en la [vista lógica](../../docs/architecture.md#1-vista-lógica).
