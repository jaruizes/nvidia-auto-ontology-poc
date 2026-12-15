# NovaRetail: cómo funciona la PoC
Esta investigación separa datos, conocimiento y capacidad de razonamiento. No entrena los modelos: usa LLM externos para descubrir metadatos semánticos y consultar una base de datos sintética. Las hipótesis aún deben contrastarse; una respuesta correcta no demuestra causalidad ni certifica una consulta.
## 1. Arquitectura y responsabilidades
```mermaid
flowchart TD
 U[Orquestador Python / Make] --> G[Gateway autenticado NVIDIA]
 G --> Q[Backend de consultas]
 G --> I[Ingestion service]
 I --> D[(NovaRetail PostgreSQL)]
 I --> S[(Semantic Store PostgreSQL pgvector)]
 Q --> S
 Q --> D
 I --> L[LLM de compilación]
 Q --> R[LLM consumidor]
 S --> O[Exportación Apache Ossie]
 U --> E[Gold SQL y evaluación]
 E --> D
 E --> H[JSON CSV HTML]
```
| Componente | Responsabilidad |
|---|---|
| PostgreSQL NovaRetail | Datos originales, seis esquemas y permisos de solo lectura para el agente. |
| Ingestion service | Descubre catálogo, genera términos y relaciones, persiste resultados. |
| Semantic Store | Catálogo, conocimiento nativo y embeddings; independiente de los pesos del modelo. |
| Backend | Recupera contexto, genera SQL, consulta datos, devuelve evidencia. |
| Gateway | Autenticación y APIs, no hace falta usar la UI. |
| Runner | Controla modelos, estados, evaluación y exportación. |
| Apache Ossie | Representación e intercambio de conocimiento, no motor de ejecución. |
## 2. Datos de partida
La escala por defecto crea 27 tablas: Ecommerce (6), POS (5), CRM (3), Finance (5), Inventory (5), Marketing (3). Hay 2.500 clientes, 2.500 productos, 15.000 pedidos, 35.000 tickets, 50 tiendas y 5 almacenes. La generación es determinista. Las identidades se reparten por sistemas deliberadamente; las reglas de negocio se mantienen fuera del descubrimiento.
```mermaid
flowchart LR
 C[CRM Customer] --> I[customer_identities]
 I -->|web_ref| W[Ecommerce user]
 I -->|card_ref| P[POS ticket]
 I -->|billing_ref| F[Finance invoice]
 E[Ecommerce product] -->|sku| S[Inventory stock item]
 A[POS article] -->|sku| S
 S -->|item_ref| K[Finance item cost]
```
Estas son relaciones esperadas, no necesariamente descubiertas. No hay FK entre dominios. Facturas y abonos usan importes sin IVA; pedidos y tickets contienen IVA. Hay cancelaciones, borradores y devoluciones. El gasto publicitario no existe. Marketing y Finance definen cliente activo de forma distinta.
## 3. Ejecución cronológica
```mermaid
sequenceDiagram
 participant M as Make/Python
 participant D as NovaRetail
 participant I as Ingestion
 participant S as Semantic store
 participant Q as Backend
 M->>D: Seed de 27 tablas
 M->>I: Activar compilación con Super
 I->>D: Catalogar y validar
 I->>S: Persistir T0
 M->>S: Exportar create.zip vía API
 loop Lightning y Super
 M->>Q: 9 preguntas independientes
 Q->>S: Recuperar conocimiento
 Q->>D: Ejecutar SQL
 Q-->>M: Resultado y evidencia
 M->>D: Gold SQL
 end
 M->>D: Añadir support_cases (600 registros)
 M->>I: Compilar incrementalmente con Lightning
 I->>S: Evolucionar a T1
 M->>S: Exportar update.zip vía API
 loop Lightning y Super
 M->>Q: 11 preguntas
 Q-->>M: Evidencia
 M->>D: Gold SQL
 end
 M->>M: Scoring, diff y dashboard
```
### Paso 1: aislamiento
make experiment instala dependencias, fija la versión NVIDIA y crea un identificador aleatorio, redes, volúmenes y dos proyectos Compose. Evita reutilizar accidentalmente una ontología anterior. El puerto del gateway es 13000 por defecto.
### Paso 2: seed
El script carga el esquema y los datos sintéticos, valida y concede acceso al lector. Gold SQL utiliza una conexión separada. No se entrega la referencia semántica al agente.
### Paso 3: catálogo
NVIDIA inspecciona tablas, columnas, claves y muestras. Un catálogo describe estructura; aún no representa necesariamente conceptos de negocio.
### Paso 4: compilación
Se activa la compilación, se espera un nuevo estado exitoso y se exporta. Super es el modelo de razonamiento de creación por defecto; los modelos de embedding, rerank y no razonamiento se mantienen fijos. La compilación combina recuperación, LLM y validación de datos. Se comprueba la cobertura esperada de 27 datasets y conceptos.
### Paso 5: snapshot T0
create.zip contiene semantic_model.yaml, ontology.yaml y mapping.yaml. El formato puede incluir extensiones nativas NVIDIA. Guardar un ZIP no prueba interoperabilidad ni un round trip.
### Paso 6: evaluar T0
Se recrea únicamente el backend cambiando su modelo de razonamiento. Lightning y Super reciben nueve preguntas independientes. El almacén semántico se conserva y la compilación se desactiva. Siete preguntas numéricas y dos cualitativas: ROAS no calculable y cliente activo ambiguo.
```mermaid
flowchart LR
 A[Pregunta] --> B[LLM + ontología]
 A --> C[Gold SQL independiente]
 B --> D[SQL generado]
 D --> F[(Mismos datos)]
 C --> F
 F --> E[Comparar valores y evidencia]
 E --> G[Pass / Fail / Unverified / Shape error / Technical error]
```
Ejemplo real previo: ingresos netos correctos 1.286.158,00; Lightning obtuvo 1.323.419,35 usando tickets, Super 1.470.493,93 usando ventas y devoluciones. SQL válido no equivale a definición funcional correcta.
### Paso 7: evolución
Se añade crm.support_cases con 600 registros, FK a customers y fecha de apertura. No se borran los conceptos anteriores. Se recrea el servicio de ingesta con el modelo actualizador y se espera una compilación nueva. El snapshot T1 debe tener 28 datasets/conceptos. Esta prueba representa una nueva entidad, no todos los tipos de cambio empresarial.
### Paso 8: evaluar T1
Se repiten las nueve preguntas y se añaden dos sobre soporte: contar casos y cruzar clientes de soporte con pedidos online completados y entregados durante noviembre. Se mide regresión y nuevo conocimiento por separado.
### Paso 9: resultados
Se conservan ZIP, JSON, duración de compilación, SQL y resultados. El evaluador deserializa las respuestas reales de NVIDIA y selecciona aliases de métricas cuando hay varias columnas. No convierte prosa en prueba SQL. La exactitud cuenta errores y no verificables en el denominador de casos numéricos; los cualitativos quedan aparte. Un resultado igual puede ser casual.
### Paso 10: análisis y visualización
La referencia externa define relaciones requeridas, opcionales conocidas y relaciones explícitamente incorrectas. Se normalizan los endpoints a tabla/columna física, incluyendo claves compuestas. Los vínculos desconocidos no se declaran falsos sin revisión. Recall = relaciones requeridas encontradas / requeridas; precisión conocida excluye desconocidas; F1 combina ambas. No es una certificación exhaustiva del grafo. El HTML autónomo muestra métricas, gaps, cambios y SQL.
## 4. Matriz de experimentación
| Creación | Actualización | Consumo |
|---|---|---|
| Lightning | Lightning | Ambos |
| Lightning | Super | Ambos |
| Super | Lightning | Ambos |
| Super | Super | Ambos |
make experiment-matrix ejecuta cuatro entornos independientes (160 preguntas). make experiment-paired-matrix propone un diseño más controlado: dos creaciones, una por modelo, cada una bifurcada mediante restauración del dump PostgreSQL nativo de T0; la fuente evolucionada es idéntica en ambas ramas. Se guarda el hash de T0 y se copian las evaluaciones iniciales compartidas. Son 124 llamadas distintas por defecto (36 iniciales + 88 finales), aunque los cuatro informes contienen 160 filas lógicas. No sumar copias como observaciones independientes.
```mermaid
flowchart TD
 T[Un T0 por creador] --> C[Checkpoint nativo con escritores detenidos]
 C --> L[Actualizar Lightning]
 C --> S[Restaurar T0 y actualizar Super]
 D[Misma evolución de datos] --> L
 D --> S
 L --> EL[11 preguntas por consumidor]
 S --> ES[11 preguntas por consumidor]
 EL --> CMP[Comparar regresión y nuevos conceptos]
 ES --> CMP
```
El modo emparejado reutiliza el mismo stack, por lo que las ramas son secuenciales; no es una clonación simultánea. Requiere validar la restauración y no debe confundirse con la portabilidad Ossie. Los dumps pueden contener datos sensibles y credenciales internas: no compartir ni versionar. La recuperación de ramas emparejadas no está automatizada.
## 5. Uso
```sh
export NVIDIA_API_KEY="nvapi-..."
make experiment-test
make experiment
make experiment-paired-matrix
make knowledge-evaluate
make experiment-dashboard
open experiments/runs/dashboard.html
make ontology-diff FROM=path/to/create.zip TO=path/to/update.zip
```
Para una ejecución simple interrumpida después de T0, usar experiment-rescore y experiment-resume con RUN. No borrar sus volúmenes si se quiere recuperar. Revisar state.json: completed significa que terminó el pipeline, no que todas las respuestas fueron correctas.
## 6. Límites y siguientes fases
El coste y los tokens no se inventan: todavía no se dispone de telemetría fiable de todas las llamadas internas. La latencia es de extremo a extremo y depende del servicio remoto. Es necesario repetir las ejecuciones, controlar el orden y revisar relaciones desconocidas. La referencia de relaciones mide una selección explícita; las métricas y reglas de negocio requieren validación funcional adicional. Después compararemos raw data, documentación, capa semántica tradicional, ontología automática y enriquecida. El gobierno, la reimportación y la aplicación empresarial no forman parte de esta iteración.

## 7. Entorno permanente frente al laboratorio experimental

El [Business Lab](business-lab.md) reutiliza el despliegue original y mantiene PostgreSQL operacional y Semantic Store entre sesiones. `make lab-start` carga datos solo cuando la base está vacía; `make lab-stop` conserva volúmenes. NVIDIA escucha en 3000, los datos operacionales en 5434 y el almacén semántico en 5436. Los experimentos mm-* siguen siendo independientes. Las futuras aplicaciones operacionales y cognitivas compartirán el origen de datos del Business Lab, no el de una ejecución experimental. La consulta SQL desde DataGrip y `make lab-ask` permiten comparar ambos caminos sobre la misma base viva.

## 8. Knowledge Value Benchmark

La siguiente fase compara diferentes representaciones de conocimiento con 50 preguntas y el mismo agente de referencia, además del agente nativo NVIDIA. Ver [guía del benchmark](knowledge-value-benchmark.md). Los entornos kv-* son independientes del Business Lab y de los experimentos mm-*.

## Enriquecimiento y aplicaciones vivas

Ver [Enrichment and Business Workspace](enrichment-workspace.md): contrato curado versionado, APIs NVIDIA, benchmark enriquecido y aplicaciones operacionales y analíticas sobre el Business Lab.
