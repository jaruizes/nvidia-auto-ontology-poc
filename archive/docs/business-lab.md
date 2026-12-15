# NovaRetail Business Lab — entorno empresarial permanente

## 1. Objetivo

El Business Lab simula una empresa que mantiene sus datos operacionales y su conocimiento entre sesiones. El Experiment Lab sigue existiendo para comparar modelos con datos aislados. No reutilizamos las bases experimentales como producción del laboratorio.

```mermaid
flowchart TD
 DG[DataGrip / psql] --> D[(NovaRetail PostgreSQL)]
 U[Usuario de negocio] --> N[NVIDIA UI / API]
 N --> Q[Backend de consultas]
 I[Ingestion service] --> D
 I --> S[(Semantic Store)]
 Q --> S
 Q -->|Solo lectura| D
 F[Dashboard futuro] -.-> C[Cognitive Business API futura]
 C -.-> N
 O[Aplicaciones operacionales futuras] -.-> B[Servicios de dominio futuros]
 B -.->|Transacciones| D
```

Las líneas discontinuas son componentes futuros. La ontología no es el sistema transaccional y el LLM no debe escribir pedidos ni facturas.

## 2. Arranque inicial

```sh
make setup
# Configurar .env y infrastructure/auto-ontology.env.
make lab-start
make lab-status
make lab-compile
```

En .env, configurar POSTGRES_PASSWORD (propietario), READER_PASSWORD (lectura), POSTGRES_PORT (5434 por defecto), DATA_SCALE. En infrastructure/auto-ontology.env configurar la clave NVIDIA, contraseña PostgreSQL semántica distinta, credenciales admin y AUTH_SECRET. CONNECTION_STRINGS debe usar ontology_reader y el mismo READER_PASSWORD codificado como URI, host novaretail-db:5432/novaretail. APP_URL=http://localhost:3000. No cambiar contraseñas de un volumen existente únicamente editando el fichero: PostgreSQL no las rota al reiniciar.

lab-start comprueba configuración, arranca PostgreSQL, inspecciona el esquema y carga datos únicamente si está vacío. Si encuentra los seis dominios y sus tablas principales, conserva los datos; si el estado es inesperado, se detiene sin borrar. No valida toda la integridad del esquema evolucionado ni fuerza compilación automática. Después arranca NVIDIA. lab-compile activa la compilación y espera una finalización nueva. La compilación queda habilitada según la configuración nativa. Si el gateway tarda, el cliente espera disponibilidad; si falla, revisar logs.

## 3. Conexiones desde tu Mac

| Servicio | Host | Puerto | Usuario / base |
|---|---|---|---|
| PostgreSQL operacional | localhost | 5434 (POSTGRES_PORT) | ontology_reader / novaretail |
| PostgreSQL operacional propietario | localhost | 5434 | novaretail / novaretail |
| PostgreSQL semántico | localhost | 5436 (SEMANTIC_DB_PORT) | postgres / auto_ontology |
| NVIDIA UI | localhost | 3000 | admin configurado |
| pgAdmin | localhost | 5050 | PGADMIN_EMAIL |

Contraseñas operacionales en .env; semántica y UI en infrastructure/auto-ontology.env. El puerto interno de ambos PostgreSQL es 5432, pero se publican en puertos distintos y solo en loopback. El almacén semántico debe inspeccionarse, no modificarse manualmente. El propietario operacional es para administración; para análisis usar ontology_reader.

## 4. Comparar SQL y lenguaje natural

En DataGrip o make lab-sql:

```sql
SELECT count(*) AS products FROM ecommerce.products;
```

En NVIDIA UI pregunta: How many products are registered in the ecommerce system? O desde terminal:

```sh
make lab-ask QUESTION="How many products are registered in the ecommerce system?"
```

El JSON devuelve response, sql_code y sql_response_from_db. Copia sql_code a DataGrip y comprueba su resultado. Para una prueba funcional más interesante, compara esta definición independiente de ingresos netos con el SQL del agente:

```sql
SELECT
 (SELECT COALESCE(SUM(amount),0) FROM finance.invoices
  WHERE status='POSTED' AND posted_at >= DATE '2026-11-01'
  AND posted_at < DATE '2026-12-01')
 -
 (SELECT COALESCE(SUM(amount),0) FROM finance.credit_notes
  WHERE status='POSTED' AND posted_at >= DATE '2026-11-01'
  AND posted_at < DATE '2026-12-01') AS net_revenue;
```

```sh
make lab-ask QUESTION="What was our net revenue in November 2026?"
```

```mermaid
flowchart LR
 Q[Pregunta de negocio] --> G[Gold SQL independiente]
 Q --> N[NVIDIA + ontología]
 N --> S[SQL generado]
 G --> D[(Misma base operacional)]
 S --> D
 D --> C[Comparar valores y semántica]
```

En un entorno vivo los datos pueden cambiar entre consultas. Para una comparación rigurosa, evitar escrituras concurrentes o usar un snapshot consistente. No se garantiza igualdad de resultados: esa es precisamente la hipótesis a evaluar. No se entrega Gold SQL a NVIDIA. El valor inicial depende de la escala y de si has modificado datos.

## 5. Ciclo de vida y evolución

| Comando | Función |
|---|---|
| make lab-start | Arrancar o recuperar entorno persistente; seed solo inicial |
| make lab-stop | Detener sin eliminar volúmenes |
| make lab-status | Estado de ambos proyectos |
| make lab-sql | psql operacional propietario |
| make lab-semantic-sql | psql del almacén semántico |
| make lab-logs | Logs NVIDIA |
| make lab-refresh | Reiniciar ingesta para volver a inspeccionar catálogo |
| make lab-compile | Activar compilación y esperar resultado nuevo |
| make lab-semantic-status | Estado de compilación |
| make lab-ask QUESTION="..." | Consulta independiente en lenguaje natural |
| make lab-export | Exportar ZIP Ossie con timestamp en lab/exports |

Tras una migración de esquema, conceder explícitamente permisos de lectura sobre nuevas tablas y esquemas al rol ontology_reader, ejecutar lab-refresh y lab-compile, y revisar resultados. La compilación incremental no garantiza reconciliación de atributos renombrados ni preservación de enriquecimientos afectados. No resetear el semantic store para resolver cambios sin backup y revisión. El comando data-seed sigue siendo destructivo y no es una migración.

## 6. Próximas aplicaciones

Se podrán construir APIs operacionales de CRM, pedidos y soporte con transacciones y permisos específicos; dashboards con métricas SQL certificadas; un copilot con consultas dinámicas; y una capa de reconciliación de conocimiento. Todas deben trabajar con el mismo origen operacional. El entorno no incluye todavía esas aplicaciones, ni CDC, ni generación de eventos, ni CI/CD semántico.

## 7. Aislamiento y diagnóstico

El Business Lab conserva el proyecto Compose original de datos (nombre derivado del directorio) y novaretail-ontology. Ejecutar Make desde el mismo checkout para reutilizar volúmenes. Los experimentos usan proyectos y redes mm-* y puerto 13000. El Business Lab usa 3000, 5434, 5436 y 5050; comprobar conflictos con otros servicios locales. No ejecutar dos lab-start simultáneamente.

Si DataGrip devuelve connection refused, comprobar docker ps y make lab-status. Si falla autenticación, revisar las credenciales del volumen existente. Si NVIDIA no descubre tablas, verificar el rol lector, conexión y logs. No eliminar volúmenes para solucionar un problema de puerto.

Validación pendiente: arranque Docker real, reinicio con datos modificados, consulta y exportación en NVIDIA v1.3.0. No se han ejecutado estas pruebas en el entorno de autoría.

## Business Workspace

`make workspace-start` arranca la aplicación local en 14200 y aplica una migración aditiva de soporte. `make knowledge-plan` y `make knowledge-enrich` permiten revisar y aplicar conocimiento curado. Ver [guía](enrichment-workspace.md). Los datos persistentes no se regeneran.
