-- Gold queries, not installed as views or supplied to discovery.
SELECT 'net_revenue_nov_2026' AS metric,
 (SELECT coalesce(sum(amount),0) FROM finance.invoices WHERE status='POSTED' AND posted_at>=DATE '2026-11-01' AND posted_at<DATE '2026-12-01')
 -(SELECT coalesce(sum(amount),0) FROM finance.credit_notes WHERE status='POSTED' AND posted_at>=DATE '2026-11-01' AND posted_at<DATE '2026-12-01') AS value;
SELECT 'omnichannel_2026' AS metric,count(*) AS value FROM crm.customer_identities c
WHERE EXISTS (SELECT 1 FROM ecommerce.orders o WHERE o.user_id=c.web_ref AND o.status='COMPLETED' AND delivered_at>=DATE '2026-01-01' AND delivered_at<DATE '2027-01-01')
AND EXISTS (SELECT 1 FROM pos.tickets t WHERE t.card_ref=c.card_ref AND sold_at>=DATE '2026-01-01' AND sold_at<DATE '2027-01-01');
SELECT 'available_stock_2026' AS metric,sum(on_hand-reserved) AS value FROM inventory.stock_levels WHERE snapshot_at=DATE '2026-12-31';
