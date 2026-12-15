# Ciclo de vida de la ontología, de principio a fin

Este documento sigue la ontología de NovaRetail desde que solo existen los esquemas y las tablas, con NVIDIA vacío, hasta que se mantiene viva mientras el modelo de datos y el negocio cambian. Para cada paso dice quién lo hace, con qué comando, dónde queda guardado y qué se ve en la UI de NVIDIA.

```mermaid
flowchart LR
  A[Modelos SQL<br/>6 sistemas] -->|1. lab-compile| B[Borrador automático<br/>NVIDIA]
  B -->|2. PR al contrato| C[Enriquecimiento<br/>experto de dominio]
  C -->|3. knowledge-certify| D[Aplicado y certificado<br/>en NVIDIA]
  D -->|4. app-publish| E[Versión publicada<br/>registro + Ossie]
  E --> F[Consumo<br/>agente, MCP, apps, Snowflake]
  F -->|6. cambios| G{¿Qué cambia?}
  G -->|esquema| A
  G -->|definición de negocio| C
  G -->|mejora de enriquecimiento| C
```

## Dónde vive cada cosa

| Qué | Dónde | Quién escribe | Se ve en |
|---|---|---|---|
| Datos de negocio | PostgreSQL NovaRetail (`retail-data`) | Las aplicaciones operacionales | `make lab-sql` |
| Borrador y ontología en uso | Almacén semántico de NVIDIA (volumen de `novaretail-ontology`) | NVIDIA (compilación) y la PoC por API | UI de NVIDIA, http://localhost:3000 |
| Conocimiento curado, con versiones | `knowledge/curated/novaretail.json` en Git | Expertos de dominio, por PR | GitHub |
| Versión en vigor para las apps | `lab/registry/` | Pipeline `evolve.py`, tras verificar | App de negocio, `make app-status` |
| Copia portable | `build/ossie/novaretail-v<x>.yaml` | Pipeline (`to_ossie.py`) | Snowflake y otras plataformas |
| Copias de seguridad de cada aplicación | `lab/knowledge/<fecha>-v<x>/` (antes, después, diario) | `knowledge-apply` | Ficheros locales |

**Git es la fuente de verdad. NVIDIA es donde ese conocimiento se ejecuta.** Si los dos se separan, por ejemplo porque alguien edita en la UI o porque una recompilación pisa lo curado, `make lifecycle-drift` lo detecta.

## 0. Punto de partida: solo esquemas y tablas

```sh
make setup                      # submódulo NVIDIA y ficheros de configuración
make lab-wipe CONFIRM=si        # opcional: borra todo lo anterior (datos, ontología, publicaciones)
make lab-start                  # siembra NovaRetail si está vacío y arranca NVIDIA
```

NovaRetail son 6 esquemas y 27 tablas sin claves entre sistemas. NVIDIA arranca vacío: en la UI no hay términos.

## 1. Generar: NVIDIA analiza la base de negocio

```sh
make lab-compile
make lifecycle-snapshot LABEL=0-draft     # foto del borrador para comparar después
```

**Quién:** NVIDIA, sin intervención humana. Lee el catálogo (tablas, columnas, claves y muestras de datos), perfila, propone relaciones y genera un término por tabla con su descripción.

**En la UI:** unos 27 términos y el grafo de *Exploration*. Lo que no sabe se ve a simple vista: las tiendas, la web y las finanzas quedan en islas, porque nada en el esquema dice que la tarjeta de fidelización, el usuario web y el cliente del CRM son la misma persona.

## 2. Enriquecer: el experto añade lo que el esquema no dice

**Quién:** el responsable de cada dominio (Finanzas, Marketing, Operaciones…), con el equipo de datos o con un asistente de IA. El cambio es un PR al contrato, que otra persona revisa.

Cada elemento lleva la versión en la que nace (`since`):

```json
{ "id": "net_revenue", "name": "Net Revenue", "source": "finance.invoices", "since": "1.0.0",
  "description": "Signed posted invoice and credit note amounts excluding VAT...",
  "sql": "SELECT posted_at AS posting_date, amount AS value FROM finance.invoices WHERE status='POSTED' UNION ALL ..." }
```

| Elemento del contrato | Para qué | En NVIDIA se convierte en |
|---|---|---|
| `concepts` | Significado de una tabla, puentes entre sistemas, trampas (IVA, estados) | Descripción del término |
| `attributes` | Significado de una columna concreta | Atributo de columna, con nombre y descripción |
| `metrics` | La definición oficial y su SQL | *SQL Attribute* "NovaRetail: …" |
| `relationships` | Puentes que no son FK | FK semántica hacia el atributo de la columna clave (`make knowledge-bridges-apply`): arista en el grafo y join para el agente |
| `versions` | Qué cambia en cada versión, quién y cuándo | Etiquetas y nombres de lo deprecado |

```sh
make knowledge-plan VERSION=1.0.0         # qué se va a escribir en NVIDIA; no escribe nada
```

## 3. Aplicar y certificar

```sh
make knowledge-apply VERSION=1.0.0        # escribe en NVIDIA, sin certificar: para probar
make case-ask CASE=1                      # ¿responde mejor el agente?
make knowledge-certify VERSION=1.0.0      # tras revisar: escribe y marca como certificado
make knowledge-bridges VERSION=1.0.0      # plan de los puentes entre sistemas; no escribe
make knowledge-bridges-apply VERSION=1.0.0  # los importa como FK semánticas: las islas se unen
make lifecycle-snapshot LABEL=1-certified
make lifecycle-diff A=0-draft B=1-certified
```

**Qué pasa:**
- Todo se hace por la API pública. Antes de escribir se exporta la ontología completa y al terminar otra vez, junto con un diario de operaciones.
- La recompilación programada se desactiva, para que NVIDIA no pise lo curado. A partir de aquí, recompilar es una decisión explícita.

**En la UI:**
- Descripciones certificadas en los términos.
- SQL Attributes "NovaRetail: Net Revenue", "NovaRetail: Available Stock"…
- Tras `knowledge-bridges-apply`, aristas nuevas en *Exploration*: tiendas, web y finanzas conectadas con el cliente del CRM y con el inventario por SKU.
- "Total Line Cost" en `cost_amount`.

## 4. Publicar

```sh
make app-publish VERSION=1.0.0
make ossie-publish VERSION=1.0.0          # opcional: copia portable validada
```

Publicar es más que certificar. El pipeline ejecuta cada métrica contra la base actual y comprueba que los conceptos y relaciones existen. Solo entonces marca la versión como **en vigor**. Con NVIDIA arrancado, además vuelve a leer el esquema, recompila, aplica y certifica. Las aplicaciones leen siempre la versión en vigor.

## 5. Consumir

- **Agente de NVIDIA:** en la UI o con `make case-ask` / `make lab-ask QUESTION="…"`.
- **Otros agentes** (Claude, Cursor…): por MCP, con `make mcp-start`.
- **Aplicaciones de negocio:** `make app-start`. El Copiloto de campañas solo usa términos de la ontología.
- **Otras plataformas:** el YAML Ossie hacia Snowflake (caso 8).

## 6. Mantener viva la ontología

Hay tres tipos de cambio, y los tres pasan por el mismo pipeline: `make app-change VERSION=x`.

| Tipo | Ejemplo en la PoC | ¿Lo detecta una máquina? | Qué hace el pipeline |
|---|---|---|---|
| **Cambio de esquema** | 1.1.0: columna renombrada y tabla nueva. 1.3.0: tabla retirada | Sí: el esquema es distinto | Migra, detecta, mide el impacto, propone la reparación, verifica la versión curada y publica |
| **Cambio de definición de negocio** | 1.2.0: Finanzas pasa "cliente activo" de 12 a 6 meses | **No:** el esquema no cambia | Verifica y publica; la métrica antigua queda deprecada |
| **Mejora de enriquecimiento** | 1.4.0: Marketing documenta los canjes de promociones (no son gasto) y Atención al cliente añade "casos abiertos" | No hace falta: es conocimiento nuevo | Verifica y publica |

```sh
make app-change VERSION=1.1.0     # cambio de esquema
make app-change VERSION=1.2.0     # cambio de definición
make app-change VERSION=1.3.0     # retirada de tabla y de la métrica deprecada
make app-change VERSION=1.4.0     # mejora de enriquecimiento
make lifecycle-drift VERSION=1.4.0  # con NVIDIA: ¿coinciden contrato, NVIDIA y fuente?
make app-reset                    # vuelve a 1.0.0 para repetir
```

Cómo se añade una mejora (lo que hizo la 1.4.0):

1. Añadir la versión a `versions`, con fecha, responsable y motivo.
2. Añadir los elementos nuevos con `"since": "1.4.0"`. Si hay que cambiar uno existente, añadirle una entrada en `revisions`, sin editar el original.
3. Abrir un PR. Al fusionarlo, `make app-change VERSION=1.4.0`.

Cómo se depreca y retira algo:
- Se marca con `deprecated_in` y `replaced_by`. En NVIDIA queda con el prefijo "[DEPRECATED x]", sin certificar y con la etiqueta `deprecated`.
- En una versión posterior, `retired_in` lo borra.
- Entre las dos hay un periodo de gracia para quien aún lo use, y el pipeline avisa al retirarlo.

### Qué protege el pipeline

- **Nada se publica sin verificar.** Si una métrica no ejecuta, las apps siguen con la versión anterior.
- **La interfaz de las métricas es un contrato.** Si una versión cambia las columnas que devuelve una métrica, no se publica, porque rompería a las aplicaciones.
- **El arreglo de un renombrado se propone solo,** pero se publica la revisión curada, aprobada por una persona.

## Lo que falta o depende de NVIDIA

- **Relaciones por importación de modelo.** v1.4.0 no tiene un endpoint para crear una relación suelta. Los puentes se cargan exportando el modelo, añadiendo las FK semánticas e importándolo sin reemplazar (solo añade). Para deshacerlo se reimporta la copia de antes con reemplazo. Al retirar un puente, la importación no lo borra: desaparece cuando se retira la tabla.
- **No todo puente es una FK.** Los canjes de campañas apuntan a un pedido web o a un ticket de tienda según su canal. Esa referencia polimórfica se queda como regla en la descripción y no como relación; por eso Marketing sigue suelto en el grafo, y es lo correcto ([caso 2](../use-cases/02-cliente-360/README.md)).
- **Sin estado "deprecado" nativo.** Se modela con nombre, descripción, certificación y etiqueta.
- **Lo editado en la UI no vuelve a Git.** Se detecta como deriva, pero no se convierte en un PR.
- **Negocio no edita JSON.** El contrato es el formato en el que se guarda, no la herramienta de trabajo. La herramienta podría ser un asistente de IA que proponga el PR con evidencia, o el glosario que ya use la empresa.
- **Sin verificar con NVIDIA real:** los pasos que escriben en NVIDIA (3 y la parte NVIDIA de 4 y 6), la lectura de la app desde NVIDIA y las preguntas al agente. Lo verificado en local: SQL de todas las versiones, migraciones en ambos sentidos, pipeline completo de 1.0.0 a 1.4.0 y vuelta atrás, y la app antes y después de cada cambio.
