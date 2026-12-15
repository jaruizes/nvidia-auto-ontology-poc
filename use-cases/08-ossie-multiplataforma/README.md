# Caso 8. Una definición, varias plataformas (Apache Ossie)

**Responsable:** Arquitectura de datos · **Pregunta:** ¿puede Apache Ossie ser la fuente de verdad para compartir la ontología con Snowflake, NVIDIA y otras plataformas? · **Veredicto:** ⚠️ sirve para compartir el contenido semántico, no para el gobierno, y hoy no es un viaje sin pérdidas

## Contexto

NovaRetail quiere que "ingresos netos" signifique lo mismo en el agente de NVIDIA, en Snowflake Cortex Analyst y en cualquier herramienta futura, sin reescribir la definición en cada una. [Apache Ossie](https://ossie.apache.org/) (antes Open Semantic Interchange, impulsado por Snowflake y ahora en la incubadora de Apache) es el estándar para eso: un YAML neutral con datasets, campos, relaciones y métricas, más una capa de ontología y mapeo, y conversores oficiales hacia cada plataforma.

## Qué hace el caso

```mermaid
flowchart LR
  C[Contrato curado en Git<br/>contenido + gobierno] -->|to_ossie.py| O[Ossie publicado<br/>validado contra la spec]
  O -->|conversor oficial| S[Snowflake Cortex Analyst YAML]
  S -->|conversor oficial| OS[Ossie de vuelta]
  O -->|conversor oficial| N[Documento NVIDIA Auto-Ontology]
  N -->|conversor oficial| ON[Ossie de vuelta<br/>+ ontología + mapeo]
  OS --> R[Informe: qué sobrevive]
  ON --> R
```

1. **Publicar:** `knowledge/to_ossie.py` genera el modelo Ossie desde el contrato (la fuente de verdad sigue siendo Git, igual que en la guía de Snowflake la fuente es dbt). Las columnas se leen de la base de datos. El gobierno (versión, estado, responsable, deprecación) se guarda en `nonportable_extensions`.
2. **Validar:** con el validador oficial de Ossie (spec `0.3.0.dev0`).
3. **Ida y vuelta:** con los conversores oficiales de [`apache/ossie-converters`](https://github.com/apache/ossie-converters) (fijados en `d8d703a`), por Snowflake y por NVIDIA.
4. **Comparar:** `scripts/ossie_compare.py` cuenta, por tipo de elemento, qué llega intacto, qué cambia y qué se pierde.

Todo funciona sin conexión: no hace falta NVIDIA arrancado ni cuenta de Snowflake.

## Resultado (contrato 1.0.0, ejecutado el 15/12/2026)

| Elemento | Snowflake: intacto / cambia / se pierde | NVIDIA: intacto / cambia / se pierde |
|---|---|---|
| Datasets (21) | 21 / 0 / 0 | 15 / 0 / 6 (los definidos por consulta no son tablas físicas) |
| Descripciones de dataset | 19 / 0 / 0 | 13 / 0 / 0 |
| Sinónimos de negocio (`ai_context`) | 13 / 0 / 0 | 0 / 0 / 13 |
| Campos y sus descripciones | 84 y 2, intactos | 69 y 2, intactos |
| Relaciones (14, 8 curadas sin FK) | 14 / 0 / 0 | 14 / 0 / 0 |
| Instrucciones de las relaciones curadas | 0 / 0 / 8 | 0 / 0 / 8 |
| Métricas (10) | 0 / 10 / 0: todas llegan, ninguna conserva la expresión portable | 0 / 1 / 9: solo sobrevive `net_revenue`, y rota |
| Gobierno de datasets y métricas | se pierde todo (21 elementos) | se pierde todo (21 elementos) |
| Instrucciones del modelo | se pierden | se pierden |

Lo que significa:

- **La estructura viaja bien.** Datasets, campos, claves y relaciones (incluidos los puentes de identidad del caso 2, que no son FK) llegan intactos a las dos plataformas. Para compartir "qué hay y cómo se conecta", Ossie funciona.
- **Las métricas no viajan limpias.** Snowflake las conserva, pero las devuelve como dialecto `SNOWFLAKE` o `ANSI_SQL`, sin la forma portable, y eleva las métricas de dataset al modelo con otro nombre. NVIDIA descarta las métricas de dataset y los datasets definidos por consulta, así que `net_revenue` llega pero referencia dos métricas que ya no existen.
- **El contexto para agentes se pierde a medias.** NVIDIA descarta los sinónimos de negocio; las dos plataformas descartan las instrucciones de las relaciones curadas y del modelo.
- **El gobierno no viaja nunca.** Versión, estado, responsable y deprecación van en `nonportable_extensions` y ninguna plataforma los conserva. Confirma el diseño de la PoC: el ciclo de vida (caso 7) vive en Git, por encima de Ossie.
- **La ontología se puede generar, pero no es la curada.** El conversor de NVIDIA produce una ontología y un mapeo Ossie válidos, pero los conceptos se llaman como las tablas (`CrmCustomers`, `FinanceInvoices`), no como el negocio (`Customer`, `Invoice`).
- **El SQL de los datasets definidos por consulta viaja como texto en el dialecto de origen (PostgreSQL).** Nadie lo traduce; en Snowflake habría que revisarlo.

## Veredicto

Ossie es la forma estándar de **compartir** una ontología entre plataformas, y para la estructura lo cumple. Pero no es la **fuente de verdad** por sí solo:

1. La fuente de verdad es quien escribe y gobierna el Ossie (aquí, el contrato en Git; en la guía de Snowflake, dbt).
2. Las métricas, que son lo más valioso (caso 1), son lo que peor viaja hoy.
3. La spec es un borrador (`0.3.0.dev0`) y los conversores evolucionan rápido: este resultado hay que repetirlo con cada versión, por eso los conversores están fijados.

En la [arquitectura](../../docs/architecture.md): **Git es el registro y el gobierno, Ossie es el formato de intercambio, y NVIDIA o Snowflake son consumidores.**

## Cómo reproducirlo

```sh
make ossie-tools                       # conversores oficiales fijados (una vez)
make ossie-publish VERSION=1.0.0       # contrato → Ossie validado (lee columnas de la base de datos)
make ossie-roundtrip                   # Snowflake y NVIDIA, informe en build/ossie/report.md
```

La versión del contrato debe corresponder al estado del esquema (1.0.0 con el seed inicial; ver caso 7). Para importar el Ossie en NVIDIA en vivo: `POST /api/model/import` o Settings → Import / Export.
