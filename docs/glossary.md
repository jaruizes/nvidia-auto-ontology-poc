# Glosario

Términos que se confunden a menudo. La PoC los usa con este significado.

| Término | Qué es | Qué no es | En NovaRetail |
|---|---|---|---|
| **Catálogo de datos** | Inventario técnico: tablas, columnas, tipos, propietarios, linaje físico | No dice qué significan los datos para el negocio | La ingesta de NVIDIA lo construye primero |
| **Capa semántica (BI)** | Métricas y dimensiones definidas una vez y reutilizadas por herramientas de BI (dbt, Cube, LookML) | No modela relaciones entre conceptos fuera del modelo dimensional | Ingresos netos como vista SQL certificada |
| **Knowledge graph** | Datos (instancias) conectados como grafo: "el cliente 42 compró el pedido 7" | No define por sí mismo qué es un cliente | No se usa: los datos se quedan en PostgreSQL |
| **Ontología** | Modelo de significado: conceptos, relaciones, reglas y cómo se mapean a los datos | No almacena los datos ni ejecuta cálculos | Borrador de NVIDIA + contrato curado |
| **Término** | Concepto de negocio en NVIDIA (Customer, Invoice), ligado a una o varias tablas | No es una tabla | 27 tablas → términos tras compilar |
| **Atributo de columna** | Significado de una columna dentro de un término | No es la columna física | `cost_amount` = coste total de la línea, no unitario |
| **Atributo SQL / métrica** | SQL revisado guardado bajo un término para calcular siempre igual | No es una vista en la base de datos | `NovaRetail: Net Revenue` |
| **Certificación** | Marca de que un experto ha revisado ese elemento | No obliga al agente a usarlo | `knowledge-certify` |
| **Compilación semántica** | Proceso de NVIDIA que genera o actualiza la ontología desde el catálogo | No es determinista: usa LLM | `make lab-compile` |
| **Apache Ossie** | Formato abierto para intercambiar modelos semánticos | No es un motor ni un backup completo | `make lab-export` |
| **MCP** | Protocolo para que cualquier agente use herramientas externas | No es un modelo | `make mcp-start`, Claude o Cursor como clientes |
| **Contrato de conocimiento** | El conocimiento curado, versionado en Git con ciclo de vida | No es el estado de NVIDIA: se aplica a él | `knowledge/curated/novaretail.json` |
| **Deriva** | Diferencia entre lo que el contrato dice y lo que NVIDIA o la fuente tienen ahora | No siempre es un error: puede ser un cambio pendiente de curar | `make lifecycle-drift` |
