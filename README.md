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
| 8 | [Una definición, varias plataformas](use-cases/08-ossie-multiplataforma/README.md) | ⚠️ Ossie comparte el contenido, no el gobierno | Por Snowflake llegan las 8 métricas pero reescritas; por NVIDIA se pierden 7 de 8 |

Las cifras salen de `make case-evidence` y `make ossie-roundtrip` sobre el seed determinista. Las respuestas del agente se obtienen con `make case-ask` y dependen de cada ejecución.

## Documentación

| Documento | Para qué |
|---|---|
| [Arquitectura cognitiva](docs/architecture.md) | Vistas lógica, física y dinámica con NVIDIA Auto-Ontology |
| [Cuándo usar una ontología](docs/when-to-use.md) | El razonamiento, las alternativas y la lista de comprobación |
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

## Demo visual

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
scripts/         cliente NVIDIA, ejecutor de casos, ciclo de vida, ida y vuelta por Ossie, datos de la demo
data/            esquema y seed determinista de NovaRetail
applications/    demo visual estática (applications/demo)
infrastructure/  NVIDIA Auto-Ontology v1.4.0 (submódulo) y override de red
```

## Límites

Datos sintéticos y reglas contables simplificadas. NVIDIA cubre hoy datos estructurados (text-to-SQL); los documentos quedan fuera. El router de intención de la arquitectura está descrito, no implementado. Las respuestas cualitativas (aclarar, negarse) se revisan a mano.
