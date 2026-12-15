-- Deshace la fase 2: vuelve al esquema de la versión 1.0.0.
ALTER TABLE inventory.stock_levels RENAME COLUMN reserved_units TO reserved;
DROP TABLE IF EXISTS crm.support_cases;
