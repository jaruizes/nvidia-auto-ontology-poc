ALTER TABLE legacy.item_costs SET SCHEMA finance;
GRANT SELECT ON finance.item_costs TO ontology_reader;
