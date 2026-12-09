DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM ecommerce.orders o JOIN (SELECT order_id,sum(round(qty*unit_net*(1+tax_rate),2)) AS total FROM ecommerce.order_items GROUP BY order_id) l USING(order_id) WHERE o.amount<>l.total) THEN RAISE EXCEPTION 'Order totals mismatch'; END IF;
 IF EXISTS (SELECT 1 FROM ecommerce.orders o LEFT JOIN (SELECT order_id,sum(amount) AS total FROM ecommerce.payments GROUP BY order_id) p USING(order_id) WHERE o.status='COMPLETED' AND o.amount IS DISTINCT FROM p.total) THEN RAISE EXCEPTION 'Payment totals mismatch'; END IF;
 IF EXISTS (SELECT 1 FROM finance.invoices f LEFT JOIN (SELECT invoice_id,sum(amount) AS total FROM finance.invoice_lines GROUP BY invoice_id) l USING(invoice_id) WHERE f.amount IS DISTINCT FROM l.total) THEN RAISE EXCEPTION 'Invoice totals mismatch'; END IF;
 IF EXISTS (SELECT 1 FROM finance.credit_notes c LEFT JOIN (SELECT credit_id,sum(amount) AS total FROM finance.credit_note_lines GROUP BY credit_id) l USING(credit_id) WHERE c.amount IS DISTINCT FROM l.total) THEN RAISE EXCEPTION 'Credit totals mismatch'; END IF;
 IF EXISTS (SELECT 1 FROM ecommerce.users u LEFT JOIN crm.customer_identities c ON c.web_ref=u.user_id WHERE c.customer_id IS NULL) THEN RAISE EXCEPTION 'Missing web identity'; END IF;
 IF EXISTS (SELECT 1 FROM pos.tickets t LEFT JOIN crm.customer_identities c ON c.card_ref=t.card_ref WHERE t.card_ref IS NOT NULL AND c.customer_id IS NULL) THEN RAISE EXCEPTION 'Missing POS identity'; END IF;
 IF NOT EXISTS (SELECT 1 FROM ecommerce.orders o JOIN (SELECT order_id FROM ecommerce.payments GROUP BY order_id HAVING count(*)>1) p USING(order_id) JOIN (SELECT order_id FROM ecommerce.order_items GROUP BY order_id HAVING count(*)>1) l USING(order_id)) THEN RAISE EXCEPTION 'Missing fanout case'; END IF;
 IF NOT EXISTS (SELECT 1 FROM finance.credit_notes) THEN RAISE EXCEPTION 'Missing credits'; END IF;
END $$;
SELECT 'Validation passed' AS status;
