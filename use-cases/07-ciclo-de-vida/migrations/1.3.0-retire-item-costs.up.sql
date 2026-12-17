-- Fase 4: Finanzas retira la tabla legacy de costes estándar (contrato 1.3.0).
-- Reversible: se mueve a un esquema sin permisos de lectura para NVIDIA en lugar de borrarla.
CREATE SCHEMA IF NOT EXISTS legacy;
REVOKE ALL ON SCHEMA legacy FROM PUBLIC;
ALTER TABLE finance.item_costs SET SCHEMA legacy;
