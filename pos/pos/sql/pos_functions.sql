-- POS report functions (installed by: python manage.py setup_pos_accounts, or install_pos_sql)
-- Customer and supplier account statements, date wise, with the opening balance and a running balance.

-- ---------------------------------------------------------------------------------------------------
-- Customer statement. Balance = what the customer owes (positive, Dr) or has paid in advance (negative, Cr).
--   Debit : sales, cash refunds of returns, penalties charged, deposits paid back
--   Credit: paid at sale, sales returns, installments received, deposits received
--   Paid from the customer's deposit: shown with no amount (the deposit was already counted when received)
-- ---------------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_pos_customer_statement(p_customer TEXT, p_from DATE, p_to DATE, p_center TEXT DEFAULT NULL)
RETURNS TABLE (row_no BIGINT, tran_date DATE, particular TEXT, ref_no TEXT, debit NUMERIC, credit NUMERIC, balance NUMERIC)
LANGUAGE plpgsql STABLE AS $$
BEGIN
  RETURN QUERY
  WITH pt AS (
    SELECT code, name, kind FROM pos_payment_type
  ),
  mv AS (
    -- sales
    SELECT i.invoice_date AS d, 1 AS s, i.id AS k,
           'Sale' || CASE WHEN i.sales_type = 'EMI' THEN ' (EMI)' ELSE '' END || ' ' || i.invoice_no AS p,
           i.invoice_no::TEXT AS r, i.net_amount AS dr, 0::NUMERIC AS cr
      FROM pos_invoice i
     WHERE i.tran_type = 'SL' AND i.customer_id = p_customer AND (p_center IS NULL OR i.center_code = p_center)
    UNION ALL
    -- paid at the sale (down payment / cash paid)
    SELECT i.invoice_date, 2, i.id,
           CASE WHEN COALESCE(t.kind, 'C') = 'D' THEN 'Paid at sale from deposit'
                ELSE 'Paid at sale (' || COALESCE(t.name, 'Cash') || ')' END
           || CASE WHEN i.payment_ref <> '' THEN ' ' || i.payment_ref ELSE '' END,
           i.invoice_no, 0, CASE WHEN COALESCE(t.kind, 'C') = 'D' THEN 0 ELSE i.total_pay END
      FROM pos_invoice i LEFT JOIN pt t ON t.code = i.payment_type
     WHERE i.tran_type = 'SL' AND i.total_pay > 0 AND i.customer_id = p_customer
       AND (p_center IS NULL OR i.center_code = p_center)
    UNION ALL
    -- sales returns
    SELECT i.invoice_date, 3, i.id, 'Sales return ' || i.invoice_no
           || CASE WHEN i.reference_no <> '' THEN ' (sale ' || i.reference_no || ')' ELSE '' END,
           i.invoice_no, 0, i.net_amount
      FROM pos_invoice i
     WHERE i.tran_type = 'RT' AND i.customer_id = p_customer AND (p_center IS NULL OR i.center_code = p_center)
    UNION ALL
    SELECT i.invoice_date, 4, i.id, 'Cash refund of return ' || i.invoice_no, i.invoice_no, i.total_pay, 0
      FROM pos_invoice i
     WHERE i.tran_type = 'RT' AND i.total_pay > 0 AND i.customer_id = p_customer
       AND (p_center IS NULL OR i.center_code = p_center)
    UNION ALL
    -- installments received
    SELECT e.entry_date, 5, e.id,
           'Penalty charged (memo ' || e.memo_no || ')', e.memo_no, e.penalty, 0
      FROM pos_emi_receive e
     WHERE e.penalty > 0 AND e.customer_id = p_customer AND (p_center IS NULL OR e.center_code = p_center)
    UNION ALL
    SELECT e.entry_date, 6, e.id,
           'Installment received, sale ' || i.invoice_no || ' ('
           || CASE WHEN COALESCE(t.kind, 'C') = 'D' THEN 'from deposit' ELSE COALESCE(t.name, 'Cash') END || ')'
           || CASE WHEN e.payment_ref <> '' THEN ' ' || e.payment_ref ELSE '' END,
           e.memo_no, 0, CASE WHEN COALESCE(t.kind, 'C') = 'D' THEN 0 ELSE e.amount + e.penalty END
      FROM pos_emi_receive e JOIN pos_invoice i ON i.id = e.invoice_id LEFT JOIN pt t ON t.code = e.payment_type
     WHERE e.customer_id = p_customer AND (p_center IS NULL OR e.center_code = p_center)
    UNION ALL
    -- deposits received / paid back
    SELECT dp.deposit_date, 7, dp.id,
           'Deposit received (' || COALESCE(t.name, 'Cash') || ')'
           || CASE WHEN dp.payment_ref <> '' THEN ' ' || dp.payment_ref ELSE '' END,
           dp.memo_no, 0, dp.amount
      FROM pos_deposit dp LEFT JOIN pt t ON t.code = dp.payment_type
     WHERE dp.source = 'DEP' AND dp.customer_id = p_customer AND (p_center IS NULL OR dp.center_code = p_center)
    UNION ALL
    SELECT dp.deposit_date, 8, dp.id, 'Deposit paid back', dp.memo_no, -dp.amount, 0
      FROM pos_deposit dp
     WHERE dp.source = 'CLOS' AND dp.customer_id = p_customer AND (p_center IS NULL OR dp.center_code = p_center)
    UNION ALL
    -- entries made in Accounts (Account Transaction, Journal Voucher ...) on the customer's party account;
    -- the vouchers of POS entries (type POS...) are left out: those entries are listed above
    SELECT td.transaction_date, 9, td.batch_number,
           'Accounts: ' || COALESCE(NULLIF(td.transaction_narration, ''), td.tran_type),
           'V' || td.batch_number::TEXT,
           CASE WHEN td.tran_debit_credit = 'D' THEN td.tran_amount ELSE 0 END,
           CASE WHEN td.tran_debit_credit = 'C' THEN td.tran_amount ELSE 0 END
      FROM finance_transaction_details td JOIN finance_accounts_balance ab ON ab.account_number = td.account_number
     WHERE ab.client_id = p_customer AND td.tran_type NOT LIKE 'POS%' AND td.cancel_by IS NULL
       AND (p_center IS NULL OR td.branch_code = (SELECT c.branch_code FROM pos_center c WHERE c.center_code = p_center))
  ),
  op AS (
    SELECT COALESCE(SUM(dr - cr), 0) AS amt FROM mv WHERE p_from IS NOT NULL AND d < p_from
  ),
  lst AS (
    SELECT p_from AS d, 0 AS s, 0 AS k, 'Opening balance'::TEXT AS p, ''::TEXT AS r,
           GREATEST((SELECT amt FROM op), 0) AS dr, GREATEST(-(SELECT amt FROM op), 0) AS cr
    UNION ALL
    SELECT mv.d, mv.s, mv.k, mv.p, mv.r, mv.dr, mv.cr FROM mv
     WHERE (p_from IS NULL OR mv.d >= p_from) AND (p_to IS NULL OR mv.d <= p_to)
  )
  SELECT ROW_NUMBER() OVER w, lst.d, lst.p, lst.r, lst.dr, lst.cr, SUM(lst.dr - lst.cr) OVER w
    FROM lst
  WINDOW w AS (ORDER BY lst.s = 0 DESC, lst.d, lst.s, lst.k ROWS UNBOUNDED PRECEDING)
  ORDER BY 1;
END;
$$;


-- ---------------------------------------------------------------------------------------------------
-- Supplier statement. Balance = what we owe the supplier (positive, Cr) or have paid in advance (negative).
-- Also lists payments made in Accounts on the supplier's party account.
--   Credit: purchases, refunds received on purchase returns
--   Debit : paid at purchase, purchase returns, bills paid (Transaction Entry, type Bill)
-- ---------------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_pos_supplier_statement(p_supplier TEXT, p_from DATE, p_to DATE, p_center TEXT DEFAULT NULL)
RETURNS TABLE (row_no BIGINT, tran_date DATE, particular TEXT, ref_no TEXT, debit NUMERIC, credit NUMERIC, balance NUMERIC)
LANGUAGE plpgsql STABLE AS $$
BEGIN
  RETURN QUERY
  WITH pt AS (
    SELECT code, name FROM pos_payment_type
  ),
  mv AS (
    SELECT i.invoice_date AS d, 1 AS s, i.id AS k,
           'Purchase ' || i.invoice_no || CASE WHEN i.reference_no <> '' THEN ' (bill ' || i.reference_no || ')' ELSE '' END AS p,
           i.invoice_no::TEXT AS r, 0::NUMERIC AS dr, i.net_amount AS cr
      FROM pos_invoice i
     WHERE i.tran_type = 'PH' AND i.supplier_id = p_supplier AND (p_center IS NULL OR i.center_code = p_center)
    UNION ALL
    SELECT i.invoice_date, 2, i.id,
           'Paid at purchase (' || COALESCE(t.name, 'Cash') || ')' || CASE WHEN i.payment_ref <> '' THEN ' ' || i.payment_ref ELSE '' END,
           i.invoice_no, i.total_pay, 0
      FROM pos_invoice i LEFT JOIN pt t ON t.code = i.payment_type
     WHERE i.tran_type = 'PH' AND i.total_pay > 0 AND i.supplier_id = p_supplier
       AND (p_center IS NULL OR i.center_code = p_center)
    UNION ALL
    SELECT i.invoice_date, 3, i.id,
           'Purchase return ' || i.invoice_no || CASE WHEN i.reference_no <> '' THEN ' (purchase ' || i.reference_no || ')' ELSE '' END,
           i.invoice_no, i.net_amount, 0
      FROM pos_invoice i
     WHERE i.tran_type = 'PR' AND i.supplier_id = p_supplier AND (p_center IS NULL OR i.center_code = p_center)
    UNION ALL
    SELECT i.invoice_date, 4, i.id, 'Refund received on return ' || i.invoice_no, i.invoice_no, 0, i.total_pay
      FROM pos_invoice i
     WHERE i.tran_type = 'PR' AND i.total_pay > 0 AND i.supplier_id = p_supplier
       AND (p_center IS NULL OR i.center_code = p_center)
    UNION ALL
    SELECT c.tran_date, 5, c.id,
           'Bill paid, purchase ' || i.invoice_no || CASE WHEN c.narration <> '' THEN ' - ' || c.narration ELSE '' END,
           c.tran_no::TEXT, c.amount, 0
      FROM pos_cash_tran c JOIN pos_invoice i ON i.id = c.purchase_id
     WHERE c.tran_type = 'BIL' AND i.supplier_id = p_supplier AND (p_center IS NULL OR c.center_code = p_center)
    UNION ALL
    -- payments made in Accounts (Account Transaction: Supplier Bill Payment, Journal Voucher ...) on the
    -- supplier's party account (client id S<supplier>); POS vouchers (type POS...) are listed above
    SELECT td.transaction_date, 6, td.batch_number,
           'Accounts: ' || COALESCE(NULLIF(td.transaction_narration, ''), td.tran_type),
           'V' || td.batch_number::TEXT,
           CASE WHEN td.tran_debit_credit = 'D' THEN td.tran_amount ELSE 0 END,
           CASE WHEN td.tran_debit_credit = 'C' THEN td.tran_amount ELSE 0 END
      FROM finance_transaction_details td JOIN finance_accounts_balance ab ON ab.account_number = td.account_number
     WHERE ab.client_id IN ('S' || p_supplier, p_supplier) AND ab.client_id LIKE 'S%'
       AND td.tran_type NOT LIKE 'POS%' AND td.cancel_by IS NULL
       AND (p_center IS NULL OR td.branch_code = (SELECT c.branch_code FROM pos_center c WHERE c.center_code = p_center))
  ),
  op AS (
    SELECT COALESCE(SUM(cr - dr), 0) AS amt FROM mv WHERE p_from IS NOT NULL AND d < p_from
  ),
  lst AS (
    SELECT p_from AS d, 0 AS s, 0 AS k, 'Opening balance'::TEXT AS p, ''::TEXT AS r,
           GREATEST(-(SELECT amt FROM op), 0) AS dr, GREATEST((SELECT amt FROM op), 0) AS cr
    UNION ALL
    SELECT mv.d, mv.s, mv.k, mv.p, mv.r, mv.dr, mv.cr FROM mv
     WHERE (p_from IS NULL OR mv.d >= p_from) AND (p_to IS NULL OR mv.d <= p_to)
  )
  SELECT ROW_NUMBER() OVER w, lst.d, lst.p, lst.r, lst.dr, lst.cr, SUM(lst.cr - lst.dr) OVER w
    FROM lst
  WINDOW w AS (ORDER BY lst.s = 0 DESC, lst.d, lst.s, lst.k ROWS UNBOUNDED PRECEDING)
  ORDER BY 1;
END;
$$;


-- ---------------------------------------------------------------------------------------------------
-- Product cost & profit. Stock is valued per product and branch by the costing method:
--   FIFO: the first stock in is the first sold (each sale takes the oldest purchase prices first)
--   AVG : weighted average (each purchase re-averages the cost of all stock in hand)
--   SERIAL: a sale with a serial no costs what that unit was bought for (specific identification); others FIFO
-- Stock in : purchase (net price after discount), transfer in (its cost), sales return (at the last sale's cost)
-- Stock out: sale, damage, purchase return, transfer out
-- ---------------------------------------------------------------------------------------------------
-- Purchase cost of a unit by its serial no (the latest purchase line of the product that lists the serial;
-- a purchase line can list several serials separated by commas). NULL when no purchase has the serial.
CREATE OR REPLACE FUNCTION fn_pos_serial_cost(p_product BIGINT, p_serial TEXT, p_qty NUMERIC DEFAULT 1)
RETURNS NUMERIC
LANGUAGE sql STABLE AS $$
  SELECT ROUND(COALESCE(NULLIF(pl.net_price, 0) / NULLIF(pl.quantity, 0), pl.rate), 2)
    FROM pos_invoice_line pl JOIN pos_invoice pi ON pi.id = pl.invoice_id
   WHERE pi.tran_type IN ('PH', 'OS') AND pl.product_id = p_product AND TRIM(COALESCE(p_serial, '')) <> ''
     AND UPPER(TRIM(p_serial)) = ANY (SELECT UPPER(TRIM(s)) FROM unnest(string_to_array(pl.serial_no, ',')) s)
   ORDER BY pi.invoice_date DESC, pl.id DESC
   LIMIT 1;
$$;


CREATE OR REPLACE FUNCTION fn_pos_profit_rows(p_from DATE, p_to DATE, p_center TEXT, p_product BIGINT, p_method TEXT)
RETURNS TABLE (product_id BIGINT, center_code TEXT, sold_qty NUMERIC, sales_value NUMERIC, sales_cost NUMERIC,
               ret_qty NUMERIC, ret_value NUMERIC, ret_cost NUMERIC, dmg_qty NUMERIC, dmg_cost NUMERIC,
               close_qty NUMERIC, close_value NUMERIC)
LANGUAGE plpgsql STABLE AS $$
DECLARE
  r RECORD; cur_p BIGINT := NULL; cur_c TEXT := NULL;
  lq NUMERIC[]; lr NUMERIC[];                  -- FIFO layers: quantity, unit cost (oldest first)
  aq NUMERIC; av NUMERIC; last_cost NUMERIC;   -- stock in hand: quantity, value; cost of the last stock out
  unit NUMERIC; cost NUMERIC; need NUMERIC; take NUMERIC; k INT; n INT; inp BOOLEAN;
  s_q NUMERIC; s_v NUMERIC; s_c NUMERIC; r_q NUMERIC; r_v NUMERIC; r_c NUMERIC; d_q NUMERIC; d_c NUMERIC; act BOOLEAN;
BEGIN
  FOR r IN
    SELECT l.product_id AS pid, iv.center_code AS cc, iv.tran_type AS tt, iv.invoice_date AS d, l.quantity AS q,
           l.net_price AS np, l.cost_rate AS cr, l.rate AS rt, pr.purchase_price AS pp, l.serial_no AS sn
      FROM pos_invoice_line l JOIN pos_invoice iv ON iv.id = l.invoice_id JOIN pos_product pr ON pr.id = l.product_id
     WHERE iv.tran_type IN ('OS', 'PH', 'TI', 'RT', 'SL', 'DM', 'PR', 'TO') AND l.quantity > 0
       AND (p_to IS NULL OR iv.invoice_date <= p_to) AND (p_center IS NULL OR iv.center_code = p_center)
       AND (p_product IS NULL OR l.product_id = p_product)
     ORDER BY l.product_id, iv.center_code, iv.invoice_date,
              CASE WHEN iv.tran_type IN ('OS', 'PH', 'TI', 'RT') THEN 0 ELSE 1 END, iv.id, l.id
  LOOP
    IF cur_p IS DISTINCT FROM r.pid OR cur_c IS DISTINCT FROM r.cc THEN
      IF cur_p IS NOT NULL AND (act OR aq <> 0) THEN
        product_id := cur_p; center_code := cur_c; sold_qty := s_q; sales_value := s_v; sales_cost := ROUND(s_c, 2);
        ret_qty := r_q; ret_value := r_v; ret_cost := ROUND(r_c, 2); dmg_qty := d_q; dmg_cost := ROUND(d_c, 2);
        close_qty := aq; close_value := ROUND(av, 2);
        RETURN NEXT;
      END IF;
      cur_p := r.pid; cur_c := r.cc; lq := '{}'; lr := '{}'; aq := 0; av := 0; last_cost := NULL;
      s_q := 0; s_v := 0; s_c := 0; r_q := 0; r_v := 0; r_c := 0; d_q := 0; d_c := 0; act := FALSE;
    END IF;
    inp := p_from IS NULL OR r.d >= p_from;
    IF r.tt IN ('OS', 'PH', 'TI', 'RT') THEN                                  -- stock in
      unit := CASE WHEN r.tt IN ('PH', 'OS') THEN COALESCE(NULLIF(r.np, 0) / r.q, r.rt)
                        WHEN r.tt = 'TI' THEN COALESCE(NULLIF(r.cr, 0), r.pp)
                        ELSE COALESCE(last_cost, NULLIF(r.cr, 0), r.pp) END;
      IF p_method = 'AVG' THEN
        aq := aq + r.q; av := av + r.q * unit;
      ELSE
        lq := lq || r.q; lr := lr || unit; aq := aq + r.q; av := av + r.q * unit;
      END IF;
      IF r.tt = 'RT' AND inp THEN r_q := r_q + r.q; r_v := r_v + r.np; r_c := r_c + r.q * unit; act := TRUE; END IF;
    ELSE                                                                -- stock out
      IF p_method = 'AVG' THEN
        unit := CASE WHEN aq > 0 THEN av / aq ELSE COALESCE(last_cost, r.pp) END;
        cost := unit * r.q;
      ELSE
        unit := NULL;
        IF p_method = 'SERIAL' AND r.tt = 'SL' AND TRIM(COALESCE(r.sn, '')) <> '' THEN
          unit := fn_pos_serial_cost(r.pid, r.sn, r.q);          -- this very unit's purchase price
        END IF;
        IF unit IS NOT NULL THEN
          cost := unit * r.q; need := r.q; n := COALESCE(array_length(lq, 1), 0); k := 1;
          WHILE need > 0 AND k <= n LOOP                          -- take it out of its own purchase layer
            IF lr[k] = unit AND lq[k] > 0 THEN take := LEAST(need, lq[k]); lq[k] := lq[k] - take; need := need - take; END IF;
            k := k + 1;
          END LOOP;
          k := 1;
          WHILE need > 0 AND k <= n LOOP                          -- not found: from the oldest layers
            take := LEAST(need, lq[k]); lq[k] := lq[k] - take; need := need - take; k := k + 1;
          END LOOP;
        ELSE
          need := r.q; cost := 0; k := 1; n := COALESCE(array_length(lq, 1), 0);
          WHILE need > 0 AND k <= n LOOP
            take := LEAST(need, lq[k]);
            cost := cost + take * lr[k]; lq[k] := lq[k] - take; need := need - take;
            IF lq[k] = 0 THEN k := k + 1; END IF;
          END LOOP;
          IF need > 0 THEN cost := cost + need * COALESCE(last_cost, r.pp); END IF;   -- sold more than in stock
        END IF;
        -- drop the empty layers
        SELECT COALESCE(array_agg(a.q ORDER BY a.i), '{}'), COALESCE(array_agg(a.r ORDER BY a.i), '{}') INTO lq, lr
          FROM unnest(lq, lr) WITH ORDINALITY AS a(q, r, i) WHERE a.q > 0;
      END IF;
      aq := aq - r.q; av := av - cost; last_cost := cost / r.q;
      IF aq <= 0 AND p_method = 'AVG' THEN av := 0; END IF;
      IF inp THEN
        IF r.tt = 'SL' THEN s_q := s_q + r.q; s_v := s_v + r.np; s_c := s_c + cost; act := TRUE;
        ELSIF r.tt = 'DM' THEN d_q := d_q + r.q; d_c := d_c + cost; act := TRUE; END IF;
      END IF;
    END IF;
  END LOOP;
  IF cur_p IS NOT NULL AND (act OR aq <> 0) THEN
    product_id := cur_p; center_code := cur_c; sold_qty := s_q; sales_value := s_v; sales_cost := ROUND(s_c, 2);
    ret_qty := r_q; ret_value := r_v; ret_cost := ROUND(r_c, 2); dmg_qty := d_q; dmg_cost := ROUND(d_c, 2);
    close_qty := aq; close_value := ROUND(av, 2);
    RETURN NEXT;
  END IF;
END;
$$;


-- Product-wise profit / loss for a period (all branches added together when p_center is NULL)
CREATE OR REPLACE FUNCTION fn_pos_product_profit(p_from DATE, p_to DATE, p_center TEXT DEFAULT NULL,
                                                 p_product BIGINT DEFAULT NULL, p_method TEXT DEFAULT 'FIFO')
RETURNS TABLE (product_id BIGINT, product_code TEXT, product_name TEXT, group_name TEXT,
               sold_qty NUMERIC, net_sales NUMERIC, cost_of_sales NUMERIC, gross_profit NUMERIC, margin_pct NUMERIC,
               ret_qty NUMERIC, dmg_qty NUMERIC, dmg_cost NUMERIC, net_profit NUMERIC, close_qty NUMERIC, close_value NUMERIC)
LANGUAGE sql STABLE AS $$
  SELECT p.id, p.product_code::TEXT, (p.product_name || CASE WHEN p.model_no <> '' THEN ' - ' || p.model_no ELSE '' END)::TEXT,
         g.group_name::TEXT,
         SUM(x.sold_qty) - SUM(x.ret_qty),
         SUM(x.sales_value) - SUM(x.ret_value),
         SUM(x.sales_cost) - SUM(x.ret_cost),
         (SUM(x.sales_value) - SUM(x.ret_value)) - (SUM(x.sales_cost) - SUM(x.ret_cost)),
         CASE WHEN SUM(x.sales_value) - SUM(x.ret_value) <> 0
              THEN ROUND(((SUM(x.sales_value) - SUM(x.ret_value)) - (SUM(x.sales_cost) - SUM(x.ret_cost))) * 100
                         / (SUM(x.sales_value) - SUM(x.ret_value)), 2) END,
         SUM(x.ret_qty), SUM(x.dmg_qty), SUM(x.dmg_cost),
         (SUM(x.sales_value) - SUM(x.ret_value)) - (SUM(x.sales_cost) - SUM(x.ret_cost)) - SUM(x.dmg_cost),
         SUM(x.close_qty), SUM(x.close_value)
    FROM fn_pos_profit_rows(p_from, p_to, p_center, p_product, p_method) x
    JOIN pos_product p ON p.id = x.product_id LEFT JOIN pos_product_group g ON g.id = p.group_id
   GROUP BY p.id, p.product_code, p.product_name, p.model_no, g.group_name
   ORDER BY p.product_name;
$$;


-- Cost of one unit for the next stock out of a product in a branch on a date (used when a sale is saved,
-- so the accounts' cost of goods sold follows the same costing method as the profit report)
CREATE OR REPLACE FUNCTION fn_pos_unit_cost(p_product BIGINT, p_center TEXT, p_date DATE, p_qty NUMERIC,
                                            p_method TEXT DEFAULT 'FIFO', p_exclude_invoice BIGINT DEFAULT NULL)
RETURNS NUMERIC
LANGUAGE plpgsql STABLE AS $$
DECLARE
  r RECORD; lq NUMERIC[] := '{}'; lr NUMERIC[] := '{}'; aq NUMERIC := 0; av NUMERIC := 0; last_cost NUMERIC;
  unit NUMERIC; cost NUMERIC; need NUMERIC; take NUMERIC; k INT; n INT; pp NUMERIC;
BEGIN
  SELECT purchase_price INTO pp FROM pos_product WHERE id = p_product;
  FOR r IN
    SELECT iv.tran_type AS tt, l.quantity AS q, l.net_price AS np, l.cost_rate AS cr, l.rate AS rt, l.serial_no AS sn
      FROM pos_invoice_line l JOIN pos_invoice iv ON iv.id = l.invoice_id
     WHERE l.product_id = p_product AND iv.center_code = p_center AND iv.invoice_date <= p_date AND l.quantity > 0
       AND iv.tran_type IN ('OS', 'PH', 'TI', 'RT', 'SL', 'DM', 'PR', 'TO')
       AND (p_exclude_invoice IS NULL OR iv.id <> p_exclude_invoice)
     ORDER BY iv.invoice_date, CASE WHEN iv.tran_type IN ('OS', 'PH', 'TI', 'RT') THEN 0 ELSE 1 END, iv.id, l.id
  LOOP
    IF r.tt IN ('OS', 'PH', 'TI', 'RT') THEN
      unit := CASE WHEN r.tt IN ('PH', 'OS') THEN COALESCE(NULLIF(r.np, 0) / r.q, r.rt)
                        WHEN r.tt = 'TI' THEN COALESCE(NULLIF(r.cr, 0), pp) ELSE COALESCE(last_cost, NULLIF(r.cr, 0), pp) END;
      lq := lq || r.q; lr := lr || unit; aq := aq + r.q; av := av + r.q * unit;
    ELSE
      IF p_method = 'AVG' THEN
        unit := CASE WHEN aq > 0 THEN av / aq ELSE COALESCE(last_cost, pp) END; cost := unit * r.q;
      ELSE
        unit := NULL;
        IF p_method = 'SERIAL' AND r.tt = 'SL' AND TRIM(COALESCE(r.sn, '')) <> '' THEN
          unit := fn_pos_serial_cost(p_product, r.sn, r.q);
        END IF;
        need := r.q; cost := 0; n := COALESCE(array_length(lq, 1), 0);
        IF unit IS NOT NULL THEN
          cost := unit * r.q; k := 1;
          WHILE need > 0 AND k <= n LOOP
            IF lr[k] = unit AND lq[k] > 0 THEN take := LEAST(need, lq[k]); lq[k] := lq[k] - take; need := need - take; END IF;
            k := k + 1;
          END LOOP;
          k := 1;
          WHILE need > 0 AND k <= n LOOP take := LEAST(need, lq[k]); lq[k] := lq[k] - take; need := need - take; k := k + 1; END LOOP;
        ELSE
          k := 1;
          WHILE need > 0 AND k <= n LOOP
            take := LEAST(need, lq[k]); cost := cost + take * lr[k]; lq[k] := lq[k] - take; need := need - take;
            IF lq[k] = 0 THEN k := k + 1; END IF;
          END LOOP;
          IF need > 0 THEN cost := cost + need * COALESCE(last_cost, pp); END IF;
        END IF;
        SELECT COALESCE(array_agg(a.q ORDER BY a.i), '{}'), COALESCE(array_agg(a.r ORDER BY a.i), '{}') INTO lq, lr
          FROM unnest(lq, lr) WITH ORDINALITY AS a(q, r, i) WHERE a.q > 0;
      END IF;
      aq := aq - r.q; av := av - cost; last_cost := cost / r.q;
      IF aq <= 0 AND p_method = 'AVG' THEN av := 0; END IF;
    END IF;
  END LOOP;
  -- the next p_qty units
  IF p_method = 'AVG' THEN
    RETURN ROUND(CASE WHEN aq > 0 THEN av / aq ELSE COALESCE(last_cost, pp) END, 2);
  END IF;
  need := p_qty; cost := 0; k := 1; n := COALESCE(array_length(lq, 1), 0);
  WHILE need > 0 AND k <= n LOOP
    take := LEAST(need, lq[k]); cost := cost + take * lr[k]; need := need - take; k := k + 1;
  END LOOP;
  IF need > 0 THEN cost := cost + need * COALESCE(last_cost, pp); END IF;
  RETURN ROUND(cost / NULLIF(p_qty, 0), 2);
END;
$$;
