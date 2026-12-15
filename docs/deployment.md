# Despliegue

Versión fijada de NVIDIA: [v1.4.0](https://github.com/NVIDIA/auto-ontology/releases/tag/v1.4.0), commit `f6a21107b6da9522f470114262e692e54c0c796a`, como submódulo Git sin fork. Requiere Git, Make, Docker Compose ≥ 2.24.4, Python 3.11+, `uv` (solo para el MCP) y una clave de API de [build.nvidia.com](https://build.nvidia.com/). La inferencia es remota: no hace falta GPU.

## Primera vez

```sh
make setup
# .env: contraseñas de NovaRetail (propietario y lector).
# infrastructure/auto-ontology.env: todos los CHANGE_ME, clave NVIDIA y AUTH_SECRET (openssl rand -hex 32).
# CONNECTION_STRINGS debe usar ontology_reader con el mismo READER_PASSWORD de .env (codificado para URL).
make lab-start
make lab-compile
```

Abrir http://localhost:3000 con las credenciales de administrador. `lab-start` siembra datos solo si la base está vacía; si encuentra los seis esquemas, los conserva; si el estado es inesperado, se detiene sin borrar nada.

## Conexiones

| Servicio | Dirección | Usuario |
|---|---|---|
| NovaRetail (operacional) | `localhost:5434` / `novaretail` | `ontology_reader` (lectura) o `novaretail` (propietario) |
| Almacén semántico de NVIDIA | `localhost:5436` / `auto_ontology` | `postgres`; solo inspección |
| UI y API de NVIDIA | http://localhost:3000 | administrador configurado |
| MCP | http://127.0.0.1:3003/mcp | inicio de sesión de NVIDIA |
| pgAdmin | http://localhost:5050 | `PGADMIN_EMAIL` |

Todo se publica solo en loopback. El backend (3001) y la ingesta (3002) no se publican: ver [fronteras de seguridad](architecture.md#fronteras-de-seguridad).

## MCP

```sh
make mcp-start
```

Arranca el servidor MCP oficial de NVIDIA v1.4.0 con `uvx`, en primer plano. El valor `AUTO_ONTOLOGY_MCP_PUBLIC_URL` de `infrastructure/auto-ontology.env` debe coincidir con la URL que usa el cliente (`http://127.0.0.1:3003`). Configuración de Claude Desktop:

```json
{ "mcpServers": { "auto-ontology": { "command": "npx", "args": ["mcp-remote", "http://127.0.0.1:3003/mcp"] } } }
```

El cliente pide iniciar sesión en NVIDIA y cada llamada se hace con los permisos de esa persona.

## Ciclo de vida del entorno

- `make lab-stop` para contenedores sin borrar volúmenes; `make lab-start` los recupera.
- `make data-seed` es **destructivo**: reconstruye los seis esquemas.
- `make lifecycle-migrate` / `lifecycle-rollback` aplican y deshacen los cambios de esquema del caso 7.
- No versionar nunca los ficheros `.env`, exportaciones ni volcados del almacén semántico.

## Cambios respecto a v1.3.0

- Nuevo servidor MCP con `check_answerable`, `ask_question` y herramientas de lectura de términos.
- Ruta de cobertura semántica `/api/question-entity-coverage`.
- Certificación por término, atributo y métrica; etiquetas y propietarios.
- Los nombres de servicio de Compose no cambian: el override de este repo sigue siendo válido (`docker compose config` verificado).

## Estado de verificación

Verificado en el entorno de desarrollo: merge de Compose v1.4.0 + override (solo loopback, 3001/3002 sin publicar), seed, migraciones del caso 7 en ambos sentidos y SQL de todas las métricas del contrato en sus cuatro versiones. No verificado: arranque completo del stack, compilación y llamadas al agente, porque requieren clave de NVIDIA.
