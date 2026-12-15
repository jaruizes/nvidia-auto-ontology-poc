-- Deshace el cambio rompedor. La tabla de soporte se conserva (es aditiva y el Workspace la usa).
ALTER TABLE inventory.stock_levels RENAME COLUMN reserved_units TO reserved;
