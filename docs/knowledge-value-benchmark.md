# Knowledge Value Benchmark
## Objetivo
Determinar cuánto aporta la representación del conocimiento y cuánto corresponde al motor que lo consume. No asumir que una ontología gana. SQL determinista sigue siendo la mejor referencia para cálculos conocidos.
## Escenarios
| Estrategia | Motor | Contexto |
|---|---|---|
| raw | Agente Python + Nemotron | DDL físico |
| documented | Mismo agente | DDL + reglas de negocio |
| semantic-layer | Mismo agente | DDL + reglas + vistas y contratos |
| ossie | Mismo agente | DDL + YAML Ossie automático sin extensión propietaria |
| ontology | Agente NVIDIA | Ontología automática nativa |
| enriched | Pendiente PR8 | Conocimiento revisado |
Los primeros cuatro comparten prompt y modelo. La comparación native vs reference no aísla solo la ontología: retrieval, planificación y número de llamadas difieren. El escenario semantic-layer tiene reglas explícitas; Ossie automático no. Es una comparación de capacidades y no de representaciones con contenido idéntico.
```mermaid
flowchart TD
 Q[50 preguntas] --> R[Agente de referencia]
 Q --> N[NVIDIA nativo]
 A[DDL] --> R
 B[Reglas] --> R
 C[Vistas semánticas] --> R
 O[Ossie sin extensión] --> R
 S[Semantic Store] --> N
 R --> V[Validador SQL]
 V --> D[(PostgreSQL aislado)]
 N --> D
 G[Gold SQL independiente] --> D
 D --> E[Evaluación y dashboard]
```
## Ejecución
1. Crear proyecto kv-* independiente usando seed determinista y puertos privados. UI NVIDIA 13001 si se necesita.
2. Calcular Gold SQL antes de ejecutar agentes; nunca se incluye en sus prompts.
3. Para native/Ossie, compilar 27 tablas y guardar exportación automática. Modelo creador Super por defecto, consumidor Lightning.
4. Ejecutar estrategias con las mismas preguntas. Las vistas tradicionales se crean al final, después de las pruebas native y Ossie, para no contaminar descubrimiento.
5. Cada consulta de referencia se valida con SQLGlot y ejecuta con rol lector, transacción read-only, timeout y límite de filas. El agente NVIDIA utiliza su propia ejecución con rol lector.
6. Guardar evidencia por pregunta, estado, latencia y usage del endpoint de referencia si existe.
7. Generar HTML autónomo y limpiar contenedores en éxito. Volúmenes conservados. Fallos de infraestructura retienen recursos para diagnóstico.
```mermaid
sequenceDiagram
 participant B as Benchmark
 participant D as PostgreSQL aislado
 participant N as NVIDIA
 participant R as Agente referencia
 B->>D: Seed 27 tablas
 B->>D: Gold SQL
 B->>N: Compilar y exportar
 B->>N: Evaluación nativa
 B->>R: Raw, documented, Ossie
 R->>D: SQL validado
 B->>D: Crear vistas semánticas
 B->>R: Traditional semantic layer
 R->>D: SQL validado
 B->>B: JSON y dashboard
```
## Preguntas y evaluación
50 preguntas: 5 básicas, 10 métricas, 10 multidominio, 10 composición, 5 temporales, 5 ambigüedad y 5 no resolubles. 40 numéricas y 10 cualitativas. Los casos holdout están marcados en cases.json: no deben utilizarse para decidir el enriquecimiento. Están visibles en el repo, no son un conjunto ciego. Los resultados numéricos comparan escalar con tolerancia 0,005; resultados con múltiples columnas sin alias value son errores de forma, no necesariamente errores semánticos. Los cualitativos requieren revisión humana con rúbrica, no se califican automáticamente. No se mide equivalencia general de SQL; coincidencia de valor no demuestra corrección universal.
## Uso
```sh
export NVIDIA_API_KEY="nvapi-..."
make benchmark-test
make benchmark-all BENCHMARK_ARGS="--limit 2"
make benchmark-all
make benchmark-raw BENCHMARK_ARGS="--model super --split holdout"
make benchmark-documented
make benchmark-semantic-layer
make benchmark-ossie
make benchmark-ontology
make benchmark-dashboard
open benchmarks/results/dashboard.html
```
Cada comando individual crea un entorno separado con el mismo seed; para comparación directa preferir benchmark-all. 250 preguntas por ejecución completa de cinco estrategias, más llamadas internas NVIDIA. En el futuro enriched se añadirá como sexto escenario. El orden de ejecución es fijo y puede sesgar latencia, repetir y alternar en pruebas posteriores.
## Seguridad y límites
No toca Business Lab ni sus datos. Los dumps/env no se versionan; resultados están ignorados. La validación SQL es deliberadamente restrictiva y puede rechazar consultas válidas; los errores quedan separados. No es un sandbox para SQL hostil en producción. La telemetría usage es la devuelta por la API; no se estima el consumo nativo sin datos. El coste monetario, evaluación cualitativa automática, reintentos/resume y validación Docker end-to-end siguen pendientes. El agente referencia devuelve explicación del plan y filas, no realiza una segunda llamada para verbalizar resultados. No se han ejecutado tests ni llamadas remotas durante autoría.
