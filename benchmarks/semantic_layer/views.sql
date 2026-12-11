-- Install only after native ontology snapshot/evaluation. No gold answers stored.
CREATE SCHEMA benchmark_semantic;
CREATE VIEW benchmark_semantic.customer_identity AS
 SELECT c.customer_id,c.segment,c.created_at,i.web_ref,i.card_ref,i.billing_ref,l.member_id
 FROM crm.customers c LEFT JOIN crm.customer_identities i USING(customer_id)
 LEFT JOIN crm.loyalty_members l USING(customer_id);
CREATE VIEW benchmark_semantic.valid_purchases AS
 SELECT c.customer_id,'ONLINE'::text channel,o.delivered_at purchase_date,o.order_id transaction_id
 FROM ecommerce.orders o JOIN crm.customer_identities c ON c.web_ref=o.user_id
 WHERE o.status='COMPLETED' AND o.delivered_at IS NOT NULL
 UNION ALL
 SELECT c.customer_id,'STORE',t.sold_at,t.ticket_id FROM pos.tickets t JOIN crm.customer_identities c ON c.card_ref=t.card_ref;
CREATE VIEW benchmark_semantic.revenue_facts AS
 SELECT i.posted_at posting_date,i.billing_ref,i.source_channel,i.amount net_revenue
 FROM finance.invoices i WHERE i.status='POSTED'
 UNION ALL
 SELECT c.posted_at,i.billing_ref,i.source_channel,-c.amount
 FROM finance.credit_notes c JOIN finance.invoices i USING(invoice_id) WHERE c.status='POSTED';
CREATE VIEW benchmark_semantic.margin_facts AS
 SELECT i.posted_at posting_date,i.billing_ref,i.source_channel,l.item_ref,l.amount-l.cost_amount gross_margin
 FROM finance.invoice_lines l JOIN finance.invoices i USING(invoice_id) WHERE i.status='POSTED'
 UNION ALL
 SELECT c.posted_at,i.billing_ref,i.source_channel,l.item_ref,-(l.amount-l.cost_amount)
 FROM finance.credit_note_lines l JOIN finance.credit_notes c USING(credit_id) JOIN finance.invoices i USING(invoice_id) WHERE c.status='POSTED';
CREATE VIEW benchmark_semantic.stock_facts AS
 SELECT sku,warehouse_id,snapshot_at,on_hand,reserved,on_hand-reserved available_units FROM inventory.stock_levels;
GRANT USAGE ON SCHEMA benchmark_semantic TO ontology_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA benchmark_semantic TO ontology_reader;
