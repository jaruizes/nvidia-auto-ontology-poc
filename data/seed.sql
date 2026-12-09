-- Deterministic integer arithmetic, fixed date window; scale=1 is a laptop dataset.
CREATE TEMP TABLE config AS SELECT :scale::int AS s;
INSERT INTO crm.customers SELECT 'CUST-'||i,'Synthetic customer '||i,(ARRAY['Standard','Premium','Budget'])[1+i%3],DATE '2024-01-01'+i%365 FROM generate_series(1,2500*(SELECT s FROM config)) i;
INSERT INTO crm.customer_identities SELECT customer_id,'USR-'||i,'CARD-'||i,'BILL-'||i FROM crm.customers CROSS JOIN LATERAL (SELECT split_part(customer_id,'-',2)::int AS i) x;
INSERT INTO crm.loyalty_members SELECT 'LOY-'||customer_id,customer_id,created_at+30 FROM crm.customers WHERE split_part(customer_id,'-',2)::int%3=0;
INSERT INTO ecommerce.users SELECT web_ref,split_part(web_ref,'-',2)::int%11<>0 FROM crm.customer_identities;
INSERT INTO ecommerce.products SELECT 'P-'||i,(ARRAY['Headphones','Running shoes','Jacket','Desk lamp','Board game','Coffee'])[1+i%6]||' model '||i,(ARRAY['Electronics','Sports','Fashion','Home','Toys','Food'])[1+i%6],'SKU-'||i FROM generate_series(1,2500) i;
INSERT INTO pos.articles SELECT 'ART-'||split_part(sku,'-',2),name,category,sku FROM ecommerce.products;
INSERT INTO inventory.stock_items SELECT sku,name,'ITEM-'||split_part(sku,'-',2) FROM ecommerce.products;
INSERT INTO pos.shops SELECT i,(ARRAY['Madrid','Barcelona','Valencia','Seville','Bilbao'])[1+i%5] FROM generate_series(1,50) i;
INSERT INTO inventory.warehouses SELECT i,'Warehouse '||i FROM generate_series(1,5) i;
INSERT INTO finance.item_costs SELECT item_ref,d,round((5+split_part(item_ref,'-',2)::int%90)*factor,2) FROM inventory.stock_items CROSS JOIN (VALUES (DATE '2025-01-01',0.55::numeric),(DATE '2026-01-01',0.60::numeric)) v(d,factor);
-- November/December are deliberately overrepresented; fixed reporting window.
CREATE TEMP TABLE transactions AS
SELECT i, CASE WHEN i<=15000*s THEN 'ONLINE' ELSE 'STORE' END AS channel,
  1+((i::bigint*7919)% (2500*s)) AS customer,
  CASE WHEN i%4=0 THEN DATE '2025-11-01'+(i%61)
       WHEN i%4=1 THEN DATE '2026-11-01'+(i%61)
       ELSE DATE '2025-01-01'+((i::bigint*37)%730)::int END AS d,
  CASE WHEN i<=15000*s AND i%13=0 THEN 'CANCELLED'
       WHEN i<=15000*s AND i%17=0 THEN 'PENDING' ELSE 'COMPLETED' END AS status
FROM config CROSS JOIN LATERAL generate_series(1,50000*s) i;
CREATE TEMP TABLE lines AS
SELECT t.i,t.channel,l AS line_no,1+((t.i::bigint*97+l*101)%2500)::int AS p,1+(t.i+l)%3 AS qty
FROM transactions t CROSS JOIN LATERAL generate_series(1,1+t.i%4) l;
ALTER TABLE lines ADD COLUMN unit_net numeric(12,2);
UPDATE lines SET unit_net=5+p%90;
CREATE TEMP TABLE totals AS SELECT i,sum(qty*unit_net) AS net,sum(round(qty*unit_net*1.21,2)) AS gross FROM lines GROUP BY i;
INSERT INTO ecommerce.orders SELECT t.i,'USR-'||customer,d,CASE WHEN status='COMPLETED' THEN d+2 END,status,gross FROM transactions t JOIN totals USING(i) WHERE channel='ONLINE';
INSERT INTO ecommerce.order_items SELECT i,line_no,'P-'||p,qty,unit_net,0.21 FROM lines WHERE channel='ONLINE';
INSERT INTO ecommerce.payments SELECT order_id*2,order_id,ordered_at,CASE WHEN order_id%5=0 THEN round(amount/2,2) ELSE amount END FROM ecommerce.orders WHERE status='COMPLETED';
INSERT INTO ecommerce.payments SELECT order_id*2+1,order_id,ordered_at+1,amount-round(amount/2,2) FROM ecommerce.orders WHERE status='COMPLETED' AND order_id%5=0;
INSERT INTO pos.tickets SELECT t.i,CASE WHEN t.i%7<>0 THEN 'CARD-'||customer END,1+t.i%50,d,gross FROM transactions t JOIN totals USING(i) WHERE channel='STORE';
INSERT INTO pos.ticket_lines SELECT i,line_no,'ART-'||p,qty,unit_net,0.21 FROM lines WHERE channel='STORE';
INSERT INTO ecommerce.refunds SELECT o.order_id,o.order_id,1,o.delivered_at+7,1,round(l.unit_net*1.21,2) FROM ecommerce.orders o JOIN ecommerce.order_items l ON l.order_id=o.order_id AND l.line_no=1 WHERE o.status='COMPLETED' AND o.order_id%9=0;
INSERT INTO pos.ticket_returns SELECT t.ticket_id,t.ticket_id,1,t.sold_at+7,1,round(l.unit_net*1.21,2) FROM pos.tickets t JOIN pos.ticket_lines l ON l.ticket_id=t.ticket_id AND l.line_no=1 WHERE t.ticket_id%11=0;
INSERT INTO finance.invoices SELECT t.i,CASE WHEN channel='STORE' AND t.i%7=0 THEN NULL ELSE 'BILL-'||customer END,channel,t.i,d+2,CASE WHEN t.i%19<>0 THEN d+3 END,CASE WHEN t.i%19=0 THEN 'DRAFT' ELSE 'POSTED' END,net FROM transactions t JOIN totals USING(i) WHERE status='COMPLETED';
INSERT INTO finance.invoice_lines SELECT f.invoice_id,l.line_no,'ITEM-'||p,qty,qty*unit_net,qty*round(unit_net*CASE WHEN f.issued_at<DATE '2026-01-03' THEN 0.55 ELSE 0.60 END,2) FROM finance.invoices f JOIN lines l ON l.i=f.source_ref;
INSERT INTO finance.credit_notes
SELECT f.invoice_id,f.invoice_id,r.d,'POSTED',round(r.amount/1.21,2)
FROM finance.invoices f JOIN (
 SELECT order_id AS id,refunded_at AS d,amount FROM ecommerce.refunds
 UNION ALL SELECT ticket_id,returned_at,amount FROM pos.ticket_returns
) r ON r.id=f.source_ref WHERE f.status='POSTED';
INSERT INTO finance.credit_note_lines SELECT c.credit_id,1,l.item_ref,1,c.amount,round(l.cost_amount/l.qty,2) FROM finance.credit_notes c JOIN finance.invoice_lines l ON l.invoice_id=c.invoice_id AND l.line_no=1;
INSERT INTO inventory.stock_levels SELECT sku,warehouse_id,d,100+i%300, i%25 FROM inventory.stock_items CROSS JOIN inventory.warehouses CROSS JOIN (VALUES (DATE '2025-12-31'),(DATE '2026-12-31')) v(d) CROSS JOIN LATERAL (SELECT split_part(sku,'-',2)::int+warehouse_id AS i) x;
INSERT INTO inventory.stock_movements SELECT i,'SKU-'||(1+i%2500),1+i%5,DATE '2025-01-01'+i%730,CASE WHEN i%2=0 THEN 20 ELSE -5 END FROM generate_series(1,10000*(SELECT s FROM config)) i;
INSERT INTO inventory.purchase_orders SELECT i,'SKU-'||(1+i%2500),1+i%5,DATE '2025-01-01'+i%730,20+i%100,CASE WHEN i%5=0 THEN 'OPEN' ELSE 'RECEIVED' END FROM generate_series(1,1000*(SELECT s FROM config)) i;
INSERT INTO marketing.campaigns SELECT i,CASE WHEN i=1 THEN 'Black Friday 2026' ELSE 'Campaign '||i END,CASE WHEN i=1 THEN DATE '2026-11-23' ELSE DATE '2025-01-01'+(i*7)%700 END,CASE WHEN i=1 THEN DATE '2026-11-30' ELSE DATE '2025-01-08'+(i*7)%700 END FROM generate_series(1,100) i;
INSERT INTO marketing.promotions SELECT campaign_id,campaign_id,5+campaign_id%15 FROM marketing.campaigns;
-- Redemptions are attribution records, not additional discounts to subtract from already-net sales.
INSERT INTO marketing.campaign_redemptions SELECT t.i,c.campaign_id,t.channel,t.i,t.d,round(tot.net*(5+c.campaign_id%15)/100,2)
FROM transactions t JOIN totals tot USING(i) JOIN LATERAL (SELECT campaign_id FROM marketing.campaigns WHERE t.d BETWEEN starts_at AND ends_at ORDER BY campaign_id LIMIT 1) c ON true WHERE t.status='COMPLETED' AND t.i%5=0;
ANALYZE;
