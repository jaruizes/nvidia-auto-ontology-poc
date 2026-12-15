# Copiloto de campañas: la app que no se entera del cambio

Una aplicación de negocio de Marketing que prepara una campaña: a cuántos clientes activos dirigirse, qué productos empujar (los más vendidos entre web y tienda) y si hay stock para la campaña o hay que pedir a proveedores. Cruza cuatro sistemas: CRM, e-commerce, tiendas e inventario.

La aplicación **no conoce ninguna tabla**. La operación está en [`playbook.yaml`](playbook.yaml), escrita solo con términos de la ontología (`Units Sold`, `Available Stock`…). En cada petición la aplicación pregunta qué versión de la ontología está publicada, resuelve el SQL de cada término y compone el resultado sobre la interfaz de la métrica (sus columnas de salida), nunca sobre las tablas.

Al lado, la misma operación con el SQL escrito dentro de la aplicación, como se hace sin ontología.

## Guion de la demo (5 minutos)

```sh
make app-reset                    # fuente y ontología en la versión 1.0.0
make app-start                    # http://localhost:14300
```

1. **Situación inicial.** Las dos columnas dan el mismo resultado: 1.807 clientes activos, 10 productos y uno que hay que reponer (SKU-1512, pedir 112 unidades).
2. **Cambia el modelo SQL.** En otra terminal:
   ```sh
   make app-change VERSION=1.1.0
   ```
   Operaciones renombra `inventory.stock_levels.reserved` a `reserved_units` y añade `crm.support_cases`. El pipeline:
   - aplica la migración;
   - detecta el cambio: la tabla nueva y el renombrado;
   - mide el impacto: `Available Stock` de la versión 1.0.0 deja de ejecutar;
   - propone una reparación automática y comprueba que coincide con la revisión curada en el contrato 1.1.0;
   - verifica la versión 1.1.0: todas las métricas ejecutan y devuelven las mismas columnas que antes;
   - con NVIDIA arrancado: reingesta, recompilación del borrador, aplicación y certificación de la curación;
   - publica la 1.1.0 y la exporta a Ossie para Snowflake.
3. **La pantalla se actualiza sola.** La columna con ontología pasa a la v1.1.0 y da exactamente el mismo resultado. La columna con SQL fijo falla con `column "reserved" does not exist`: hay que cambiar código, probar y desplegar.
   En **Preguntas de la operación**, cada pregunta tiene «Ver las dos consultas» (la compuesta sobre la ontología y la escrita a mano, lado a lado) y un botón «Ejecutar» que lanza las dos y muestra sus resultados en dos columnas. Tras el cambio, «¿Cuánto stock disponible hay de cada candidato?» queda en «Solo funciona con ontología». El desplegable de arriba a la derecha dice qué versión está en vigor, cuándo se publicó y qué cambió.
4. **Más cambios.** `make app-change VERSION=1.2.0` cambia una definición sin tocar el esquema. `make app-change VERSION=1.3.0` retira una tabla y una métrica deprecada, y el pipeline avisa de quién debería dejar de usarla. La app sigue igual porque no usa ninguna de las dos. `make app-change VERSION=1.4.0` es una mejora de enriquecimiento: no toca ni el esquema ni las definiciones, y solo añade conocimiento.
5. **Marcha atrás.** `make app-rollback VERSION=1.3.0`, o `make app-reset` para empezar de nuevo.

## Qué demuestra y qué no

- **Demuestra** que, si las aplicaciones dependen de términos de negocio y no de tablas, un cambio del modelo SQL se absorbe en la capa de conocimiento: se detecta, se repara, se verifica y se publica una vez, y todas las aplicaciones lo reciben a la vez.
- **La interfaz de cada métrica es un contrato.** Si una versión nueva cambiara las columnas que devuelve una métrica, el pipeline no la publica. Así cambiar la ontología no rompe a sus consumidores.
- **No es automático del todo.** La reparación del renombrado se propone sola, pero lo que se publica es la revisión curada del contrato, que alguien de Operaciones ha aprobado en Git. Un cambio de significado (versión 1.2.0) siempre es una decisión humana.
- **Hay una ventana.** Entre la migración y la publicación, la versión anterior está rota también para la app con ontología: son segundos en este pipeline. En producción se evita migrando en dos pasos (primero añadir la columna nueva, publicar y después quitar la vieja), o publicando la ontología en el mismo despliegue que la migración.
- **NVIDIA.** Con `KNOWLEDGE_SOURCE=nvidia make app-start`, la app lee las métricas certificadas directamente de NVIDIA Auto-Ontology en lugar del registro local. La pregunta libre del final de la pantalla va al agente de NVIDIA; la app ejecuta el SQL que genera con el usuario de solo lectura (`ontology_reader`, 15 s como máximo, 200 filas) y muestra el resultado. Debajo, «Cómo ha usado la ontología» explica la consulta: qué buscó el agente y qué métricas certificadas vio y si las usó (lo devuelve NVIDIA), y qué conceptos intervienen y por qué relaciones los ha unido, marcando cada join como relación curada, FK de la base de datos o deducida por el agente (lo reconstruye [`knowledge/explain.py`](../../knowledge/explain.py) analizando el SQL contra la versión publicada). Ninguna de las dos cosas está verificada sin clave de NVIDIA. Sin NVIDIA, el pipeline lo indica y publica solo en el registro local (`lab/registry/`).

La conexión a la base es la de solo lectura (`ontology_reader`), la misma que usa NVIDIA. La migración usa el propietario de la base (`POSTGRES_PASSWORD` de `.env`).
