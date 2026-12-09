SELECT 'CREATE ROLE ontology_reader LOGIN' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='ontology_reader') \gexec
ALTER ROLE ontology_reader WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD :'reader_password';
ALTER ROLE ontology_reader SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE novaretail TO ontology_reader;
GRANT USAGE ON SCHEMA crm,ecommerce,pos,finance,inventory,marketing TO ontology_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA crm,ecommerce,pos,finance,inventory,marketing TO ontology_reader;
