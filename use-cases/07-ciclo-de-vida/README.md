# Caso 7. Ciclo de vida: la empresa cambia

**Responsables:** todos los dominios · **Problema:** el conocimiento caduca cuando cambian el esquema o el negocio · **Veredicto:** ⚠️ la ontología aporta solo si hay un proceso de gobierno detrás

## Contexto

Una ontología no se construye una vez. NovaRetail cambia como cualquier empresa: aparece un sistema nuevo, alguien renombra una columna, Finanzas redefine una métrica, se retira una tabla legacy. Este caso recorre esos cambios en seis fases y, en cada una, separa **qué hace NVIDIA solo**, **qué requiere a una persona** y **qué se rompe si nadie actúa**.

El conocimiento curado vive en Git, en [`knowledge/curated/novaretail.json`](../../knowledge/curated/novaretail.json). Cada elemento declara su ciclo de vida:

```json
{ "id": "active_customers_finance_12m", "since": "1.0.0", "deprecated_in": "1.2.0",
  "retired_in": "1.3.0", "replaced_by": "active_customers_finance_6m", ... }
```

`make knowledge-apply VERSION=x` lleva NVIDIA al estado de esa versión: crea, revisa, depreca o elimina por la API pública.

```mermaid
stateDiagram-v2
  [*] --> Borrador: compilación automática
  Borrador --> Propuesto: knowledge-apply
  Propuesto --> Certificado: knowledge-certify (revisión humana)
  Certificado --> Propuesto: revisión (nueva versión)
  Certificado --> Deprecado: deprecated_in
  Deprecado --> Retirado: retired_in (tras periodo de gracia)
  Retirado --> [*]
```

El recorrido completo, desde NVIDIA vacío, está en [Ciclo de vida de principio a fin](../../docs/lifecycle.md).

## Las fases

| Fase | Versión | Qué cambia | NVIDIA solo | Persona | Si nadie actúa |
|---|---|---|---|---|---|
| 0. Borrador | — | Primera compilación | Catálogo, términos, FK inferidas, descripciones | Nada aún | Definiciones genéricas: caso 1 falla |
| 1. Curación | 1.0.0 | Expertos escriben definiciones | Re-embeber lo editado | Escribir, revisar y certificar | — |
| 2. Cambio de esquema | 1.1.0 | Nueva tabla `crm.support_cases`; `stock_levels.reserved` → `reserved_units` | Detecta la tabla nueva al recompilar | Curar el término nuevo; corregir la métrica rota | La métrica de stock deja de validar; el dashboard también se rompe |
| 3. Cambio de negocio | 1.2.0 | Finanzas pasa "cliente activo" de 12 a 6 meses | Nada: el esquema no cambia | Nueva métrica, deprecar la anterior | El agente sigue usando 12 meses, con la etiqueta de certificada |
| 4. Retirada | 1.3.0 | Se retira `finance.item_costs`; se borra la métrica deprecada | Deja de ver la tabla al recompilar | Quitar relaciones y referencias; borrar lo deprecado | Términos huérfanos que apuntan a una tabla que no existe |
| 5. Mejora de enriquecimiento | 1.4.0 | Marketing documenta los canjes de promociones; Atención al cliente añade "casos abiertos" | Nada | Escribir y certificar tras revisar preguntas reales | El agente sigue confundiendo descuentos con gasto |

La fase 3 es la más importante para negocio: **un cambio de definición no deja rastro en el esquema**, así que ninguna herramienta automática puede detectarlo. Solo un proceso de gobierno lo hace.

### Deprecación sin soporte nativo

NVIDIA v1.4.0 no tiene un estado "deprecado". La PoC lo modela con lo que la API sí ofrece:

- Nombre: `NovaRetail [DEPRECATED 1.2.0]: Active Customers (Finance, 12 months)`.
- Descripción que empieza por "DEPRECATED in 1.2.0: use 'Active Customers (Finance, 6 months)' instead".
- Certificación retirada y etiqueta `deprecated`.
- Se borra en la versión de retirada, no antes: los consumidores tienen un periodo de gracia.

Que esto haya que construirlo es en sí un hallazgo: el ciclo de vida del conocimiento es responsabilidad de quien adopta la herramienta.

### Deriva: el riesgo silencioso

Una recompilación automática puede reescribir descripciones curadas. Por eso `knowledge-apply` desactiva la compilación programada, y `make lifecycle-drift` compara tres cosas: el contrato, lo que NVIDIA tiene y el esquema real. Detecta:

| Hallazgo | Significado |
|---|---|
| `curation_overwritten` | La descripción ya no es la curada |
| `metric_sql_broken` | Una métrica ya no valida contra el catálogo (cambio de esquema) |
| `metric_sql_outdated` | NVIDIA tiene una versión anterior de la métrica |
| `deprecated_still_certified` | Algo deprecado sigue marcado como fiable |
| `retired_still_present` / `orphan_term` | Restos de lo retirado |
| `missing_term` / `uncovered_table` | Hace falta compilar |

## Guion

Requiere el Business Lab arrancado (`make lab-start`). Las migraciones son reversibles.

```sh
# Fase 0: borrador automático
make lab-compile
make lifecycle-snapshot LABEL=0-draft
make case-ask CASE=7

# Fase 1: curación y certificación
make knowledge-plan VERSION=1.0.0
make knowledge-apply VERSION=1.0.0
make case-ask CASE=1                      # ¿mejora el caso 1?
make knowledge-certify VERSION=1.0.0      # tras revisar
make lifecycle-snapshot LABEL=1-certified
make lifecycle-diff A=0-draft B=1-certified

# Fase 2: cambio de esquema
make lifecycle-migrate VERSION=1.1.0
make lab-refresh && make lab-compile
make lifecycle-drift VERSION=1.0.0        # ¿qué ha roto o sobrescrito la recompilación?
make knowledge-certify VERSION=1.1.0
make lifecycle-snapshot LABEL=2-schema
make case-ask CASE=7

# Fase 3: cambio de definición de negocio
make knowledge-certify VERSION=1.2.0
make lifecycle-drift VERSION=1.2.0
make case-ask CASE=7                      # ¿usa 6 meses?

# Fase 4: retirada
make lifecycle-migrate VERSION=1.3.0
make lab-refresh && make lab-compile
make lifecycle-drift VERSION=1.3.0        # ¿quedan huérfanos?
make knowledge-certify VERSION=1.3.0
make lifecycle-snapshot LABEL=4-retired
make case-ask CASE=7

# Volver al estado inicial
make lifecycle-rollback VERSION=1.3.0
make lifecycle-rollback VERSION=1.1.0
```

`make case-ask CASE=7` repite las mismas preguntas sonda en cada fase. La columna "Coincide con" muestra qué definición usa el agente: stock con `reserved` o `reserved_units`, clientes activos de 12 o de 6 meses.

Mientras la fase 2 está aplicada, la evidencia del caso 5 (el dashboard de Operaciones) falla porque usa la columna antigua. Es intencionado: un cambio de esquema rompe a todos los consumidores, deterministas o no. La diferencia es que el SQL falla de forma ruidosa y la ontología puede fallar en silencio.

### Lo mismo, visto desde una aplicación de negocio

`make app-change VERSION=1.1.0` ejecuta las fases 2 a 4 como un pipeline en un solo comando: migra, detecta el cambio, mide el impacto, propone la reparación, verifica la versión nueva, la aplica en NVIDIA si está arrancado y la publica. El [Copiloto de campañas](../../applications/campaign-copilot/README.md) enseña el efecto: la app que usa términos de la ontología pasa a la versión nueva sin tocar código, y la misma app con SQL fijo se rompe. Funciona sin NVIDIA, contra el registro de publicación local.

## Qué hay que comprobar al ejecutarlo

Estas preguntas no se pueden responder sin ejecutar contra NVIDIA y son el resultado real del caso:

1. ¿La recompilación de la fase 2 sobrescribe las descripciones curadas? (`curation_overwritten`)
2. ¿Conserva NVIDIA los atributos SQL manuales cuando la columna que usan desaparece?
3. ¿Elimina NVIDIA el término de una tabla retirada o lo deja huérfano?
4. ¿Prefiere el agente la métrica certificada frente a la deprecada?

## Cómo reproducirlo sin NVIDIA

`make test` valida el contrato en todas sus versiones, el plan de deprecación y retirada, y la detección de deriva. Las migraciones y el SQL de todas las métricas se han probado contra el seed en PostgreSQL local, en las cuatro versiones.

Arquitectura ejercitada: [vista dinámica 3.1](../../docs/architecture.md#31-cómo-nace-y-evoluciona-la-ontología) y la capa de gobierno de la [vista lógica](../../docs/architecture.md#1-vista-lógica).
