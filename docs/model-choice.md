# Qué modelo usar para crear la ontología y cuál para consultarla

Este documento plantea las dos preguntas y las hipótesis para responderlas. **No contiene resultados medidos.** La única evidencia real disponible es una ejecución del caso 1, citada en la sección 4. El resto son hipótesis razonadas y la forma de comprobarlas.

1. Al **generar** la ontología, ¿es mejor un modelo potente o uno ligero?
2. Al **consultar** y generar el SQL, ¿es mejor un modelo potente o uno ligero?

## 1. Qué modelos intervienen y en qué tarea

NVIDIA Auto-Ontology v1.4.0 no usa un solo modelo. Según el código del submódulo y `infrastructure/auto-ontology.env.example`, usa cuatro:

| Variable | Modelo en la PoC | Dónde se usa |
|---|---|---|
| `REASONING_MODEL` | `nemotron-3.5-lightning-30b-a3b` | **Creación:** extracción de términos, FK semánticas, puentes, sugerencia de atributos SQL (`auto_ontology/semantic/*`). **Consulta:** el bucle ReAct que busca en el catálogo y escribe el SQL (`retrieval/text_to_sql/react`). |
| `NON_REASONING_MODEL` | `nemotron-3.5-lightning-30b-a3b` | **Consulta:** redacta la respuesta final a partir de las filas. |
| `EMBED_MODEL` | `nemotron-3.5-embed-1b` | Indexa y recupera los términos. Debe ser el mismo al crear y al consultar. |
| `RERANK_MODEL` | `nemotron-3.5-rerank-8b` | Reordena los candidatos recuperados. |

La pregunta "¿potente o ligero?" se refiere al **modelo de razonamiento**. Embeddings y rerank quedan fijos. Cambiar el modelo de embeddings obliga a reindexar, y no es una decisión que se pueda tomar por separado en cada fase.

Los candidatos de la familia Nemotron 3.5 son dos:

| | Lightning | Super |
|---|---|---|
| Parámetros | 30B totales, 3B activos (MoE) | 120B totales, 12B activos (MoE) |
| Perfil | Rápido y barato | Más capacidad de razonamiento, más latencia y más coste por llamada |

**Cómo se configura.** En el laboratorio, el servicio de compilación (`ingestion-service`) y el de consulta (`auto-ontology`) leen el mismo `infrastructure/auto-ontology.env`. Por defecto usan el mismo modelo. Para separarlos hay que fijar `REASONING_MODEL` por servicio en `infrastructure/auto-ontology.override.yaml`, dentro de `environment` de cada uno, y recrear ese servicio. El runner de `experiments/` en `main` hacía eso: recreaba solo el backend con otro modelo.

## 2. En qué se diferencian las dos tareas

La respuesta depende de las propiedades de cada tarea más que del modelo.

| Propiedad | Creación (compilar la ontología) | Consumo (preguntar) |
|---|---|---|
| Frecuencia | Pocas veces: al empezar y cuando cambia el esquema | Cada pregunta de cada usuario o agente |
| Volumen de llamadas | Proporcional al esquema (tablas, columnas) | Proporcional al uso. Crece sin límite |
| Quién espera | Nadie: es un proceso en segundo plano | Una persona o un agente, en tiempo real |
| Alcance de un error | **Sistemático:** un concepto mal definido o una relación inventada afecta a todas las consultas que pasen por ahí | **Local:** una respuesta mal, en una pregunta |
| Revisión humana | Sí: el borrador se cura antes de publicarlo (caso 7, `docs/lifecycle.md`) | Normalmente no: la respuesta llega directa al usuario |
| Qué tiene que razonar | Qué significa cada tabla y columna, qué es la misma entidad en sistemas distintos y qué relaciones existen, a partir de nombres, muestras y estadísticas | Qué pide la pregunta, qué términos y relaciones de la ontología la cubren y cómo componerlos sin duplicar filas |
| Contexto disponible | Solo el esquema y los datos. Nadie le explica el negocio | La ontología: si está curada, ya contiene las definiciones |
| Reproducibilidad | Importa: cambiar de modelo entre versiones cambia el borrador y genera diferencias que no vienen del esquema | Importa menos: cada respuesta es independiente |

## 3. Las cuatro combinaciones y sus hipótesis

### A. Potente para crear, ligero para consultar (hipótesis principal)

**Por qué debería ser la mejor opción:**

- **H1. El coste de crear se amortiza y el de consultar no.** Compilar las 27 tablas con Super se paga una vez por versión del esquema. Cada consulta con Super se paga siempre. El coste exacto no está medido (la API no devuelve tokens), pero el volumen de consultas acaba superando al de creación.
- **H2. Los errores de creación se multiplican.** Si el borrador no reconoce que `crm.customer_identities.card_ref` y `pos.tickets.card_ref` son el mismo cliente, ninguna pregunta omnicanal sale bien, use el modelo que use. Un modelo potente debería encontrar más relaciones y más conceptos correctos y menos falsos. Así se reduce el trabajo de curación, que es lo caro de verdad.
- **H3. La creación es la tarea con más inferencia y menos contexto.** Deducir significado a partir de `qty`, `units`, `item_ref` y unas muestras exige más razonamiento que aplicar una definición que ya está escrita.
- **H4. Con la ontología curada, la consulta se vuelve una tarea de composición guiada.** La definición de «ingresos netos», el camino entre identidades y la métrica certificada ya están en la ontología. El modelo ligero solo tiene que encontrarlas y usarlas. La explicabilidad de la app (bloque «Cómo ha usado la ontología») permite comprobar si lo hace.
- **H5. La latencia importa en el consumo.** Un agente que encadena diez consultas multiplica la diferencia de latencia entre modelos. Un usuario de negocio abandona una respuesta que tarda un minuto.

**Qué la contradiría:** que Super al crear no encuentre más relaciones curadas que Lightning, o que Lightning al consultar falle preguntas que Super acierta *incluso con la ontología curada*.

### B. Ligero para crear, potente para consultar (la hipótesis contraria)

Tiene argumentos serios, y hay que medirla en lugar de descartarla.

- **H6. Si de todos modos se va a curar, la calidad del borrador importa menos.** En la PoC, la curación reescribe las métricas, los sinónimos y las relaciones entre sistemas. Si el borrador de Super y el de Lightning acaban igual tras curar, pagar Super al crear no aporta nada.
- **H7. Las preguntas reales son más abiertas que el esquema.** El esquema es finito y conocido. Las preguntas no: son ambiguas, tienen varios saltos o piden algo que no existe (ROAS en el caso 4, «cliente activo» sin contexto en el caso 3). Saber pedir aclaración o negarse con criterio puede requerir más capacidad en el consumo que en la creación.
- **H8. La composición es la parte frágil.** Aunque las definiciones estén bien, unir tablas sin duplicar filas (fanout), respetar el grano, las fechas y las unidades exige razonamiento en cada pregunta. Lo hace el modelo de consulta, no la ontología.
- **H9. Poco volumen.** Si los usuarios son pocos analistas y no miles de agentes, el argumento del coste por consulta pierde peso.

**Cuándo podría ganar:** una ontología muy curada, consultada por pocas personas con preguntas complejas y abiertas.

### C. Potente para las dos

Es el **techo de calidad** y sirve como referencia: cuánto se pierde al bajar a ligero en cada fase. Su problema es el coste y la latencia del consumo a escala. También tapa los defectos de la ontología: un modelo potente compensa una ontología pobre deduciendo lo que falta, y eso esconde un problema de conocimiento detrás de un modelo caro.

### D. Ligero para las dos (la configuración actual del laboratorio)

Es el **suelo de coste**. Si con la ontología curada da los mismos resultados que C, la conclusión es que la inversión debe ir a curar, no al modelo.

### La hipótesis transversal: el conocimiento pesa más que el modelo

- **H10. Curar mejora más que cambiar de modelo.** Con la ontología automática, ningún modelo puede saber que «ingresos netos» es una definición contable de Finanzas: la información no está en ninguna parte. Con la curada, los dos deberían acertar. Si se confirma, la pregunta "¿potente o ligero?" pasa a segundo plano frente a "¿curada o no?".

## 4. Evidencia disponible

Hay una sola ejecución real, contra NVIDIA v1.3.0, con la ontología automática sin curar ([caso 1](../use-cases/01-ingresos-netos/README.md), [when-to-use](when-to-use.md)):

| Modelo de consulta | Resultado | Qué hizo |
|---|---|---|
| Correcto (Finanzas) | 1.286.158,00 | Facturas y abonos contabilizados, sin IVA |
| Lightning | 1.323.419,35 | Sumó tickets de tienda |
| Super | 1.470.493,93 | Combinó ventas y devoluciones de varios sistemas |

Super no acertó más: compuso más y se alejó más del valor correcto. Esto apoya **H10** y **H4**: sin la definición, un modelo más potente no la inventa bien. Es un solo caso y una sola ejecución, así que no basta para concluir nada.

## 5. Cómo se comprobaría

Sin implementar, este sería el diseño, usando lo que ya existe en la rama:

**Creación.** Compilar desde cero dos veces sobre la misma base, una con cada modelo. Antes, guardar la ontología del laboratorio con `/api/model/export` y restaurarla al final con `/api/model/import?replace=true`, como hace `knowledge/bridges.py`. Comparar cada borrador con el contrato curado (`knowledge/curated/novaretail.json`), que hace de referencia:

- cuántas de las 15 tablas con concepto curado reconoce como concepto;
- cuántas de las 9 relaciones curadas encuentra sola (recall);
- cuántas relaciones propone que no existen (precisión);
- cuánto tarda la compilación.

**Consumo.** Una matriz de modelo de consulta (Lightning o Super) por ontología (automática o curada), con las 14 preguntas de los casos 1 a 6:

- Las numéricas se comparan con la evidencia SQL (`make case-evidence`).
- Las de comportamiento (aclarar, negarse) se revisan a mano.
- Por cada respuesta: acierto, valor frente al correcto, latencia y la explicación de `knowledge/explain.py` (conceptos, si los joins son relaciones curadas o deducidas, si usó la métrica certificada).
- Al menos tres repeticiones por celda, porque las respuestas varían entre ejecuciones.

**Cómo leer el resultado:**

| Si se observa… | Apoya |
|---|---|
| Super encuentra más relaciones curadas y menos falsas al crear | H2, H3 → A |
| Tras curar, los borradores de los dos modelos quedan igual | H6 → B |
| Con la ontología curada, Lightning y Super aciertan lo mismo al consultar | H4, H10 → A o D |
| Con la ontología curada, Super acierta claramente más (aclarar, negarse, fanout) | H7, H8 → B o C |
| La diferencia entre automática y curada es mayor que entre modelos | H10 |

## 6. Límites

- **Sin coste real:** la API no devuelve tokens, así que la latencia es la única aproximación disponible.
- **Pocas preguntas y un dominio:** 14 preguntas de retail sintético. Sirven para orientar, no para generalizar.
- **Creación incremental:** cambiar de modelo entre versiones de la ontología produce diferencias que no vienen del esquema. En producción conviene fijar el modelo de creación igual que se fija la versión de NVIDIA.
- **Igualdad numérica no prueba el SQL:** un valor correcto puede salir de una consulta incorrecta. Por eso hay que revisar la explicación de cada respuesta.

## 7. Recomendación provisional

Mientras no haya medidas:

1. **Curar antes de discutir modelos.** Es lo que la única evidencia apoya.
2. **Potente para crear, ligero para consultar** como punto de partida, por coste, latencia y alcance de los errores.
3. **Pasar a un modelo potente en consumo solo** donde las preguntas sean abiertas y de poco volumen, y comprobar con la explicabilidad que la diferencia viene del razonamiento y no de una ontología incompleta.
