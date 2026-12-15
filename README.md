# Ontologías en la empresa: cuándo sí y cuándo no

PoC basada en [NVIDIA Auto-Ontology](https://github.com/NVIDIA/auto-ontology) v1.4.0 sobre **NovaRetail**, una empresa de retail sintética con seis sistemas (CRM, e-commerce, tiendas, finanzas, inventario y marketing) y los problemas habituales: identificadores distintos por sistema, importes con y sin IVA, definiciones en conflicto y datos que faltan.

No es un benchmark ni un "hello world". Son ocho casos de uso que responden a tres preguntas:

1. **¿Para qué y por qué** hace falta una ontología?
2. **¿Qué problemas resuelve y cuáles no?**
3. **¿Cuál es su ciclo de vida?** Cómo se crea, se cura, se actualiza y se depreca.

## La respuesta corta

Una ontología no calcula ni sustituye al SQL. Hace explícito **qué significan los datos**, cómo se conectan y qué definición es la oficial, para que un agente no tenga que adivinarlo. Aporta cuando las preguntas son abiertas y los datos están repartidos en sistemas con definiciones que chocan. No aporta cuando la pregunta y la fórmula se conocen de antemano, ni cuando el problema es que faltan datos. Y solo funciona si alguien la gobierna.

| # | Caso | ¿Ontología? | Evidencia |
|---|---|---|---|
| 1 | [¿Cuánto vendimos en noviembre?](use-cases/01-ingresos-netos/README.md) | ✅ Sí, curada | Cinco cifras válidas para "ventas", de 1,29 M a 1,82 M |
| 2 | [Cliente 360 entre sistemas](use-cases/02-cliente-360/README.md) | ✅ Sí | Sin el puente de identidades, el resultado es 0 o un 60 % menos |
| 3 | [¿Cuántos clientes activos?](use-cases/03-cliente-activo/README.md) | ✅ Sí, para hacer visible la ambigüedad | Marketing 1.807, Finanzas 2.096 |
| 4 | [Preguntas sin datos](use-cases/04-preguntas-sin-datos/README.md) | ✅ Sí, si declara lo que falta | Un ROAS de 80x inventado con descuentos |
| 5 | [KPIs fijos y operaciones](use-cases/05-kpis-fijos/README.md) | ❌ No | SQL en milisegundos; el agente tarda decenas de segundos por respuesta, según NVIDIA |
| 6 | [Datos incompletos](use-cases/06-calidad-de-datos/README.md) | ❌ No lo arregla | 12,9 % de ventas en tienda sin cliente |
| 7 | [Ciclo de vida](use-cases/07-ciclo-de-vida/README.md) | ⚠️ Solo con gobierno | Cambio de esquema, de definición y retirada |
| 8 | [Una definición, varias plataformas](use-cases/08-ossie-multiplataforma/README.md) | ⚠️ Ossie comparte el contenido, no el gobierno | Por Snowflake llegan las 10 métricas pero reescritas; por NVIDIA se pierden 9 de 10 |

Las cifras salen de `make case-evidence` y `make ossie-roundtrip` sobre el seed determinista. Las respuestas del agente se obtienen con `make case-ask` y dependen de cada ejecución.

## Documentación

| Documento | Para qué |
|---|---|
| [Arquitectura cognitiva](docs/architecture.md) | Vistas lógica, física y dinámica con NVIDIA Auto-Ontology |
| [Ciclo de vida de principio a fin](docs/lifecycle.md) | De las tablas al borrador, la curación, la publicación y el mantenimiento, con comandos |
| [Cuándo usar una ontología](docs/when-to-use.md) | El razonamiento, las alternativas y la lista de comprobación |
| [Qué modelo usar para crear y para consultar](docs/model-choice.md) | Hipótesis sobre modelo potente o ligero en cada fase y cómo comprobarlas |
| [Glosario](docs/glossary.md) | Catálogo, capa semántica, knowledge graph, ontología… |
| [Casos de uso](use-cases/README.md) | Índice y cómo leer los resultados |
| [Despliegue](docs/deployment.md) | Instalación, conexiones, MCP y seguridad |
| [Reglas de negocio](docs/business-rules.md) | Las definiciones "oficiales" de NovaRetail (no se dan a la ingesta automática) |

## Puesta en marcha

Requiere Docker Compose ≥ 2.24.4, Make, Python 3.11+ y una clave de [build.nvidia.com](https://build.nvidia.com).

```sh
make setup                  # submódulo NVIDIA y ficheros de configuración
# editar .env e infrastructure/auto-ontology.env
make lab-start              # NovaRetail + NVIDIA; siembra datos solo si la base está vacía
make lab-compile            # borrador automático de la ontología
make case-evidence CASE=1   # evidencia SQL, sin NVIDIA
make case-ask CASE=1        # misma pregunta al agente de NVIDIA
make mcp-start              # opcional: la misma ontología para Claude, Cursor u otro agente
```

## Demo: la app de negocio que no se entera del cambio

La idea de fondo de la PoC: varios sistemas con su propio modelo SQL, una capa de conocimiento encima y aplicaciones de negocio que solo hablan con esa capa. Cuando el modelo SQL cambia, se actualiza la ontología y las aplicaciones siguen funcionando sin tocar su código.

```sh
make app-reset                    # fuente y ontología en la versión 1.0.0
make app-start                    # http://localhost:14300, Copiloto de campañas
make app-change VERSION=1.1.0     # en otra terminal: cambia el esquema y publica la ontología nueva
```

La app con ontología pasa sola a la versión nueva y da el mismo resultado; la misma operación con SQL fijo falla. Guion completo y límites en [applications/campaign-copilot](applications/campaign-copilot/README.md).

## Demo visual de los casos

```sh
make demo                   # http://localhost:14200, sin NVIDIA ni base de datos
make demo-data              # opcional: regenera los datos desde la base y los resultados guardados
```

Cuatro vistas: los casos con su evidencia, el grafo de la ontología por versión, el ciclo de vida (qué nace, se revisa, se depreca y se retira) y lo que sobrevive al compartirla con Ossie.

`make help` lista todos los comandos. `make test` ejecuta los tests sin Docker ni NVIDIA.

## Estructura

```
use-cases/       ocho casos: README + case.yaml (interpretaciones SQL y preguntas)
knowledge/       contrato curado y versionado (since / deprecated_in / retired_in), su aplicación a NVIDIA y su exportación a Ossie
scripts/         cliente NVIDIA, ejecutor de casos, ciclo de vida, pipeline de cambio, ida y vuelta por Ossie
data/            esquema y seed determinista de NovaRetail
applications/    app de negocio (campaign-copilot) y demo visual estática (demo)
infrastructure/  NVIDIA Auto-Ontology v1.4.0 (submódulo) y override de red
```

## Límites

Datos sintéticos y reglas contables simplificadas. NVIDIA cubre hoy datos estructurados (text-to-SQL); los documentos quedan fuera. El router de intención de la arquitectura está descrito, no implementado. Las respuestas cualitativas (aclarar, negarse) se revisan a mano.
