# Arquitectura cognitiva

Este documento describe cómo encaja una ontología en una arquitectura empresarial de agentes, primero en abstracto (vista lógica) y después tal y como se despliega en esta PoC con NVIDIA Auto-Ontology v1.4.0 (vista física). La vista dinámica muestra los dos flujos que importan: cómo nace y evoluciona el conocimiento, y cómo se responde una pregunta.

Los casos de uso de [`use-cases/`](../use-cases/README.md) ejercitan partes concretas de estas vistas; cada caso indica cuáles.

## 1. Vista lógica

La idea central es separar cuatro responsabilidades que un "chat con tus datos" suele mezclar:

| Capa | Pregunta que responde | En NovaRetail |
|---|---|---|
| **Datos** | ¿Qué información existe? | 6 dominios operacionales en PostgreSQL, sin FK entre ellos |
| **Conocimiento** | ¿Qué significa, dónde está, cómo se calcula, me puedo fiar? | La ontología: borrador automático + contrato curado |
| **Razonamiento** | ¿Qué quiere el usuario y cómo lo compongo? | Agente de NVIDIA (o cualquier agente vía MCP) |
| **Ejecución** | ¿Cómo obtengo un resultado correcto y reproducible? | SQL validado contra el catálogo, rol de solo lectura |

El LLM no calcula ni recuerda el negocio: interpreta la intención, recupera conocimiento y compone SQL que ejecuta un motor determinista. La ontología no ejecuta nada: describe.

```mermaid
flowchart TB
  subgraph C[Consumidores]
    direction LR
    BI[Dashboard / KPIs fijos]
    APP[Aplicación operacional]
    AG[Agentes: chat, Claude, Cursor, agentes internos]
  end
  subgraph R[Router de intención]
    K1{¿Qué tipo de petición?}
  end
  subgraph RZ[Razonamiento]
    PL[Agente: retrieve → run_sql → submit]
    CA[check_answerable / cobertura]
  end
  subgraph KN[Conocimiento: la ontología]
    direction LR
    CO[Concepto<br/>qué significa]
    MA[Mapeo<br/>dónde está]
    RE[Relación<br/>con qué conecta]
    ME[Métrica / atributo SQL<br/>cómo se calcula]
    LI[Linaje<br/>de dónde viene]
    CE[Certificación<br/>me puedo fiar]
  end
  subgraph EX[Ejecución determinista]
    V[Validación contra catálogo + rol lector + timeout]
  end
  subgraph D[Datos]
    DB[(Fuentes operacionales)]
  end
  subgraph G[Gobierno, transversal]
    direction LR
    OW[Responsables por dominio]
    VER[Contrato versionado en Git / Ossie]
    PER[Permisos]
  end
  BI -->|SQL / vista certificada| V
  APP -->|transacciones| DB
  AG --> K1
  K1 -->|métrica conocida| V
  K1 -->|combinación nueva| PL
  K1 -->|ambigua| U[Pedir aclaración]
  K1 -->|sin datos| X[Explicar el límite]
  CA --> K1
  PL --> KN
  PL --> V
  V --> DB
  G -.-> KN
```

Puntos clave:

- **El router es la frontera entre "cuándo sí" y "cuándo no".** Una métrica conocida no necesita un LLM (caso 5); una combinación nueva sí puede beneficiarse del conocimiento componible (casos 1 y 2); una pregunta ambigua o sin datos debe detenerse antes de generar SQL (casos 3 y 4). En esta PoC el router es conceptual: NVIDIA ofrece las piezas (`check_answerable`, cobertura, métricas SQL), pero el enrutado lo decide el consumidor.
- **Los seis elementos de la ontología** son los que define NVIDIA: concepto, mapeo, relación, métrica (atributo SQL), linaje y certificación. Las métricas certificadas son lo que evita que cada agente reinvente "ingresos netos".
- **La aplicación operacional no pasa por la ontología.** Escribir pedidos o facturas es transaccional y determinista; la ontología no es un sistema de registro.
- **El gobierno es transversal y humano.** Sin responsables por dominio que certifiquen y versionen, la ontología es un borrador automático que se degrada con cada cambio (caso 7).

### Dónde encaja Apache Ossie

La ontología no vive en una sola herramienta. En esta PoC se separan tres papeles (caso 8):

| Papel | Pieza | Qué guarda |
|---|---|---|
| Fuente de verdad y gobierno | Contrato en Git (`knowledge/curated`) | Definiciones, versiones, responsables, certificación, deprecación |
| Formato de intercambio | Apache Ossie (spec `0.3.0.dev0`) | Datasets, campos, relaciones, métricas, sinónimos e instrucciones |
| Consumidores | NVIDIA Auto-Ontology, Snowflake Cortex Analyst, otros | Su propia representación, generada con los conversores oficiales |

```mermaid
flowchart LR
  G[Contrato en Git<br/>fuente de verdad] -->|to_ossie.py| O[Ossie<br/>formato neutral]
  O -->|conversor| N[NVIDIA Auto-Ontology]
  O -->|conversor| S[Snowflake Cortex Analyst]
  O -->|conversor| X[Otras plataformas]
  G -->|API: aplicar y certificar| N
```

Ossie es el medio para compartir, no el registro: el gobierno viaja en extensiones que los conversores no conservan, y hoy el viaje pierde métricas (sobre todo hacia NVIDIA). Por eso NVIDIA se sigue alimentando también por API desde el contrato.

## 2. Vista física

Cómo se materializa en esta PoC. Todo corre en local con Docker; los modelos son remotos.

```mermaid
flowchart LR
  subgraph HOST[Máquina local, solo loopback]
    UI[Navegador<br/>localhost:3000]
    CLI[make / scripts Python<br/>case.py, lifecycle.py, knowledge/cli.py]
    WS[Demo estática<br/>localhost:14200]
    APP[App de negocio<br/>Copiloto de campañas<br/>localhost:14300]
    REG[(Registro de publicación<br/>lab/registry)]
    MCP[auto-ontology-mcp<br/>127.0.0.1:3003/mcp]
    EXT[Claude Desktop / Cursor]
  end
  subgraph NVN[Compose novaretail-ontology, red privada]
    FE[auto-ontology-frontend<br/>Next.js: UI, auth, API pública<br/>:3000]
    BE[auto-ontology<br/>FastAPI: agente text-to-SQL<br/>:3001 sin publicar]
    IN[ingestion-service<br/>FastAPI: ingesta y compilación<br/>:3002 sin publicar]
    SS[(postgres + pgvector<br/>catálogo, ontología, embeddings<br/>loopback :5436)]
  end
  subgraph NRN[Compose novaretail, red novaretail-network]
    OP[(PostgreSQL NovaRetail<br/>27+ tablas, 6 esquemas<br/>loopback :5434)]
  end
  subgraph CLOUD[build.nvidia.com]
    M1[REASONING / NON_REASONING<br/>nemotron-3.5-lightning]
    M2[EMBED nemotron-3.5-embed]
    M3[RERANK nemotron-3.5-rerank]
  end
  UI --> FE
  CLI -->|REST + sesión admin| FE
  CLI -->|SQL lector| OP
  CLI -->|demo_data.py: JSON| WS
  CLI -->|evolve.py: verifica y publica| REG
  APP -->|versión en vigor| REG
  APP -.->|KNOWLEDGE_SOURCE=nvidia| FE
  APP -->|SQL lector| OP
  EXT -->|MCP + OAuth| MCP --> FE
  FE --> BE
  FE --> SS
  BE --> IN
  BE --> SS
  IN --> SS
  BE -->|SQL como ontology_reader| OP
  IN -->|esquema y muestras| OP
  BE --> M1
  IN --> M1
  BE --> M2
  IN --> M2
  IN --> M3
```

| Componente | Imagen / origen | Responsabilidad | Exposición |
|---|---|---|---|
| `auto-ontology-frontend` | NVIDIA v1.4.0 | UI, autenticación, RBAC, API pública (`/api/*`) | `127.0.0.1:3000` |
| `auto-ontology` | NVIDIA v1.4.0 | Agente de respuesta, APIs de catálogo y ontología | Solo red privada |
| `ingestion-service` | NVIDIA v1.4.0 | Ingesta del catálogo y compilación semántica | Solo red privada (sin autenticación propia) |
| `postgres` (semántico) | NVIDIA v1.4.0 | Catálogo, ontología y embeddings en pgvector | `127.0.0.1:5436`, solo inspección |
| `auto-ontology-mcp` | NVIDIA v1.4.0 vía `uvx` | Herramientas MCP de solo lectura sobre la API pública | `127.0.0.1:3003` |
| `novaretail-db` | Este repo | Datos operacionales sintéticos | `127.0.0.1:5434` |
| Demo | Este repo | Vista estática de casos, ontología, ciclo de vida y Ossie | `127.0.0.1:14200` |
| Copiloto de campañas | Este repo | App de negocio que solo usa términos de la ontología | `127.0.0.1:14300` |
| Registro de publicación | Este repo (`lab/registry`) | Versión en vigor, verificada contra el esquema actual | Fichero local |
| Conversores Ossie | `apache/ossie-converters` (fijado) | Traducen Ossie a Snowflake y NVIDIA y de vuelta; sin conexión | CLI local |
| Contrato curado | Este repo, Git | Conocimiento experto versionado | Se aplica por API |

### Fronteras de seguridad

- **3001 y 3002 nunca se publican.** El backend confía en la identidad que le pasa el frontend y la ingesta no tiene autenticación propia. El override de Compose (`infrastructure/auto-ontology.override.yaml`) los deja en la red privada.
- **NVIDIA lee la fuente como `ontology_reader`**, un rol de solo lectura con `default_transaction_read_only`. El agente no puede escribir aunque el LLM lo intente.
- **Qué sale hacia los modelos externos:** nombres de tablas y columnas, descripciones, valores de muestra del perfilado y, al responder, el contexto recuperado y la pregunta. Con datos reales hay que activar la detección de PII de NVIDIA o usar NIM autoalojados. NovaRetail es sintético.
- **El MCP hereda los permisos del usuario** que inicia sesión: un visor obtiene respuestas de visor. No guarda credenciales.

## 3. Vista dinámica

### 3.1 Cómo nace y evoluciona la ontología

```mermaid
sequenceDiagram
  autonumber
  participant SRC as Fuente NovaRetail
  participant ING as Ingesta NVIDIA
  participant LLM as Modelos NVIDIA
  participant SS as Almacén semántico
  participant EXP as Experto de dominio
  participant GIT as Contrato en Git
  ING->>SRC: Catálogo: tablas, columnas, claves, muestras
  ING->>LLM: Perfilado, FK candidatas, nombres y descripciones
  ING->>SS: Borrador automático (T0)
  EXP->>SS: Prueba con preguntas reales (case-ask)
  EXP->>GIT: Escribe definiciones (contrato 1.0.0)
  GIT->>SS: knowledge-apply: conceptos, atributos, métricas SQL
  EXP->>SS: knowledge-certify tras revisar
  Note over SRC,SS: La empresa cambia
  SRC->>SRC: Nueva tabla, columna renombrada, tabla retirada
  ING->>SS: Recompilación (puede reescribir lo curado)
  EXP->>SS: lifecycle-drift: ¿qué se ha roto o sobrescrito?
  EXP->>GIT: Nueva versión del contrato (deprecar, revisar, retirar)
  GIT->>SS: knowledge-apply de la nueva versión
```

El recorrido completo, con comandos y dónde se guarda cada cosa, está en [Ciclo de vida de principio a fin](lifecycle.md). La parte automática (pasos 1 a 3 y 10) es la que NVIDIA resuelve. Todo lo demás es trabajo humano que la herramienta facilita pero no sustituye. El caso 7 recorre este flujo completo.

### 3.2 Cómo se responde una pregunta

```mermaid
sequenceDiagram
  autonumber
  participant U as Usuario o agente
  participant FE as API pública / MCP
  participant BE as Agente NVIDIA
  participant SS as Ontología
  participant DB as Fuente (solo lectura)
  U->>FE: "¿Ingresos netos de noviembre?"
  FE->>BE: chat/completions
  loop Hasta enviar o agotar el límite de herramientas
    BE->>SS: retrieve: conceptos, métricas SQL, rutas de join
    BE->>DB: run_sql: probar valores o un borrador
  end
  BE->>DB: submit: SQL final validado contra el catálogo
  DB-->>BE: Filas
  BE-->>U: Respuesta + SQL + pasos
  Note over U: case.py compara las filas con cada<br/>interpretación de negocio conocida
```

Cada respuesta trae su SQL. Por eso la PoC puede decir no solo si una respuesta es correcta, sino **qué definición de negocio ha usado** el agente (caso 1).

### 3.3 Cuando cambia el modelo SQL

Las aplicaciones de negocio no dependen de tablas, sino de términos de la ontología. Cuando el esquema cambia, el pipeline (`make app-change`) absorbe el cambio en la capa de conocimiento y publica una versión nueva. Las aplicaciones la usan en su siguiente petición sin cambiar código ([Copiloto de campañas](../applications/campaign-copilot/README.md)).

```mermaid
sequenceDiagram
  autonumber
  participant OPS as Equipo de datos
  participant SRC as Fuente NovaRetail
  participant PIPE as Pipeline (evolve.py)
  participant GIT as Contrato en Git
  participant NV as NVIDIA Auto-Ontology
  participant REG as Registro de publicación
  participant APP as App de negocio
  OPS->>SRC: Migración (renombra una columna)
  PIPE->>SRC: Lee el esquema y lo compara con el publicado
  PIPE->>PIPE: Impacto: qué métricas publicadas dejan de ejecutar
  PIPE->>GIT: Propone la reparación y la compara con la revisión curada
  PIPE->>SRC: Verifica la versión nueva: SQL e interfaz de cada métrica
  PIPE->>NV: Reingesta, recompila, aplica y certifica (si está arrancado)
  PIPE->>REG: Publica la versión nueva (y la exporta a Ossie)
  APP->>REG: ¿Qué versión está en vigor? ¿Cuál es el SQL de "Available Stock"?
  APP->>SRC: Ejecuta, con el mismo resultado que antes del cambio
```

Si la versión nueva no verifica, o cambia las columnas que devuelve una métrica, no se publica y las aplicaciones siguen con la anterior.

## 4. Qué parte es de NVIDIA y qué parte es de la PoC

| Pieza | NVIDIA Auto-Ontology | Esta PoC |
|---|---|---|
| Ingesta, perfilado y borrador | Sí | Fuente de datos con trampas realistas |
| Agente text-to-SQL | Sí | Evidencia: qué interpretación elige |
| MCP, `check_answerable` | Sí | Se usa en casos 4 y 7 |
| Certificación por elemento | Sí (flags) | Decisión explícita `knowledge-certify` |
| Versionado del conocimiento | Exportación Ossie | Contrato con `since` / `deprecated_in` / `retired_in` |
| Deprecación | No hay estado nativo en v1.4.0 | Convención: nombre, descripción, sin certificar, etiqueta `deprecated` |
| Detección de deriva | No | `lifecycle-drift` y el pipeline `app-change` |
| Publicación verificada para aplicaciones | Certificación por elemento | Registro con la versión en vigor y compatibilidad de interfaz |
| Router de intención | Piezas sueltas | Descrito, no implementado |
| Intercambio con otras plataformas | Conversor Ossie oficial (solo tablas físicas) | `to_ossie.py` y la ida y vuelta del caso 8 |
