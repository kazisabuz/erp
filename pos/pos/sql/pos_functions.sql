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
