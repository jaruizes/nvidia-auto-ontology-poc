# Withheld reference semantics

Use reporting as-of date 2026-12-31, not CURRENT_DATE. These rules are fictional and are intentionally not installed as source database views or comments during discovery.

- Net revenue: posted invoice amounts less posted credit note amounts, excluding VAT, filtered by each document's posting date. Drafts are excluded.
- Gross margin: net revenue minus invoice line cost plus credited line cost, with matching posting dates.
- Customer: CRM identity, not web account. Join web_ref, card_ref and billing_ref through crm.customer_identities. Anonymous physical purchases cannot be attributed to an individual.
- Active customer (Marketing): completed online orders by delivery date or identified store purchases by sale date in the previous 90 days (inclusive reporting date).
- Active customer (Finance): customers with posted invoices in the previous 12 months.
- Omnichannel: identified customers with completed online and physical purchases in the requested period.
- Product: match online and POS sku with inventory.stock_items.sku; finance item_ref maps through inventory.stock_items.
- Available stock: on_hand minus reserved at a specified snapshot date.
- Orders and tickets contain VAT; invoice and credit amounts exclude VAT. A refund is not a second credit deduction.
- Marketing redemptions are attribution signals; advertising spend is absent, so ROAS is not answerable.
- Avoid line/payment fanout: aggregate separately at order grain.
- This is a simplified synthetic accounting policy, not GAAP/IFRS guidance.
