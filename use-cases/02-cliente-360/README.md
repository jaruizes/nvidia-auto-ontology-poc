# Caso 2. Cliente 360 entre sistemas

**Responsable:** CRM y Atención al cliente · **Problema:** la misma persona tiene un identificador distinto en cada sistema · **Veredicto:** ✅ la ontología aporta

## Contexto

Atención al cliente quiere saber cuánto ha facturado un cliente este año en todos los canales. El cliente existe en el CRM (`CUST-42`), en la web (`USR-42`), en la tarjeta de fidelización de tienda (`CARD-42`) y en facturación (`BILL-42`). No hay claves foráneas entre esquemas: cada sistema se compró o se construyó por separado, como en casi cualquier empresa.

El puente es `crm.customer_identities`, pero nada en el esquema dice que `web_ref` corresponde a `ecommerce.orders.user_id` o que `card_ref` corresponde a `pos.tickets.card_ref`.

## Evidencia sin ontología

`make case-evidence CASE=2`:

| Interpretación | Valor | Desviación |
|---|---:|---:|
| **CRM: facturación contabilizada de CUST-42 en 2026 vía billing_ref, menos abonos** | **1.898** | referencia |
| Suponer que `user_id = customer_id` | 0 | −100 % |
| Solo canal web, vía identidad (con IVA) | 757,46 | −60,1 % |
| Web + tienda vía identidad (con IVA, sin devoluciones) | 2.308,68 | +21,6 % |
| Clientes omnicanal en 2026 | 1.873 | |
| Omnicanal cruzando `user_id` con `card_ref` directamente | 0 | |

El fallo típico no es un error de SQL: es un resultado vacío o parcial que parece plausible.

## Qué aporta la ontología

- **Relaciones** explícitas entre identidades, aunque no existan FK. NVIDIA infiere algunas a partir de los datos; el contrato curado documenta las que faltan.
- Un **concepto** "Customer" que dice que el cliente es la persona del CRM, no la cuenta web, y que las ventas anónimas no se pueden atribuir.
- Una **métrica** `Identified Purchases` que ya resuelve el puente para web y tienda, reutilizable para omnicanal, actividad o segmentación.

Este es el caso donde una ontología aporta más frente a una capa semántica de BI: el problema no es una fórmula, es **cómo se conectan** conceptos que viven en sistemas distintos.

## Qué no resuelve

- No crea el dato de identidad. Si el CRM no tuviera la tabla puente, no habría nada que modelar (ver caso 6).
- v1.4.0 no tiene un endpoint para crear una relación suelta, pero sí importa modelos completos. `make knowledge-bridges-apply` carga los puentes de identidad como FK semánticas: unen las islas del grafo y el agente las usa para decidir los joins. Sin ese paso, los puentes solo viven en descripciones y en el SQL de las métricas. Probado en NVIDIA: tras cargarlos, tiendas, web, finanzas e inventario quedan conectados en el grafo.
- Marketing sigue suelto, y es correcto: `campaign_redemptions.transaction_ref` apunta a un pedido web o a un ticket de tienda según `channel`. Esa referencia polimórfica no cabe en una FK; una FK hacia una sola tabla haría que el agente uniera mal la mitad de los canjes. La regla vive en la descripción del concepto (contrato 1.4.0). No todo el conocimiento es una relación.

## Cómo reproducirlo

```sh
make case-evidence CASE=2
make case-ask CASE=2
```

Arquitectura ejercitada: relación y mapeo en la [vista lógica](../../docs/architecture.md#1-vista-lógica).
