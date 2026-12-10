-- New table, no change to the original 27 tables. Same delta for all runs.
CREATE TABLE crm.support_cases (
 case_id bigint PRIMARY KEY,
 customer_id text REFERENCES crm.customers(customer_id),
 opened_at date NOT NULL,
 status text NOT NULL
);
INSERT INTO crm.support_cases
SELECT i, 'CUST-' || (1+(i*37)%2500), DATE '2026-11-01'+(i%30),
 CASE WHEN i%3=0 THEN 'OPEN' ELSE 'CLOSED' END
FROM generate_series(1,600) i;
GRANT SELECT ON crm.support_cases TO ontology_reader;
ANALYZE crm.support_cases;
