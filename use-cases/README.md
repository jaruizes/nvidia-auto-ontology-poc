# Casos de uso

Ocho situaciones reales de una empresa de retail, con datos sintéticos pero problemas reconocibles. Cada caso responde a las mismas preguntas: qué problema hay, qué pasa sin ontología, qué aporta, qué no resuelve y cómo reproducirlo.

| # | Caso | Problema de negocio | ¿Ontología? | Por qué |
|---|---|---|---|---|
| 1 | [¿Cuánto vendimos en noviembre?](01-ingresos-netos/README.md) | Un nombre, cinco cifras (de 1,29 M a 1,82 M) | ✅ Sí, curada | Fija una definición compartida y reutilizable |
| 2 | [Cliente 360 entre sistemas](02-cliente-360/README.md) | Cuatro identificadores por persona, sin FK | ✅ Sí | Hace explícitas las relaciones entre sistemas |
| 3 | [¿Cuántos clientes activos?](03-cliente-activo/README.md) | Dos definiciones legítimas (1.807 frente a 2.096) | ✅ Sí, para hacer visible la ambigüedad | No elige: obliga a preguntar |
| 4 | [Preguntas sin datos](04-preguntas-sin-datos/README.md) | ROAS de 80x inventado con descuentos | ✅ Sí, si declara lo que falta | Permite decir "no se puede" |
| 5 | [KPIs fijos y operaciones](05-kpis-fijos/README.md) | Dashboard diario y altas de pedidos | ❌ No | SQL o vistas: más rápido, barato y estable |
| 6 | [Datos incompletos](06-calidad-de-datos/README.md) | 12,9 % de ventas en tienda anónimas | ❌ No lo arregla | El problema está en el origen |
| 7 | [Ciclo de vida](07-ciclo-de-vida/README.md) | Esquema y definiciones cambian | ⚠️ Solo con gobierno | Sin proceso, la ontología se degrada en silencio |
| 8 | [Una definición, varias plataformas](08-ossie-multiplataforma/README.md) | La misma ontología en NVIDIA y Snowflake | ⚠️ Ossie comparte el contenido, no el gobierno | El intercambio aún pierde métricas y metadatos |

## Cómo se ejecutan

```sh
make case-evidence CASE=1   # SQL determinista de cada interpretación; no necesita NVIDIA
make case-ask CASE=1        # además pregunta al agente de NVIDIA y dice qué interpretación ha usado
make ossie-roundtrip        # caso 8: publica en Ossie y hace la ida y vuelta por Snowflake y NVIDIA
```

La evidencia sin ontología está verificada contra el seed por defecto. Las respuestas del agente dependen de la ejecución y se guardan en `use-cases/NN/results/` (ignorado por Git). Las preguntas que requieren pedir aclaración o negarse a responder se marcan para revisión humana con su rúbrica: no se puntúan de forma automática.

## Cómo leer el estado de una respuesta

| Estado | Significado |
|---|---|
| `pass` | El valor del SQL del agente coincide con la definición esperada |
| `semantic_fail` | SQL válido, definición de negocio distinta; "Coincide con" dice cuál usó |
| `result_shape_error` | El resultado no es un único valor comparable |
| `unverified` | No hubo SQL: respuesta en prosa |
| `manual_review` | Pregunta de aclaración o rechazo; leer la respuesta |
| `technical_error` | Fallo de infraestructura |
