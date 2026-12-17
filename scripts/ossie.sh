#!/bin/sh
# Caso 8: publica el contrato como Apache Ossie y lo pasa por los conversores oficiales.
# Todo es offline: no hace falta NVIDIA ni una cuenta de Snowflake.
set -eu
cd "$(dirname "$0")/.."
root=$(pwd)
tools="$root/.tools/ossie-converters"
pin=d8d703a          # apache/ossie-converters, con la spec 0.3.0.dev0 como submódulo
out="$root/build/ossie"
py="$root/.venv/bin/python"

tools() {
  if [ ! -d "$tools" ]; then
    git clone -q --recurse-submodules https://github.com/apache/ossie-converters.git "$tools"
  fi
  git -C "$tools" checkout -q "$pin" && git -C "$tools" submodule update -q --init
  (cd "$tools/nvidia" && uv sync -q) && (cd "$tools/snowflake" && uv sync -q) && (cd "$tools/ossie" && uv sync -q 2>/dev/null || true)
}

# Descarga los conversores la primera vez (o si cambia el pin) para que publish y roundtrip funcionen solos.
ensure_tools() {
  command -v uv >/dev/null 2>&1 || { echo "Hace falta uv (https://docs.astral.sh/uv/) para los conversores de Ossie" >&2; exit 1; }
  if [ ! -d "$tools/ossie" ] || [ "$(git -C "$tools" rev-parse --short=7 HEAD 2>/dev/null)" != "$pin" ]; then
    echo "Descargando los conversores oficiales de Ossie ($pin)..."
    tools
  fi
}

publish() {
  ensure_tools
  mkdir -p "$out"
  "$py" knowledge/to_ossie.py ${VERSION:+--version "$VERSION"} -o "$out/novaretail.yaml"
  (cd "$tools/ossie" && uv run -q validation/validate.py "$out/novaretail.yaml")
}

roundtrip() {
  ensure_tools
  # Snowflake Cortex Analyst: ida y vuelta completa.
  (cd "$tools/snowflake" && uv run -q ossie-snowflake ossie-to-snowflake -i "$out/novaretail.yaml" -o "$out/snowflake.cortex.yaml" \
    && uv run -q ossie-snowflake snowflake-to-ossie -i "$out/snowflake.cortex.yaml" -o "$out/roundtrip.snowflake.yaml") 2>"$out/snowflake.warnings.txt"
  # NVIDIA solo acepta términos sobre tablas físicas: los datasets definidos por consulta no pueden viajar.
  excluded=$("$py" -c "
import sys, yaml
d = yaml.safe_load(open(sys.argv[1])); keep = [x for x in d['datasets'] if not x['source'].lstrip().upper().startswith(('SELECT', 'WITH'))]
print(len(d['datasets']) - len(keep)); d['datasets'] = keep
yaml.safe_dump(d, open(sys.argv[2], 'w'), sort_keys=False, allow_unicode=True)" "$out/novaretail.yaml" "$out/novaretail.tables-only.yaml")
  (cd "$tools/nvidia" && uv run -q ossie-nvidia-auto-ontology export -i "$out/novaretail.tables-only.yaml" -o "$out/nvidia.auto_ontology.yaml" \
    && uv run -q ossie-nvidia-auto-ontology import -i "$out/nvidia.auto_ontology.yaml" -o "$out/roundtrip.nvidia.yaml" \
         --ontology-output "$out/nvidia.ontology.yaml" --mapping-output "$out/nvidia.mapping.yaml") 2>"$out/nvidia.warnings.txt"
  {
    "$py" scripts/ossie_compare.py "$out/novaretail.yaml" "$out/roundtrip.snowflake.yaml" --label "Snowflake Cortex Analyst"
    echo
    "$py" scripts/ossie_compare.py "$out/novaretail.yaml" "$out/roundtrip.nvidia.yaml" --label "NVIDIA Auto-Ontology" --excluded "$excluded"
  } > "$out/report.md"
  cat "$out/report.md"
  echo
  echo "Artefactos en build/ossie/: Ossie publicado, YAML de Snowflake, documento NVIDIA, ontología y mapeo Ossie generados por NVIDIA."
}

case "${1:-}" in
  tools) tools ;;
  publish) publish ;;
  roundtrip) roundtrip ;;
  all) tools; publish; roundtrip ;;
  *) echo "Uso: $0 tools|publish|roundtrip|all" >&2; exit 2 ;;
esac
